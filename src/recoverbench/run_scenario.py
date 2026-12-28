import argparse
import asyncio
import json
import math
import sys
import time

import pandas as pd
from mavsdk import System

from faults import PX4Injector
from nominal import horiz_dist, logger, ne_to_latlon, wait_until, watchers
from hazards import layout_for
from planner import path_length
from supervisor import DrainDetector, decide


async def fly_square(drone, s, spec, home):
    side = spec["side_m"]
    for n, e in [(side, 0.0), (side, side), (0.0, side), (0.0, 0.0)]:
        lat, lon = ne_to_latlon(home[0], home[1], n, e)
        await drone.action.goto_location(lat, lon, home[2] + spec["altitude_m"], 0.0)
        await wait_until(lambda: horiz_dist(s["lat"], s["lon"], lat, lon) < 3.0,
                         120, "waypoint")
    await drone.action.land()


def local_ne(home, lat, lon):
    n = horiz_dist(home[0], home[1], lat, home[1]) * (1 if lat >= home[0] else -1)
    e = horiz_dist(home[0], home[1], home[0], lon) * (1 if lon >= home[1] else -1)
    return n, e


async def fly_path(drone, s, spec, home, path, alt=None):
    alt = spec["altitude_m"] if alt is None else alt
    for n, e in path[1:]:
        lat, lon = ne_to_latlon(home[0], home[1], n, e)
        await drone.action.goto_location(lat, lon, home[2] + alt, 0.0)
        await wait_until(lambda: horiz_dist(s["lat"], s["lon"], lat, lon) < 3.0, 90, "diversion")
    await drone.action.land()


async def battery_strategy(drone, s, spec, ev, t0, t_arm, mission, home):
    k, strat = spec["speed_factor"], spec["strategy"]
    det, lay = DrainDetector(warmup_s=36.0), layout_for(spec["seed"], spec["side_m"])
    det.t0 = 0.0                                  # warmup counts from arming
    try:
        async for b in drone.telemetry.battery():
            pct = b.remaining_percent
            if pct != pct:                        # NaN before the first real reading
                continue
            t = (time.monotonic() - t_arm) * k
            det.update(t, pct)
            if det.alarm_t is None:
                continue
            if strat in ("supervisor", "supervisor2", "supervisor3") and det.tte_s() is None and t - det.alarm_t < 8.0:
                continue
            break
        ev["detect_sim_s"] = det.alarm_t
        ev["decide_sim_s"] = t
        ev["decide_sim_s"] = t
        ev["detect_wall"] = time.monotonic() - t0
        mission.cancel()
        pos = local_ne(home, s["lat"], s["lon"])
        if strat == "land_det":
            ev["decision"] = "land_now"
            await drone.action.land()
            return
        if strat == "divert_straight":
            tgt = min(lay.targets(), key=lambda d: math.hypot(pos[0] - d.x, pos[1] - d.y) - d.r)
            path, ev["decision"] = [pos, (tgt.x, tgt.y)], "divert"
        else:
            tte = det.tte_s() or 0.0
            ev["tte_est_s"] = tte
            v2 = strat in ("supervisor2", "supervisor3")
            d = decide(lay.nofly, lay.targets(), pos, spec["speed_ms"], s["rel_alt"], tte,
                       safety=0.75 if v2 else 1.0, v2=v2,
                       noland=lay.noland if strat == "supervisor3" else ())
            ev["decision"] = d["action"]
            ev["divert_kind"] = d.get("kind")
            if d["action"] == "land_now":
                await drone.action.land()
                return
            path = d["path"]
        ev["path_len_m"] = path_length(path)
        await fly_path(drone, s, spec, home, path, alt=8.0 if strat in ("supervisor2", "supervisor3") else None)
    except Exception as exc:
        ev["strategy_error"] = repr(exc)
        try:
            await drone.action.land()
        except Exception:
            pass


async def fault_task(drone, s, spec, ev, t0, mission):
    k = spec["speed_factor"]
    target = spec["t_inject_s"] * spec["speed_ms"]
    travelled, prev = 0.0, (s["lat"], s["lon"])
    while travelled < target:
        await asyncio.sleep(0.1)
        cur = (s["lat"], s["lon"])
        travelled += horiz_dist(prev[0], prev[1], cur[0], cur[1])
        prev = cur
    ev["inject_wall"] = time.monotonic() - t0
    if spec["fault_type"] != "none":
        try:
            await PX4Injector().inject(drone, spec["fault_type"], spec.get("drain_s"))
        except Exception as exc:
            ev["inject_error"] = repr(exc)
    if spec["strategy"] == "land_now":
        mission.cancel()
        await asyncio.sleep(spec["detect_delay_s"] / k)
        ev["land_cmd_wall"] = time.monotonic() - t0
        try:
            await drone.action.land()
        except Exception as exc:
            ev["land_error"] = repr(exc)


async def run(spec):
    k = spec["speed_factor"]
    drone = System()
    await drone.connect(system_address="udpin://0.0.0.0:14540")
    async for st in drone.core.connection_state():
        if st.is_connected:
            break
    async for h in drone.telemetry.health():
        if h.is_global_position_ok and h.is_home_position_ok:
            break

    s, rows, ev = {}, [], {}
    t0 = time.monotonic()
    tasks = await watchers(drone, s)
    tasks.append(asyncio.create_task(logger(s, rows, t0)))
    result = "completed"
    mission = fault = strat_task = None
    try:
        await wait_until(lambda: "lat" in s and "armed" in s, 20, "telemetry")
        home = (s["lat"], s["lon"], s["abs_alt"])
        await drone.action.set_takeoff_altitude(spec["altitude_m"])
        await drone.action.arm()
        t_arm = time.monotonic()
        await drone.action.takeoff()
        await wait_until(lambda: s["rel_alt"] > spec["altitude_m"] - 1.5, 60, "takeoff")
        ev["armed_seen"] = True
        await drone.param.set_param_float("MPC_XY_CRUISE", spec["speed_ms"])
        t_start = time.monotonic()
        ev["mission_start_wall"] = t_start - t0

        mission = asyncio.create_task(fly_square(drone, s, spec, home))

        def note(task):
            if not task.cancelled() and task.exception():
                ev["mission_error"] = repr(task.exception())

        mission.add_done_callback(note)
        fault = asyncio.create_task(fault_task(drone, s, spec, ev, t0, mission))
        if spec["strategy"] in ("land_det", "divert_straight", "supervisor", "supervisor2", "supervisor3"):
            strat_task = asyncio.create_task(
                battery_strategy(drone, s, spec, ev, t0, t_arm, mission, home))

        deadline = t_start + spec["timeout_s"] / k
        while not s.get("armed") is False:
            if time.monotonic() > deadline:
                result = "timeout"
                break
            await asyncio.sleep(0.5)
    except Exception as exc:
        result = f"error: {exc!r}"
    finally:
        for t in tasks + [x for x in (mission, fault, strat_task) if x is not None]:
            t.cancel()
        df = pd.DataFrame(rows)
        df["run_id"] = spec["run_id"]
        df.to_parquet(f"/work/data/runs/{spec['run_id']}.parquet")
        print("RESULT " + json.dumps({"run_id": spec["run_id"], "result": result, **ev}))
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    sys.exit(asyncio.run(run(json.loads(ap.parse_args().spec))))
