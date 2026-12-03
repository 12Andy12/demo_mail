import logging
from pathlib import Path

from demo_mail.log_manager import _LoggerFileRouter, setup_logging


def test_file_router_splits_by_logger_root(tmp_path: Path) -> None:
    router = _LoggerFileRouter(tmp_path)
    router.emit(
        logging.LogRecord(
            name="demo_mail.service",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="письмо собрано",
            args=(),
            exc_info=None,
        )
    )
    router.emit(
        logging.LogRecord(
            name="aio_pika.connection",
            level=logging.WARNING,
            pathname=__file__,
            lineno=1,
            msg="соединение закрыто",
            args=(),
            exc_info=None,
        )
    )
    router.close()

    mail_log = (tmp_path / "demo_mail.log").read_text(encoding="utf-8")
    aio_log = (tmp_path / "aio_pika.log").read_text(encoding="utf-8")
    assert "demo_mail.service: письмо собрано" in mail_log
    assert "aio_pika.connection: соединение закрыто" in aio_log
    assert "соединение закрыто" not in mail_log


def test_setup_logging_captures_faststream() -> None:
    import faststream  # noqa: F401

    owned = logging.getLogger("faststream")
    owned.handlers.clear()
    owned.propagate = False
    owned.addHandler(logging.NullHandler())

    setup_logging()

    assert owned.propagate
    assert owned.handlers == []
