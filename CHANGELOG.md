# Changelog

## [0.4.0] - 2026-12-02

### Added

- Browse and filter catalogs by category, genre, creator, and organization, with term indexes and links from item details ([#46](https://github.com/charabaruk/biblioteq-web/pull/46), [#47](https://github.com/charabaruk/biblioteq-web/pull/47))
- Browse books and periodical issues by series, including books with multiple series and periodicals without ISSNs ([#12](https://github.com/charabaruk/biblioteq-web/issues/12), [#13](https://github.com/charabaruk/biblioteq-web/issues/13))
- Match book searches against call numbers, Dewey numbers, and Library of Congress control numbers ([#48](https://github.com/charabaruk/biblioteq-web/pull/48))
- Cache catalog metadata in bounded worker-local storage or a shared Redis-compatible service ([#44](https://github.com/charabaruk/biblioteq-web/pull/44))
- Add a touch-friendly navigation flyout for mobile and tablet screens ([#37](https://github.com/charabaruk/biblioteq-web/pull/37))
- Load an optional SQLite ICU extension for case-insensitive searches containing non-ASCII characters ([#28](https://github.com/charabaruk/biblioteq-web/issues/28))

### Changed

- Show complete periodical volume and issue metadata on cards, and sort issues by volume, issue, display number, and date ([#35](https://github.com/charabaruk/biblioteq-web/issues/35), [#36](https://github.com/charabaruk/biblioteq-web/issues/36))
- Tailor item page and card titles by type, including localized periodical dates, book series subtitles, and normalized placeholder volume and issue values ([#34](https://github.com/charabaruk/biblioteq-web/pull/34))

## [0.3.0] - 2026-11-01

### Added

- Browse registered locations, filter search and browse results by location, and link locations from items and copies ([`a9996f9`](https://github.com/charabaruk/biblioteq-web/commit/a9996f9), [`1391146`](https://github.com/charabaruk/biblioteq-web/commit/1391146), [`10857da`](https://github.com/charabaruk/biblioteq-web/commit/10857da), [`6636374`](https://github.com/charabaruk/biblioteq-web/commit/6636374))
- Show copy-level holdings information on item pages ([`739f280`](https://github.com/charabaruk/biblioteq-web/commit/739f280), [`fca8fb0`](https://github.com/charabaruk/biblioteq-web/commit/fca8fb0))
- Provide a French interface with request-time language selection ([`1335f6f`](https://github.com/charabaruk/biblioteq-web/commit/1335f6f), [`3327d11`](https://github.com/charabaruk/biblioteq-web/commit/3327d11))

### Changed

- Improve accessibility of search forms ([`955b44a`](https://github.com/charabaruk/biblioteq-web/commit/955b44a))

## [0.2.0] - 2026-10-26

### Changed

- Match item field labels and order to BiblioteQ, and use explicit collection plural names ([`112d06c`](https://github.com/charabaruk/biblioteq-web/commit/112d06c), [`262da45`](https://github.com/charabaruk/biblioteq-web/commit/262da45))
- Display periodical issue numbers consistently and hide unset issue and volume values ([`89c4de6`](https://github.com/charabaruk/biblioteq-web/commit/89c4de6))
- Use square cover images on music CD cards ([`6388d60`](https://github.com/charabaruk/biblioteq-web/commit/6388d60))

### Added

- Organize item details into tabs and sections, with lazy loading and in-page tab switching ([`f56f0b2`](https://github.com/charabaruk/biblioteq-web/commit/f56f0b2), [`eb4582a`](https://github.com/charabaruk/biblioteq-web/commit/eb4582a), [`7fcec8a`](https://github.com/charabaruk/biblioteq-web/commit/7fcec8a))
- Show track listings for music CDs ([`81e85ca`](https://github.com/charabaruk/biblioteq-web/commit/81e85ca))
- Sort search and browse titles naturally, with configurable numeric sorting ([`1c6eea1`](https://github.com/charabaruk/biblioteq-web/commit/1c6eea1), [`b8b04bb`](https://github.com/charabaruk/biblioteq-web/commit/b8b04bb))
- Add favicon and Apple touch icon support ([`d3a36cf`](https://github.com/charabaruk/biblioteq-web/commit/d3a36cf))

### Fixed

- Treat BiblioteQ's `N/A` field values as empty ([`78dd020`](https://github.com/charabaruk/biblioteq-web/commit/78dd020))
- Avoid duplicate accession-number fields for photograph collections ([`df02173`](https://github.com/charabaruk/biblioteq-web/commit/df02173), [`8c8d94e`](https://github.com/charabaruk/biblioteq-web/commit/8c8d94e))

## [0.1.0] - 2026-10-18

_Initial release._

### Added

- Search and browse BiblioteQ collections, with item details, covers, and availability counts ([`7470553`](https://github.com/charabaruk/biblioteq-web/commit/7470553), [`2ca5413`](https://github.com/charabaruk/biblioteq-web/commit/2ca5413), [`385e582`](https://github.com/charabaruk/biblioteq-web/commit/385e582))
- Connect to PostgreSQL or SQLite databases using read-only access ([`54422b3`](https://github.com/charabaruk/biblioteq-web/commit/54422b3))
- Provide Docker, systemd, and nginx deployment examples ([`fc11b31`](https://github.com/charabaruk/biblioteq-web/commit/fc11b31), [`0852ab7`](https://github.com/charabaruk/biblioteq-web/commit/0852ab7))

### Fixed

- Decode base64-encoded cover images ([`b18483c`](https://github.com/charabaruk/biblioteq-web/commit/b18483c))
- Match photograph collection fields to the database schema ([`cb8165a`](https://github.com/charabaruk/biblioteq-web/commit/cb8165a))

[0.4.0]: https://github.com/charabaruk/biblioteq-web/releases/tag/v0.4.0
[0.3.0]: https://github.com/charabaruk/biblioteq-web/releases/tag/v0.3.0
[0.2.0]: https://github.com/charabaruk/biblioteq-web/releases/tag/v0.2.0
[0.1.0]: https://github.com/charabaruk/biblioteq-web/releases/tag/v0.1.0
