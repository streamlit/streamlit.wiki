"""TCP proxy that adds fixed one-way latency. Usage: latency_proxy.py LISTEN_PORT TARGET_PORT DELAY_MS"""

import asyncio
import sys

listen, target, delay = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]) / 1000


async def pipe(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
    loop, q = asyncio.get_running_loop(), asyncio.Queue()

    async def drain() -> None:
        while (item := await q.get()) is not None:
            await asyncio.sleep(max(0, item[0] - loop.time()))
            w.write(item[1])
            await w.drain()
        w.close()

    task = asyncio.create_task(drain())
    try:
        while data := await r.read(65536):
            q.put_nowait((loop.time() + delay, data))
    except ConnectionError:
        pass
    q.put_nowait(None)
    await asyncio.gather(task, return_exceptions=True)


async def handle(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
    tr, tw = await asyncio.open_connection("127.0.0.1", target)
    await asyncio.gather(pipe(r, tw), pipe(tr, w))


async def main() -> None:
    async with await asyncio.start_server(handle, "127.0.0.1", listen) as s:
        await s.serve_forever()


asyncio.run(main())
