import sys

import numpy as np
import pandas as pd
from pyulog import ULog

SPECS = {
    "gt": ("vehicle_local_position_groundtruth", ["x", "y", "z", "vx", "vy", "vz"]),
    "est": ("vehicle_local_position", ["x", "y", "z", "vx", "vy", "vz"]),
    "batt": ("battery_status", ["voltage_v", "current_a", "discharged_mah", "remaining"]),
    "land": ("vehicle_land_detected", ["landed", "ground_contact"]),
    "stat": ("vehicle_status", ["nav_state", "arming_state", "failsafe"]),
}


def load(u, name, cols):
    ds = [d for d in u.data_list if d.name == name and d.multi_id == 0]
    if not ds:
        return None
    d = ds[0].data
    keep = [c for c in cols if c in d]
    df = pd.DataFrame({"t": d["timestamp"] / 1e6, **{c: d[c] for c in keep}})
    return df.sort_values("t")


def convert(ulg_path, out_path, hz=20):
    u = ULog(ulg_path)
    frames = {k: load(u, *v) for k, v in SPECS.items()}
    gt = frames["gt"]
    grid = pd.DataFrame({"t": np.arange(gt.t.min(), gt.t.max(), 1.0 / hz)})
    for k, df in frames.items():
        if df is None:
            continue
        df = df.rename(columns={c: f"{k}_{c}" for c in df.columns if c != "t"})
        grid = pd.merge_asof(grid, df, on="t", direction="backward")
    grid["t_abs"] = grid["t"]
    grid["t"] -= grid["t"].iloc[0]
    grid.to_parquet(out_path)
    return grid


if __name__ == "__main__":
    g = convert(sys.argv[1], sys.argv[2])
    print("rows", len(g), "sim_seconds", round(g.t.max(), 1))
    print("max altitude (m)", round(float((-g.gt_z).max()), 1))
    print("max speed (m/s)", round(float(np.hypot(g.gt_vx, g.gt_vy).max()), 1))
    print("columns", list(g.columns))
