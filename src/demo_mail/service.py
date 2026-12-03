from typing import Protocol

import aiosmtplib
from faststream.exceptions import AckMessage

from demo_mail.errors import PermanentMailError
from demo_mail.renderer import Letter, Renderer
from demo_mail.schemas import MailMessage


class MailLog(Protocol):
    def info(self, msg: str, *args: object) -> None: ...

    def error(self, msg: str, *args: object) -> None: ...


class MailSender(Protocol):
    async def send(self, letter: Letter) -> None: ...


async def deliver(message: MailMessage, renderer: Renderer, sender: MailSender, logger: MailLog) -> None:
    try:
        letter = renderer.render(message)
    except PermanentMailError as exc:
        # Повтор того же тела ничего не исправит. AckMessage снимает сообщение с очереди.
        logger.error("Письмо для %s отклонено: %s", message.to, exc.detail)
        raise AckMessage() from None

    logger.info("Отправка шаблона %s на %s", message.template, message.to)
    try:
        await sender.send(letter)
    except aiosmtplib.SMTPDataError as exc:
        # Сервер отверг само письмо. Повтор той же копии ничего не изменит.
        logger.error("SMTP отклонил письмо для %s: %s %s", message.to, exc.code, _smtp_reply(exc.message))
        raise AckMessage() from None
    except (aiosmtplib.SMTPException, OSError, TimeoutError) as exc:
        logger.error("SMTP не принял письмо для %s (%s)", message.to, type(exc).__name__)
        raise


def _smtp_reply(message: object) -> str:
    if isinstance(message, bytes):
        return message.decode("utf-8", errors="replace")
    return str(message)
