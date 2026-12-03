import asyncio

from demo_mail.app import app
from demo_mail.log_manager import setup_logging


def main() -> None:
    setup_logging()
    asyncio.run(app.run())


if __name__ == "__main__":
    main()
