"""Definitions and value identity for catalog facets."""

from dataclasses import dataclass

from app.item_types import ItemType


@dataclass(frozen=True)
class Facet:
    """A named facet whose column is declared by each eligible item type."""

    key: str

    def column(self, spec: ItemType) -> str | None:
        """Return the resolved column for this facet, if the type supports it."""
        return next((column for key, column in spec.facet_columns if key == self.key), None)


FACETS = {facet.key: facet for facet in (Facet("category"), Facet("genre"))}
_UNAVAILABLE_VALUE = "n/a"


def parse_values(value: str | None) -> list[str]:
    """Split a BiblioteQ field into non-placeholder, trimmed values."""
    if value is None:
        return []
    return [
        term
        for line in value.split("\n")
        if (term := line.strip()) and term.casefold() != _UNAVAILABLE_VALUE
    ]
