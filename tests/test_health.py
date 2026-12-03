import asyncio

from demo_mail.app import health_body, start_health_server


def test_health_body() -> None:
    assert health_body("/health", True) == (200, b"ok")
    assert health_body("/health?ready=1", False) == (503, b"down")
    assert health_body("/other", True)[0] == 404


def test_health_server_follows_the_broker() -> None:
    class Broker:
        def __init__(self) -> None:
            self.ok = True

        async def ping(self, timeout: float | None) -> bool:
            return self.ok

    async def run() -> None:
        broker = Broker()
        server = await start_health_server(broker, "127.0.0.1", 0)
        sockets = server.sockets or []
        port = sockets[0].getsockname()[1]
        task = asyncio.create_task(server.serve_forever())
        try:
            assert await _get(port, "/health") == (200, b"ok")
            broker.ok = False
            assert await _get(port, "/health") == (503, b"down")
            assert (await _get(port, "/nope"))[0] == 404
        finally:
            task.cancel()
            server.close()
            await server.wait_closed()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


async def _get(port: int, path: str) -> tuple[int, bytes]:
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(f"GET {path} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n".encode())
    await writer.drain()
    raw = await reader.read()
    writer.close()
    head, _, body = raw.partition(b"\r\n\r\n")
    status = int(head.split()[1])
    return status, body
