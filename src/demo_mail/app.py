import asyncio
import contextlib
import logging
from typing import Protocol

import aiosmtplib
from faststream import FastStream, Logger
from faststream.exceptions import NackMessage
from faststream.middlewares import AckPolicy
from faststream.rabbit import (
    Channel,
    ExchangeType,
    QueueType,
    RabbitBroker,
    RabbitExchange,
    RabbitQueue,
)

from demo_mail.config import Settings, get_settings
from demo_mail.constants import (
    DEAD_LETTER_STRATEGY,
    DELIVERY_LIMIT,
    HEALTH_HOST,
    HEALTH_PORT,
    MAIL_DLQ,
    MAIL_DLX,
    MAIL_QUEUE,
    SMTP_RETRY_PAUSE_SECONDS,
)
from demo_mail.log_manager import setup_logging
from demo_mail.renderer import Renderer
from demo_mail.schemas import MailMessage
from demo_mail.sender import SmtpSender
from demo_mail.service import MailSender, deliver


class HealthBroker(Protocol):
    async def ping(self, timeout: float | None) -> bool: ...


def create_app(
    settings: Settings,
    sender: MailSender | None = None,
    retry_pause: float = SMTP_RETRY_PAUSE_SECONDS,
) -> FastStream:
    setup_logging()
    broker = RabbitBroker(
        settings.RABBITMQ_URL,
        default_channel=Channel(prefetch_count=1),
        logger=logging.getLogger("demo_mail"),
    )
    mail_sender = sender or SmtpSender(settings)
    renderer = Renderer()

    # Кворумная очередь считает повторные доставки. После лимита RabbitMQ
    # сам перекладывает письмо в mail.dlx, даже если потребитель просит вернуть его.
    work = RabbitQueue(
        MAIL_QUEUE,
        queue_type=QueueType.QUORUM,
        durable=True,
        arguments={
            "x-delivery-limit": DELIVERY_LIMIT,
            "x-dead-letter-exchange": MAIL_DLX,
            "x-dead-letter-strategy": DEAD_LETTER_STRATEGY,
        },
    )
    dead = RabbitExchange(MAIL_DLX, type=ExchangeType.FANOUT, durable=True)
    dead_letters = RabbitQueue(MAIL_DLQ, durable=True)

    @broker.subscriber(work, ack_policy=AckPolicy.REJECT_ON_ERROR)
    async def send_mail(message: MailMessage, logger: Logger) -> None:
        try:
            await deliver(message, renderer, mail_sender, logger)
        except (aiosmtplib.SMTPException, OSError, TimeoutError):
            await asyncio.sleep(retry_pause)
            raise NackMessage(requeue=True) from None

    @broker.subscriber(dead_letters, dead, ack_policy=AckPolicy.ACK)
    async def drop_mail(message: dict[str, object], logger: Logger) -> None:
        logger.error(
            "Письмо снято с очереди: to=%s template=%s",
            message.get("to"),
            message.get("template"),
        )

    app = FastStream(broker)
    health_task: asyncio.Task[None] | None = None

    @app.after_startup
    async def start_health() -> None:
        nonlocal health_task
        health_task = asyncio.create_task(serve_health(broker))

    @app.on_shutdown
    async def stop_health() -> None:
        if health_task is None:
            return
        health_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await health_task

    return app


def health_body(path: str, healthy: bool) -> tuple[int, bytes]:
    if path.split("?", 1)[0] != "/health":
        return 404, b"not found"
    if healthy:
        return 200, b"ok"
    return 503, b"down"


async def start_health_server(
    broker: HealthBroker,
    host: str = HEALTH_HOST,
    port: int = HEALTH_PORT,
) -> asyncio.Server:
    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            request = await asyncio.wait_for(reader.read(1024), timeout=2)
        except (TimeoutError, ConnectionError):
            request = b""
        path = "/"
        parts = request.split(b"\r\n", 1)[0].split()
        if len(parts) >= 2:
            path = parts[1].decode("ascii", errors="replace")
        try:
            healthy = await broker.ping(2)
        except Exception:
            healthy = False
        status, body = health_body(path, healthy)
        reason = {200: "OK", 404: "Not Found", 503: "Service Unavailable"}[status]
        writer.write(
            f"HTTP/1.1 {status} {reason}\r\nContent-Type: text/plain\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode()
            + body
        )
        try:
            await writer.drain()
        finally:
            writer.close()

    return await asyncio.start_server(handle, host, port)


async def serve_health(broker: HealthBroker, host: str = HEALTH_HOST, port: int = HEALTH_PORT) -> None:
    server = await start_health_server(broker, host, port)
    async with server:
        await server.serve_forever()


def __getattr__(name: str) -> FastStream:
    if name == "app":
        value = create_app(get_settings())
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name}")
