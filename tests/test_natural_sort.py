import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, text

from app import repository
from app.repository import title_sort_key

SCHEMA = Path(__file__).parent / "schema_sqlite.sql"
PERIODICAL_ROWS = [
    (5, "A Periodical", 1, 1, 1, "2024-01-01"),
    (10, "Same Periodical", 2, 1, 2, "2023-01-01"),
    (11, "Same Periodical", 1, 1, 10, "2022-01-01"),
    (12, "Same Periodical", 1, 2, 1, "2020-01-01"),
    (13, "Same Periodical", 1, 1, 2, "2024-01-01"),
    (14, "Same Periodical", 1, 1, 2, "12/31/2023"),
]


def _ordered(titles, numbers):
    return sorted(titles, key=title_sort_key(numbers))


def test_integer_runs_sort_numerically():
    assert _ordered(["Volume 10", "Volume 2", "Volume 1"], "integer") == [
        "Volume 1",
        "Volume 2",
        "Volume 10",
    ]


def test_sort_ignores_case():
    assert _ordered(["b", "A", "c"], "integer") == ["A", "b", "c"]


def test_missing_title_sorts_first():
    assert _ordered(["Volume 1", None, ""], "integer")[-1] == "Volume 1"


def test_integer_mode_keeps_version_order():
    assert _ordered(["v2.10", "v2.9"], "integer") == ["v2.9", "v2.10"]


def test_decimal_mode_reads_fractions():
    assert _ordered(["v2.9", "v2.10"], "decimal") == ["v2.10", "v2.9"]


@pytest.fixture
def conn_and_catalog(tmp_path):
    path = tmp_path / "library.db"
    with sqlite3.connect(path) as db:
        db.executescript(SCHEMA.read_text())
        db.execute("DELETE FROM book")
        db.execute("DELETE FROM journal")
        db.execute("DELETE FROM magazine")
        db.executemany(
            "INSERT INTO book (title, quantity) VALUES (?, 1)",
            [("Vol 10",), ("Vol 2",), ("Vol 1",), ("vol 3",)],
        )
        for table in ("journal", "magazine"):
            db.executemany(
                f"INSERT INTO {table} "
                "(myoid, title, issuevolume, issueno, display_number, pdate) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                PERIODICAL_ROWS,
            )
    engine = create_engine(f"sqlite:///{path}")
    with engine.connect() as conn:
        yield conn, repository.load_catalog(conn, "public")
    engine.dispose()


def _titles(page):
    return [i["title"] for i in page.items]


@pytest.mark.parametrize("type_key", ["journal", "magazine"])
@pytest.mark.parametrize("natural", [None, "integer"])
@pytest.mark.parametrize(
    ("direction", "expected_ids"),
    [
        ("asc", [5, 14, 13, 11, 12, 10]),
        ("desc", [5, 10, 12, 11, 13, 14]),
    ],
)
def test_periodical_ordering(conn_and_catalog, type_key, natural, direction, expected_ids):
    conn, catalog = conn_and_catalog
    page = repository.search(
        conn,
        catalog,
        "",
        [type_key],
        1,
        10,
        natural,
        issue_direction=direction,
    )
    assert [item["id"] for item in page.items] == expected_ids


def test_periodical_pagination_follows_issue_order(conn_and_catalog):
    conn, catalog = conn_and_catalog
    first = repository.search(conn, catalog, "", ["journal"], 1, 3, issue_direction="asc")
    second = repository.search(conn, catalog, "", ["journal"], 2, 3, issue_direction="asc")
    assert [item["id"] for item in first.items] == [5, 14, 13]
    assert [item["id"] for item in second.items] == [11, 12, 10]


@pytest.mark.parametrize("natural", [None, "integer"])
@pytest.mark.parametrize(("direction", "expected"), [("asc", [14, 11]), ("desc", [11, 14])])
def test_filtered_periodicals_keep_issue_order(conn_and_catalog, natural, direction, expected):
    conn, _ = conn_and_catalog
    conn.execute(text("ALTER TABLE journal ADD COLUMN category TEXT"))
    conn.execute(text("UPDATE journal SET category = 'History' WHERE myoid IN (11, 14)"))
    conn.commit()
    catalog = repository.load_catalog(conn, "public")
    first = repository.search(
        conn,
        catalog,
        "",
        ["journal"],
        1,
        1,
        natural,
        issue_direction=direction,
        facet_filters={"category": ["history"]},
    )
    second = repository.search(
        conn,
        catalog,
        "",
        ["journal"],
        2,
        1,
        natural,
        issue_direction=direction,
        facet_filters={"category": ["history"]},
    )
    assert first.total == second.total == 2
    assert [first.items[0]["id"], second.items[0]["id"]] == expected


@pytest.mark.parametrize(("direction", "expected"), [("asc", [14, 13]), ("desc", [13, 14])])
def test_filtered_periodicals_preserve_database_null_order(conn_and_catalog, direction, expected):
    conn, _ = conn_and_catalog
    conn.execute(text("ALTER TABLE journal ADD COLUMN category TEXT"))
    conn.execute(text("UPDATE journal SET category = 'History' WHERE myoid IN (13, 14)"))
    conn.execute(text("UPDATE journal SET pdate = NULL WHERE myoid = 14"))
    conn.commit()
    catalog = repository.load_catalog(conn, "public")
    page = repository.search(
        conn,
        catalog,
        "",
        ["journal"],
        1,
        10,
        issue_direction=direction,
        facet_filters={"category": ["history"]},
    )
    assert [item["id"] for item in page.items] == expected


@pytest.mark.parametrize("type_key", ["journal", "magazine"])
@pytest.mark.parametrize("natural", [None, "integer"])
def test_periodical_series_group_before_pagination(conn_and_catalog, type_key, natural):
    conn, catalog = conn_and_catalog
    conn.execute(text(f"DELETE FROM {type_key}"))
    conn.execute(
        text(
            f"INSERT INTO {type_key} (myoid, title, id, issuevolume, issueno, display_number) "
            "VALUES (:oid, :title, :identifier, :volume, :issue, :display)"
        ),
        [
            {
                "oid": 1,
                "title": "Z Old",
                "identifier": "Shared",
                "volume": 1,
                "issue": 1,
                "display": 1,
            },
            {
                "oid": 2,
                "title": "A New",
                "identifier": "Shared",
                "volume": 2,
                "issue": 1,
                "display": 1,
            },
            {
                "oid": 3,
                "title": "Shared",
                "identifier": None,
                "volume": 1,
                "issue": 1,
                "display": 1,
            },
            {"oid": 4, "title": "Shared", "identifier": " ", "volume": 1, "issue": 2, "display": 2},
            {
                "oid": 5,
                "title": "Shared",
                "identifier": "Other",
                "volume": 1,
                "issue": 1,
                "display": 1,
            },
        ],
    )
    conn.commit()
    spec = catalog.types[type_key]
    first = repository.browse_periodical_series(conn, spec, 1, 2, natural)
    second = repository.browse_periodical_series(conn, spec, 2, 2, natural)

    assert first.total == second.total == 3
    assert [item["id"] for item in first.items + second.items] == [2, 5, 4]
    assert second.items[0]["series_url"].endswith("/by-title/Shared")
    assert repository.browse_periodical_series(conn, spec, 99, 2, natural).page == 2


@pytest.mark.parametrize("missing_field", ["identifier", "issue"])
def test_series_queries_require_periodical_fields(conn_and_catalog, missing_field):
    conn, catalog = conn_and_catalog
    spec = replace(catalog.types["journal"], **{missing_field: None})

    result = repository.browse_periodical_series(conn, spec, 1, 10)
    assert result.items == []
    assert result.total == 0
    assert repository.get_series(conn, catalog, spec, "ISSN", 1, 10) is None


def test_series_lookup_for_book_and_other_types(conn_and_catalog):
    conn, catalog = conn_and_catalog
    book = catalog.types["book"]
    other = replace(book, key="other")

    assert repository.get_series(conn, catalog, book, "Series", 1, 10) is None
    assert repository.get_series(conn, catalog, other, "Series", 1, 10) is None


def test_book_series_filters_normalises_and_sorts_before_pagination(conn_and_catalog):
    conn, catalog = conn_and_catalog
    conn.execute(
        text(
            "INSERT INTO book (myoid, title, series_title, volume_number, quantity) "
            "VALUES (:id, :title, :series, :volume, 1)"
        ),
        [
            {"id": 100, "title": "Ten", "series": " Shared  Series ", "volume": "10"},
            {"id": 101, "title": "Two B", "series": "Shared Series", "volume": "2"},
            {"id": 102, "title": "Two A", "series": "Shared Series", "volume": "2"},
            {"id": 103, "title": "Decimal", "series": "Shared Series", "volume": "1.5"},
            {"id": 104, "title": "Four B", "series": "Shared Series", "volume": "4B"},
            {"id": 105, "title": "Four A", "series": "Shared Series", "volume": "4A"},
            {"id": 106, "title": "Secondary", "series": "Other\nShared Series", "volume": "1"},
            {"id": 107, "title": "No Volume", "series": "Shared Series", "volume": None},
            {"id": 108, "title": "Wrong Case", "series": "shared series", "volume": "3"},
            {"id": 109, "title": "Blank", "series": " \n ", "volume": "4"},
            {"id": 110, "title": "Null", "series": None, "volume": "5"},
        ],
    )
    conn.commit()

    ascending = repository.get_series(
        conn, catalog, catalog.types["book"], "Shared Series", 1, 5, "asc", "decimal"
    )
    descending = repository.get_series(
        conn, catalog, catalog.types["book"], "Shared Series", 1, 20, "desc", "decimal"
    )

    assert ascending is not None
    assert ascending.title == "Shared Series"
    assert ascending.items.total == 8
    assert [item["id"] for item in ascending.items.items] == [103, 102, 101, 105, 104]
    assert [item["volume_number"] for item in ascending.items.items] == [
        "1.5",
        "2",
        "2",
        "4A",
        "4B",
    ]
    assert descending is not None
    assert [item["id"] for item in descending.items.items] == [
        100,
        104,
        105,
        102,
        101,
        103,
        107,
        106,
    ]
    assert descending.items.items[-1]["volume_number"] is None

    last_page = repository.get_series(
        conn, catalog, catalog.types["book"], "Shared Series", 2, 5, "asc", "decimal"
    )
    assert last_page is not None
    assert [item["id"] for item in last_page.items.items] == [100, 107, 106]
    assert (
        repository.get_series(
            conn, catalog, catalog.types["book"], "Missing", 1, 5, "asc", "decimal"
        )
        is None
    )


def test_book_series_sorts_roman_numerals_as_plain_text(conn_and_catalog):
    conn, catalog = conn_and_catalog
    conn.execute(
        text(
            "INSERT INTO book (myoid, title, series_title, volume_number, quantity) "
            "VALUES (120, 'Two', 'Roman Series', 'II', 1), "
            "(121, 'One', 'Roman Series', 'I', 1), "
            "(122, 'Four', 'Roman Series', 'IV', 1)"
        )
    )
    conn.commit()

    result = repository.get_series(
        conn, catalog, catalog.types["book"], "Roman Series", 1, 10, "asc", "integer"
    )

    assert result is not None
    assert [item["id"] for item in result.items.items] == [121, 120, 122]


def test_book_series_breaks_volume_and_title_ties_by_primary_key(conn_and_catalog):
    conn, catalog = conn_and_catalog
    conn.execute(
        text(
            "INSERT INTO book (myoid, title, series_title, volume_number, quantity) "
            "VALUES (130, 'Same', 'Tie Series', '2', 1), "
            "(129, 'Same', 'Tie Series', '2', 1)"
        )
    )
    conn.commit()

    result = repository.get_series(
        conn, catalog, catalog.types["book"], "Tie Series", 1, 10, "asc", "integer"
    )

    assert result is not None
    assert [item["id"] for item in result.items.items] == [129, 130]


@pytest.mark.parametrize("natural", [None, "integer"])
def test_book_series_browse_groups_normalised_titles_before_pagination(conn_and_catalog, natural):
    conn, catalog = conn_and_catalog
    conn.execute(text("DELETE FROM book"))
    conn.execute(
        text(
            "INSERT INTO book (myoid, title, author, isbn13, series_title, "
            "volume_number, quantity, front_cover) "
            "VALUES (:id, :title, :author, :identifier, :series, :volume, 1, :cover)"
        ),
        [
            {
                "id": 200,
                "title": "Old Shared",
                "author": "Old Author",
                "identifier": "OLD",
                "series": " Shared  Series \n Series 10",
                "volume": "1",
                "cover": b"old",
            },
            {
                "id": 201,
                "title": "New Shared",
                "author": "New Author",
                "identifier": "NEW",
                "series": "Shared Series",
                "volume": "2",
                "cover": None,
            },
            {
                "id": 202,
                "title": "Series Two",
                "author": "Two Author",
                "identifier": "TWO",
                "series": "Series 2",
                "volume": "2",
                "cover": b"two",
            },
            {
                "id": 203,
                "title": "Different Case",
                "author": "Case Author",
                "identifier": "CASE",
                "series": "series 2",
                "volume": "1",
                "cover": b"case",
            },
            {
                "id": 204,
                "title": "Blank",
                "author": None,
                "identifier": None,
                "series": " \n ",
                "volume": None,
                "cover": b"blank",
            },
            {
                "id": 205,
                "title": "Null",
                "author": None,
                "identifier": None,
                "series": None,
                "volume": None,
                "cover": b"null",
            },
        ],
    )
    conn.commit()

    first = repository.browse_book_series(conn, catalog.types["book"], 1, 2, natural)
    second = repository.browse_book_series(conn, catalog.types["book"], 2, 2, natural)

    expected = (
        ["Series 10", "Series 2", "series 2", "Shared Series"]
        if natural is None
        else ["Series 2", "series 2", "Series 10", "Shared Series"]
    )
    assert first.total == second.total == 4
    assert [item["title"] for item in first.items + second.items] == expected
    expected_ids = [200, 202, 203, 201] if natural is None else [202, 203, 200, 201]
    assert [item["id"] for item in first.items + second.items] == expected_ids
    assert first.items[0]["creator"] is None
    assert first.items[0]["identifier"] is None
    assert not second.items[1]["has_cover"]
    assert second.items[1]["series_url"].endswith("/by-title/Shared%20Series")
    assert repository.browse_book_series(conn, catalog.types["book"], 99, 2, natural).page == 2


def test_book_series_browse_requires_series_columns(conn_and_catalog):
    conn, catalog = conn_and_catalog
    spec = replace(catalog.types["book"], series=None)

    assert repository.browse_book_series(conn, spec, 1, 10).items == []
    assert repository.get_series(conn, catalog, spec, "Missing", 1, 10) is None


def test_book_series_browse_skips_representative_removed_before_card_fetch(conn_and_catalog):
    conn, catalog = conn_and_catalog
    conn.execute(
        text(
            "INSERT INTO book (myoid, title, series_title, quantity) "
            "VALUES (140, 'Race Book', 'Race Series', 1)"
        )
    )
    conn.commit()

    def remove_selected_book(connection, cursor, statement, parameters, context, executemany):
        if " IN (" in statement:
            connection.exec_driver_sql("DELETE FROM book WHERE myoid = 140")

    event.listen(conn, "before_cursor_execute", remove_selected_book)
    try:
        result = repository.browse_book_series(conn, catalog.types["book"], 1, 10)
    finally:
        event.remove(conn, "before_cursor_execute", remove_selected_book)

    assert result.total == 1
    assert result.items == []


def test_book_series_skips_member_removed_before_card_fetch(conn_and_catalog):
    conn, catalog = conn_and_catalog
    conn.execute(
        text(
            "INSERT INTO book (myoid, title, series_title, quantity) "
            "VALUES (141, 'Race Book', 'Race Detail Series', 1)"
        )
    )
    conn.commit()

    def remove_selected_book(connection, cursor, statement, parameters, context, executemany):
        if " IN (" in statement:
            connection.exec_driver_sql("DELETE FROM book WHERE myoid = 141")

    event.listen(conn, "before_cursor_execute", remove_selected_book)
    try:
        result = repository.get_series(
            conn, catalog, catalog.types["book"], "Race Detail Series", 1, 10
        )
    finally:
        event.remove(conn, "before_cursor_execute", remove_selected_book)

    assert result is not None
    assert result.items.items == []


def test_periodical_series_breaks_issue_ties_by_primary_key(conn_and_catalog):
    conn, catalog = conn_and_catalog
    conn.execute(
        text(
            "INSERT INTO journal (myoid, id, title, issuevolume, issueno, display_number, pdate) "
            "VALUES (:oid, :identifier, :title, :volume, :issue, :display, :published)"
        ),
        [
            {
                "oid": 20,
                "identifier": "TIE",
                "title": "Tied",
                "volume": 1,
                "issue": 1,
                "display": 1,
                "published": "2024-01-01",
            },
            {
                "oid": 21,
                "identifier": "TIE",
                "title": "Tied",
                "volume": 1,
                "issue": 1,
                "display": 1,
                "published": "2024-01-01",
            },
        ],
    )
    conn.commit()

    result = repository.browse_periodical_series(conn, catalog.types["journal"], 1, 20)
    assert [item["id"] for item in result.items if item["identifier"] == "TIE"] == [20]


def test_periodical_series_skips_issue_removed_before_card_fetch(conn_and_catalog):
    conn, catalog = conn_and_catalog

    def remove_selected_issue(connection, cursor, statement, parameters, context, executemany):
        if " IN (" in statement:
            connection.exec_driver_sql("DELETE FROM journal WHERE myoid = 5")

    event.listen(conn, "before_cursor_execute", remove_selected_issue)
    try:
        result = repository.browse_periodical_series(conn, catalog.types["journal"], 1, 20)
    finally:
        event.remove(conn, "before_cursor_execute", remove_selected_issue)

    assert result.total == 2
    assert [item["id"] for item in result.items] == [10]


def test_periodical_search_filters_exact_identifier_and_paginates(conn_and_catalog):
    conn, catalog = conn_and_catalog
    conn.execute(
        text("UPDATE journal SET id = :identifier WHERE myoid IN (10, 11, 12)"),
        {"identifier": "SERIES-A"},
    )
    conn.execute(
        text("UPDATE journal SET id = :identifier WHERE myoid = 13"),
        {"identifier": "SERIES-AB"},
    )
    conn.commit()

    first = repository.search(
        conn,
        catalog,
        "",
        ["journal"],
        1,
        2,
        issue_direction="asc",
        identifier_filter="SERIES-A",
    )
    second = repository.search(
        conn,
        catalog,
        "",
        ["journal"],
        2,
        2,
        issue_direction="asc",
        identifier_filter="SERIES-A",
    )

    assert first.total == 3
    assert [item["id"] for item in first.items] == [11, 12]
    assert [item["id"] for item in second.items] == [10]


@pytest.mark.parametrize(
    ("direction", "expected_ids"),
    [
        ("asc", [5, 13, 14, 11, 12, 10]),
        ("desc", [5, 10, 12, 11, 14, 13]),
    ],
)
def test_periodical_null_date_order_uses_database_default(
    conn_and_catalog, direction, expected_ids
):
    conn, catalog = conn_and_catalog
    conn.execute(text("UPDATE journal SET pdate = NULL WHERE myoid = 13"))
    page = repository.search(conn, catalog, "", ["journal"], 1, 10, issue_direction=direction)
    assert [item["id"] for item in page.items] == expected_ids


def test_search_orders_naturally(conn_and_catalog):
    conn, catalog = conn_and_catalog
    page = repository.search(conn, catalog, "", ["book"], 1, 10, "integer")
    assert _titles(page) == ["Vol 1", "Vol 2", "vol 3", "Vol 10"]
    assert page.total == 4
    assert {"creator", "identifier", "has_cover"} <= page.items[0].keys()


def test_search_without_natural_orders_in_sql(conn_and_catalog):
    conn, catalog = conn_and_catalog
    page = repository.search(conn, catalog, "", ["book"], 1, 10)
    assert _titles(page) == ["Vol 1", "Vol 10", "Vol 2", "vol 3"]


def test_natural_pagination_follows_order(conn_and_catalog):
    conn, catalog = conn_and_catalog
    first = repository.search(conn, catalog, "", ["book"], 1, 3, "integer")
    second = repository.search(conn, catalog, "", ["book"], 2, 3, "integer")
    assert _titles(first) == ["Vol 1", "Vol 2", "vol 3"]
    assert _titles(second) == ["Vol 10"]
    assert second.total == 4
    clamped = repository.search(conn, catalog, "", ["book"], 99, 3, "integer")
    assert clamped.page == 2


def test_natural_search_filters_by_terms(conn_and_catalog):
    conn, catalog = conn_and_catalog
    page = repository.search(conn, catalog, "vol 1", ["book"], 1, 10, "integer")
    assert _titles(page) == ["Vol 1", "Vol 10"]
