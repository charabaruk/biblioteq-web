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
