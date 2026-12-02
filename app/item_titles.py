"""Page title, display title and subtitle of an item page (ADR-0012, ADR-0013)."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import NamedTuple

from babel import UnknownLocaleError
from babel.dates import format_skeleton

from app.item_types import ItemType

EMPTY_DISPLAY_NUMBER = "-1"
EMPTY_COUNTER = "0"
PUBLICATION_DATE_FORMATS = ("%m/%d/%Y", "%Y-%m-%d")  # BiblioteQ writes the first
MONTH_AND_YEAR_SKELETON = "yMMMM"
FALLBACK_LANGUAGE = "en"


@dataclass(frozen=True)
class TitleValues:
    """Raw column values the titles are built from; absent or empty values are None or sentinels."""

    display_number: str | None = None
    volume: str | None = None
    issue: str | None = None
    published: str | None = None
    series_title: str | None = None
    volume_number: str | None = None


@dataclass(frozen=True)
class SeriesTitleText:
    """One displayed series title and the volume associated with it, if any."""

    title: str
    volume: str | None = None


@dataclass(frozen=True)
class ItemTexts:
    """The `<title>`, `<h1>` and optional `<h2>` texts; the title excludes the site name."""

    page_title: str
    display_title: str
    subtitle: str | None = None
    series_titles: tuple[SeriesTitleText, ...] = ()


def _clean(value: str | None, empty: str | None = None) -> str | None:
    """The stripped value, or None when blank or equal to the type's empty sentinel."""
    stripped = (value or "").strip()
    return None if not stripped or stripped == empty else stripped


def normalize_series_titles(raw: str | None) -> list[str]:
    """Return each normalized, non-empty line from a multi-series value."""
    if not raw:
        return []
    return [normalized for line in raw.splitlines() if (normalized := " ".join(line.split()))]


class IssueNumbers(NamedTuple):
    """A periodical's display number, volume and issue, with unset values as None."""

    display: str | None
    volume: str | None
    issue: str | None


def normalize_issue(display: str | None, volume: str | None, issue: str | None) -> IssueNumbers:
    """Drop the placeholder volume of 0 that repeats or stands in for the display number."""
    number = _clean(display, EMPTY_DISPLAY_NUMBER)
    vol = _clean(volume, EMPTY_COUNTER)
    iss = _clean(issue, EMPTY_COUNTER)

    if vol is None and iss is not None:
        number = number or iss
        if iss == number:
            iss = None
    return IssueNumbers(number, vol, iss)


def _volume_and_issue(
    gettext: Callable[[str], str], volume: str | None, issue: str | None
) -> str | None:
    if volume and issue:
        return gettext("vol. %(volume)s no. %(issue)s") % {"volume": volume, "issue": issue}
    if issue:
        return gettext("no. %(issue)s") % {"issue": issue}
    if volume:
        return gettext("vol. %(volume)s") % {"volume": volume}
    return None


def _month_and_year(published: str | None, language: str) -> str | None:
    """The date as month and year in the language; unparsable text is returned as written."""
    if published is None:
        return None
    for date_format in PUBLICATION_DATE_FORMATS:
        try:
            parsed = datetime.strptime(published, date_format)
        except ValueError:
            continue
        locale = language.replace("-", "_")
        try:
            return format_skeleton(MONTH_AND_YEAR_SKELETON, parsed, locale=locale)
        except (UnknownLocaleError, ValueError):
            return format_skeleton(MONTH_AND_YEAR_SKELETON, parsed, locale=FALLBACK_LANGUAGE)
    return published


def _periodical_texts(
    title: str, values: TitleValues, gettext: Callable[[str], str], language: str
) -> ItemTexts:
    number, volume, issue = normalize_issue(values.display_number, values.volume, values.issue)
    counters = _volume_and_issue(gettext, volume, issue)

    # With a display number, volume and issue follow in parentheses; without, they trail the title.
    if number:
        page_title = f"{title} {number}" + (f" ({counters})" if counters else "")
        display_title = f"{title} {number}"
    elif issue:
        page_title = display_title = f"{title} {counters}"
    else:
        page_title = display_title = title

    # The subtitle repeats the volume and issue unless the display title already shows them.
    shown_in_display_title = not number and issue is not None
    parts = [
        _month_and_year(_clean(values.published), language),
        None if shown_in_display_title or not counters else f"({counters})",
    ]
    subtitle = " ".join(part for part in parts if part) or None
    return ItemTexts(page_title, display_title, subtitle)


def build_item_texts(
    spec: ItemType,
    title: str,
    values: TitleValues,
    gettext: Callable[[str], str],
    language: str,
) -> ItemTexts:
    """Titles for an item; types without a rule keep the item title and have no subtitle."""
    if spec.issue:
        return _periodical_texts(title, values, gettext, language)

    if spec.series:
        titles = normalize_series_titles(values.series_title)
        volume = _clean(values.volume_number)
        series_titles = tuple(
            SeriesTitleText(series, volume if index == 0 else None)
            for index, series in enumerate(titles)
        )
        subtitle_parts = [
            (
                gettext("%(series)s volume %(volume)s")
                % {"series": part.title, "volume": part.volume}
                if part.volume
                else part.title
            )
            for part in series_titles
        ]
        return ItemTexts(title, title, "; ".join(subtitle_parts) or None, series_titles)

    return ItemTexts(title, title)
