"""Convert an ArduPilot dataflash log (.BIN) to the same table layout as the PX4 ULog pipeline.
usage: ap_log_to_parquet.py in.BIN out.parquet     (needs pymavlink: run inside the rb-apsim container)"""
import sys
import numpy as np
import pandas as pd
from pymavlink import mavutil

HZ = 20.0


def read(path):
    m = mavutil.mavlink_connection(path)
    sim, bat, arm = [], [], []
    while True:
        msg = m.recv_match(type=["SIM2", "BAT", "ARM"])
        if msg is None:
            break
        t, k = msg.TimeUS * 1e-6, msg.get_type()
        if k == "SIM2":
            sim.append((t, msg.PN, msg.PE, msg.PD, msg.VN, msg.VE, msg.VD))
        elif k == "BAT" and msg.Inst == 0:
            bat.append((t, msg.Volt, msg.Curr, msg.CurrTot, msg.RemPct))
        elif k == "ARM":
            arm.append((t, int(msg.ArmState)))
    return np.array(sim), np.array(bat), arm


def convert(path):
    sim, bat, arm = read(path)
    t_abs = np.arange(sim[0, 0], sim[-1, 0], 1.0 / HZ)
    col = lambda a, j: np.interp(t_abs, a[:, 0], a[:, j])
    out = pd.DataFrame({"t": t_abs - t_abs[0]})
    first_arm = next((t for t, s in arm if s == 1), t_abs[-1])
    pre = sim[sim[:, 0] < first_arm]
    rest = np.median(pre[:, 3]) if len(pre) else sim[0, 3]
    out["gt_x"], out["gt_y"], out["gt_z"] = col(sim, 1), col(sim, 2), col(sim, 3) - rest
    out["gt_vx"], out["gt_vy"], out["gt_vz"] = col(sim, 4), col(sim, 5), col(sim, 6)
    for c in ("est_x", "est_y", "est_z", "est_vx", "est_vy", "est_vz"):
        out[c] = np.nan
    if len(bat):
        out["batt_voltage_v"], out["batt_current_a"] = col(bat, 1), col(bat, 2)
        out["batt_discharged_mah"], out["batt_remaining"] = col(bat, 3), col(bat, 4) / 100.0
    else:
        for c in ("batt_voltage_v", "batt_current_a", "batt_discharged_mah", "batt_remaining"):
            out[c] = np.nan
    state = np.ones(len(t_abs))
    ev = arm + [(t_abs[-1] + 1.0, 0)]
    for (ta, s), (tb, _) in zip(ev, ev[1:]):
        if s == 1:
            state[(t_abs >= ta) & (t_abs < tb)] = 2.0
    alt = -out["gt_z"].to_numpy()
    out["land_landed"] = (alt < 0.15).astype(float)
    out["land_ground_contact"] = out["land_landed"]
    out["stat_nav_state"] = 0.0
    out["stat_arming_state"] = state
    out["stat_failsafe"] = 0.0
    out["t_abs"] = t_abs
    return out


if __name__ == "__main__":
    df = convert(sys.argv[1])
    df.to_parquet(sys.argv[2])
    print(f"{len(df)} rows, {df.t.iloc[-1]:.1f} s")
    armed = df.stat_arming_state == 2
    seg = (armed != armed.shift()).cumsum()
    for _, g in df[armed].groupby(seg[armed]):
        print(f"armed {g.t.iloc[0]:6.1f}-{g.t.iloc[-1]:6.1f} s: max alt {-g.gt_z.min():5.1f} m, "
              f"max north {g.gt_x.max():5.1f} m, final alt {-g.gt_z.iloc[-1]:4.1f} m, "
              f"V {g.batt_voltage_v.iloc[0]:.2f}->{g.batt_voltage_v.iloc[-1]:.2f}")
