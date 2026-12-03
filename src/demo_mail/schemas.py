from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class VerifyEmailContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    login: str = Field(min_length=1, max_length=127)
    confirm_url: str = Field(min_length=1, max_length=2000)


class MailMessage(BaseModel):
    """Сообщение в очереди mail.send.

    template — имя пары файлов templates/<template>.mjml и .txt.
    context проверяется моделью этого шаблона.
    """

    to: EmailStr
    template: str = Field(min_length=1, max_length=64)
    subject: str | None = Field(default=None, max_length=200)
    context: dict[str, Any] = Field(default_factory=dict)

    @field_validator("subject")
    @classmethod
    def blank_subject(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None
