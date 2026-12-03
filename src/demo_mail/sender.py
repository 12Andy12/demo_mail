import aiosmtplib
from email.message import EmailMessage

from demo_mail.config import Settings
from demo_mail.renderer import Letter


class SmtpSender:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def send(self, letter: Letter) -> None:
        message = EmailMessage()
        message["From"] = self._settings.mail_from()
        message["To"] = letter.to
        message["Subject"] = letter.subject
        message.set_content(letter.text)
        message.add_alternative(letter.html, subtype="html")

        # 465 — сразу TLS. Другой порт, в том числе Selectel 1126, поднимает шифрование через STARTTLS.
        use_tls = self._settings.SMTP_PORT == 465
        await aiosmtplib.send(
            message,
            hostname=self._settings.SMTP_HOST,
            port=self._settings.SMTP_PORT,
            username=self._settings.SMTP_USER,
            password=self._settings.SMTP_PASSWORD.get_secret_value(),
            use_tls=use_tls,
            start_tls=not use_tls,
            timeout=30,
        )
