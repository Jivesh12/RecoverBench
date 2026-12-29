"""Smoke test: MAVSDK against ArduCopter SITL. Takeoff to 30 m, fly 50 m north, land."""
import asyncio
from mavsdk import System
from pymavlink import mavutil


def set_guided():
    """ArduCopter only accepts takeoff in GUIDED; MAVSDK cannot switch modes, so use a second port."""
    m = mavutil.mavlink_connection("tcp:127.0.0.1:5762")
    m.wait_heartbeat(timeout=30)
    m.set_mode_apm("GUIDED")
    for _ in range(10):
        hb = m.recv_match(type="HEARTBEAT", blocking=True, timeout=2)
        if hb and hb.custom_mode == 4:  # ArduCopter GUIDED
            m.close()
            return
    raise SystemExit("could not enter GUIDED mode")


async def until(agen, ok, secs, what):
    async def run():
        async for x in agen:
            if ok(x):
                return x
    try:
        return await asyncio.wait_for(run(), secs)
    except asyncio.TimeoutError:
        raise SystemExit(f"TIMEOUT waiting for {what} ({secs}s)")


async def main():
    d = System()
    await d.connect(system_address="tcpout://127.0.0.1:5760")
    await until(d.core.connection_state(), lambda s: s.is_connected, 30, "connection")
    print("connected")
    # ArduPilot streams almost nothing by default: ask for the telemetry we need
    for name, hz in (("position", 5.0), ("gps_info", 2.0), ("home", 1.0), ("in_air", 2.0), ("battery", 2.0)):
        try:
            await getattr(d.telemetry, f"set_rate_{name}")(hz)
        except Exception as e:
            print(f"rate {name}: {str(e)[:70]}")
    g = await until(d.telemetry.gps_info(), lambda g: g.fix_type.value >= 3, 120, "3D GPS fix")
    print("3D GPS fix, satellites:", g.num_satellites)
    home = await until(d.telemetry.position(), lambda p: True, 30, "position")
    set_guided()
    print("GUIDED mode")
    for _ in range(80):
        try:
            await d.action.arm()
            break
        except Exception as e:
            print("arm retry:", str(e)[:90])
            await asyncio.sleep(3)
    print("armed")
    await d.action.set_takeoff_altitude(30.0)
    await d.action.takeoff()
    p = await until(d.telemetry.position(), lambda p: p.relative_altitude_m > 28, 90, "climb to 30 m")
    print("at altitude", round(p.relative_altitude_m, 1))
    await d.action.goto_location(home.latitude_deg + 50 / 111320, home.longitude_deg,
                                 home.absolute_altitude_m + 30, 0)
    p = await until(d.telemetry.position(),
                    lambda p: abs((p.latitude_deg - home.latitude_deg) * 111320 - 50) < 3, 90, "50 m north")
    print("north offset reached", round((p.latitude_deg - home.latitude_deg) * 111320, 1), "m")
    await d.action.land()
    p = await until(d.telemetry.position(), lambda p: p.relative_altitude_m < 0.5, 120, "landing")
    print("landed")

asyncio.run(main())
