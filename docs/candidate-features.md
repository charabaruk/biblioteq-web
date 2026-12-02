# Candidate Features

This checklist follows the version goals in the [roadmap](roadmap.md). Items listed as additional candidates are not committed release scope.

## v0.2: More Useful Item Pages

- [x] **Music CD track listings:** Show tracks ordered by disc and track number.
- [x] **Square Music CD browse images:** Use square images for Music CDs on browse pages while retaining the current aspect ratio for other item types.
- [x] **Natural title sorting:** Sort titles naturally in browse and other title-ordered results, so, for example, `Volume 2` precedes `Volume 10`.

## v0.3: Localization and Holdings Information

- [x] **Initial localization support:** Replace bare strings in templates with translatable strings and generate translation catalogs.
- [x] **Item copy info:** Show information about individual item copies under each item page.
- [x] **Locations:** Pages for item locations, and browsing items at them.

## v0.4: Related Catalog Records

- [x] **Book series pages:** Browse and group books by each normalized series title and show the volume strings that apply to the first series. A null or empty series title means the book is standalone.
- [x] **Journal and magazine publication pages:** Group issues by ISSN and show all issues for the serial publication.
- [x] **Category browsing:** List item categories and browse items in them.
- [x] **Author browsing:** List authors / artists and browse items by them.
- [x] **Call/Dewey Number search:** Find related items by call number or Dewey class.

## v0.5: Photograph Galleries

- [ ] **Photograph collection galleries:** Show the photographs belonging to a collection on its detail page. This is distinct from using one photograph as the collection's browse thumbnail.
- [ ] **Attached-file listings:** List files attached to supported item types. Do not retrieve or serve file contents; file access is deferred.
- [ ] **Attached-file access:** Consider downloads separately from file listings, after deciding access policy, content handling, and large-file behavior.

## v0.6: Reassess and Extend

- [ ] **Client caching support:** Reduce bandwidth use by checking `ETag` headers before sending files or cover images.

## Other Candidates

- [x] **Favicon:** Include the BiblioteQ icon for identifying pages.
- [ ] **Browse/search result sorting:** Custom sort on specified fields (e.g. author, call number).
