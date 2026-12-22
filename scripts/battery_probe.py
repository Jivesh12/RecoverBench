import asyncio
from mavsdk import System


async def getp(d, name):
    for fn in (d.param.get_param_int, d.param.get_param_float):
        try:
            return await fn(name)
        except Exception:
            pass
    return "?"


async def main():
    d = System()
    await d.connect(system_address="udpin://0.0.0.0:14540")
    async for s in d.core.connection_state():
        if s.is_connected:
            break
    async for h in d.telemetry.health():
        if h.is_global_position_ok and h.is_home_position_ok:
            break
    for n in ("COM_LOW_BAT_ACT", "BAT_LOW_THR", "BAT_CRIT_THR", "BAT_EMERGEN_THR",
              "SIM_BAT_DRAIN", "SIM_BAT_MIN_PCT"):
        print(n, await getp(d, n), flush=True)
    st = {}

    async def batt():
        async for b in d.telemetry.battery():
            st["v"], st["pct"] = b.voltage_v, b.remaining_percent

    async def mode():
        async for m in d.telemetry.flight_mode():
            st["mode"] = str(m)

    async def alt():
        async for p in d.telemetry.position():
            st["alt"] = p.relative_altitude_m

    tasks = [asyncio.ensure_future(f()) for f in (batt, mode, alt)]
    await d.action.set_takeoff_altitude(30)
    await d.action.arm()
    await d.action.takeoff()
    await asyncio.sleep(45)
    print(f"before: v={st.get('v')} pct={st.get('pct')} alt={st.get('alt')}", flush=True)
    print("INJECT: SIM_BAT_MIN_PCT = 0", flush=True)
    await d.param.set_param_float("SIM_BAT_MIN_PCT", 0.0)
    for i in range(60):
        print(f"t={2*i:3d}s alt={st.get('alt', 0):5.1f} v={st.get('v', 0):5.2f} "
              f"pct={st.get('pct')} mode={st.get('mode')}", flush=True)
        await asyncio.sleep(2)
    await d.action.land()
    for t in tasks:
        t.cancel()


asyncio.run(main())
