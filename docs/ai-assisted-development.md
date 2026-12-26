# Get a second opinion on AI-generated code

Your coding agent added a retry and wrote a passing test. The test simulates
a request that never reached the payment provider. What if the provider
charged the card and only the **reply** got lost?

A separate review gives you another chance to catch that assumption.
The Toolkit starts OCR from the Git changes and project context. It does
not automatically forward the coding conversation. Anything you put in the
reviewed files, rules or supplied context can still reach the reviewer.

## Review the change before committing

After [installation](../README.md#install), choose an approved
[model and authentication method](local.md#llm-authentication). The provider
can receive code and context. Run these commands at the worktree root.

```sh
ocr-ci preflight --local
ocr-ci local workspace
```

This checks tracked edits against HEAD. If the agent also created an
untracked test, include it explicitly in the review command instead.

```sh
ocr-ci local workspace --include-untracked test_retry.py
```

Use the actual path and repeat the flag for each new file. Including a test
lets OCR read it. Run the test yourself to verify the behavior.

Already committed? Use `ocr-ci local commit HEAD` for the latest commit or
`ocr-ci local range main HEAD` for the branch if main is an ancestor of HEAD.
For a fresh assessment, omit `--reuse`. See [review preparation](local.md#review-preparation)
for other histories and cost checks.

## Turn a finding into a test

Open the printed `review.md` and check which files were excluded or unfinished.
Then follow the finding through the code. In this illustrative payment example,
the provider treats a new payment key as a new charge.

| Step | What to check |
| --- | --- |
| First attempt | Have a fake provider record a successful charge, then drop the reply. |
| Retry | Let the real retry code handle the timeout. Capture both payment keys. |
| Assertion | Check that the order was charged exactly once. A second charge reproduces the defect. |
| Correction | Verify the provider's retry contract. If it supports idempotency, keep the same key for the same payment and a distinct key for a new order. Run both cases. |

Keep a failing test that passes after the fix. If the finding cannot be
reproduced, record which branch or contract rules it out. Ask a teammate
to resolve remaining uncertainty before merging.

## Choose the reviewer

Start with a change whose defects you know. The [seven-model case study](model-study.md)
shows why correct comments and missed defects need separate checks.

**Can I use the same model?** Yes. A fresh run can question the author's
assumptions, but both runs may overlook the same edge case.

**When should I switch models?** For high-risk changes such as payments or
access control, prefer a different model from the one that wrote the code.
This applies across model families. If the authoring agent dismisses a
finding, ask a person to check its reasoning against the code and tests.
Changing providers alone cannot guarantee an independent result.

**How do I switch?** Choose an approved model that can receive this code.
Set `OCR_LLM_MODEL` to an exact supported
identifier in the review environment. When changing providers, check the
endpoint, credentials and protocol together, then repeat preflight.
See [configuration](configuration.md) for mode-specific requirements.

**What changes in GitLab?** Configure the reviewer in the
[GitLab CI job](gitlab.md#first-integration-sequence) using API authentication.
The job reviews a specific revision. Check the coverage summary, discuss
findings on the merge request and verify fixes against the updated revision.
On trusted runners, [experimental GitLab reuse](gitlab.md#experimental-file-reuse)
can skip previously clean files after a push. Check the partial coverage
and earlier discussions before deciding to merge. Keep the merge decision with your team.

**Does a clean report mean the change is safe?** Even complete coverage
only describes the work performed. Keep tests and human review in the process.

## Instructions for a coding agent

Adapt this example for your project's `AGENTS.md` or `CLAUDE.md` if model
access and review costs are already approved.

> Before committing, list the changed files and identify any new tests.
> Run `ocr-ci local workspace` with an explicit `--include-untracked PATH`
> for each approved new file. Report exclusions and unfinished work.
> For each finding, show a reproducer or explain why the code rules it out.
> Run the relevant tests before and after each fix. Flag unresolved questions
> for a human reviewer. A clean report does not authorize a merge.
