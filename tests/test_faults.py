import asyncio
from types import SimpleNamespace

from recoverbench.faults import PX4Injector, boot_env


def fake_drone():
    calls = []

    async def set_param_int(name, value):
        calls.append(("param", name, value))

    async def inject(unit, ftype, instance):
        calls.append(("failure", unit.name, ftype.name, instance))

    drone = SimpleNamespace(param=SimpleNamespace(set_param_int=set_param_int),
                            failure=SimpleNamespace(inject=inject))
    return drone, calls


def test_gps_loss_sets_estimator_param():
    d, calls = fake_drone()
    asyncio.run(PX4Injector().inject(d, "gps_loss"))
    assert calls == [("param", "EKF2_GPS_CTRL", 0)]


def test_motor_loss_uses_failure_plugin():
    d, calls = fake_drone()
    asyncio.run(PX4Injector().inject(d, "motor_loss"))
    assert calls == [("failure", "SYSTEM_MOTOR", "OFF", 1)]


def test_boot_env():
    assert boot_env("motor_loss") == {"PX4_PARAM_CA_FAILURE_MODE": "1"}
    assert boot_env("gps_loss") == {}
