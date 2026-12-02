import sqlite3
from dataclasses import replace

import pytest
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
        assert columns[key] == {"category": "category", "genre": None}
    assert columns["videogame"] == {"category": None, "genre": "genre"}
    assert columns["photograph"] == {"category": None, "genre": None}


@pytest.fixture
def facet_catalog(tmp_path):
    path = tmp_path / "facets.db"
    with sqlite3.connect(path) as db:
        db.executescript(
            """
            CREATE TABLE book (myoid INTEGER PRIMARY KEY, title TEXT, category TEXT);
            CREATE TABLE dvd (myoid INTEGER PRIMARY KEY, title TEXT, category TEXT);
            CREATE TABLE videogame (myoid INTEGER PRIMARY KEY, title TEXT, genre TEXT);
            INSERT INTO book VALUES (1, 'A', ' history
Straße
N/A
UNKNOWN');
            INSERT INTO dvd VALUES (1, 'B', 'History
STRASSE');
            INSERT INTO videogame VALUES (1, 'C', 'History');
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


def test_type_can_declare_both_facets(facet_catalog):
    _, catalog = facet_catalog
    book = catalog.types["book"]
    both = replace(book, facet_columns=(*book.facet_columns, ("genre", "genre")))
    assert FACETS["category"].column(both) == "category"
    assert FACETS["genre"].column(both) == "genre"
