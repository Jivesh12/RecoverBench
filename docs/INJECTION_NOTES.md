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

## ArduPilot recipes (from source, master as of 2026-12-29; recheck on the pinned release)
- GPS loss: SIM_GPS1_ENABLE=0. Motor loss: SIM_ENGINE_FAIL=1 (bit 0 = motor 1). Baro: SIM_BARO_DISABLE=1.
- Battery is load-based (current x dt from capacity, voltage sag = I x R). Fault = set SIM_BATT_CAP_AH small; maybe_reset refills from SIM_BATT_VOLTAGE at the new capacity. Time-to-empty depends on current draw, so levels are matched by measured time-to-empty, not by a clock constant.
- Native battery failsafe ships as warn-only (FS_LOW_ACT=0, CRT disabled; LOW_VOLT 10.5 V, LOW_TIMER 10 s). Pre-register S1a (shipped) and S1b (configured RTL/land cascade).
- Battery percent needs BATT_CAPACITY consistent with SIM_BATT_CAP_AH.
- ArduCopter 4.7.3 param names (verified on the running sim): cruise speed is WP_SPD (m/s; WPNAV_SPEED no longer exists). Descent: WP_SPD_DN 1.5 m/s, LAND_SPD_MS 0.5 m/s final, climb WP_SPD_UP 2.5 m/s. The supervisor's landing-time constants were tuned on PX4 and must be re-measured on ArduPilot before strategy runs.
