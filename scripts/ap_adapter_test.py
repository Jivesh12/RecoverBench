"""Drive the ArduPilot adapter through a full flight (run in the rb-apsim container against a running SITL)."""
import asyncio, sys
sys.path.insert(0, "/work/src/recoverbench")
from mavsdk import System
from autopilot import get_adapter


async def main():
    ap = get_adapter("ardupilot")
    d = System()
    await ap.connect(d)
    print("connected, 3D fix, control channel up")
    print("SIM_GPS1_ENABLE =", ap.ctl.get_param("SIM_GPS1_ENABLE"),
          "| SIM_BATT_VOLTAGE =", round(ap.ctl.get_param("SIM_BATT_VOLTAGE"), 2))
    spec = {"altitude_m": 30.0, "speed_ms": 5.0, "fault_type": None}
    await ap.set_speed(d, spec)
    print("WP_SPD =", ap.ctl.get_param("WP_SPD"))
    await ap.arm_and_takeoff(d, spec)
    async for p in d.telemetry.position():
        if p.relative_altitude_m > 28:
            break
    print("at altitude", round(p.relative_altitude_m, 1))
    home = p
    await d.action.goto_location(home.latitude_deg + 50 / 111320, home.longitude_deg, home.absolute_altitude_m, 0)
    async for p in d.telemetry.position():
        if abs((p.latitude_deg - home.latitude_deg) * 111320 - 50) < 3:
            break
    print("reached 50 m north")
    await d.action.land()
    async for p in d.telemetry.position():
        if p.relative_altitude_m < 0.5:
            break
    print("landed")

asyncio.run(asyncio.wait_for(main(), 300))
