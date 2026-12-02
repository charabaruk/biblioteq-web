"""Definitions and value identity for catalog facets."""

from dataclasses import dataclass

from app.item_types import DisplayText, ItemType, _


@dataclass(frozen=True)
class Facet:
    """A named facet whose column is declared by each eligible item type."""

    key: str
    title: DisplayText  # plural heading and navigation label
    label: DisplayText  # active-filter heading
    selected: DisplayText  # active-filter heading with one value, takes %(name)s
    clear_all: DisplayText
    clear_value: DisplayText  # takes %(value)s

    def column(self, spec: ItemType) -> str | None:
        """Return the resolved column for this facet, if the type supports it."""
        return next((column for key, column in spec.facet_columns if key == self.key), None)


FACETS = {
    facet.key: facet
    for facet in (
        Facet(
            "category",
            _("Categories"),
            _("Category:"),
            _("Category: %(name)s"),
            _("Clear all category filters"),
            _("Clear category filter for %(value)s"),
        ),
        Facet(
            "genre",
            _("Genres"),
            _("Genre:"),
            _("Genre: %(name)s"),
            _("Clear all genre filters"),
            _("Clear genre filter for %(value)s"),
        ),
        Facet(
            "author",
            _("Authors"),
            _("Author:"),
            _("Author: %(name)s"),
            _("Clear all author filters"),
            _("Clear author filter for %(value)s"),
        ),
        Facet(
            "artist",
            _("Artists"),
            _("Artist:"),
            _("Artist: %(name)s"),
            _("Clear all artist filters"),
            _("Clear artist filter for %(value)s"),
        ),
        Facet(
            "director",
            _("Directors"),
            _("Director:"),
            _("Director: %(name)s"),
            _("Clear all director filters"),
            _("Clear director filter for %(value)s"),
        ),
        Facet(
            "actor",
            _("Actors"),
            _("Actor:"),
            _("Actor: %(name)s"),
            _("Clear all actor filters"),
            _("Clear actor filter for %(value)s"),
        ),
        Facet(
            "publisher",
            _("Publishers"),
            _("Publisher:"),
            _("Publisher: %(name)s"),
            _("Clear all publisher filters"),
            _("Clear publisher filter for %(value)s"),
        ),
        Facet(
            "developer",
            _("Developers"),
            _("Developer:"),
            _("Developer: %(name)s"),
            _("Clear all developer filters"),
            _("Clear developer filter for %(value)s"),
        ),
        Facet(
            "client",
            _("Clients"),
            _("Client:"),
            _("Client: %(name)s"),
            _("Clear all client filters"),
            _("Clear client filter for %(value)s"),
        ),
        Facet(
            "studio",
            _("Studios"),
            _("Studio:"),
            _("Studio: %(name)s"),
            _("Clear all studio filters"),
            _("Clear studio filter for %(value)s"),
        ),
        Facet(
            "recording_label",
            _("Recording Labels"),
            _("Recording label:"),
            _("Recording label: %(name)s"),
            _("Clear all recording label filters"),
            _("Clear recording label filter for %(value)s"),
        ),
    )
}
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
