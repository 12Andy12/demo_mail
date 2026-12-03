class PermanentMailError(Exception):
    """Письмо нельзя отправить повторной попыткой: шаблон или данные неверные."""

    def __init__(self, detail: str) -> None:
        self.detail = detail
        super().__init__(detail)
