# ADR-0017: Category and genre browsing

- Status: Proposed
- Date: 2026-12-01
- Issues:
  - [#14](https://github.com/charabaruk/biblioteq-web/issues/14)
  - [#15](https://github.com/charabaruk/biblioteq-web/issues/15)

## Context

Most catalog item types store categories in a `category` text column. Video games use the equivalent `genre` column. Each column contains newline-separated plain-text values; there is no shared category or genre table. BiblioteQ's item search compares category and genre values case-insensitively, but its `menu_Category` is a media-type filter and does not define category or genre identity or browsing.

The application already supports a reusable cache for derived catalog data ([ADR-0016](0016-shared-cache-facility.md)). Category and genre discovery should use it to avoid rereading all fields on every index request, while item results should continue to reflect the current database.

Because an item type might later gain a `category` column, a `genre` column, both, or neither, the two concepts are kept distinct.

## Decision

### 1. Single top-level index with facet and optional type

Provide one top-level route that hosts the category and genre indexes (and any future facets):

- `/terms/{facet}` — distinct names for that facet across all eligible item types  
  (e.g. `/terms/category`, `/terms/genre`)
- `/terms/{facet}/{type}` — distinct names for that facet on one item type only  
  (e.g. `/terms/category/book`, `/terms/genre/videogame`)

`{facet}` is required and is currently either `category` or `genre`. `{type}` is optional. An unknown facet, or an unknown or ineligible type, returns a not-found response.

Each index supports `?q=&page=` for case-insensitive substring search over names and pagination. Filter and sort the complete name set before pagination.

### 2. Build on existing browse routes for items by term

Item discovery by category or genre uses the existing search and type-browse routes, which accept exact-match `category` and `genre` filters. No separate route or template is introduced solely to list the items belonging to one term.

A convenience redirect from a former or proposed term-specific item URL to the appropriate filtered search or browse URL may be added later; it is not part of this decision.

### 3. Keep category and genre distinct

Declare the relevant column in the item-type registry:

- `category` for books, DVDs, CDs, journals and magazines
- `genre` for video games

Only resolved item types that declare the column participate. Other item types are not assigned categories or genres by inference. A future item type may declare one, the other, both, or neither without affecting the existing indexes.

### Shared parsing, identity, and caching rules

- Parse each column by splitting on newlines, trimming leading and trailing whitespace from each line, and discarding blank lines and `N/A` (case-insensitively). Preserve other text, including `UNKNOWN`, as an ordinary value. Do not normalize internal whitespace or remove diacritics.
- Treat identity as Unicode case-insensitive: values with the same `casefold()` key are one category (or one genre). Preserve a deterministic display form by selecting the lexicographically smallest original spelling among variants. Sort names with the configured natural, case-insensitive title sort, using the display spelling as a final tie-break.
- Use URL-encoded query parameters for category and genre names on the filtered search and browse routes. Category and genre links on item pages point to the appropriate filtered search or browse URL, using the canonical display form of the term (the lexicographically smallest original spelling).
- On search and type-browse routes, accept `?category=` and/or `?genre=` as exact-match filters. On type-browse routes for item types that do not declare the corresponding column, reject that filter as invalid.
- Derive each complete normalized name set from registry-approved columns with read-only, parameterized, dialect-neutral queries. Cache only the name sets through the shared cache facility, under versioned keys. Apply the user's `q` filter, sorting and pagination after reading the cached set. Do not cache item membership, counts or filtered item results; those queries use current database contents.
- If a cached name set is unavailable, return an unavailable response rather than an empty list. Item result queries remain live and use the read-only database connection.

## Consequences

- Categories and genres are browsable separately without schema changes or database writes. An item type can later gain either field without forcing the other to exist.
- Case and surrounding-whitespace variants collapse to one identity; a deterministic spelling is displayed. Internal whitespace, accents and punctuation remain significant.
- The indexes can be stale within the configured cache freshness and maximum-stale periods from ADR-0016. Matching item results remain live, so a stale name can lead to an empty filtered page.
- Building or refreshing the full name sets reads each eligible type's category or genre field. Filtered item matching also reads eligible item data; caching the names does not remove that cost.
- Natural sorting and case folding happen in the application, keeping behavior consistent between SQLite and PostgreSQL.
- Type-scoped indexes live under the same top-level route as the cross-type indexes, so only one top-level path is added. Additional facets can be introduced later without new top-level routes.

## Alternatives considered

- **Separate top-level routes** (`/categories` and `/genres`): clearer short-term URLs, but requires a new top-level path for every future facet and makes the two indexes feel more distinct than they need to be.
- **Type as a query parameter** (`/terms/category?type=book`): keeps a shorter route template but makes the primary scoping mechanism less visible and less bookmarkable than a path segment.
- **Dedicated `/category?name=` and `/genre?name=` item pages:** convenient for direct links, but duplicates the filtering already available on search and type-browse routes and adds another pair of routes and templates to maintain.
- **Case-sensitive identity:** conflicts with BiblioteQ's case-insensitive category/genre search and would split names such as `History` and `history`.
- **Substring item matching:** can return items assigned to `Science Fiction` for the category `Science`; filters instead represent exact newline-delimited values.
- **Path parameters for category or genre names:** can be ambiguous or fail to round-trip for slashes and other special characters; query parameters preserve arbitrary plain-text values.
- **Cache item memberships or counts with the names:** reduces database work but makes item results stale and increases cache size and invalidation complexity.
