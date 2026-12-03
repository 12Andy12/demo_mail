import logging
import re
import sys
from pathlib import Path

from rich.console import Console
from rich.logging import RichHandler
from rich.traceback import install as install_rich_traceback

LOGS_DIR = Path(__file__).resolve().parents[2] / "logs"

LOG_FORMAT = "%(message)s"
LOG_DATEFMT = "%H:%M:%S"
FILE_FORMAT = "%(asctime)s %(levelname)-8s %(name)s: %(message)s"
FILE_DATEFMT = "%Y-%m-%d %H:%M:%S"
_INVALID_FILENAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

logger = logging.getLogger("demo_mail")
_console: Console | None = None
_configured = False
_CAPTURED_LOGGERS = (
    "demo_mail",
    "faststream",
)


def get_console() -> Console | None:
    """Консоль Rich, общая для логов."""
    return _console


class _LoggerFileRouter(logging.Handler):
    """Пишет запись в logs/{корневое имя логгера}.log."""

    def __init__(self, directory: Path) -> None:
        super().__init__()
        self._directory = directory
        self._handlers: dict[str, logging.FileHandler] = {}
        self._directory.mkdir(parents=True, exist_ok=True)
        self.setFormatter(
            logging.Formatter(FILE_FORMAT, datefmt=FILE_DATEFMT),
        )

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._handler_for(record.name).emit(record)
        except Exception:
            self.handleError(record)

    def _handler_for(self, name: str) -> logging.FileHandler:
        group = _log_group(name)
        handler = self._handlers.get(group)
        if handler is not None:
            return handler
        path = self._directory / _log_filename(group)
        handler = logging.FileHandler(path, encoding="utf-8")
        if self.formatter is not None:
            handler.setFormatter(self.formatter)
        self._handlers[group] = handler
        return handler

    def close(self) -> None:
        for handler in self._handlers.values():
            handler.close()
        self._handlers.clear()
        super().close()


def _log_group(name: str) -> str:
    head, _, _ = name.partition(".")
    return head or "root"


def _log_filename(name: str) -> str:
    cleaned = _INVALID_FILENAME.sub("_", name).strip(" .")
    if cleaned in {"", ".", ".."}:
        cleaned = "root"
    return f"{cleaned}.log"


def _capture_logger(name: str, level: int) -> None:
    """Снять собственные обработчики и отдать записи общим."""
    captured = logging.getLogger(name)
    captured.handlers.clear()
    captured.propagate = True
    captured.setLevel(level)


def _configure_root(level: int = logging.DEBUG) -> None:
    global _configured, _console
    logging.getLogger().setLevel(level)
    logging.getLogger("asyncio").setLevel(logging.WARNING)
    # Кадры AMQP на DEBUG забивают консоль. Свои логи остаются на DEBUG.
    for name in ("aio_pika", "aiormq", "pamqp"):
        logging.getLogger(name).setLevel(logging.INFO)
    if _configured:
        return
    handlers: list[logging.Handler] = [_LoggerFileRouter(LOGS_DIR)]
    _console = None
    if sys.stderr is not None or sys.stdout is not None:
        _console = Console(stderr=True)
        console = _console
        install_rich_traceback(
            console=console,
            show_locals=False,
        )
        handlers.append(
            RichHandler(
                console=console,
                rich_tracebacks=True,
                tracebacks_show_locals=False,
                show_time=True,
                show_level=True,
                show_path=True,
                log_time_format=LOG_DATEFMT,
                markup=False,
            )
        )
        handlers[-1].setFormatter(logging.Formatter(LOG_FORMAT, datefmt=LOG_DATEFMT))

    logging.basicConfig(
        level=level,
        format=LOG_FORMAT,
        datefmt=LOG_DATEFMT,
        handlers=handlers,
        force=True,
    )
    _configured = True


def setup_logging(level: int = logging.DEBUG) -> None:
    """Писать логи в консоль и в logs/{корневое имя логгера}.log."""
    _configure_root(level)
    for name in _CAPTURED_LOGGERS:
        _capture_logger(name, level)
