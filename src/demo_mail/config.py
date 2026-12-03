from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    RABBITMQ_URL: str
    SMTP_HOST: str
    SMTP_PORT: int = 465
    SMTP_USER: str
    SMTP_PASSWORD: SecretStr
    # Адрес в поле From. У Selectel логин — номер ресурса, а отправитель — адрес на домене.
    SMTP_FROM: str = ""

    def mail_from(self) -> str:
        sender = self.SMTP_FROM.strip()
        return sender or self.SMTP_USER


@lru_cache
def get_settings() -> Settings:
    return Settings()
