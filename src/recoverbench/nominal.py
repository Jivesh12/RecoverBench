import argparse
import asyncio
import math
import sys
import time

import pandas as pd
from mavsdk import System

ALT = 30.0
SPEED = 5.0
SIDE = 100.0
WAYPOINTS_NE = [(SIDE, 0.0), (SIDE, SIDE), (0.0, SIDE), (0.0, 0.0)]
M_PER_DEG = 111320.0


def ne_to_latlon(lat0, lon0, north, east):
    lat = lat0 + north / M_PER_DEG
    lon = lon0 + east / (M_PER_DEG * math.cos(math.radians(lat0)))
    return lat, lon


def horiz_dist(lat1, lon1, lat2, lon2):
    dn = (lat2 - lat1) * M_PER_DEG
    de = (lon2 - lon1) * M_PER_DEG * math.cos(math.radians(lat1))
    return math.hypot(dn, de)


async def wait_until(cond, timeout, what):
    start = time.monotonic()
    while not cond():
        if time.monotonic() - start > timeout:
            raise TimeoutError(what)
        await asyncio.sleep(0.2)


async def watchers(drone, s):
    async def pos():
        async for p in drone.telemetry.position():
            s.update(lat=p.latitude_deg, lon=p.longitude_deg,
                     abs_alt=p.absolute_altitude_m, rel_alt=p.relative_altitude_m)

    async def vel():
        async for v in drone.telemetry.velocity_ned():
            s.update(vn=v.north_m_s, ve=v.east_m_s, vd=v.down_m_s)

    async def att():
        async for a in drone.telemetry.attitude_euler():
            s.update(roll=a.roll_deg, pitch=a.pitch_deg, yaw=a.yaw_deg)

    async def bat():
        async for b in drone.telemetry.battery():
            s.update(batt_v=b.voltage_v, batt_remaining=b.remaining_percent)

    async def mode():
        async for m in drone.telemetry.flight_mode():
            s.update(mode=str(m))

    async def in_air():
        async for a in drone.telemetry.in_air():
            s.update(in_air=a)

    async def armed():
        async for a in drone.telemetry.armed():
            s.update(armed=a)

    return [asyncio.create_task(f()) for f in (pos, vel, att, bat, mode, in_air, armed)]


async def logger(s, rows, t0):
    while True:
        rows.append({"t": time.monotonic() - t0, **s})
        await asyncio.sleep(0.1)


async def fly(run_id, out_dir):
    drone = System()
    await drone.connect(system_address="udpin://0.0.0.0:14540")
    async for st in drone.core.connection_state():
        if st.is_connected:
            break
    async for h in drone.telemetry.health():
        if h.is_global_position_ok and h.is_home_position_ok:
            break

    s, rows = {}, []
    t0 = time.monotonic()
    tasks = await watchers(drone, s)
    tasks.append(asyncio.create_task(logger(s, rows, t0)))
    result = "ok"
    try:
        await wait_until(lambda: "lat" in s and "armed" in s, 20, "telemetry")
        home_lat, home_lon, home_alt = s["lat"], s["lon"], s["abs_alt"]

        await drone.action.set_takeoff_altitude(ALT)
        await drone.action.arm()
        await drone.action.takeoff()
        await wait_until(lambda: s["rel_alt"] > ALT - 1.5, 60, "takeoff")

        await drone.param.set_param_float("MPC_XY_CRUISE", SPEED)
        for n, e in WAYPOINTS_NE:
            lat, lon = ne_to_latlon(home_lat, home_lon, n, e)
            await drone.action.goto_location(lat, lon, home_alt + ALT, 0.0)
            await wait_until(
                lambda: horiz_dist(s["lat"], s["lon"], lat, lon) < 3.0,
                120, "waypoint")

        await drone.action.land()
        await wait_until(lambda: not s.get("in_air", True), 120, "landing")
        await wait_until(lambda: not s.get("armed", True), 60, "disarm")
    except Exception as exc:
        result = f"fail: {exc!r}"
    finally:
        for t in tasks:
            t.cancel()
        df = pd.DataFrame(rows)
        df["run_id"] = run_id
        df["result"] = result
        df.to_parquet(f"{out_dir}/{run_id}.parquet")
        print(f"{run_id}: {result}, rows={len(df)}, duration={df['t'].max():.1f}s")
    return 0 if result == "ok" else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", default="nominal_000")
    ap.add_argument("--out", default="/work/data/runs")
    a = ap.parse_args()
    sys.exit(asyncio.run(fly(a.run_id, a.out)))
