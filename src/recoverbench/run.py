import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from pyulog import ULog

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "recoverbench"))
from batch import LOGDIR, sh  # noqa: E402
from faults import boot_env  # noqa: E402
from hazards import layout_for, score  # noqa: E402
from scenario import load, resolve  # noqa: E402
from ulog_to_parquet import convert  # noqa: E402


def start_sim(speed, env):
    sh(["docker", "rm", "-f", "px4"], check=False)
    cmd = ["docker", "run", "-dit", "--name", "px4", "-e", f"PX4_SIM_SPEED_FACTOR={speed}"]
    for key, val in env.items():
        cmd += ["-e", f"{key}={val}"]
    cmd += ["-v", f"{ROOT}:/work", "rb-sim", "bash", "-c",
            "cd /px4 && make px4_sitl gz_x500"]
    sh(cmd)
    t0 = time.time()
    while time.time() - t0 < 180:
        r = sh(["docker", "logs", "px4"], check=False)
        if "Startup script returned successfully" in (r.stdout + r.stderr):
            return
        time.sleep(2)
    raise TimeoutError("simulator did not start")


def injection_time(u, fault_type):
    if fault_type == "battery_sag":
        for ts, k, v in u.changed_parameters:
            if k == "SIM_BAT_MIN_PCT" and float(v) == 0.0:
                return ts * 1e-6
        return None
    if fault_type == "gps_loss":
        for ts, name, val in u.changed_parameters:
            if name == "EKF2_GPS_CTRL" and val == 0:
                return ts / 1e6
        return None
    for d in u.data_list:
        if d.name == "vehicle_command":
            idx = np.where(d.data["command"] == 420)[0]
            if len(idx):
                return d.data["timestamp"][idx[0]] / 1e6
    return None


def metrics(g, t_inj):
    a = g[g.stat_arming_state == 2].copy()
    z0 = a.gt_z.iloc[0]
    a["alt"] = z0 - a.gt_z
    out = {"armed_sim_s": float(a.t.max() - a.t.min()),
           "max_alt_m": float(a.alt.max()),
           "end_alt_m": float(a.alt.iloc[-1]),
           "end_offset_m": float(np.hypot(a.gt_x.iloc[-1] - a.gt_x.iloc[0],
                                          a.gt_y.iloc[-1] - a.gt_y.iloc[0]))}
    if t_inj is None:
        return out
    post = a[a.t_abs >= t_inj]
    if len(post) < 2:
        return out
    out["alt_at_fault_m"] = float(post.alt.iloc[0])
    out["peak_down_ms"] = float(post.gt_vz.max())
    out["hard_descent"] = bool(out["peak_down_ms"] > 5.0)
    out["brownout"] = False
    out["t_empty_after_fault_s"] = None
    if "batt_remaining" in post:
        e = post[post.batt_remaining <= 0.005]
        if len(e):
            t_e = float(e.t_abs.iloc[0])
            out["t_empty_after_fault_s"] = t_e - t_inj
            out["alt_at_empty_m"] = float(post[post.t_abs <= t_e].alt.iloc[-1])
            out["brownout"] = bool(out["alt_at_empty_m"] > 1.0)
    down = post[post.alt < 1.0]
    out["reached_ground"] = bool(len(down))
    if len(down):
        t_td = float(down.t_abs.iloc[0])
        out["time_to_ground_s"] = t_td - t_inj
        w = a[(a.t_abs >= t_td - 1.5) & (a.t_abs <= t_td)]
        out["impact_speed_ms"] = float(w.gt_vz.abs().max())
        out["crash"] = bool(out["impact_speed_ms"] > 3.0)
    else:
        out["time_to_ground_s"] = None
        out["impact_speed_ms"] = None
        out["crash"] = None
    return out


def hazard_metrics(g, lay):
    a = g[g.stat_arming_state == 2]
    x = (a.gt_x - a.gt_x.iloc[0]).to_numpy()
    y = (a.gt_y - a.gt_y.iloc[0]).to_numpy()
    alt = (a.gt_z.iloc[0] - a.gt_z).to_numpy()
    up = int(np.argmax(alt > 5.0)) if (alt > 5.0).any() else 0
    after = alt[up:] < 1.0
    k = up + int(np.argmax(after)) if after.any() else len(alt) - 1
    return score(lay, list(zip(x, y)), (float(x[k]), float(y[k])))


def finish_row(row, g, lay):
    row.update(hazard_metrics(g, lay))
    row["success"] = bool(row.get("result") == "completed" and not row.get("brownout")
                          and not row.get("crash") and not row["touchdown_in_noland"]
                          and not row["nofly_violation"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario")
    ap.add_argument("--speed", type=int, default=4)
    ap.add_argument("--keep-ulog", action="store_true")
    a = ap.parse_args()

    sc = load(a.scenario)
    spec = {**resolve(sc), "run_id": f"{sc.id}_{sc.strategy}_s{sc.seed}",
            "fault_type": sc.fault.type, "drain_s": sc.fault.drain_s, "seed": sc.seed, "strategy": sc.strategy,
            "side_m": sc.mission.side_m, "speed_factor": a.speed,
            "timeout_s": max(sc.timeout_s, 400), "detect_delay_s": 1.0}
    rid = spec["run_id"]
    row = {"run_id": rid, "scenario": sc.id, "strategy": sc.strategy, "seed": sc.seed,
           "fault": sc.fault.type}
    try:
        start_sim(a.speed, boot_env(sc.fault.type))
        r = sh(["docker", "exec", "px4", "python3", "/work/src/recoverbench/run_scenario.py",
                "--spec", json.dumps(spec)], check=False)
        line = [x for x in r.stdout.splitlines() if x.startswith("RESULT ")]
        row.update(json.loads(line[-1][7:]) if line else {"result": "no RESULT line",
                                                          "stderr": r.stderr[-400:]})
        ulg = sh(["docker", "exec", "px4", "sh", "-c",
                  f"ls -t {LOGDIR}/*/*.ulg | head -1"]).stdout.strip()
        local = ROOT / "data" / "ulog" / f"{rid}.ulg"
        local.parent.mkdir(parents=True, exist_ok=True)
        sh(["docker", "cp", f"px4:{ulg}", str(local)])
        g = convert(str(local), str(ROOT / "data" / "runs" / f"{rid}_ulog.parquet"))
        t_inj = injection_time(ULog(str(local)), sc.fault.type)
        row["t_inj_sim"] = t_inj
        row.update(metrics(g, t_inj))
        finish_row(row, g, layout_for(sc.seed, sc.mission.side_m))
        if not a.keep_ulog:
            local.unlink()
    except Exception as exc:
        row["error"] = repr(exc)
    finally:
        sh(["docker", "rm", "-f", "px4"], check=False)
    (ROOT / "data" / "runs" / f"{rid}_metrics.json").write_text(json.dumps(row, indent=2))
    print(json.dumps(row, indent=2))
