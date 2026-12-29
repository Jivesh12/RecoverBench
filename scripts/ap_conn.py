"""Which simulator port will MAVSDK connect to? usage: ap_conn.py <port>"""
import asyncio, sys
from mavsdk import System


async def main(port):
    d = System()
    print(f"[{port}] connecting...")
    await d.connect(system_address=f"tcpout://127.0.0.1:{port}")
    print(f"[{port}] connect() returned; waiting up to 40 s for a heartbeat")

    async def wait():
        async for s in d.core.connection_state():
            print(f"[{port}] state: {s}")
            if s.is_connected:
                return
    try:
        await asyncio.wait_for(wait(), 40)
        print(f"[{port}] CONNECTED")
    except asyncio.TimeoutError:
        print(f"[{port}] TIMEOUT: no heartbeat")

asyncio.run(main(int(sys.argv[1])))
