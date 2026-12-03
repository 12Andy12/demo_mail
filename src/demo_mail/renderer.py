from dataclasses import dataclass
from pathlib import Path

import mrml
from jinja2 import Environment, FileSystemLoader, StrictUndefined, TemplateError, select_autoescape
from pydantic import BaseModel, ValidationError

from demo_mail.errors import PermanentMailError
from demo_mail.schemas import MailMessage, VerifyEmailContext

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"


@dataclass(frozen=True)
class TemplateSpec:
    subject: str
    context_model: type[BaseModel]


@dataclass(frozen=True)
class Letter:
    to: str
    subject: str
    html: str
    text: str


# Новый шаблон — пара файлов templates/<имя>.mjml и .txt и строка в этом словаре.
TEMPLATES: dict[str, TemplateSpec] = {
    "verify_email": TemplateSpec(
        subject="Подтверждение почты",
        context_model=VerifyEmailContext,
    ),
}


class Renderer:
    def __init__(self, templates_dir: Path = TEMPLATES_DIR) -> None:
        loader = FileSystemLoader(templates_dir)
        # Сначала Jinja подставляет данные в MJML, потом mrml собирает HTML.
        self._mjml = Environment(
            loader=loader,
            autoescape=select_autoescape(enabled_extensions=("mjml",)),
            undefined=StrictUndefined,
        )
        self._text = Environment(
            loader=loader,
            autoescape=False,
            undefined=StrictUndefined,
        )

    def render(self, message: MailMessage) -> Letter:
        spec = TEMPLATES.get(message.template)
        if spec is None:
            raise PermanentMailError(f"Неизвестный шаблон '{message.template}'")
        context = _context(spec, message)
        try:
            mjml_source = self._mjml.get_template(f"{message.template}.mjml").render(context)
            text = self._text.get_template(f"{message.template}.txt").render(context).strip()
        except TemplateError as exc:
            raise PermanentMailError(f"Шаблон '{message.template}' не собрался") from exc
        html = _compile_mjml(mjml_source)
        subject = message.subject or spec.subject
        return Letter(to=str(message.to), subject=subject, html=html, text=text)


def _context(spec: TemplateSpec, message: MailMessage) -> dict[str, object]:
    try:
        parsed = spec.context_model.model_validate(message.context)
    except ValidationError as exc:
        raise PermanentMailError(f"Неверные данные шаблона '{message.template}'") from exc
    return parsed.model_dump()


def _compile_mjml(source: str) -> str:
    try:
        result = mrml.to_html(source)
    except OSError as exc:
        raise PermanentMailError("MJML не собрался") from exc
    if result.warnings:
        details = ", ".join(str(item.kind) for item in result.warnings)
        raise PermanentMailError(f"MJML не собрался: {details}")
    html = result.content
    if not html:
        raise PermanentMailError("MJML собрался в пустой HTML")
    return html
