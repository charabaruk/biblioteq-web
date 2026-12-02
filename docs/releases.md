# Releases

This project uses [Semantic Versioning](https://semver.org/) and records user-visible changes in
[CHANGELOG.md](../CHANGELOG.md), following the [Common Changelog](https://common-changelog.org/).

## Versioning

- Increment the patch version for compatible bug fixes and other compatible corrections.
- Increment the minor version for backward-compatible features.
- Increment the major version for incompatible changes.
- While the version is `0.y.z`, minor releases may include breaking changes.

The versions in `pyproject.toml` and `app/__init__.py` represent the next planned release on
`main`, not the latest release. Keep the values exactly equal; a test enforces this so runtime
metadata cannot drift from project metadata. Give ongoing development a `X.Y.Z.dev0` version so it
remains greater than the current release. Select `X.Y.Z` according to SemVer and the work planned
after the release.

## Preparing a release

1. Review changes since the previous release and include user-visible features, fixes, and other UX
   changes in `CHANGELOG.md`. Do not add an "Unreleased" section.
2. Write concise, imperative entries under the Common Changelog categories, in this order:
   `Changed`, `Added`, `Removed`, `Fixed`. Omit empty categories. Explain user impact, mark breaking
   changes, and link relevant commits, issues, or pull requests.
3. Order releases newest first. Use the version without a `v` prefix and the release date in
   `YYYY-MM-DD` format in the heading.
4. Change both `pyproject.toml` and `app/__init__.py` from `X.Y.Z.dev0` to the final `X.Y.Z`
   version. Regenerate the messages catalog with `X.Y.Z` using the [localization
   workflow](localization.md), even when no localizable messages changed. Then run `ruff check .`
   and `pytest`. Commit the release documentation, versions, and catalog together, create the
   matching `vX.Y.Z` tag, and publish the release notes.
5. Immediately increment both `pyproject.toml` and `app/__init__.py` to the next planned
   `X.Y.Z.dev0` version and commit the bump separately. The post-release bump must use a
   Conventional Commits message and is not part of the release tag.

## Updating a released version

Create fixes and other updates for a published version on a dedicated `support/X.Y` branch created
from the affected release tag. Immediately increment its patch version to the next unreleased
`X.Y.Z.dev0` version. This branch is the release line for follow-up patch releases, such as updated
translations or a high-impact bug or security fix.

1. Make and validate the changes on the support branch.
2. Add the patch release to `CHANGELOG.md`, following the category and release ordering above.
3. Change the support branch from `X.Y.Z.dev0` to the final `X.Y.Z` version in both
   `pyproject.toml` and `app/__init__.py`. Regenerate the messages catalog with `X.Y.Z`, run
   `ruff check .` and `pytest`, then tag and publish `vX.Y.Z`.
4. Immediately increment both version values on the support branch for its next `X.Y.Z.dev0`
   patch release and commit the bump separately.
5. Merge the support branch back into `main`. During the merge, keep `main`'s greater version and
   reconcile the changelog so that releases and sections remain correctly ordered.
