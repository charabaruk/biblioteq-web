"""Rendered-DOM WCAG 2.2 AA scan with axe-core, one case per template and state."""

import pytest

axe_mod = pytest.importorskip("axe_playwright_python.sync_playwright")

WCAG_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]

# Known gaps from ACCESSIBILITY.md; each entry is a defect to fix, not an exemption.
KNOWN_GAPS: dict[str, str] = {}

PAGES = {
    "home": "/",
    "search-empty-query": "/search",
    "search-results": "/search?q=dune",
    "search-no-results": "/search?q=zzzznothing",
    "browse": "/browse/book",
    "browse-periodicals": "/browse/journal",
    "browse-periodical-series": "/browse/journal/by-series",
    "browse-book-series": "/browse/book/by-series",
    "browse-location": "/browse/book?location=Orphan%20Room",
    "browse-category": "/browse/book?category=History",
    "search-location": "/search?location=Orphan%20Room",
    "search-category": "/search?category=History",
    "location": "/location/Shelf%20A",
    "location-unknown": "/location/UNKNOWN",
    "location-empty": "/location/Reading%20Room",
    "terms-category": "/terms/category",
    "terms-category-filtered": "/terms/category/book?q=history",
    "terms-genre": "/terms/genre",
    "terms-genre-filtered": "/terms/genre/videogame?q=adventure",
    "terms-author": "/terms/author",
    "terms-author-filtered": "/terms/author/book?q=adams",
    "terms-artist": "/terms/artist",
    "terms-artist-filtered": "/terms/artist/cd?q=band",
    "terms-director": "/terms/director",
    "terms-director-filtered": "/terms/director/dvd?q=jane",
    "terms-actor": "/terms/actor",
    "terms-actor-filtered": "/terms/actor/dvd?q=pacino",
    "browse-author": "/browse/book?author=Douglas%20Adams",
    "browse-actors": "/browse/dvd?actor=Al%20Pacino&actor=Ann%20Smith",
    "search-director": "/search?director=Jane%20Roe",
    "terms-publisher": "/terms/publisher",
    "terms-publisher-filtered": "/terms/publisher/book?q=pan",
    "terms-developer": "/terms/developer",
    "terms-client": "/terms/client",
    "terms-studio": "/terms/studio",
    "terms-recording-label": "/terms/recording_label",
    "browse-publisher": "/browse/book?publisher=Pan%20Books",
    "browse-developers": "/browse/videogame?developer=Dev%20Studio&developer=Side%20Dev",
    "item": "/item/book/1",
    "item-videogame": "/item/videogame/1",
    "item-creators": "/item/dvd/1",
    "item-no-description": "/item/book/2",
    "series-no-issn": "/series/journal/by-title/Hidden%20Journal%20Values",
    "series-choices": "/series/journal/by-title/Shared%20Journal",
    "series-book": "/series/book/by-title/Dune%20Chronicles",
    "item-no-issn": "/item/journal/1",
    "not-found-item": "/item/book/9999",
    "not-found-type": "/browse/nope",
}


def _violations(page) -> list[dict]:
    results = axe_mod.Axe().run(page, options={"runOnly": {"type": "tag", "values": WCAG_TAGS}})
    return [v for v in results.response["violations"] if v["id"] not in KNOWN_GAPS]


def _describe(violations: list[dict]) -> str:
    lines = []
    for v in violations:
        lines.append(f"{v['id']} ({v['impact']}): {v['help']}")
        lines.extend(f"    {n['target']}" for n in v["nodes"])
    return "\n".join(lines)


@pytest.mark.parametrize("name", PAGES)
def test_page_has_no_wcag_violations(live_url, page, name):
    page.goto(live_url + PAGES[name])
    found = _violations(page)
    assert not found, _describe(found)


def test_item_page_with_lazy_tab_loaded(live_url, page):
    page.goto(live_url + "/item/book/1")
    page.get_by_role("tab", name="Notes").click()
    page.wait_for_selector("#tab-notes .tab-body table")
    found = _violations(page)
    assert not found, _describe(found)
