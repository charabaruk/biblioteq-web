import sqlite3
from dataclasses import replace
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app import facet_service, repository
from app.cache import Cache, CacheUnavailable, LocalCacheBackend
from app.facets import FACETS, parse_values
from app.item_types import ITEM_TYPES


def test_facet_values_preserve_content_and_discard_placeholders():
    assert parse_values(" History \n n/A\n\nUNKNOWN\nScience  Fiction\n café \r\n") == [
        "History",
        "UNKNOWN",
        "Science  Fiction",
        "café",
    ]
    assert parse_values(None) == []


def test_facet_columns_are_explicit_and_independent():
    columns = {
        spec.key: {key: facet.column(spec) for key, facet in FACETS.items()} for spec in ITEM_TYPES
    }
    for key in ("book", "dvd", "cd", "journal", "magazine"):
        assert (columns[key]["category"], columns[key]["genre"]) == ("category", None)
    assert (columns["videogame"]["category"], columns["videogame"]["genre"]) == (None, "genre")
    assert (columns["photograph"]["category"], columns["photograph"]["genre"]) == (None, None)
    assert columns["book"]["author"] == columns["greyliterature"]["author"] == "author"
    assert columns["cd"]["artist"] == "artist"
    assert columns["dvd"]["director"] == "dvddirector"
    assert columns["dvd"]["actor"] == "dvdactor"
    for creator in ("author", "artist", "director", "actor"):
        assert [key for key, facet in columns.items() if facet[creator]] == {
            "author": ["book", "greyliterature"],
            "artist": ["cd"],
            "director": ["dvd"],
            "actor": ["dvd"],
        }[creator]


@pytest.fixture
def facet_catalog(tmp_path):
    path = tmp_path / "facets.db"
    with sqlite3.connect(path) as db:
        db.executescript(
            """
            CREATE TABLE book (
                myoid INTEGER PRIMARY KEY, title TEXT, category TEXT, author TEXT, publisher TEXT
            );
            CREATE TABLE dvd (
                myoid INTEGER PRIMARY KEY, title TEXT, category TEXT,
                dvddirector TEXT, dvdactor TEXT, studio TEXT
            );
            CREATE TABLE cd (
                myoid INTEGER PRIMARY KEY, title TEXT, artist TEXT, recording_label TEXT
            );
            CREATE TABLE grey_literature (
                myoid INTEGER PRIMARY KEY, document_title TEXT, author TEXT, client TEXT
            );
            CREATE TABLE videogame (
                myoid INTEGER PRIMARY KEY, title TEXT, genre TEXT, publisher TEXT, developer TEXT
            );
            CREATE TABLE journal (
                myoid INTEGER PRIMARY KEY, title TEXT, category TEXT, location TEXT,
                display_number INTEGER, issuevolume INTEGER, issueno INTEGER, pdate TEXT
            );
            INSERT INTO book VALUES (1, 'A', ' history
Straße
N/A
UNKNOWN', 'Ann Smith
Bob Jones
N/A', 'Acme Press
acme press');
            INSERT INTO dvd VALUES (1, 'B', 'History
STRASSE', 'Jane Roe', 'Al Pacino
al pacino
N/A', 'Big Studio
N/A');
            INSERT INTO cd VALUES (1, 'D', 'The Band
Guest Singer', 'Indie Label
indie label');
            INSERT INTO grey_literature VALUES (1, 'E', 'ann smith', 'Client A
client a');
            INSERT INTO videogame VALUES (1, 'C', 'History', 'Big Pub', 'Dev Studio
Side Dev');
            """
        )
    engine = create_engine(f"sqlite:///{path}")
    with engine.connect() as conn:
        yield conn, repository.load_catalog(conn, "public")
    engine.dispose()


@pytest.fixture
def facet_cache():
    return Cache(
        LocalCacheBackend(1024 * 1024),
        namespace="test",
        freshness_seconds=60,
        max_stale_seconds=120,
        wait_timeout_seconds=1,
    )


def test_cached_terms_are_canonical_and_scoped(facet_catalog, facet_cache):
    conn, catalog = facet_catalog
    assert facet_service.terms(conn, catalog, facet_cache, "category") == [
        "History",
        "STRASSE",
        "UNKNOWN",
    ]
    assert facet_service.terms(conn, catalog, facet_cache, "category", "book") == [
        "Straße",
        "UNKNOWN",
        "history",
    ]
    assert facet_service.terms(conn, catalog, facet_cache, "genre") == ["History"]
    conn.execute(text("UPDATE book SET category = 'New'"))
    conn.commit()
    assert "New" not in facet_service.terms(conn, catalog, facet_cache, "category")


def test_facet_terms_refresh_after_cache_freshness(facet_catalog):
    conn, catalog = facet_catalog
    clock = [100.0]
    cache = Cache(
        LocalCacheBackend(1024 * 1024),
        namespace="test",
        freshness_seconds=60,
        max_stale_seconds=120,
        wait_timeout_seconds=1,
        clock=lambda: clock[0],
    )
    facet_service.terms(conn, catalog, cache, "category", "book")
    conn.execute(text("UPDATE book SET category = 'New term'"))
    conn.commit()
    clock[0] += 61
    assert facet_service.terms(conn, catalog, cache, "category", "book") == ["New term"]


def test_term_discovery_rejects_unknown_or_ineligible_scope(facet_catalog, facet_cache):
    conn, catalog = facet_catalog
    with pytest.raises(ValueError):
        facet_service.terms(conn, catalog, facet_cache, "other")
    with pytest.raises(ValueError):
        facet_service.terms(conn, catalog, facet_cache, "genre", "book")
    with pytest.raises(ValueError):
        facet_service.terms(conn, catalog, facet_cache, "category", "missing")


def test_unavailable_cache_is_not_an_empty_term_set(facet_catalog, facet_cache, monkeypatch):
    conn, catalog = facet_catalog

    def fail(*args):
        raise RuntimeError("load failed")

    monkeypatch.setattr(repository, "facet_values", fail)
    with pytest.raises(CacheUnavailable):
        facet_service.terms(conn, catalog, facet_cache, "category")


@pytest.mark.parametrize("cached_value", [None, ["History", 1]])
def test_cached_terms_reject_invalid_cache_values(
    facet_catalog, facet_cache, monkeypatch, cached_value
):
    conn, catalog = facet_catalog
    monkeypatch.setattr(facet_cache, "get_or_load", lambda key, loader: cached_value)

    with pytest.raises(CacheUnavailable, match="invalid cached facet terms"):
        facet_service.terms(conn, catalog, facet_cache, "category")


def test_type_can_declare_both_facets(facet_catalog):
    _, catalog = facet_catalog
    book = catalog.types["book"]
    both = replace(book, facet_columns=(*book.facet_columns, ("genre", "genre")))
    assert FACETS["category"].column(both) == "category"
    assert FACETS["genre"].column(both) == "genre"


@pytest.mark.parametrize("natural", [None, "integer"])
def test_facet_filters_match_live_whole_values_before_pagination(facet_catalog, natural):
    conn, catalog = facet_catalog
    conn.execute(
        text("INSERT INTO book (myoid, title, category) VALUES (:id, :title, :category)"),
        [
            {"id": 2, "title": "Vol 10", "category": "History\nScience Fiction"},
            {"id": 3, "title": "Vol 2", "category": "history\nscience fiction\nN/A"},
            {"id": 4, "title": "Vol 1", "category": "History\nScience"},
        ],
    )
    conn.commit()
    filters = {"category": [" HISTORY ", "science fiction"]}
    first = repository.search(conn, catalog, "", [], 1, 1, natural, facet_filters=filters)
    last = repository.search(conn, catalog, "", [], 99, 1, natural, facet_filters=filters)
    assert first.total == last.total == 2
    assert last.page == 2
    assert [first.items[0]["title"], last.items[0]["title"]] == (
        ["Vol 2", "Vol 10"] if natural else ["Vol 10", "Vol 2"]
    )
    assert (
        repository.search(
            conn, catalog, "", [], 1, 10, natural, facet_filters={"category": ["strasse"]}
        ).total
        == 2
    )
    assert (
        repository.search(
            conn, catalog, "", [], 1, 10, natural, facet_filters={"category": ["N/A"]}
        ).total
        == 0
    )
    assert (
        repository.search(
            conn, catalog, "Vol", [], 1, 10, natural, facet_filters={"category": ["Science"]}
        ).total
        == 1
    )


def test_distinct_facets_require_every_value_and_supported_column(facet_catalog):
    conn, catalog = facet_catalog
    conn.execute(text("ALTER TABLE book ADD COLUMN genre TEXT"))
    conn.execute(text("UPDATE book SET genre = 'Adventure'"))
    conn.commit()
    catalog = repository.load_catalog(conn, "public")
    book = catalog.types["book"]
    book = replace(book, facet_columns=(*book.facet_columns, ("genre", "genre")))
    catalog = replace(catalog, types={**catalog.types, "book": book})
    result = repository.search(
        conn,
        catalog,
        "",
        [],
        1,
        10,
        facet_filters={"category": ["history", "STRASSE"], "genre": ["adventure"]},
    )
    assert [(item["type"], item["title"]) for item in result.items] == [("book", "A")]
    assert (
        repository.search(
            conn, catalog, "", ["videogame"], 1, 10, facet_filters={"category": ["history"]}
        ).total
        == 0
    )


def test_facet_filter_does_not_depend_on_cached_term_sets(facet_catalog, facet_cache):
    conn, catalog = facet_catalog
    facet_service.terms(conn, catalog, facet_cache, "category")
    conn.execute(text("UPDATE book SET category = 'New term'"))
    conn.commit()
    assert "New term" not in facet_service.terms(conn, catalog, facet_cache, "category")
    result = repository.search(
        conn, catalog, "", ["book"], 1, 10, facet_filters={"category": ["new term"]}
    )
    assert result.total == 1


def test_unknown_facet_is_rejected(facet_catalog):
    conn, catalog = facet_catalog
    with pytest.raises(ValueError, match="Unknown facet"):
        repository.search(conn, catalog, "", [], 1, 10, facet_filters={"invalid": ["term"]})


@pytest.fixture
def facet_client(facet_catalog, monkeypatch):
    from app.config import get_settings
    from app.db import get_conn
    from app.deps import get_catalog
    from app.main import app

    conn, catalog = facet_catalog
    monkeypatch.setenv("BIBLIOTEQ_PAGE_SIZE", "1")
    get_settings.cache_clear()
    app.dependency_overrides[get_conn] = lambda: conn
    app.dependency_overrides[get_catalog] = lambda: catalog
    try:
        with TestClient(app, root_path="/library") as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_conn)
        app.dependency_overrides.pop(get_catalog)
        get_settings.cache_clear()


class _PageLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.link_titles = []
        self.link_aria_labels = []
        self.inputs = []
        self.link_texts = []
        self._link_text = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and "href" in attrs:
            self.links.append(attrs["href"])
            self.link_titles.append(attrs.get("title", ""))
            self.link_aria_labels.append(attrs.get("aria-label", ""))
            self._link_text = ""
        if tag == "input" and attrs.get("type") == "hidden":
            self.inputs.append((attrs.get("name"), attrs.get("value")))

    def handle_data(self, data):
        if self._link_text is not None:
            self._link_text += data

    def handle_endtag(self, tag):
        if tag == "a" and self._link_text is not None:
            self.link_texts.append(self._link_text.strip())
            self._link_text = None


def test_terms_index_global_and_type_scopes(facet_client):
    response = facet_client.get("/library/terms/category")
    assert response.status_code == 200
    assert "<h1>Categories</h1>" in response.text

    page = _PageLinks()
    page.feed(response.text)
    term_link = next(
        link
        for link in page.links
        if urlsplit(link).path == "/library/search" and "category" in urlsplit(link).query
    )
    assert parse_qs(urlsplit(term_link).query) == {"category": ["History"]}

    response = facet_client.get("/library/terms/genre")
    assert response.status_code == 200
    page = _PageLinks()
    page.feed(response.text)
    term_link = next(
        link
        for link in page.links
        if urlsplit(link).path == "/library/search" and urlsplit(link).query
    )
    assert parse_qs(urlsplit(term_link).query) == {"genre": ["History"]}

    response = facet_client.get("/library/terms/genre/videogame")
    assert response.status_code == 200
    assert "Video Games" in response.text
    assert "History" in response.text
    page = _PageLinks()
    page.feed(response.text)
    term_link = next(
        link
        for link in page.links
        if urlsplit(link).path == "/library/browse/videogame" and urlsplit(link).query
    )
    assert parse_qs(urlsplit(term_link).query) == {"genre": ["History"]}

    response = facet_client.get("/library/terms/category/book")
    assert response.status_code == 200
    assert "STRASSE" not in response.text


@pytest.mark.parametrize(
    "path",
    ["/terms/unknown", "/terms/category/missing", "/terms/genre/book"],
)
def test_terms_index_rejects_unknown_or_unsupported_scopes(facet_client, path):
    assert facet_client.get(path).status_code == 404


def test_terms_index_filters_sorts_and_paginates(facet_client, facet_catalog):
    conn, _ = facet_catalog
    conn.execute(
        text("UPDATE book SET category = :value WHERE myoid = 1"),
        {"value": "Volume 10\nVolume 2\nVolume 1"},
    )
    conn.commit()

    response = facet_client.get("/library/terms/category", params={"q": "vOl", "page": 2})
    assert response.status_code == 200
    assert "Volume 2" in response.text
    assert "Volume 10" not in response.text
    page = _PageLinks()
    page.feed(response.text)
    term_link = next(
        link
        for link in page.links
        if urlsplit(link).path == "/library/search" and urlsplit(link).query
    )
    assert parse_qs(urlsplit(term_link).query) == {"category": ["Volume 2"]}
    assert any("q=vOl&page=1" in link for link in page.links)


def test_terms_index_pagination_without_search_query(facet_client):
    response = facet_client.get("/library/terms/category")
    assert response.status_code == 200
    page = _PageLinks()
    page.feed(response.text)
    next_link = next(link for link in page.links if "page=2" in link)
    assert urlsplit(next_link).path == "/library/terms/category"
    assert parse_qs(urlsplit(next_link).query) == {"page": ["2"]}


def test_terms_index_encodes_names_and_shows_empty_results(facet_client, facet_catalog):
    conn, _ = facet_catalog
    value = "A&B / 100% <tag>"
    conn.execute(
        text("UPDATE book SET category = :value WHERE myoid = 1"),
        {"value": value},
    )
    conn.commit()

    response = facet_client.get("/library/terms/category/book")
    assert response.status_code == 200
    assert "&lt;tag&gt;" in response.text
    page = _PageLinks()
    page.feed(response.text)
    term_link = next(
        link
        for link in page.links
        if urlsplit(link).path == "/library/browse/book" and urlsplit(link).query
    )
    assert parse_qs(urlsplit(term_link).query) == {"category": [value]}

    response = facet_client.get("/library/terms/category/book", params={"q": "missing"})
    assert response.status_code == 200
    assert "No matching terms." in response.text


def test_terms_index_does_not_link_overlong_terms(facet_client, facet_catalog):
    conn, _ = facet_catalog
    long_term = "x" * 501
    conn.execute(
        text("UPDATE book SET category = :value WHERE myoid = 1"),
        {"value": long_term},
    )
    conn.commit()

    response = facet_client.get("/library/terms/category/book", params={"q": "x"})
    assert response.status_code == 200
    assert long_term in response.text
    page = _PageLinks()
    page.feed(response.text)
    assert not any(
        urlsplit(link).path == "/library/browse/book" and urlsplit(link).query
        for link in page.links
    )


def test_terms_index_reports_unavailable_cached_names(facet_client, monkeypatch):
    def unavailable(*args):
        raise CacheUnavailable("unavailable")

    monkeypatch.setattr(facet_service, "terms", unavailable)
    assert facet_client.get("/library/terms/category").status_code == 503


@pytest.mark.parametrize(
    ("item_type", "facet", "update"),
    [
        ("book", "category", "UPDATE book SET category = :value WHERE myoid = 1"),
        ("videogame", "genre", "UPDATE videogame SET genre = :value WHERE myoid = 1"),
    ],
)
def test_item_facet_links_open_type_browse(facet_client, facet_catalog, item_type, facet, update):
    conn, _ = facet_catalog
    value = "A&B / 100% <tag>"
    conn.execute(
        text(update),
        {"value": f" History \n{value}\nN/A\n\nUNKNOWN"},
    )
    conn.commit()
    if item_type == "book":
        conn.execute(text("UPDATE dvd SET category = 'HISTORY' WHERE myoid = 1"))
        conn.commit()

    response = facet_client.get(f"/library/item/{item_type}/1")
    assert response.status_code == 200
    page = _PageLinks()
    page.feed(response.text)
    links = {
        label: urlsplit(link)
        for label, link in zip(page.link_texts, page.links, strict=True)
        if urlsplit(link).path == f"/library/browse/{item_type}" and facet in urlsplit(link).query
    }
    assert set(links) == {"History", value, "UNKNOWN"}
    assert parse_qs(links["History"].query) == {
        facet: ["HISTORY" if item_type == "book" else "History"]
    }
    assert parse_qs(links[value].query) == {facet: [value]}
    assert parse_qs(links["UNKNOWN"].query) == {facet: ["UNKNOWN"]}
    assert "&lt;tag&gt;" in response.text
    for link in links.values():
        result = facet_client.get(link.geturl())
        assert result.status_code == 200
        assert f'data-type="{item_type}"' in result.text


def test_item_facet_links_can_target_global_search(facet_client, monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("BIBLIOTEQ_FACET_LINK_TARGET", "search")
    get_settings.cache_clear()

    response = facet_client.get("/library/item/book/1")
    assert response.status_code == 200
    page = _PageLinks()
    page.feed(response.text)
    term_link = next(
        link
        for link in page.links
        if urlsplit(link).path == "/library/search" and "category" in urlsplit(link).query
    )
    assert parse_qs(urlsplit(term_link).query) == {"category": ["History"]}
    assert facet_client.get(term_link).status_code == 200


def test_item_facet_links_in_lazy_tab(facet_client, facet_catalog):
    from app.deps import get_catalog
    from app.item_types import FieldsSection, TabSpec
    from app.main import app

    conn, catalog = facet_catalog
    book = catalog.types["book"]
    lazy = TabSpec(
        "categories", "Categories", (FieldsSection((("category", "Categories"),)),), True
    )
    catalog = replace(catalog, types={**catalog.types, "book": replace(book, tabs=(lazy,))})
    app.dependency_overrides[get_catalog] = lambda: catalog
    conn.execute(text("UPDATE book SET category = 'History' WHERE myoid = 1"))
    conn.commit()

    for headers in ({}, {"X-Requested-With": "fetch"}):
        response = facet_client.get("/library/item/book/1/categories", headers=headers)
        assert response.status_code == 200
        assert 'href="/library/browse/book?category=History"' in response.text


def test_item_facet_links_handle_new_and_overlong_values(facet_client, facet_catalog):
    conn, _ = facet_catalog
    assert facet_client.get("/library/item/book/1").status_code == 200
    long_term = "x" * 501
    conn.execute(
        text("UPDATE book SET category = :value WHERE myoid = 1"),
        {"value": f"New category\n{long_term}"},
    )
    conn.commit()
    response = facet_client.get("/library/item/book/1")
    assert 'href="/library/browse/book?category=New+category"' in response.text
    assert long_term in response.text
    assert f"category={long_term}" not in response.text
    assert "A" in facet_client.get("/library/browse/book?category=New+category").text


def test_item_facet_links_surface_unavailable_terms(facet_client, monkeypatch):
    def unavailable(*args):
        raise CacheUnavailable("unavailable")

    monkeypatch.setattr(facet_service, "terms", unavailable)
    assert facet_client.get("/library/item/book/1").status_code == 503


def test_item_facet_placeholder_only_is_hidden(facet_client, facet_catalog):
    conn, _ = facet_catalog
    conn.execute(text("UPDATE book SET category = ' n/a ' WHERE myoid = 1"))
    conn.commit()
    response = facet_client.get("/library/item/book/1")
    assert "<dt>Categories</dt>" not in response.text


def test_search_facet_only_and_pagination_preserve_values(facet_client):
    response = facet_client.get(
        "/search", params=[("category", "history"), ("category", "strasse")]
    )
    assert response.status_code == 200
    assert "2 results" in response.text
    assert 'data-type="book"' in response.text
    page = _PageLinks()
    page.feed(response.text)
    assert ("category", "history") in page.inputs
    assert ("category", "strasse") in page.inputs
    next_link = next(link for link in page.links if "page=2" in link)
    assert next_link.startswith("/library/search?")
    assert parse_qs(urlsplit(next_link).query) == {
        "category": ["history", "strasse"],
        "page": ["2"],
    }


def test_search_active_facets_have_localized_clear_links(facet_client):
    response = facet_client.get(
        "/search",
        params=[
            ("q", "Dune"),
            ("type", "book"),
            ("location", "Shelf & A"),
            ("category", "A&B / 100%"),
            ("genre", "Sci Fi"),
        ],
    )
    assert response.status_code == 200
    assert "Category:" in response.text
    assert "Genre:" in response.text

    page = _PageLinks()
    page.feed(response.text)
    clear_links = dict(zip(page.link_titles, page.links, strict=True))
    clear_texts = dict(zip(page.link_titles, page.link_texts, strict=True))
    clear_aria_labels = dict(zip(page.link_titles, page.link_aria_labels, strict=True))
    assert clear_texts["Clear category filter for A&B / 100%"] == "[clear]"
    assert clear_aria_labels["Clear category filter for A&B / 100%"] == (
        "Clear category filter for A&B / 100%"
    )
    assert parse_qs(urlsplit(clear_links["Clear category filter for A&B / 100%"]).query) == {
        "q": ["Dune"],
        "type": ["book"],
        "location": ["Shelf & A"],
        "genre": ["Sci Fi"],
    }
    assert clear_texts["Clear genre filter for Sci Fi"] == "[clear]"
    assert parse_qs(urlsplit(clear_links["Clear genre filter for Sci Fi"]).query) == {
        "q": ["Dune"],
        "type": ["book"],
        "location": ["Shelf & A"],
        "category": ["A&B / 100%"],
    }
    assert "[clear all]" not in page.link_texts


def test_search_can_clear_individual_facet_values(facet_client):
    response = facet_client.get(
        "/search",
        params=[
            ("q", "Dune"),
            ("type", "book"),
            ("location", "Shelf & A"),
            ("category", "History"),
            ("category", "Science"),
            ("genre", "Sci Fi"),
            ("genre", "Fantasy"),
        ],
    )
    assert response.status_code == 200

    page = _PageLinks()
    page.feed(response.text)
    clear_links = dict(zip(page.link_titles, page.links, strict=True))
    clear_aria_labels = dict(zip(page.link_titles, page.link_aria_labels, strict=True))
    assert response.text.count('<ul class="filter-values">') == 2
    assert page.link_texts.count("[clear all]") == 2
    assert page.link_texts.count("[clear]") == 4
    assert clear_aria_labels["Clear all category filters"] == "Clear all category filters"
    assert clear_aria_labels["Clear genre filter for Sci Fi"] == "Clear genre filter for Sci Fi"

    assert parse_qs(urlsplit(clear_links["Clear category filter for History"]).query) == {
        "q": ["Dune"],
        "type": ["book"],
        "location": ["Shelf & A"],
        "category": ["Science"],
        "genre": ["Sci Fi", "Fantasy"],
    }
    assert parse_qs(urlsplit(clear_links["Clear category filter for Science"]).query) == {
        "q": ["Dune"],
        "type": ["book"],
        "location": ["Shelf & A"],
        "category": ["History"],
        "genre": ["Sci Fi", "Fantasy"],
    }
    assert parse_qs(urlsplit(clear_links["Clear all category filters"]).query) == {
        "q": ["Dune"],
        "type": ["book"],
        "location": ["Shelf & A"],
        "genre": ["Sci Fi", "Fantasy"],
    }
    assert parse_qs(urlsplit(clear_links["Clear genre filter for Sci Fi"]).query) == {
        "q": ["Dune"],
        "type": ["book"],
        "location": ["Shelf & A"],
        "category": ["History", "Science"],
        "genre": ["Fantasy"],
    }


def test_search_filters_support_special_characters_and_blank_values(facet_client, facet_catalog):
    conn, _ = facet_catalog
    conn.execute(text("UPDATE book SET category = :value WHERE myoid = 1"), {"value": "A&B / 100%"})
    conn.commit()
    response = facet_client.get("/search", params=[("category", " A&B / 100% "), ("genre", " ")])
    assert response.status_code == 200
    assert "1 result" in response.text
    assert 'value="A&amp;B / 100%"' in response.text
    assert "result" not in facet_client.get("/search?category=%20").text


def test_search_enforces_facet_value_length(facet_client):
    assert facet_client.get("/search", params={"category": "x" * 501}).status_code == 422


@pytest.mark.parametrize("path", ["/search", "/browse/videogame"])
def test_genre_filter_matches_video_games(facet_client, path):
    response = facet_client.get(path, params={"genre": "history"})
    assert response.status_code == 200
    assert 'data-type="videogame"' in response.text
    assert 'data-type="book"' not in response.text


def test_search_requires_both_distinct_facets(facet_client):
    response = facet_client.get("/search", params={"category": "history", "genre": "history"})
    assert response.status_code == 200
    assert "0 results" in response.text


def test_browse_filters_and_pagination_preserve_repeated_values(facet_client, facet_catalog):
    conn, _ = facet_catalog
    conn.execute(
        text("INSERT INTO book (myoid, title, category) VALUES (2, 'Second', :category)"),
        {"category": "HISTORY\nstrasse"},
    )
    conn.commit()
    response = facet_client.get(
        "/browse/book", params=[("category", "history"), ("category", "strasse")]
    )
    assert response.status_code == 200
    assert "2 items" in response.text
    page = _PageLinks()
    page.feed(response.text)
    next_link = next(link for link in page.links if "page=2" in link)
    assert next_link.startswith("/library/browse/book?")
    assert parse_qs(urlsplit(next_link).query) == {
        "category": ["history", "strasse"],
        "page": ["2"],
    }


@pytest.mark.parametrize("path", ["/search", "/browse/book"])
def test_facet_pagination_round_trips_special_values(facet_client, facet_catalog, path):
    conn, _ = facet_catalog
    conn.execute(
        text("INSERT INTO book (myoid, title, category) VALUES (:id, :title, :category)"),
        [
            {"id": 2, "title": "Facet 1", "category": "A&B / 100%\nStraße"},
            {"id": 3, "title": "Facet 2", "category": "A&B / 100%\nSTRASSE"},
        ],
    )
    conn.commit()
    params = [("category", "A&B / 100%"), ("category", "Straße")]
    if path == "/search":
        params.append(("q", "Facet"))
    response = facet_client.get(path, params=params)
    assert response.status_code == 200
    assert ("2 results" if path == "/search" else "2 items") in response.text
    page = _PageLinks()
    page.feed(response.text)
    next_link = next(link for link in page.links if "page=2" in link)
    assert urlsplit(next_link).path == f"/library{path}"
    expected = {"category": ["A&B / 100%", "Straße"], "page": ["2"]}
    if path == "/search":
        expected["q"] = ["Facet"]
    assert parse_qs(urlsplit(next_link).query) == expected


def test_browse_rejects_unsupported_facets_but_ignores_blank_values(facet_client):
    assert facet_client.get("/browse/book?genre=History").status_code == 400
    assert facet_client.get("/browse/videogame?category=History").status_code == 400
    assert facet_client.get("/browse/book?genre=%20").status_code == 200
    assert facet_client.get("/browse/book", params={"category": "x" * 501}).status_code == 422


def test_browse_links_supported_facet_indexes_after_active_filters(facet_client):
    response = facet_client.get(
        "/library/browse/journal", params={"category": "History", "location": "Room"}
    )
    assert response.status_code == 200
    assert response.text.index('title="Clear category filter for History"') < response.text.index(
        "browse-facets"
    )
    assert response.text.index("Clear filter") < response.text.index("browse-facets")
    assert response.text.index("browse-facets") < response.text.index('class="count"')

    page = _PageLinks()
    page.feed(response.text)
    links = set(zip(page.link_texts, page.links, strict=True))
    assert ("Categories", "/library/terms/category/journal") in links
    assert ("Genres", "/library/terms/genre/journal") not in links

    response = facet_client.get("/library/browse/videogame")
    assert response.status_code == 200
    page = _PageLinks()
    page.feed(response.text)
    links = set(zip(page.link_texts, page.links, strict=True))
    assert ("Genres", "/library/terms/genre/videogame") in links
    assert ("Categories", "/library/terms/category/videogame") not in links


def test_periodical_sort_form_preserves_facet_filters(facet_client, facet_catalog):
    conn, _ = facet_catalog
    conn.execute(
        text(
            "INSERT INTO journal (myoid, title, category, location, display_number, "
            "issuevolume, issueno) VALUES "
            "(1, 'Journal', 'History', 'Room', 1, 1, 1), "
            "(2, 'Journal', 'History', 'Room', 2, 1, 2)"
        )
    )
    conn.commit()
    response = facet_client.get(
        "/browse/journal", params={"category": "History", "location": "Room", "sort": "desc"}
    )
    assert response.status_code == 200
    assert "2 items" in response.text
    assert 'data-id="2"' in response.text
    page = _PageLinks()
    page.feed(response.text)
    assert ("category", "History") in page.inputs
    assert ("location", "Room") in page.inputs
    next_link = next(link for link in page.links if "page=2" in link)
    assert parse_qs(urlsplit(next_link).query) == {
        "category": ["History"],
        "location": ["Room"],
        "sort": ["desc"],
        "page": ["2"],
    }


def test_browse_clear_links_preserve_other_filters_and_issue_sort(facet_client, facet_catalog):
    conn, _ = facet_catalog
    conn.execute(
        text(
            "INSERT INTO journal (myoid, title, category, location, display_number, "
            "issuevolume, issueno) VALUES (1, 'Journal', 'A&B / 100%', 'Shelf & A', 1, 1, 1)"
        )
    )
    conn.commit()
    response = facet_client.get(
        "/browse/journal",
        params=[
            ("category", "A&B / 100%"),
            ("category", "History"),
            ("location", "Shelf & A"),
            ("sort", "desc"),
        ],
    )
    assert response.status_code == 200
    assert "Category:" in response.text

    page = _PageLinks()
    page.feed(response.text)
    clear_links = dict(zip(page.link_titles, page.links, strict=True))
    clear_link = clear_links["Clear all category filters"]
    individual_clear_link = clear_links["Clear category filter for A&B / 100%"]
    location_clear_link = next(
        link
        for link, label in zip(page.links, page.link_texts, strict=True)
        if label == "Clear filter"
    )
    assert urlsplit(clear_link).path == "/library/browse/journal"
    assert parse_qs(urlsplit(clear_link).query) == {
        "sort": ["desc"],
        "location": ["Shelf & A"],
    }
    assert parse_qs(urlsplit(individual_clear_link).query) == {
        "sort": ["desc"],
        "location": ["Shelf & A"],
        "category": ["History"],
    }
    assert urlsplit(location_clear_link).path == "/library/browse/journal"
    assert parse_qs(urlsplit(location_clear_link).query) == {
        "sort": ["desc"],
        "category": ["A&B / 100%", "History"],
    }


@pytest.mark.parametrize("natural", [None, "integer"])
def test_facet_filtering_on_configured_database(db_url, natural):
    marker = f"facet{uuid4().hex}"
    term = f"Straße {marker}"
    names = [f"{marker} Vol 10", f"{marker} Vol 2"]
    engine = create_engine(db_url)
    try:
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO book (title, category) VALUES (:title, :category)"),
                [
                    {"title": names[0], "category": f"{term}\nHistory"},
                    {"title": names[1], "category": f"{term.upper()}\nhistory"},
                ],
            )
        with engine.connect() as conn:
            catalog = repository.load_catalog(conn, "public")
            filters = {"category": [term.upper(), "history"]}
            first = repository.search(
                conn, catalog, marker, ["book"], 1, 1, natural, facet_filters=filters
            )
            second = repository.search(
                conn, catalog, marker, ["book"], 2, 1, natural, facet_filters=filters
            )
            assert first.total == second.total == 2
            assert [first.items[0]["title"], second.items[0]["title"]] == (
                names[::-1] if natural else names
            )
    finally:
        with engine.begin() as conn:
            conn.execute(
                text("DELETE FROM book WHERE title = :first OR title = :second"),
                {"first": names[0], "second": names[1]},
            )
        engine.dispose()


CREATOR_FACETS = {
    "author": ("book", "greyliterature"),
    "artist": ("cd",),
    "director": ("dvd",),
    "actor": ("dvd",),
}


def test_creator_terms_split_lines_and_merge_case_variants(facet_catalog, facet_cache):
    conn, catalog = facet_catalog
    assert facet_service.terms(conn, catalog, facet_cache, "author") == [
        "Ann Smith",
        "Bob Jones",
    ]
    assert facet_service.terms(conn, catalog, facet_cache, "author", "greyliterature") == [
        "ann smith"
    ]
    assert facet_service.terms(conn, catalog, facet_cache, "artist") == [
        "Guest Singer",
        "The Band",
    ]
    assert facet_service.terms(conn, catalog, facet_cache, "director") == ["Jane Roe"]
    assert facet_service.terms(conn, catalog, facet_cache, "actor") == ["Al Pacino"]
    with pytest.raises(ValueError):
        facet_service.terms(conn, catalog, facet_cache, "actor", "book")


@pytest.mark.parametrize(
    ("facet", "values", "types"),
    [
        ("author", ["ann smith"], {"book", "greyliterature"}),
        ("author", ["Bob Jones", "Ann Smith"], {"book"}),
        ("artist", ["guest singer"], {"cd"}),
        ("director", ["JANE ROE"], {"dvd"}),
        ("actor", ["AL PACINO"], {"dvd"}),
    ],
)
def test_creator_filters_match_whole_values(facet_catalog, facet, values, types):
    conn, catalog = facet_catalog
    result = repository.search(conn, catalog, "", [], 1, 10, facet_filters={facet: values})
    assert {item["type"] for item in result.items} == types


def test_creator_filters_do_not_match_partial_names(facet_catalog):
    conn, catalog = facet_catalog
    result = repository.search(conn, catalog, "", [], 1, 10, facet_filters={"author": ["Ann"]})
    assert result.items == []


@pytest.mark.parametrize(("facet", "types"), CREATOR_FACETS.items())
def test_creator_terms_index_scopes(facet_client, facet, types):
    assert facet_client.get(f"/library/terms/{facet}").status_code == 200
    for type_key in types:
        assert facet_client.get(f"/library/terms/{facet}/{type_key}").status_code == 200
    assert facet_client.get(f"/library/terms/{facet}/videogame").status_code == 404


def test_creator_terms_index_lists_each_name_and_heading(facet_client):
    response = facet_client.get("/library/terms/author")
    assert "<h1>Authors</h1>" in response.text
    page = _PageLinks()
    page.feed(response.text)
    links = {
        text: parse_qs(urlsplit(link).query)
        for text, link in zip(page.link_texts, page.links, strict=True)
        if urlsplit(link).path == "/library/search" and urlsplit(link).query
    }
    assert links == {"Ann Smith": {"author": ["Ann Smith"]}}
    assert "<h1>Directors - DVDs</h1>" in facet_client.get("/library/terms/director/dvd").text


def test_creator_item_links_are_per_name(facet_client):
    response = facet_client.get("/library/item/dvd/1")
    assert response.status_code == 200
    page = _PageLinks()
    page.feed(response.text)
    links = {
        text: parse_qs(urlsplit(link).query)
        for text, link in zip(page.link_texts, page.links, strict=True)
        if urlsplit(link).path == "/library/browse/dvd" and urlsplit(link).query
    }
    assert links["Jane Roe"] == {"director": ["Jane Roe"]}
    assert links["Al Pacino"] == {"actor": ["Al Pacino"]}
    assert links["al pacino"] == {"actor": ["Al Pacino"]}
    assert "N/A" not in response.text

    book = facet_client.get("/library/item/book/1")
    page = _PageLinks()
    page.feed(book.text)
    assert "Ann Smith" in page.link_texts
    assert "Bob Jones" in page.link_texts


def test_creator_browse_filters_and_rejects_unsupported(facet_client):
    response = facet_client.get("/library/browse/dvd", params={"actor": "al pacino"})
    assert response.status_code == 200
    assert 'data-type="dvd"' in response.text
    assert "Actor: al pacino" in response.text
    nav = facet_client.get("/library/browse/dvd").text
    assert "/terms/director/dvd" in nav
    assert "/terms/actor/dvd" in nav
    assert facet_client.get("/library/browse/cd", params={"actor": "x"}).status_code == 400
    assert facet_client.get("/library/browse/book", params={"artist": "x"}).status_code == 400


def test_creator_filters_combine_with_other_facets_in_search(facet_client):
    response = facet_client.get(
        "/library/search", params=[("director", "Jane Roe"), ("actor", "Al Pacino")]
    )
    assert response.status_code == 200
    assert 'data-type="dvd"' in response.text
    page = _PageLinks()
    page.feed(response.text)
    assert ("director", "Jane Roe") in page.inputs
    assert ("actor", "Al Pacino") in page.inputs
    empty = facet_client.get("/library/search", params=[("author", "Jane Roe")])
    assert 'data-type="' not in empty.text


ORGANIZATION_FACETS = {
    "publisher": ("book", "videogame"),
    "developer": ("videogame",),
    "client": ("greyliterature",),
    "studio": ("dvd",),
    "recording_label": ("cd",),
}


def test_organization_facet_columns_are_per_type():
    for facet, types in ORGANIZATION_FACETS.items():
        eligible = {spec.key for spec in ITEM_TYPES if FACETS[facet].column(spec)}
        expected = set(types) | ({"journal", "magazine"} if facet == "publisher" else set())
        assert eligible == expected
    assert FACETS["studio"].column(next(s for s in ITEM_TYPES if s.key == "dvd")) == "studio"


def test_organization_terms_merge_case_variants_and_skip_placeholders(facet_catalog, facet_cache):
    conn, catalog = facet_catalog
    terms = facet_service.terms
    assert terms(conn, catalog, facet_cache, "publisher") == ["Acme Press", "Big Pub"]
    assert terms(conn, catalog, facet_cache, "publisher", "book") == ["Acme Press"]
    assert terms(conn, catalog, facet_cache, "developer") == ["Dev Studio", "Side Dev"]
    assert terms(conn, catalog, facet_cache, "client") == ["Client A"]
    assert terms(conn, catalog, facet_cache, "studio") == ["Big Studio"]
    assert terms(conn, catalog, facet_cache, "recording_label") == ["Indie Label"]
    with pytest.raises(ValueError):
        terms(conn, catalog, facet_cache, "developer", "book")


@pytest.mark.parametrize(
    ("facet", "values", "types"),
    [
        ("publisher", ["ACME PRESS"], {"book"}),
        ("publisher", ["big pub"], {"videogame"}),
        ("developer", ["side dev", "Dev Studio"], {"videogame"}),
        ("client", ["client a"], {"greyliterature"}),
        ("studio", ["big studio"], {"dvd"}),
        ("recording_label", ["INDIE LABEL"], {"cd"}),
    ],
)
def test_organization_filters_match_whole_values(facet_catalog, facet, values, types):
    conn, catalog = facet_catalog
    result = repository.search(conn, catalog, "", [], 1, 10, facet_filters={facet: values})
    assert {item["type"] for item in result.items} == types


@pytest.mark.parametrize(("facet", "types"), ORGANIZATION_FACETS.items())
def test_organization_term_indexes_and_browse_filters(facet_client, facet, types):
    assert facet_client.get(f"/library/terms/{facet}").status_code == 200
    for type_key in types:
        assert facet_client.get(f"/library/terms/{facet}/{type_key}").status_code == 200
        assert (
            facet_client.get(f"/library/browse/{type_key}", params={facet: "x"}).status_code == 200
        )
    assert facet_client.get(f"/library/terms/{facet}/photograph").status_code == 404
    assert facet_client.get("/library/browse/book", params={"developer": "x"}).status_code == 400


def test_organization_item_links_and_headings(facet_client):
    assert "<h1>Recording Labels</h1>" in facet_client.get("/library/terms/recording_label").text
    for path, facet, name in (
        ("/library/item/videogame/1", "developer", "Dev Studio"),
        ("/library/item/videogame/1", "publisher", "Big Pub"),
        ("/library/item/book/1", "publisher", "Acme Press"),
        ("/library/item/greyliterature/1", "client", "Client A"),
    ):
        page = _PageLinks()
        page.feed(facet_client.get(path).text)
        links = {
            text: parse_qs(urlsplit(link).query)
            for text, link in zip(page.link_texts, page.links, strict=True)
            if facet in urlsplit(link).query
        }
        assert links[name] == {facet: [name]}
    response = facet_client.get("/library/search", params=[("studio", "x"), ("studio", "y")])
    assert "[clear all]" in response.text
    assert "Clear all studio filters" in response.text
