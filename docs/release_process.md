# Release process

This document is for maintainers. Contributors only need the "Automated Releases" section of [CONTRIBUTING.md](../CONTRIBUTING.md).

Releases are fully automated by `.github/workflows/release.yml`, which runs on every push to `main`.

## How it works

1. [python-semantic-release](https://python-semantic-release.readthedocs.io/) (PSR) reads the conventional commits since the last `v*` tag and decides the next version.
2. PSR creates the annotated tag `vX.Y.Z` on the commit that was pushed and creates the GitHub Release. It does not commit anything (the workflow sets `commit: "false"`), so only the tag is pushed and nothing is ever pushed to `main`. The package version comes from that tag, see [Version number](#version-number).
3. [git-cliff](https://git-cliff.org/) renders the release notes from `cliff.toml` (grouped by type, PR titles, `@username`, new contributors).
4. `softprops/action-gh-release` replaces the release body with those notes.

If PSR finds nothing to release, steps 3 and 4 are skipped.

Configuration lives in:

| File | Controls |
|------|----------|
| `pyproject.toml` (`[tool.semantic_release]`) | 0.x behaviour, which types trigger a patch release |
| `pyproject.toml` (`[tool.hatch.version]`, `hatch-vcs`) | package version, derived from git tags |
| `cliff.toml` | release notes layout and commit grouping |
| `.github/workflows/release.yml` | trigger, permissions, step order |

## Repository prerequisites

The workflow does not run tests itself. It trusts that anything on `main` has already passed CI, so these settings are part of the design:

- Branch protection on `main` with `codestyle` and `unittest` as required status checks.
- Direct pushes to `main` disabled. Administrators can bypass branch protection unless "Do not allow bypassing the above settings" is enabled, so enable it if the rule should apply to everyone.
- Workflow permissions: `contents: write` and `pull-requests: read` (set in the workflow file).

If the required checks are removed, untested code can be tagged and released.

Because the workflow only pushes a tag, it needs no bypass permission and no personal access token. If a ruleset restricting who can create `v*` tags is ever added, `github-actions[bot]` must be allowed to create them, otherwise the push of the tag fails.

## Version bumps

| Commit | Bump |
|--------|------|
| `feat` | MINOR |
| `fix`, `perf`, `refactor` | PATCH |
| `!` after the type, or a `BREAKING CHANGE:` footer (any type) | MAJOR |
| `docs`, `style`, `test`, `build`, `ci`, `chore` | no release |
| `revert` | not recognised, ignored like a non-conventional commit |

The highest bump since the last tag wins. If no commit since the last tag triggers a bump, nothing is released, and those commits appear in the notes of the next release (`revert` commits do not, because `cliff.toml` has no parser for them). To ship a revert on its own, use a `fix:` commit.

While the project is on 0.x, `major_on_zero = false` is set, so a breaking change bumps MINOR instead of MAJOR. Moving to 1.0.0 is a deliberate manual step: tag it (or temporarily set `major_on_zero = true`) when the project is ready to promise stability.

## Version number

`pyproject.toml` does not contain a version. `hatch-vcs` derives it from git tags, so the tag created by the release workflow is the single source of truth. Nothing in `src/` reads the version at runtime.

| Source tree | Version reported |
|-------------|------------------|
| Checkout exactly on the tag `v0.1.1` | `0.1.1` |
| Commits after the last tag | next patch version plus a dev suffix, for example `0.1.1.dev4+g<sha>` |
| Shallow clone without tags (default `actions/checkout`) | `0.1.dev1+g<sha>` |
| `git archive` or GitHub "Source code" archive of a tag | the tag version, for example `0.1.1`, read from `.git_archival.txt` |
| `git archive` of an untagged commit | `0.1.1.dev<N>+g<sha>`, also read from `.git_archival.txt` |
| Plain copy of the files without `.git` | the build fails with a `setuptools-scm` `LookupError` unless `SETUPTOOLS_SCM_PRETEND_VERSION=<version>` is set |

Installing from a clone (`pip install .`, as in the README) or from `git+https://...` works. Archives work because `.git_archival.txt` and the `export-subst` line in `.gitattributes` make git fill in the tag information when it creates an archive. Keep both files. The values above were checked locally with `python -m build`, using `git archive` for the archive cases. A CI job that builds a release should check out with `fetch-depth: 0` so the tags are available.

## Non-conventional commits

PSR ignores commits that are not in conventional format. They never trigger a release, and if a push to `main` contains only such commits, nothing is released. They will usually be missing from the release notes too, because git-cliff only lists commits that match its type patterns.

The pre-commit hook that checks commit messages is opt-in, so it does not guarantee anything on `main`.

This is accepted deliberately: nothing in CI enforces the format, so a non-conventional commit is silent. Its changes are not lost, they ship with the next release triggered by a conventional commit, but they are not reflected in that release's version number. Reviewers should ask for a conventional commit message before merging.

## Troubleshooting

- **No release was created.** Check the workflow log: either no commit since the last tag is a `feat`, `fix`, `perf`, `refactor` or breaking change (`docs`, `ci`, `chore` and similar types do not trigger releases), or the last tag already covers `HEAD`.
- **Release exists but the notes are the default ones.** PSR creates the tag and release before git-cliff runs, so a git-cliff or API failure leaves a release with default notes. Re-running the workflow will not help, because PSR then sees nothing new to release. Generate the notes locally with `git-cliff --latest` (with `GITHUB_TOKEN` set) and paste them into the release, or edit the release on GitHub.
- **Wrong version tagged.** Delete the release and the tag on GitHub and push a corrected tag. There is no version in `pyproject.toml` to fix. Do this only before anyone has consumed the release.
- **The workflow fails when pushing the tag.** Check that the job still has `contents: write` and that no ruleset blocks the creation of `v*` tags by `github-actions[bot]`.
- **`pip` reports a `.devN` version.** That is expected for any checkout that is not exactly on a release tag.
