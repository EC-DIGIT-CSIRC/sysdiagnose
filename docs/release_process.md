# Release process

This document is for maintainers. Contributors only need the "Automated Releases" section of [CONTRIBUTING.md](../CONTRIBUTING.md).

Releases are fully automated by `.github/workflows/release.yml`, which runs on every push to `main`.

## How it works

1. [python-semantic-release](https://python-semantic-release.readthedocs.io/) (PSR) reads the conventional commits since the last `v*` tag and decides the next version.
2. PSR updates `version` in `pyproject.toml`, commits it as `chore(release): X.Y.Z [skip ci]`, creates the annotated tag `vX.Y.Z` and creates the GitHub Release.
3. [git-cliff](https://git-cliff.org/) renders the release notes from `cliff.toml` (grouped by type, PR titles, `@username`, new contributors).
4. `softprops/action-gh-release` replaces the release body with those notes.

If PSR finds nothing to release, steps 3 and 4 are skipped.

Configuration lives in:

| File | Controls |
|------|----------|
| `pyproject.toml` (`[tool.semantic_release]`) | version source, release commit message, 0.x behaviour |
| `cliff.toml` | release notes layout and commit grouping |
| `.github/workflows/release.yml` | trigger, permissions, step order |

## Repository prerequisites

The workflow does not run tests itself. It trusts that anything on `main` has already passed CI, so these settings are part of the design:

- Branch protection on `main` with `codestyle` and `unittest` as required status checks.
- Direct pushes to `main` disabled, including for administrators ("Include administrators").
- Workflow permissions: `contents: write` and `pull-requests: read` (set in the workflow file).

If the required checks are removed, untested code can be tagged and released.

## Version bumps

| Commit | Bump |
|--------|------|
| `feat` | MINOR |
| `fix`, `perf`, `refactor`, `docs`, `style`, `test`, `build`, `ci`, `chore`, `revert` | PATCH |
| `!` after the type, or a `BREAKING CHANGE:` footer | MAJOR |

The highest bump since the last tag wins.

While the project is on 0.x, `major_on_zero = false` is set, so a breaking change bumps MINOR instead of MAJOR. Moving to 1.0.0 is a deliberate manual step: tag it (or temporarily set `major_on_zero = true`) when the project is ready to promise stability.

## Non-conventional commits

PSR ignores commits that are not in conventional format. They never trigger a release and are left out of the release notes. If a push to `main` contains only such commits, nothing is released.

The pre-commit hook that checks commit messages is opt-in, so it does not guarantee anything on `main`.

Planned enforcement (follow-up, not yet in place): allow squash merges only, and add a required status check that validates the PR title as a conventional commit. The PR title then becomes the commit message on `main`, so only conventional commits can arrive through a PR. This does not cover direct pushes by administrators, which is why direct pushes to `main` should stay disabled. Update this section when that check is added.

## Troubleshooting

- **No release was created.** Check the workflow log: either no commit since the last tag is conventional, or the last tag already covers `HEAD`.
- **Release exists but the notes are the default ones.** PSR creates the tag and release before git-cliff runs, so a git-cliff or API failure leaves a release with default notes. Re-running the workflow will not help, because PSR then sees nothing new to release. Generate the notes locally with `git-cliff --latest` (with `GITHUB_TOKEN` set) and paste them into the release, or edit the release on GitHub.
- **Wrong version tagged.** Delete the release and the tag on GitHub, fix the `version` in `pyproject.toml` on `main` if needed, and push a corrected tag. Do this only before anyone has consumed the release.
- **Workflow ran twice for one change.** The release commit contains `[skip ci]`; check that `commit_message` in `pyproject.toml` still includes it.
