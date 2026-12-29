"""Host orchestrator for ArduPilot SITL runs: python src/recoverbench/run_ap.py scenarios/X.yaml [--speed 4]"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
import pandas as pd  # noqa: E402
from recoverbench.scenario import load, resolve  # noqa: E402
from recoverbench.run import metrics, finish_row, layout_for  # noqa: E402

J = lambda o: o.item() if hasattr(o, 'item') else str(o)  # noqa: E731  (numpy -> json)


def sh(cmd, check=True):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd[:4])}: {r.stderr[-300:]}")
    return r


def start_sim(speed):
    sh(["docker", "rm", "-f", "ap"], check=False)
    sh(["docker", "run", "-d", "--name", "ap", "-e", "PYTHONUNBUFFERED=1", "-v", f"{ROOT}:/work", "rb-apsim",
        "Tools/autotest/sim_vehicle.py", "-v", "ArduCopter", "-f", "quad", "--no-rebuild", "--no-mavproxy",
        "-w", "--speedup", str(speed)])
    time.sleep(25)


def summary(g):
    """Last armed period of the ground-truth table: basic flight facts."""
    armed = g[g.stat_arming_state == 2]
    seg = (armed.index.to_series().diff().fillna(1) != 1).cumsum().values
    a = armed[seg == seg[-1]]
    alt = -a.gt_z
    off = ((a.gt_x.iloc[-1] - a.gt_x.iloc[0]) ** 2 + (a.gt_y.iloc[-1] - a.gt_y.iloc[0]) ** 2) ** 0.5
    return dict(armed_sim_s=round(float(a.t.iloc[-1] - a.t.iloc[0]), 1), max_alt_m=round(float(alt.max()), 1),
                end_alt_m=round(float(alt.iloc[-1]), 2), end_offset_m=round(float(off), 1),
                peak_down_ms=round(float(a.gt_vz.max()), 2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario")
    ap.add_argument("--speed", type=int, default=4)
    a = ap.parse_args()
    sc = load(a.scenario)
    rid = f"ap_{sc.id}_{sc.strategy}_s{sc.seed}"
    spec = {**resolve(sc), "run_id": rid, "autopilot": "ardupilot", "fault_type": sc.fault.type,
            "drain_s": sc.fault.drain_s, "seed": sc.seed, "strategy": sc.strategy, "side_m": sc.mission.side_m,
            "speed_factor": a.speed, "timeout_s": max(sc.timeout_s, 400), "detect_delay_s": 1.0}
    row = {"run_id": rid, "scenario": sc.id, "strategy": sc.strategy, "seed": sc.seed, "fault": sc.fault.type,
           "autopilot": "ardupilot"}
    try:
        start_sim(a.speed)
        r = sh(["docker", "exec", "ap", "timeout", "1500", "python3", "/work/src/recoverbench/run_scenario.py",
                "--spec", json.dumps(spec)], check=False)
        line = [x for x in r.stdout.splitlines() if x.startswith("RESULT ")]
        row.update(json.loads(line[-1][7:]) if line else {"result": "no RESULT line", "stderr": r.stderr[-400:]})
        binpath = sh(["docker", "exec", "ap", "sh", "-c", "ls -t /ardupilot/logs/*.BIN | head -1"]).stdout.strip()
        (ROOT / "data" / "aplog").mkdir(parents=True, exist_ok=True)
        sh(["docker", "cp", f"ap:{binpath}", str(ROOT / "data" / "aplog" / f"{rid}.BIN")])
        sh(["docker", "exec", "ap", "python3", "/work/analysis/ap_log_to_parquet.py", binpath,
            f"/work/data/runs/{rid}_ulog.parquet"])
        g = pd.read_parquet(ROOT / "data" / "runs" / f"{rid}_ulog.parquet")
        row.update(summary(g))
        sh(["docker", "exec", "ap", "python3", "/work/analysis/ap_log_meta.py", binpath,
            f"/work/data/runs/{rid}_meta.json"])
        meta = json.loads((ROOT / "data" / "runs" / f"{rid}_meta.json").read_text())
        a_ = g[g.stat_arming_state == 2]
        seg = (a_.index.to_series().diff().fillna(1) != 1).cumsum().values
        g2 = g.loc[a_[seg == seg[-1]].index[0]:]
        row.update(metrics(g2, meta["t_inj_log"]))
        took = meta["mode_reason"] is not None and meta["mode_reason"] >= 3  # reason 2 = our own GCS command
        row["autopilot_took_over"] = bool(took)
        row["mode_reason"] = meta["mode_reason"]
        row["native_detect_s"] = (meta["t_mode_change"] - meta["t_inj_log"]) if took and meta["t_inj_log"] else None
        finish_row(row, g2, layout_for(sc.seed, sc.mission.side_m))
    except Exception as exc:
        row["error"] = repr(exc)
    finally:
        sh(["docker", "rm", "-f", "ap"], check=False)
    (ROOT / "data" / "runs" / f"{rid}_metrics.json").write_text(json.dumps(row, indent=2, default=J))
    print(json.dumps(row, indent=2, default=J))
