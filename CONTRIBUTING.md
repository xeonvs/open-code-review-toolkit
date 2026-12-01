# Contributing

Thank you for improving Open Code Review Toolkit. Keep changes focused, add regression tests for behavior changes, and use synthetic examples only.

Participation in this project is governed by the [Code of Conduct](CODE_OF_CONDUCT.md). Report conduct incidents through its private enforcement route rather than a public issue.

1. Search open and closed issues and PRs for the same problem. For a bug or feature, use the existing issue or open one before submitting a patch. Put the expected and observed behavior, minimal synthetic input, or feature acceptance criteria there. For a suspected vulnerability, use [private reporting](SECURITY.md) from the start. A small editorial correction or automated dependency update can use the PR alone.
2. Fork the repository and create a topic branch from the current intake branch. During the transition to protected `dev`, use `main` until a maintainer opens `dev` for contributions. Maintainers can retarget existing PRs after the new branch checks are operational. [Protected contributor intake](docs/contributor-intake.md)
3. Install the locked development environment with `uv sync --frozen`.
4. Follow the [planning workflow](docs/development.md#planning-and-documentation-lifecycle). Maintainers own the shared release plan and reconcile accepted external work there.
5. Add a Towncrier fragment for user-visible changes and run the [applicable checks](docs/development.md).
6. Link the issue in the PR and describe what changed, the tests you ran and their results, including any failures or skips. Use ordinary issue references for work tracked through stable delivery. A maintainer reviews the current revision before approving fork CI.

## AI-assisted contributions

We welcome AI-assisted changes. When an agent materially helped write the patch, tests or analysis, mention its role briefly in the PR description. A human submitter or sponsor should read the complete diff, verify the behavior, explain the design and respond to review. Keep prompts, private logs and credentials out of the submission.

For broad changes, discuss the intended scope on the issue before generating a series of PRs. Link the original work when adapting someone else's patch, preserve authorship and check its license. Keep follow-up fixes on the original PR so reviewers can compare revisions.

## Dependencies and workflow actions

Before pushing, follow the [dependency and action checks](docs/development.md#dependency-audit-before-push). Maintainers and the repository's configured Dependabot integration own dependency additions, upgrades, removals and changes to their sources or integrity pins. This includes transitive lockfile edits and GitHub Actions references. If your change needs one, explain the requirement in the issue or PR so a maintainer can prepare the dependency change separately. Report suspected security vulnerabilities through [private vulnerability reporting](SECURITY.md).

## Release and reporting

Development publication follows the [release classification](docs/release.md). Stable releases use a repository-owned `release/vX.Y.Z` branch and an exact `Release vX.Y.Z` pull-request title. Merging that reviewed PR authorizes automated publication to TestPyPI, PyPI and GitHub Releases.

Do not include real credentials, provider payloads, internal hosts, or private repository details. Security reports should follow [SECURITY.md](SECURITY.md), while conduct incidents follow [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md); neither belongs in a public issue.
