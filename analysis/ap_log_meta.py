"""Fault timing facts from an ArduPilot dataflash log. All times are log seconds (TimeUS/1e6)."""
import json
import sys
from pymavlink import mavutil

FAULT = {"SIM_GPS1_ENABLE": lambda v: v == 0, "SIM_ENGINE_FAIL": lambda v: v != 0,
         "SIM_BATT_CAP_AH": lambda v: 0 < v < 3.0}
m = mavutil.mavlink_connection(sys.argv[1])
msgs = []
while True:
    x = m.recv_match(type=["ARM", "PARM", "MODE", "ERR"], blocking=False)
    if x is None:
        break
    msgs.append(x)
t_arm = max((x.TimeUS / 1e6 for x in msgs if x.get_type() == "ARM" and x.ArmState == 1), default=None)
out = {"t_arm_log": t_arm, "t_inj_log": None, "fault_param": None, "t_mode_change": None, "mode": None,
       "mode_reason": None, "t_first_err": None, "first_err": None}
for x in msgs:
    t = x.TimeUS / 1e6
    if t_arm is None or t < t_arm:
        continue
    k = x.get_type()
    if k == "PARM" and out["t_inj_log"] is None and x.Name in FAULT and FAULT[x.Name](x.Value):
        out["t_inj_log"], out["fault_param"] = t, x.Name
    elif out["t_inj_log"] is not None and t >= out["t_inj_log"]:
        if k == "MODE" and out["t_mode_change"] is None:
            out["t_mode_change"], out["mode"], out["mode_reason"] = t, int(x.ModeNum), int(getattr(x, "Rsn", -1))
        elif k == "ERR" and out["t_first_err"] is None:
            out["t_first_err"], out["first_err"] = t, [int(x.Subsys), int(x.ECode)]
json.dump(out, open(sys.argv[2], "w"), indent=1)
print(json.dumps(out))
