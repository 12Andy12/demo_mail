import asyncio
from pathlib import Path

import aiosmtplib
import pytest
from faststream.exceptions import AckMessage
from faststream.rabbit import TestRabbitBroker
from pydantic import SecretStr

from demo_mail.app import create_app
from demo_mail.config import Settings
from demo_mail.errors import PermanentMailError
from demo_mail.renderer import Letter, Renderer
from demo_mail.constants import MAIL_QUEUE
from demo_mail.schemas import MailMessage
from demo_mail.service import deliver


class MemoryLog:
    def __init__(self) -> None:
        self.infos: list[str] = []
        self.errors: list[str] = []

    def info(self, msg: str, *args: object) -> None:
        self.infos.append(msg % args if args else msg)

    def error(self, msg: str, *args: object) -> None:
        self.errors.append(msg % args if args else msg)


class MemorySender:
    def __init__(self) -> None:
        self.letters: list[Letter] = []

    async def send(self, letter: Letter) -> None:
        self.letters.append(letter)


def _message(**overrides: object) -> MailMessage:
    payload = {
        "to": "user@example.com",
        "template": "verify_email",
        "context": {
            "login": "alice",
            "confirm_url": "https://example.com/verify?token=abc",
        },
    }
    payload.update(overrides)
    return MailMessage.model_validate(payload)


def test_verify_email_renders_html_and_text() -> None:
    letter = Renderer().render(
        _message(
            context={
                "login": "<b>alice</b>",
                "confirm_url": "https://example.com/verify?a=1&b=2",
            }
        )
    )

    assert letter.subject == "Подтверждение почты"
    assert "Подтвердить почту" in letter.html
    assert "&lt;b&gt;alice&lt;/b&gt;" in letter.html
    assert "https://example.com/verify?a=1&amp;b=2" in letter.html
    assert "<b>alice</b>" in letter.text
    assert "https://example.com/verify?a=1&b=2" in letter.text


def test_subject_can_be_replaced() -> None:
    assert Renderer().render(_message(subject="Проверьте почту")).subject == "Проверьте почту"
    assert Renderer().render(_message(subject="  ")).subject == "Подтверждение почты"


def test_unknown_template_is_permanent() -> None:
    with pytest.raises(PermanentMailError):
        Renderer().render(_message(template="missing", context={}))


def test_broken_mjml_is_permanent(tmp_path: Path) -> None:
    (tmp_path / "verify_email.txt").write_text("{{ login }}\n{{ confirm_url }}\n", encoding="utf-8")
    (tmp_path / "verify_email.mjml").write_text(
        "<mjml><mj-text>Hi</mj-text></mjml>",
        encoding="utf-8",
    )

    with pytest.raises(PermanentMailError):
        Renderer(tmp_path).render(_message())

    (tmp_path / "verify_email.mjml").write_text("<not-mjml>", encoding="utf-8")

    with pytest.raises(PermanentMailError):
        Renderer(tmp_path).render(_message())


def test_deliver_sends_one_letter() -> None:
    sender = MemorySender()

    asyncio.run(deliver(_message(), Renderer(), sender, MemoryLog()))

    assert len(sender.letters) == 1
    assert sender.letters[0].to == "user@example.com"


def test_bad_context_is_acked_without_sending() -> None:
    sender = MemorySender()
    log = MemoryLog()

    with pytest.raises(AckMessage):
        asyncio.run(
            deliver(
                _message(context={"login": "alice"}),
                Renderer(),
                sender,
                log,
            )
        )

    assert sender.letters == []
    assert log.errors


def test_smtp_data_error_is_dropped_immediately() -> None:
    class Rejected:
        async def send(self, letter: Letter) -> None:
            raise aiosmtplib.SMTPDataError(554, "5.7.1 Message rejected under suspicion of SPAM")

    log = MemoryLog()
    with pytest.raises(AckMessage):
        asyncio.run(deliver(_message(), Renderer(), Rejected(), log))

    assert log.errors == [
        "SMTP отклонил письмо для user@example.com: 554 5.7.1 Message rejected under suspicion of SPAM"
    ]


def test_smtp_failure_propagates() -> None:
    class Down:
        async def send(self, letter: Letter) -> None:
            raise aiosmtplib.SMTPConnectError("smtp down")

    with pytest.raises(aiosmtplib.SMTPException):
        asyncio.run(deliver(_message(), Renderer(), Down(), MemoryLog()))


def test_from_address_can_differ_from_the_smtp_login() -> None:
    settings = _settings()
    assert settings.mail_from() == "mail@example.com"
    with_from = settings.model_copy(update={"SMTP_FROM": "noreply@devlinks.ru"})
    assert with_from.mail_from() == "noreply@devlinks.ru"


def _settings() -> Settings:
    return Settings(
        RABBITMQ_URL="amqp://guest:guest@localhost:5672/",
        SMTP_HOST="smtp.example.com",
        SMTP_PORT=465,
        SMTP_USER="mail@example.com",
        SMTP_PASSWORD=SecretStr("secret"),
        SMTP_FROM="",
    )


def test_queue_sends_valid_letter_and_drops_unknown_template() -> None:
    sender = MemorySender()
    application = create_app(_settings(), sender=sender, retry_pause=0)
    assert application.broker is not None

    async def run() -> None:
        async with TestRabbitBroker(application.broker, connect_only=False) as broker:
            await broker.publish(_message().model_dump(), MAIL_QUEUE)
            await broker.publish(
                {"to": "user@example.com", "template": "missing", "context": {}},
                MAIL_QUEUE,
            )

    asyncio.run(run())
    assert len(sender.letters) == 1


def test_queue_keeps_consuming_when_smtp_is_down() -> None:
    calls = 0

    class Down:
        async def send(self, letter: Letter) -> None:
            nonlocal calls
            calls += 1
            raise aiosmtplib.SMTPConnectError("smtp down")

    application = create_app(_settings(), sender=Down(), retry_pause=0)
    assert application.broker is not None

    async def run() -> None:
        async with TestRabbitBroker(application.broker, connect_only=False) as broker:
            await broker.publish(_message().model_dump(), MAIL_QUEUE)

    asyncio.run(run())
    assert calls == 1
