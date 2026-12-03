# demo_mail

Воркер писем. Читает очередь RabbitMQ `mail.send`, подставляет данные в шаблон через Jinja2, собирает из MJML письмо и отправляет его по SMTP.

Для Яндекса порт `465` — это TLS сразу, и адрес `From` совпадает с `SMTP_USER`. Для Selectel порт `1126`, логин — номер ресурса, а `From` берётся из `SMTP_FROM`.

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

Пустой `subject` заменяется темой шаблона. Сейчас есть шаблон `verify_email`.

Неверный шаблон, данные или отказ `SMTPDataError` снимаются с очереди сразу. Временная ошибка SMTP возвращает письмо обратно через 5 секунд. Очередь кворумная: после 3 доставок письмо перекладывается в `mail.send.dlq`.

## Запуск

Скопируйте `.env.example` в `.env` и укажите ящик. Брокер поднимает compose API. Локально он слушает `localhost:5672`.

```
uv run python -m demo_mail
```

Воркер в Docker, после compose API:

```
docker compose up -d --build
```

Проверка живости слушает `127.0.0.1:8080/health` внутри контейнера и отвечает, пока есть соединение с RabbitMQ.

Панель RabbitMQ: http://127.0.0.1:15672/ , логин и пароль `guest`.

## Новый шаблон

1. Файлы `src/demo_mail/templates/<имя>.mjml` и `<имя>.txt`. В них переменные Jinja2.
2. Модель контекста и строка в `TEMPLATES` в `src/demo_mail/renderer.py`.
