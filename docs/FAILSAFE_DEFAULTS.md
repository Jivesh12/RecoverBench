# Failsafe defaults: PX4 v1.17.0 versus ArduPilot Copter

Status: partly filled from the documentation. TODO means not yet verified.

| Fault | PX4 behavior and parameters | ArduPilot Copter behavior and parameters |
| --- | --- | --- |
| GPS loss | TODO (read the position-loss section of the PX4 safety page) | EKF failsafe: two of three variances above FS_THR... see FS_EKF_THRESH for 1 s; FS_EKF_ACTION default 1 = Land in GPS modes |
| Battery low | COM_LOW_BAT_ACT sets the action; BAT_LOW_THR the warning level; defaults TODO | BATT_LOW_MAH threshold; BATT_FS_LOW_ACT (0 = none); BATT_FS_CRT_ACT for critical |
| RC loss | TODO | FS_THR_ENABLE: disabled, land, RTL or SmartRTL; stays in failsafe if signal returns |
| Datalink or GCS loss | TODO | FS_GCS_ENABLE; triggers after 5 s without GCS; inactive if no GCS ever connected |
| Motor loss | CA_FAILURE_MODE needed for injection; response TODO | TODO |

## Injection notes (PX4)
- Set SYS_FAILURE_EN = 1.
- Routes: MAV_CMD_INJECT_FAILURE, MAVSDK failure plugin, or the failure console command.
- Documented types: off, stuck, wrong, garbage, drift; ok clears.
- rc_signal and mavlink_signal injection are rejected: the RC fault needs another method.
