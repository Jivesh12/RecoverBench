import asyncio

from mavsdk import System
from mavsdk.failure import FailureType, FailureUnit


async def first(gen):
    async for x in gen:
        return x


async def main():
    d = System()
    await d.connect(system_address="udpin://0.0.0.0:14540")
    async for s in d.core.connection_state():
        if s.is_connected:
            break
    async for h in d.telemetry.health():
        if h.is_global_position_ok and h.is_home_position_ok:
            break
    await d.action.arm()
    await d.action.takeoff()
    await asyncio.sleep(12)

    async def show(tag):
        g = await first(d.telemetry.gps_info())
        m = await first(d.telemetry.flight_mode())
        print(tag, "fix:", g.fix_type, "sats:", g.num_satellites, "mode:", m, flush=True)

    await show("before")
    try:
        await d.failure.inject(FailureUnit.SENSOR_GPS, FailureType.OFF, 0)
        print("inject returned ok", flush=True)
    except Exception as e:
        print("inject error:", e.args[0].result, e.args[0].result_str, flush=True)
    for i in range(6):
        await asyncio.sleep(2)
        await show(f"after +{2 * (i + 1)}s")
    await d.action.land()
    await asyncio.sleep(20)


asyncio.run(main())
