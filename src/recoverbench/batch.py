import argparse
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis"))
from ulog_to_parquet import convert  # noqa: E402

LOGDIR = "/px4/build/px4_sitl_default/rootfs/log"


def sh(cmd, check=True):
    return subprocess.run(cmd, check=check, capture_output=True, text=True)


def start_sim(speed):
    sh(["docker", "rm", "-f", "px4"], check=False)
    sh(["docker", "run", "-dit", "--name", "px4",
        "-e", f"PX4_SIM_SPEED_FACTOR={speed}",
        "-v", f"{ROOT}:/work", "rb-sim",
        "bash", "-c", "cd /px4 && make px4_sitl gz_x500"])
    t0 = time.time()
    while time.time() - t0 < 180:
        r = sh(["docker", "logs", "px4"], check=False)
        if "Startup script returned successfully" in (r.stdout + r.stderr):
            return
        time.sleep(2)
    raise TimeoutError("simulator did not become ready")


def one_run(i, speed, keep_ulog):
    run_id = f"nominal_{i:03d}"
    row = {"run_id": run_id}
    try:
        start_sim(speed)
        r = sh(["docker", "exec", "px4", "python3",
                "/work/src/recoverbench/nominal.py", "--run-id", run_id], check=False)
        mission = (r.stdout.strip().splitlines() or ["no output"])[-1]
        row["mission_ok"] = f": ok," in mission
        ulg = sh(["docker", "exec", "px4", "sh", "-c",
                  f"ls -t {LOGDIR}/*/*.ulg | head -1"]).stdout.strip()
        local = ROOT / "data" / "ulog" / f"{run_id}.ulg"
        local.parent.mkdir(parents=True, exist_ok=True)
        sh(["docker", "cp", f"px4:{ulg}", str(local)])
        g = convert(str(local), str(ROOT / "data" / "runs" / f"{run_id}_ulog.parquet"))
        a = g[g["stat_arming_state"] == 2]
        row["armed_sim_s"] = float(a.t.max() - a.t.min())
        row["max_alt_m"] = float((-a.gt_z).max())
        row["max_speed_ms"] = float(np.hypot(a.gt_vx, a.gt_vy).max())
        row["landing_err_m"] = float(np.hypot(a.gt_x.iloc[-1] - a.gt_x.iloc[0],
                                              a.gt_y.iloc[-1] - a.gt_y.iloc[0]))
        if not keep_ulog:
            local.unlink()
    except Exception as exc:
        row["mission_ok"] = False
        row["error"] = repr(exc)
    finally:
        sh(["docker", "rm", "-f", "px4"], check=False)
    return row


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=2)
    ap.add_argument("--speed", type=int, default=4)
    ap.add_argument("--keep-ulog", action="store_true")
    a = ap.parse_args()
    (ROOT / "data" / "runs").mkdir(parents=True, exist_ok=True)
    rows = []
    for i in range(a.n):
        rows.append(one_run(i, a.speed, a.keep_ulog))
        print(rows[-1], flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(ROOT / "data" / "nominal_summary.csv", index=False)
    print(df.describe().round(2))
