## Summary

Reference the issue and public prior decisions by number when possible. Summarize the change. For a small editorial correction or automated dependency update without an issue, explain the scope here.

<!-- Agents need human authorization before posting, including drafts. Search open and closed issues and PRs first. Agree on a series with maintainers. Keep private project details, prompts, sessions and logs out of the PR. -->

## AI assistance (if applicable)

Follow [AI-assisted contributions](https://github.com/xeonvs/open-code-review-toolkit/blob/main/CONTRIBUTING.md#ai-assisted-contributions). Describe the agent's role and checks. Say who verified the result and what they checked, or state that human verification is pending. Identify self-review separately from independent review.

## Validation

For a bug fix, confirm the result for the synthetic case in the linked issue. Distinguish steps you ran from conclusions drawn from reading code. Identify checks still pending.

- [ ] Applicable validation from `docs/development.md` completed; list commands and results below (`scripts/quality.sh check` for implementation/release work, affected existing contracts and semantic review for documentation-only work)
- [ ] User-visible change has a Towncrier fragment, or this is classified `no-release` with the reason below
- [ ] Examples and fixtures are synthetic
- [ ] No credentials, private hosts, paths, or provider payloads are included

## Changed boundaries

Name the parser, I/O, persistence, Git, subprocess, provider, reporting, or release boundary changed by this pull request, or write `none`. Link the focused behavioral tests or gate that exercises it. Canonical invariants and validation selection live in `docs/engineering/project_principles.md` and `docs/development.md`; a pitfalls entry records the incident and links its owner rather than restating the rule.

## Security and compatibility impact

Describe changes to input bounds, redaction, rendering, posting ownership, environment variables, Python support, or upstream OCR compatibility. If not applicable, explain why. Use private reporting for suspected vulnerabilities.
