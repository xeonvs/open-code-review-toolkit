## Summary

Link the issue and summarize the change. If AI materially assisted the submission, briefly identify its role and who verified the result.

## Validation

For a bug fix, confirm the result for the synthetic case in the linked issue. Identify checks still pending.

- [ ] Applicable validation from `docs/development.md` completed; list commands and results below (`scripts/quality.sh check` for implementation/release work, affected existing contracts and semantic review for documentation-only work)
- [ ] User-visible change has a Towncrier fragment, or this is classified `no-release` with the reason below
- [ ] Examples and fixtures are synthetic
- [ ] No credentials, private hosts, paths, or provider payloads are included

## Changed boundaries

Name the parser, I/O, persistence, Git, subprocess, provider, reporting, or release boundary changed by this pull request, or write `none`. Link the focused behavioral tests or gate that exercises it. Canonical invariants and validation selection live in `docs/engineering/project_principles.md` and `docs/development.md`; a pitfalls entry records the incident and links its owner rather than restating the rule.

## Security and compatibility impact

Describe changes to input bounds, redaction, rendering, posting ownership, environment variables, Python support, or upstream OCR compatibility.
