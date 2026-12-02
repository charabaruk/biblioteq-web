# ADR-0019: Book series pages

- Status: Proposed
- Date: 2026-12-02
- Issue: [#12](https://github.com/charabaruk/biblioteq-web/issues/12)

## Context

Books store an optional series title and volume number in the columns already registered on the book `ItemType` (`series = ("series_title", "volume_number")`). These values are used today for the item-page subtitle (ADR-0012): when both are present the subtitle is “{series_title} volume {volume_number}”; when only the series title is present it is shown alone. A null or blank series title means the book is standalone; BiblioteQ does not maintain a separate series relation.

`series_title` is a free-form multi-line text field. Under MARC rules a resource may belong to multiple series (repeatable 490 fields). BiblioteQ’s import paths populate `series_title` from 490$a (MARC21), 460$t / 461$t (SRU/UNIMARC) and related fields; when more than one is present they are concatenated with newlines. `volume_number` is a separate free-text column. The documented MARC import paths do not extract 490$v (or equivalents) into it, so the column is effectively a manual or secondary value that is not tied to any particular series.

Periodical series pages are fully implemented (ADR-0014, ADR-0015). They group by exact ISSN or by exact stored title for issues that lack an ISSN, and they explicitly leave book series outside their scope. The repository already contains a stub `_book_get_series` and the series route machinery (`/series/{type_key}/by-title/{title:path}` and the query-parameter form), but both currently reject non-periodical types.

Issue #12 asks for a page that lists every book belonging to a given series, ordered by series/volume number, and for the series title on the item page to link to that page.

Constraints from earlier decisions remain in force: the application is read-only, must work against both PostgreSQL and SQLite without schema changes or server extensions (ADR-0001, ADR-0005), and SQL identifiers come only from the item-type registry (ADR-0002). Natural ordering already runs in the application with `natsort` because no portable database collation exists (ADR-0008).

## Decision

- Book series pages live at `/series/book/by-title/{title}`. The route reuses the existing title-based series path; the title is a single series title (URL-encoded). The query-parameter form (`/series/book?kind=title&value=…`) is also accepted for values that cannot safely appear in a path.
- A book may belong to zero or more series. The stored `series_title` value is split on newlines; each non-empty line (after stripping leading/trailing whitespace and collapsing internal runs of whitespace to a single space) is treated as an independent series title. Matching is exact on the normalized line (case-sensitive). Empty lines and a null/blank overall value produce no series membership. A book therefore appears on every series page that corresponds to one of its normalized lines.
- `volume_number` is treated as applying only to the first series title (the first non-empty normalized line). On that series page it is used for ordering and display. On any subsequent series pages for the same book the volume number is ignored (the book is still listed, but with no volume, and sorts after all numbered volumes). This rule is an explicit consequence of the single `volume_number` column and the absence of per-series numbering in the current BiblioteQ MARC import.
- The series page lists every book that has the requested normalized series title among its lines, ordered by the volume number that applies to that series (natural sort via `natsort`, case-insensitive, integer or decimal digit runs according to `BIBLIOTEQ_NATURAL_SORT_NUMBERS`). Books for which this series is not the first series title sort after all numbered entries (then by lowercased item title, then by primary key). The existing ascending/descending control is reused; its label becomes “Volume order” (Oldest first / Newest first) when the page is a book series.
- On a book item page each normalized series title that appears in the subtitle becomes a link to its corresponding series page. When a volume number is present it is shown only with the first series title. Links are omitted for blank series titles.
- Implementation fills in the existing `_book_get_series` stub and relaxes the type guards on the series routes so that books are accepted. The existing `series.html` template is reused; the sort-form label is conditional on item type. Normalization and “first series” logic live in the application layer.
- No schema change, no new dependency, and no change to the periodical series behaviour defined in ADR-0014 and ADR-0015. Queries remain read-only, dialect-neutral, and built from registry identifiers with bound parameters.
- A browse-by-series index for books (`/browse/book/by-series`) is out of scope for this decision; it can be added later by a separate ADR if desired.
- The rule that `volume_number` applies only to the first series title must be stated explicitly in user-facing documentation (item page help, series page help, and any schema/import notes).

## Consequences

- Readers can move from any series title on a book to the full list of books that share that series, and back. A multi-series book appears on multiple series pages.
- Exact normalized-line matching means that trivial differences in stored series titles produce distinct series pages. This matches the exact-title policy already used for periodicals and keeps the implementation simple and predictable.
- Volume numbers that are free text (“2”, “10”, “Vol. 2”, “II”, “Book Three”) receive the same natural ordering already accepted for titles, but only for the series they are deemed to belong to (the first). Purely lexical ordering is avoided.
- Series pages fetch the lightweight key rows (id, title, series_title, volume_number) for candidate books, normalize and filter in Python, sort them, then load full card data only for the requested page. Cost grows with the number of books that mention any series, the same class of trade-off already accepted for natural title sorting and periodical series grouping.
- Existing periodical series URLs, ordering, and pagination are unchanged.
- The item-page subtitle links are generated from the same normalized series titles used for grouping, so each link always resolves to the page that contains the book.
- Users must be told that volume numbers are associated only with the first series title; otherwise the ordering on secondary series pages will appear incomplete or arbitrary.

## Alternatives considered

- **Query-parameter-only series URLs:** avoids path-encoding issues but is less consistent with the existing `/series/{type}/by-title/{title}` pattern and with periodical series links.
- **Case-insensitive or fuzzy series-title matching:** would merge titles that BiblioteQ stores as distinct and would obscure which stored value defines the series.
- **A dedicated volume sort-key column or database collation:** requires a schema change or server extension outside this project’s constraints.
- **Always ordering books by title inside a series:** does not satisfy the request to order by series/volume number.
- **Extending the periodical series machinery to treat books as a special case of the same code path:** the grouping key, ordering columns, and empty-value rules differ enough that a thin book-specific implementation is clearer and keeps the periodical decisions intact.
- **Including a series browse index in this change:** useful but not required by issue #12; deferring it keeps the first increment smaller.
- **Applying the single volume_number to every series of a multi-series book:** would produce misleading orderings on secondary series pages.
- **Ignoring volume_number entirely for multi-series books:** discards useful ordering information for the common single-series (or first-series) case.
- **Requiring BiblioteQ to change its MARC import before supporting book series:** outside the scope of a read-only front-end and would delay the feature indefinitely.
