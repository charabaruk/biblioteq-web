"""Jinja2 environment shared by page routes."""

import gettext
from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates

from app import GENERATOR
from app.config import get_settings
from app.facets import FACETS
from app.item_types import localize_labels
from app.locale import available_languages

BASE_DIR = Path(__file__).resolve().parent.parent


def _context(request: Request) -> dict:
    translations = getattr(request.state, "translations", gettext.NullTranslations())
    translate = translations.gettext
    return {
        "generator": GENERATOR,
        "site_title": get_settings().site_title,
        "base": request.scope.get("root_path", ""),
        "lang": getattr(request.state, "lang", get_settings().default_lang),
        "languages": available_languages(),
        "_": translate,
        "gettext": translate,
        "ngettext": translations.ngettext,
        "pgettext": translations.pgettext,
        "facets": {key: localize_labels(facet, translations) for key, facet in FACETS.items()},
    }


templates = Jinja2Templates(directory=BASE_DIR / "app" / "templates", context_processors=[_context])
templates.env.add_extension("jinja2.ext.i18n")


def tab_templates(spec_key: str, tab) -> list[str]:
    """Template candidates for a tab body, most specific first."""
    names = [f"item/{spec_key}/{tab.key}.html", f"item/{tab.key}.html", "item/tab.html"]
    return [tab.template, *names] if tab.template else names


templates.env.globals["tab_templates"] = tab_templates
