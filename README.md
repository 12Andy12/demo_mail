# demo_mail

Сервис отправки писем. Читает очередь RabbitMQ `mail.send`, подставляет данные в шаблон через Jinja2, собирает письмо из MJML и отправляет его по SMTP.

Для Яндекса порт `465` означает немедленный TLS, адрес `From` совпадает с `SMTP_USER`. Для Selectel порт `1126`, логин — номер ресурса, адрес `From` задаётся в `SMTP_FROM`.

## Сообщение

Очередь `mail.send`, тело — JSON:

```json
{
  "to": "user@example.com",
  "template": "verify_email",
  "subject": null,
  "context": {
    "login": "alice",
    "confirm_url": "https://example.com/verify?token=abc"
  }
}
```

Пустое значение `subject` заменяется темой шаблона. В поставке есть шаблон `verify_email`.

Неверный шаблон, некорректные данные и отказ `SMTPDataError` снимают сообщение с очереди. Временная ошибка SMTP возвращает сообщение в очередь через 5 секунд. Очередь кворумная: после 3 доставок сообщение перекладывается в `mail.send.dlq`.

## Запуск

Скопировать `.env.example` в `.env` и указать параметры SMTP. Брокер поднимается compose API. В локальной среде он доступен на `localhost:5672`.

```bash
uv run python -m demo_mail
```

Запуск в Docker выполняется после compose API:

```bash
docker compose up -d --build
```

Проверка состояния слушает `127.0.0.1:8080/health` внутри контейнера и отвечает при наличии соединения с RabbitMQ.

Панель RabbitMQ: http://127.0.0.1:15672/ , учётные данные `guest` / `guest`.

## Добавление шаблона

1. Файлы `src/demo_mail/templates/<имя>.mjml` и `<имя>.txt`. В шаблонах используются переменные Jinja2.
2. Модель контекста и запись в `TEMPLATES` в `src/demo_mail/renderer.py`.
