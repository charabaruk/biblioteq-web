# biblioteq-web

[![CI](https://github.com/charabaruk/biblioteq-web/actions/workflows/ci.yml/badge.svg)](https://github.com/charabaruk/biblioteq-web/actions/workflows/ci.yml)
[![codecov](https://codecov.io/gh/charabaruk/biblioteq-web/branch/main/graph/badge.svg)](https://codecov.io/gh/charabaruk/biblioteq-web)
[![License: MIT](https://img.shields.io/github/license/charabaruk/biblioteq-web)](LICENSE)
[![Latest tag](https://img.shields.io/github/v/tag/charabaruk/biblioteq-web?sort=semver)](https://github.com/charabaruk/biblioteq-web/tags)
[![Python 3.11–3.15](https://img.shields.io/badge/python-3.11%20%7C%203.15-blue?logo=python&logoColor=white)](pyproject.toml)
[![Databases](https://img.shields.io/badge/databases-PostgreSQL%20%7C%20SQLite-336791?logo=postgresql&logoColor=white)](docs/arch/decisions/0005-support-sqlite-and-postgresql.md)
[![Crowdin](https://badges.crowdin.net/biblioteq-web/localized.svg)](https://crowdin.com/project/biblioteq-web)

A read-only web browser for [BiblioteQ](https://github.com/textbrowser/biblioteq) library collections.

It connects to an existing BiblioteQ database, either PostgreSQL (using a dedicated read-only role) or
SQLite (opened read-only), and lets users
search and browse books, DVDs, CDs, journals, magazines, video games, grey literature and photograph
collections, view item details and availability, and see cover images.

It is intended for anything from a home media server to a small or medium organizational library, and is
designed to run behind a reverse proxy such as nginx.

## Scope

- Read-only: the application never writes to the database.
- Borrower personal data is never read or displayed; availability uses counts only.
- The `marc_tags` column is not used (see [ADR-0003](docs/arch/decisions/0003-defer-marc-sru-and-marc-tags.md)).

## Quick start

Requires Python 3.11+ and a BiblioteQ PostgreSQL or SQLite database.

1. Create the read-only role: adapt and run [docs/deploy/readonly-role.sql](docs/deploy/readonly-role.sql).
2. Install and configure:

   ```sh
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   cp .env.example .env   # edit BIBLIOTEQ_DB_URL
   ```

3. Run:

   ```sh
   set -a; . ./.env; set +a
   .venv/bin/uvicorn app.main:app --port 8000
   ```

   Open <http://127.0.0.1:8000/>.

## Configuration

All settings are environment variables; see [.env.example](.env.example).

| Variable | Default | Purpose |
| --- | --- | --- |
| `BIBLIOTEQ_DB_URL` | required | `postgresql+psycopg://user:pw@host/db` or `sqlite:////absolute/path/biblioteq.sqlite` |
| `BIBLIOTEQ_DB_SCHEMA` | `public` | PostgreSQL only: schema containing the BiblioteQ tables |
| `BIBLIOTEQ_PAGE_SIZE` | `24` | Results per page (max 100) |
| `BIBLIOTEQ_NATURAL_SORT` | `true` | Sort titles naturally (`Volume 2` before `Volume 10`); `false` uses plain SQL ordering |
| `BIBLIOTEQ_NATURAL_SORT_NUMBERS` | `integer` | `integer` or `decimal`: how digit runs in titles are compared |
| `BIBLIOTEQ_FACET_LINK_TARGET` | `browse` | Item-page category and genre links target the item's browse page (`browse`) or global search (`search`) |
| `BIBLIOTEQ_DB_POOL_SIZE` / `BIBLIOTEQ_DB_MAX_OVERFLOW` | `5` / `5` | Connection pool per worker |
| `BIBLIOTEQ_DB_STATEMENT_TIMEOUT_MS` | `5000` | PostgreSQL statement timeout; SQLite busy timeout |
| `BIBLIOTEQ_CACHE_REDIS_URL` | empty | Optional Redis/Valkey URL for cache sharing across workers; empty uses worker-local memory |
| `BIBLIOTEQ_CACHE_NAMESPACE` | `biblioteq-web` | Cache namespace; use the same value for workers in one deployment and a distinct value for each deployment sharing Redis |
| `BIBLIOTEQ_CACHE_FRESHNESS_SECONDS` | `300` | Age before a cached value is refreshed |
| `BIBLIOTEQ_CACHE_MAX_STALE_SECONDS` | `3600` | Maximum age at which a cached value may be served |
| `BIBLIOTEQ_SITE_TITLE` | `Library Collection` | Title shown in the UI |
| `BIBLIOTEQ_LOG_LEVEL` | `INFO` | Python log level |
| `BIBLIOTEQ_ROOT_PATH` | empty | URL prefix when served under a sub-path |
| `DEFAULT_LANG` | `en` | Default interface language |

## Endpoints

| Path | Description |
| --- | --- |
| `/` | Search form and recently added items |
| `/search?q=&type=&location=&category=&genre=&author=&artist=&director=&actor=&publisher=&developer=&client=&studio=&recording_label=&page=` | Search across item types, optionally filtered by location and facets |
| `/browse/{type}?location=&category=&genre=&author=&artist=&director=&actor=&publisher=&developer=&client=&studio=&recording_label=&page=` | Browse one item type, optionally filtered by location and facets |
| `/terms/{facet}?q=&page=` | Browse and search category, genre, author, artist, director, actor, publisher, developer, client, studio or recording label names across eligible item types |
| `/terms/{facet}/{type}?q=&page=` | Browse and search category, genre, author, artist, director, actor, publisher, developer, client, studio or recording label names for one eligible type |
| `/browse/{type}/by-series?page=` | Browse journal, magazine, or book series; books with no series title are omitted |
| `/series/book/by-title/{title}?sort=&page=` | Browse books in one normalized, exact series title, ordered by volume |
| `/series/book?kind=title&value=&sort=&page=` | Query-parameter form of a book series URL |
| `/location/{name}` | Recently added items at a location; `UNKNOWN` lists items with none |
| `/item/{type}/{id}` | Item details and availability |
| `/cover/{type}/{id}?side=front\|back` | Cover image from the database |
| `/healthz`, `/readyz` | Liveness and database readiness |

Search and type browsing accept repeated `category`, `genre`, `author`, `artist`,
`director`, `actor`, `publisher`, `developer`, `client`, `studio` and
`recording_label` parameters, for example
`/search?category=History&category=Science`. Every supplied value must match a
whole, newline-delimited field value, ignoring case and surrounding whitespace.
Facet-only searches do not require `q`. Search excludes types without the
requested facet; browsing rejects filters unsupported by that type. The facets
remain distinct and are read from one column each: authors from books and grey
literature; artists and recording labels from music CDs; directors, actors and
studios from DVDs; publishers from books, journals, magazines and video games;
developers from video games (when the database has a `developer` column); and
clients from grey literature. The terms indexes link each name to filtered
global search or type browse results according to index scope. Item details
link each name to the corresponding filtered browse page by default; set
`BIBLIOTEQ_FACET_LINK_TARGET=search` to target global search instead. Values
longer than the 500-character filter limit are displayed without a link.

Book `series_title` values may contain multiple newline-delimited series names.
The application strips surrounding whitespace, collapses internal whitespace,
and treats each non-empty line as a separate, case-sensitive series membership.
A multi-series book appears on every matching series page. Its
`volume_number` belongs only to the first non-empty series line; later series
pages list the book without a volume and after numbered volumes.
The book series browse index shows one card per series. The member with the
highest primary key represents that card and supplies its cover; a missing
cover uses the standard placeholder.

## Production

- systemd unit: [docs/deploy/biblioteq-web.service](docs/deploy/biblioteq-web.service)
- nginx: [docs/deploy/nginx.conf](docs/deploy/nginx.conf)
- Docker: [Dockerfile](Dockerfile) and [docker-compose.example.yml](docker-compose.example.yml)

The app has no authentication; restrict access in the reverse proxy if the catalog is not public
([ADR-0004](docs/arch/decisions/0004-deployment-and-access-control.md)).

## Development

```sh
.venv/bin/ruff check .
BIBLIOTEQ_TEST_DB_URL=postgresql+psycopg://user:pw@localhost/scratch_db .venv/bin/pytest
```

The integration tests drop and recreate the `public` schema of `BIBLIOTEQ_TEST_DB_URL`; use a disposable
database. Without that variable they are skipped.

Redis-protocol integration tests are opt-in and use only uniquely prefixed keys. For a local Redis or
Valkey instance, set `BIBLIOTEQ_TEST_REDIS_URL` and run `.venv/bin/pytest -q tests/test_cache.py -m redis`.
The normal test run does not require Redis and exercises the in-process cache backend.

Translations are coordinated through [Crowdin](https://crowdin.com/project/biblioteq-web). To contribute, see [Localization and Internationalization](docs/localization.md).

Architecture documentation is in [docs/arch/](docs/arch/).

Project planning: [roadmap](docs/roadmap.md) and [candidate features](docs/candidate-features.md).

## Releases

Releases follow [Semantic Versioning](https://semver.org/). See [CHANGELOG.md](CHANGELOG.md) for
release history and [the release process](docs/releases.md) for versioning and support branches.

## License

[MIT](LICENSE)

