# ADR-0021: Report the application version

- Status: Accepted
- Date: 2026-12-02

## Context

Operators and clients need a stable way to identify the biblioteq-web release
they are running. The release version currently exists only as
`project.version` in `pyproject.toml`, but common deployments do not install
the project as a Python distribution and the Docker image does not include that
file. Runtime code therefore cannot assume that distribution metadata is
available.

Adding build tooling only to derive a version would expand the deployment
model beyond the needs of the project. Reading `pyproject.toml` at runtime
would instead make a source checkout file part of the deployed contract.
Neither approach is suitable for the current lightweight deployment.

## Decision

- Retain the static SemVer value in `pyproject.toml`.
- Expose the same value as `app.__version__` in `app/__init__.py`, using the
  conventional double-underscore name.
- Keep `app/__init__.py` dependency-free and side-effect-free so runtime code
  can import `__version__` without starting the application or accessing the
  database.
- Add a test using Python 3.11's standard-library `tomllib` that requires
  `app.__version__` to exactly match `pyproject.toml`'s `project.version`.
- Set the FastAPI application's version from `app.__version__`.
- Expose the version as the HTML generator metadata on rendered pages using
  the content `biblioteq-web VERSION`.
- Include `version` in both `/healthz` and `/readyz` JSON responses, while
  preserving their existing status values.
- Update release documentation to require changing both literals together
  from `X.Y.Z.dev0` to `X.Y.Z` for a release and then advancing both to the
  next planned `.dev0`.

## Consequences

- Version information is available to source-tree and copied-file deployments
  without requiring package installation or build-time generation.
- Page metadata and operational endpoints share one runtime value, so their
  reports cannot disagree within a running process.
- The release version is maintained in two files. The test blocks successful
  validation when either value is missed during a release transition.
- The application intentionally discloses its version through existing public
  surfaces. It does not disclose source paths, package inventories, commit
  identifiers, or build identifiers.
- The release process gains one additional literal to update and verify; no
  build-system or runtime configuration is added.

## Alternatives considered

- **Derive package metadata from `app.__version__`:** avoids duplication but
  requires a build backend and dynamic project metadata for a repository that
  otherwise does not need a build step.
- **Derive `app.__version__` from installed distribution metadata:** works
  after package installation but fails for the supported source-tree
  workflow.
- **Read `pyproject.toml` at runtime:** keeps one literal but requires that a
  development-time file be copied into every deployment.
- **Set the version from an environment variable:** introduces deployment
  configuration that can disagree with the source release and can be omitted.
- **Use one generated source module:** keeps one authored value but adds a
  generation command and creates a new opportunity for stale generated files.
