"""Autopilot adapters: everything that differs between PX4 and ArduPilot lives here.

The runner drives both through MAVSDK. What differs: how to connect, which telemetry must be requested,
how to arm and take off, how to set cruise speed, and how to inject faults. For ArduPilot, flight mode and
parameters go over a second SITL port (5762) with pymavlink; MAVSDK keeps 5760.
"""
import asyncio
import time

# PROVISIONAL: SIM_BATT_CAP_AH per second of time-to-empty at hover (probe: 0.6 Ah -> ~65 s). Calibrate first.
AH_PER_S = 1.0 / 110.0


class APControl:
    """Flight mode and parameter access for ArduPilot SITL over its second TCP port."""

    def __init__(self, port=5762):
        from pymavlink import mavutil
        self.mavutil = mavutil
        self.m = mavutil.mavlink_connection(f"tcp:127.0.0.1:{port}")
        self.m.wait_heartbeat(timeout=30)
        self.T = (self.m.target_system, self.m.target_component)

    def set_mode(self, name="GUIDED", timeout=20.0):
        self.m.set_mode_apm(name)
        want = self.m.mode_mapping()[name]
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            hb = self.m.recv_match(type="HEARTBEAT", blocking=True, timeout=2)
            if hb and hb.custom_mode == want:
                return
        raise RuntimeError(f"could not enter {name}")

    def get_param(self, name, timeout=10.0):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.m.mav.param_request_read_send(*self.T, name.encode(), -1)
            t1 = time.monotonic() + 1.5
            while time.monotonic() < t1:
                msg = self.m.recv_match(type="PARAM_VALUE", blocking=True, timeout=0.5)
                if msg is not None and msg.param_id == name:
                    return msg.param_value
        raise RuntimeError(f"no value for {name}")

    def set_param(self, name, value, timeout=10.0):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.m.mav.param_set_send(*self.T, name.encode(), float(value),
                                      self.mavutil.mavlink.MAV_PARAM_TYPE_REAL32)
            t1 = time.monotonic() + 1.5
            while time.monotonic() < t1:
                msg = self.m.recv_match(type="PARAM_VALUE", blocking=True, timeout=0.5)
                if msg is not None and msg.param_id == name \
                        and abs(msg.param_value - value) <= 1e-3 * max(1.0, abs(value)):
                    return
        raise RuntimeError(f"parameter {name} did not take value {value}")


class APInjector:
    """Same interface as faults.PX4Injector, implemented with ArduPilot SITL parameters."""

    def __init__(self, ctl):
        self.ctl = ctl

    async def inject(self, drone, fault_type, drain_s=None):
        if fault_type == "gps_loss":
            self.ctl.set_param("SIM_GPS1_ENABLE", 0)
        elif fault_type == "motor_loss":
            self.ctl.set_param("SIM_ENGINE_FAIL", 1)
        elif fault_type == "battery_sag":
            self.ctl.set_param("SIM_BATT_CAP_AH", (drain_s or 120.0) * AH_PER_S)
        else:
            raise ValueError(f"unsupported fault {fault_type}")


class PX4Adapter:
    name = "px4"

    async def connect(self, drone):
        await drone.connect(system_address="udpin://0.0.0.0:14540")
        async for st in drone.core.connection_state():
            if st.is_connected:
                break
        async for h in drone.telemetry.health():
            if h.is_global_position_ok and h.is_home_position_ok:
                break

    async def arm_and_takeoff(self, drone, spec):
        await drone.action.set_takeoff_altitude(spec["altitude_m"])
        await drone.action.arm()
        t_arm = time.monotonic()
        await drone.action.takeoff()
        return t_arm

    async def set_speed(self, drone, spec):
        await drone.param.set_param_float("MPC_XY_CRUISE", spec["speed_ms"])

    def injector(self):
        from faults import PX4Injector
        return PX4Injector()


class ArduPilotAdapter:
    name = "ardupilot"
    RATES = (("position", 5.0), ("velocity_ned", 5.0), ("attitude_euler", 5.0),
             ("battery", 2.0), ("in_air", 2.0), ("gps_info", 2.0))

    async def connect(self, drone):
        await drone.connect(system_address="tcpout://127.0.0.1:5760")
        async for st in drone.core.connection_state():
            if st.is_connected:
                break
        for name, hz in self.RATES:  # ArduPilot streams almost nothing until asked
            try:
                await getattr(drone.telemetry, f"set_rate_{name}")(hz)
            except Exception as e:
                print(f"rate {name}: {e!r}"[:90])
        async for g in drone.telemetry.gps_info():
            if g.fix_type.value >= 3:
                break
        self.ctl = APControl()

    async def arm_and_takeoff(self, drone, spec):
        self.ctl.set_mode("GUIDED")  # ArduCopter only accepts takeoff in GUIDED
        if spec.get("fault_type") == "battery_sag":
            self.ctl.set_param("SIM_BATT_CAP_AH", 3.3)  # finite battery, matches BATT_CAPACITY (3300 mAh)
        for _ in range(80):  # pre-arm checks pass once the estimator settles
            try:
                await drone.action.arm()
                break
            except Exception:
                await asyncio.sleep(3)
        else:
            raise RuntimeError("could not arm")
        t_arm = time.monotonic()
        await drone.action.set_takeoff_altitude(spec["altitude_m"])
        await drone.action.takeoff()
        return t_arm

    async def set_speed(self, drone, spec):
        self.ctl.set_param("WP_SPD", spec["speed_ms"])  # m/s (was WPNAV_SPEED in cm/s before 4.7)

    def injector(self):
        return APInjector(self.ctl)


def get_adapter(name):
    return {"px4": PX4Adapter, "ardupilot": ArduPilotAdapter}[name]()
