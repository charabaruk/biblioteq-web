"""Cached discovery of facet names."""

from sqlalchemy import Connection

from app import repository
from app.cache import Cache, CacheUnavailable
from app.facets import FACETS, parse_values
from app.repository import Catalog

_TERM_SET_VERSION = 1


def terms(
    conn: Connection, catalog: Catalog, cache: Cache, facet_key: str, type_key: str | None = None
) -> list[str]:
    """Return canonical names for a facet, optionally restricted to one item type."""
    facet = FACETS.get(facet_key)
    if facet is None:
        raise ValueError(f"Unknown facet: {facet_key}")
    if type_key is None:
        specs = list(catalog.types.values())
        scope = "all"
    else:
        spec = catalog.types.get(type_key)
        if spec is None or facet.column(spec) is None:
            raise ValueError(f"Item type does not support facet: {type_key}")
        specs = [spec]
        scope = f"type:{type_key}"

    def load() -> list[str]:
        canonical: dict[str, str] = {}
        for value in repository.facet_values(conn, specs, facet):
            for term in parse_values(value):
                key = term.casefold()
                if key not in canonical or term < canonical[key]:
                    canonical[key] = term
        return sorted(canonical.values())

    value = cache.get_or_load(f"facet-terms:v{_TERM_SET_VERSION}:{facet_key}:{scope}", load)
    if not isinstance(value, list) or not all(isinstance(term, str) for term in value):
        raise CacheUnavailable("invalid cached facet terms")
    return value
