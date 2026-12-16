from pathlib import Path
from typing import Any

from fastapi.concurrency import run_in_threadpool
from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.core.money import format_inr_paise

_TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"

_env = Environment(
    loader=FileSystemLoader(_TEMPLATES_DIR),
    autoescape=select_autoescape(["html", "xml"]),
)
_env.filters["inr"] = format_inr_paise


def _render_sync(template_name: str, context: dict[str, Any]) -> bytes:
    import weasyprint

    html = _env.get_template(template_name).render(**context)
    return weasyprint.HTML(string=html).write_pdf()


async def render_pdf(template_name: str, context: dict[str, Any]) -> bytes:
    """Render a Jinja2 HTML template to PDF bytes off the event loop."""
    return await run_in_threadpool(_render_sync, template_name, context)
