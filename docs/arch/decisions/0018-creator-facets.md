# ADR-0018: Creator facets

- Status: Accepted
- Date: 2026-12-02
- Issues:
  - [#18](https://github.com/charabaruk/biblioteq-web/issues/18)
  - [#19](https://github.com/charabaruk/biblioteq-web/issues/19)

## Context

Items name their creators in plain-text columns: `author` (books, grey literature), `artist` (music CDs), `dvddirector` and `dvdactor` (DVDs). Like `category` and `genre`, each column holds newline-separated values and there is no shared creator table.

[ADR-0017](0017-category-browsing.md) already provides term indexes, exact-match filters on search and type browse, item-page term links and a cached name set per facet, and it anticipates further columnar facets. Issue #18 asks for a page listing authors and artists; issue #19 asks for a page listing the items of one author or artist, linked from the item page.

## Decision

### 1. Four distinct columnar facets

Add the facets `author`, `artist`, `director` and `actor`, each declared in the item-type registry:

| Facet | Item type: column |
|---|---|
| `author` | book: `author`, grey literature: `author` |
| `artist` | music CD: `artist` |
| `director` | DVD: `dvddirector` |
| `actor` | DVD: `dvdactor` |

The facets are kept distinct: a person who is both author and actor appears under both, and no cross-role identity is inferred. Only item types that declare a column participate.

### 2. Reuse the ADR-0017 mechanisms unchanged

- `/terms/{facet}` and `/terms/{facet}/{type}` list the names (#18).
- `/search` and `/browse/{type}` accept `?author=`, `?artist=`, `?director=` and `?actor=` as exact-match filters, with the same rejection of unsupported facets on type browse (#19).
- Creator values on item pages link to the filtered page for each name, as category and genre values do.
- Parsing, identity, canonical spelling, natural sorting and caching of name sets follow ADR-0017. No separate "items by creator" route or template is added.

## Consequences

- Authors, artists, directors and actors are browsable without schema changes or database writes.
- Names are free text. Variants such as `Smith, J.` and `J. Smith` stay distinct; the spelling is not normalised.
- Each facet adds one cached name set that is built by reading its columns across the eligible types.
- A creator page is a filtered browse or search page; it has no biography or cross-type grouping.

## Alternatives considered

- **One merged `creator` facet:** a single index, but it mixes roles and cannot express that a type has both directors and actors.
- **A dedicated `/creator?name=` page:** duplicates the filtering that search and type browse already provide.
