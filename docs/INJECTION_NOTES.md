# Fault injection notes: PX4 v1.17.0, Gazebo gz_x500

Findings from manual tests (2026-12-22). The PX4 docs on `main` list more support than v1.17.0 implements, so the source in the image is the reference.

| Fault | Method | Result |
| --- | --- | --- |
| GPS loss | `failure gps off` and the MAVSDK failure plugin | Not handled under Gazebo: command times out, GPS unchanged (GZBridge has no handler) |
| GPS loss (emulated) | `EKF2_GPS_CTRL` set to 0 mid-flight | PX4 reports invalid setpoints, then "blind land" failsafe, lands and disarms. Emulates GPS loss at the estimator; the simulated GPS still reports a fix |
| Motor loss | `failure motor off -i 1` with `CA_FAILURE_MODE=1` set at boot | Motor stopped, ESC and attitude failure, Hold 5 s, then RTL, altitude fell from 30 m to about 5 m |
| Motor loss without CA_FAILURE_MODE | same command | Accepted but no effect on flight |
| Datalink loss | runner disconnects | Failsafe: Hold 5 s, then RTL (seen when a script crashed) |
| Battery, magnetometer, barometer | not tested | open |

## Facts about the setup
- rcS sets SYS_FAILURE_EN to 1 by default in SITL.
- Any PX4 parameter can be preset at boot with a docker env var named PX4_PARAM_<name>.
- Commander ignores INJECT_FAILURE; handlers are FailureInjector (motors), BatterySimulator, SimulatorMavlink (not used by Gazebo).
- Mission completion is observed through MAVSDK; metrics come from the ULog (simulator clock and ground truth).

## Threats to validity
- GPS loss is emulated at the estimator on PX4 but a native sensor fault on ArduPilot (SIM_ parameters), so the two are not identical faults.
