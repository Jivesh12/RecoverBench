"""Probe ArduCopter SITL battery: hover, inject a battery fault, print what the autopilot reports.
usage: ap_battery_probe.py cap <Ah> | volt <V>"""
import sys, time
from pymavlink import mavutil

fault, val = sys.argv[1], float(sys.argv[2])
m = mavutil.mavlink_connection("tcp:127.0.0.1:5760")
m.wait_heartbeat()
T = (m.target_system, m.target_component)
mav = mavutil.mavlink


def setp(name, v):
    m.mav.param_set_send(*T, name.encode(), v, mav.MAV_PARAM_TYPE_REAL32)
    time.sleep(1.0)


def cmd(c, *p):
    p = list(p) + [0] * (7 - len(p))
    m.mav.command_long_send(*T, c, 0, *p)


setp("SIM_BATT_CAP_AH", 3.3)  # match BATT_CAPACITY (3300 mAh)
for mid in (1, 30, 33, 147):  # SYS_STATUS, ATTITUDE, GLOBAL_POSITION_INT, BATTERY_STATUS
    cmd(mav.MAV_CMD_SET_MESSAGE_INTERVAL, mid, 500000)
m.set_mode_apm("GUIDED")
for _ in range(60):  # arm once the EKF is ready
    cmd(mav.MAV_CMD_COMPONENT_ARM_DISARM, 1)
    hb = m.recv_match(type="HEARTBEAT", blocking=True, timeout=3)
    if hb and hb.base_mode & mav.MAV_MODE_FLAG_SAFETY_ARMED:
        break
    time.sleep(2)
else:
    sys.exit("could not arm")
cmd(mav.MAV_CMD_NAV_TAKEOFF, 0, 0, 0, 0, 0, 0, 30)

t_inj = t_hover = None
last = -99.0
print("   t_s   alt_m      V     I_A  rem%  used_mAh")
while True:
    msg = m.recv_match(type="SYS_STATUS", blocking=True, timeout=10)
    if msg is None:
        sys.exit("no data")
    att, gp, bs = (m.messages.get(k) for k in ("ATTITUDE", "GLOBAL_POSITION_INT", "BATTERY_STATUS"))
    if not (att and gp and bs):
        continue
    t, alt = att.time_boot_ms / 1000.0, gp.relative_alt / 1000.0
    if t_hover is None and alt >= 28.0:
        t_hover = t
    if t_hover is not None and t_inj is None and t - t_hover >= 30.0:
        t_inj = t
        setp("SIM_BATT_CAP_AH" if fault == "cap" else "SIM_BATT_VOLTAGE", val)
        print(f"--- INJECT {fault}={val} at t={t:.0f}")
    if t - last >= 5.0:
        last = t
        print(f"{t:6.0f} {alt:7.1f} {msg.voltage_battery/1000:7.2f} {msg.current_battery/100:7.1f} "
              f"{msg.battery_remaining:5d} {bs.current_consumed:9d}")
    if t_inj is not None and t - t_inj >= 150.0:
        break
