# ADR-0020: Browse books by series

- Status: Accepted
- Date: 2026-12-02
- Issue: [#12](https://github.com/charabaruk/biblioteq-web/issues/12)

## Context

[ADR-0019](0019-book-series-pages.md) adds item and series-detail pages for books but
explicitly leaves a book-series index out of scope. Readers can follow an individual book
to its series page, but the book browse page has no view that shows one card per series.

Periodical series already have such a view at `/browse/{type_key}/by-series`
([ADR-0015](0015-browse-periodical-series.md)). Journal and magazine series use a
representative issue and reuse the normal card grid, while ignoring location filters.
Book series differ because `series_title` can contain multiple newline-delimited values
and a book's single `volume_number` belongs only to its first normalized series title.

The book browse index must preserve the read-only, registry-driven, dialect-neutral
constraints of ADR-0001, ADR-0002 and ADR-0005. Natural title ordering remains
application-side under ADR-0008.

## Decision

- Add `/browse/book/by-series` as a second view beside ordinary `/browse/book` browsing.
  The series view appears in the same browse-view navigation as the journal and magazine
  series indexes.
- Reuse ADR-0019's normalization rule: split `series_title` on newlines, strip
  surrounding whitespace, collapse internal whitespace, discard empty lines, and
  preserve case. Each remaining line is an independent, exact series-title key. Null or
  entirely blank values contribute no membership, and a multi-series book contributes to
  every normalized line.
- Show one card per distinct normalized series title. The card title is the normalized
  series title rather than the title of the representative book, and the card links to
  that title's existing book-series detail route.
- Select the member with the highest primary key as the representative for each series.
  This is the available proxy for the most recently added book and does not depend on
  `volume_number`, publication date, or multi-series position.
- Use the representative book's front cover on the series card. If that book has no front
  cover, show the standard placeholder; do not fall back to an older member or search for
  another book with a cover.
- Omit representative-specific book metadata from the series card. In particular, the
  author's name, ISBN and volume number must not be presented as metadata for the series.
- Sort cards by normalized series title with the configured natural-title sort
  (`BIBLIOTEQ_NATURAL_SORT` and `BIBLIOTEQ_NATURAL_SORT_NUMBERS`). Use the exact stored
  title as a deterministic tie-break.
- Fetch lightweight series-title and primary-key values, normalize and group in the
  application, sort and paginate the groups, then load full card data only for the
  representative books on the requested page.
- Series browsing is not filtered by item location or facets, matching ADR-0015. It
  remains read-only, uses registry-approved identifiers, and requires no schema change
  or new dependency.
- Preserve all existing journal and magazine grouping, representative, ordering, URL and
  navigation behavior.

## Consequences

- Readers can discover book series before selecting a particular member book.
- A book with several series memberships contributes one card to each series, while books
  with no normalized series title do not appear in the index.
- A series card consistently identifies the series, but its artwork represents the newest
  member by primary key rather than the highest volume. A series without a cover on that
  member uses the placeholder even if an older member has one.
- Exact matching means case or stored-text differences remain separate cards, consistent
  with ADR-0019's detail-page matching.
- Grouping and sorting require reading lightweight series data for all books with a
  non-NULL `series_title`. Cost grows with the number of series-bearing books and mirrors
  the accepted periodical-series and natural-sort trade-offs.
- Primary-key ordering is only a proxy for insertion recency; it is intentionally not a
  statement about publication order and is independent of volume-number semantics.

## Alternatives considered

- **Use the highest volume as representative:** better reflects the apparent end of a
  series, but free-text values make natural ordering less authoritative and secondary
  series members have no applicable volume.
- **Use the lowest volume as representative:** can identify the start of a series, but a
  first volume may not be the most useful current cover and is unavailable for
  multi-series secondary memberships.
- **Choose the newest member that has a cover:** produces more cover art, but does not
  preserve a single representative rule and hides missing artwork on the selected
  newest record.
- **Show the representative book title and metadata:** reuses existing cards without
  overrides, but makes the card appear to be one book rather than a series and exposes
  series-level metadata that belongs only to the representative.
- **Group in SQL:** would require string splitting and platform-specific behavior to
  normalize multi-line fields and naturally sort the resulting titles.
- **Add a series table or import relation:** would require changing or duplicating the
  BiblioteQ-owned schema.
