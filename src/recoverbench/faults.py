from mavsdk.failure import FailureType, FailureUnit

PX4_GPS_CTRL_DEFAULT = 7


def boot_env(fault_type):
    """Parameters PX4 must have before boot for this fault to be injectable."""
    if fault_type == "motor_loss":
        return {"PX4_PARAM_CA_FAILURE_MODE": "1"}
    return {}


class PX4Injector:
    async def inject(self, drone, fault_type, drain_s=None):
        if fault_type == "gps_loss":
            await drone.param.set_param_int("EKF2_GPS_CTRL", 0)
        elif fault_type == "motor_loss":
            await drone.failure.inject(FailureUnit.SYSTEM_MOTOR, FailureType.OFF, 1)
        elif fault_type == "battery_sag":
            await drone.param.set_param_float("SIM_BAT_DRAIN", float(drain_s or 300.0))
            await drone.param.set_param_float("SIM_BAT_MIN_PCT", 0.0)
        else:
            raise NotImplementedError(f"PX4 injection for {fault_type}")

    async def clear(self, drone, fault_type):
        if fault_type == "gps_loss":
            await drone.param.set_param_int("EKF2_GPS_CTRL", PX4_GPS_CTRL_DEFAULT)
        elif fault_type == "motor_loss":
            await drone.failure.inject(FailureUnit.SYSTEM_MOTOR, FailureType.OK, 1)
        else:
            raise NotImplementedError(f"PX4 clear for {fault_type}")
