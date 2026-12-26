# Choosing a review model

**The model that wrote the code missed both serious defects in its own change.**
Nine of its ten comments were correct. But it found only 3 of the 16 defects
reported in code and scripts. Another reviewer found 15, including both serious
defects. Both finished all 28 selected files.

**Why get a second opinion?** A model reviewing its own work may still take
the same assumptions for granted, even in a fresh session. The nine correct
comments tell you how often the reviewer was right when it spoke up.
They tell you nothing about the defects it passed over. This case illustrates
the risk but cannot establish whether bias caused either miss.

The choice of reviewer mattered in this case. Switching models alone was no
guarantee. Five other reviewers found only 2 to 5 of those 16 defects each.
Try a model on a change with known defects before you rely on it.

The Toolkit maintainer ran this experiment and [reported the results on 25 December 2026](https://github.com/xeonvs/open-code-review-toolkit/issues/484).
The figures come from that report. This summary does not independently
reproduce the reviews. The linked issue includes token counts and gateway rates.

## What the research says

These four preprints ask different questions. None establishes why the author
model missed the two serious defects in this merge request.

| Question and study | What the researchers measured | What to take away |
| --- | --- | --- |
| Do models favor their own answers? [Play Favorites](https://arxiv.org/abs/2508.06709) | The researchers compared model scores while accounting for human ratings of answer quality. | Some models gave their own answers higher scores. Scoring answers differs from finding bugs. |
| Can a model recognize its work? [Mitigating Self-Preference by Authorship Obfuscation](https://arxiv.org/abs/2512.05379) | Models tried to identify their own responses without author labels. | Some could recognize them. Hiding authorship alone cannot guarantee an independent judgment. |
| Do edits improve code? [Cross-Model LLM Code Review](https://arxiv.org/html/2607.21656v1#S4) | On 116 LiveCodeBench tasks, the authors tested drafts before and after edits. Pass rates for Codex drafts were 71.6% initially, 84.5% after self-review and 89.7% after Claude review. Claude drafts passed 91.4% initially, 91.4% after self-review and 82.8% after Codex review. | In the last pairing, edits fixed 3 tasks and broke 13. These are test outcomes. Comparisons with the initial draft do not establish a significant difference between reviewers. |
| Do reviewers catch different defects? [When Does a Second Model Help?](https://arxiv.org/html/2610.01471v2) | On 30 documents, code samples and scripts, an automated matcher counted 85 of 150 planted errors (56.7%) across one review by each model versus 64 (42.7%) across two fresh author-model reviews in the first comparison. | The mixed pair had no statistically established advantage over two reviews by the strong alternative. The comparison cannot isolate model diversity from reviewer skill. |

On code alone in the last study, the author model in a fresh session scored
higher on F1 (40.7% versus 37.2%) but had lower recall (36.7% versus 40%).
Choose a reviewer using defects you care about and test its proposed fixes.

## One merge request, seven reviewers

OCR selected 28 of the 30 changed files. The change included code, tests,
documentation, scripts and CI configuration.
Claude Opus 5.6 wrote the code and documentation. The reviews used Toolkit
0.19.1, OCR 1.15.1, one gateway, the same Git range, rules and report language.

The maintainer classified comments against the change as correct, wrong or
unhelpful, then merged reports of the same defect. Together the reviewers
identified **34 distinct defects**. This pool excludes anything every reviewer
missed. A model can make several correct comments about one defect.

| Reviewer | Files completed / 28 | Defects found / 34 | Correct comments | Serious defects / 2 | Time | Tokens | Estimated USD¹ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| OpenAI GPT 6.2 Sol | 28 | 28 | 30/32 | 2 | 1m 53s | 2.47M | 1.85 |
| GLM 5.4 | 17 | 10 | 14/32 | 0 | 17m | 8.49M | 6.57 |
| Claude Opus 5.6 (author) | 28 | 9 | 9/10 | 0 | 10m | 2.20M | ≤9.69 |
| Grok 4.7 | 21 | 7 | 11/21 | 0 | 36m | 4.72M | 4.52 |
| Kimi K3 | 28 | 5 | 6/19 | 1 | 11m | 2.82M | 1.99 |
| DeepSeek V4 Pro | 28 | 3 | 3/5 | 0 | 5m | 4.05M | 1.55 |
| Gemini 4 Hydrogen | 19 | 2 | 2/2 | 0 | 8m | 12.79M | 8.73 |

¹ *All costs use the provider’s December 2026 rates for this one merge request.
Your costs and findings will vary with the code, model and settings.
Your provider’s rates may also differ.*

The two serious defects affected test assurance. A script accepted a damaged
result file without verifying a test result. GPT and Kimi flagged it. A CI job
let the change under review supply the script deciding whether tests should run.
Only GPT flagged that. GLM and Grok left the affected files unfinished. The
other five reviewers completed them.

**Compare the total cost.** At the reported December 2026 gateway rates,
Gemini's input and output rates were lower than GPT's, yet its partial review
cost about 4.7 times as much. Token use, cache hits and completion all matter.
The maintainer treated Claude's full-input estimate as an upper bound under
the quoted read discounts. No separate cache write fees were reported.

## What did the review buy?

### For budget owners

The least expensive run finished all 28 files for $1.55 and found three
distinct defects. Another finished the same files for $1.85 and found 28.
The estimated price difference was **30 cents**². A purchasing decision
based only on the cheapest completed run would have missed that difference
in results.

| Reviewer | Estimated USD per distinct defect found² | Files left unfinished | Comments judged wrong or unhelpful |
| --- | ---: | ---: | ---: |
| GPT 6.2 Sol | 0.07 | 0 | 2 |
| GLM 5.4 | 0.66 | 11 | 18 |
| Opus 5.6 | ≤1.08 | 0 | 1 |
| Grok 4.7 | 0.65 | 7 | 10 |
| Kimi K3 | 0.40 | 0 | 13 |
| DeepSeek V4 Pro | 0.52 | 0 | 2 |
| Gemini 4 Hydrogen | 4.37 | 9 | 0 |

² *These estimates use one provider’s rates for one merge request. Different
changes, models and settings can change both the bill and the defects found.*

Divide estimated run cost by distinct defects found, including partial runs.
If a run finds none, report its spend and leave the ratio undefined.
This measure weights a documentation mistake and a serious CI defect equally.
Track serious misses separately. No one measured engineer time, avoided
incidents or financial return here.

### What would a second review add?

If you started with the author model's review and added the $1.85 review
of the same change, you would have seen **20 or 21 additional distinct
defects, including both serious ones**. That works out to **about $0.09
per additional defect**. The first review is already paid for in this
comparison. The $0.07 in the table divides the same fee by *all* 28 defects
that reviewer found.

The [reported counts](#how-much-does-the-scoring-method-matter) bound the
overlap even without a published list of defects shared by each pair of models.

1. Of the 34 defects, the second reviewer found 28 and missed six.
2. Of those six, one was found only by the author model, three only by GLM
   and one only by Kimi. The author model could also have found the sixth.
3. So one or two of the author's nine defects were absent from the second
   review. The two reviews shared seven or eight defects. Subtracting those
   from 28 leaves 21 or 20 new ones.

Dividing $1.85 by 21 or 20 gives roughly 8.8–9.3 cents. These are estimates
for one merge request at one provider's December 2026 rates. Your rates,
code and settings can change both cost and yield. The estimate excludes
human verification time. It compares two existing reports on the same
revision. A rerun after fixes would answer a different question.
Toolkit cannot infer this overlap from usage or file completion alone.

**Would you pay for all seven?** Together they used about 37.54 million
tokens and cost up to $34.90 at the reported rates. Compared with the
$1.85 run alone, the other six added six distinct defects to the pool for
up to $33.05 in additional fees. This is a retrospective comparison.
You could not know in advance which reviewer would find the most defects.
Before paying for a second pass, check which important issues it catches
that your first reviewer consistently misses.

For your budget, start with the Toolkit's [cost and pricing coverage](telemetry.md#cost-and-model-coverage).
Check unpriced runs and failed work. Add any separate Analysis fees and
measure time spent checking findings. The ratios above required manual
verification of defects. The dashboard cannot infer that from token totals.

### How much did caching change the estimate?

Six of the seven reviews disclosed cached input. At the reported rates,
those six cost an estimated **$25.22**. Pricing the same tokens at the full
input rate gives **$59.19**. The difference is **57.4%** of the full price.³

| Reviewer | Input read from cache | Full input rate, including output | With reported cache reads |
| --- | ---: | ---: | ---: |
| GPT 6.2 Sol | 77.0% | $6.36 | $1.85 |
| GLM 5.4 | 81.9% | $13.88 | $6.57 |
| Grok 4.7 | 84.6% | $10.25 | $4.52 |
| Kimi K3 | 88.2% | $2.01 | $1.99 |
| DeepSeek V4 Pro | 80.9% | $5.62 | $1.55 |
| Gemini 4 Hydrogen | 69.4% | $21.08 | $8.73 |

³ *One change at the provider’s December 2026 rates for this experiment. Prices and
findings vary with the provider, code, model and settings. The calculation
includes partial runs and excludes Claude because its read count was missing.
Totals use the reported token counts before rounding individual prices.*

Kimi had the largest cached share. Its input rate fell from $0.19 to $0.18
per million cached tokens, worth about two cents here. GPT's rate fell from
$2.50 to $0.10, worth about $4.51. Check the price difference as well as
the token share.

This comparison holds output and token volume fixed. It does not measure a
second run with caching disabled or attribute the discount to Toolkit.
The [offline report](telemetry.md#how-caching-affects-estimated-spend)
also accounts for cache writes when reported and priced.

### For review leads

Two reviewers each produced **32 comments**. For one, 30 were judged correct
and covered 28 distinct defects. For the other, 14 were judged correct and
covered ten. The same number of comments gave the team very different work
to do. Compare [samples of actual feedback](telemetry.md#check-the-findings-independently)
and record duplicates separately from false alarms.

Across the seven runs, 121 visible comments yielded 75 judged correct and
34 distinct defects after deduplication. Of those defects, **20 appeared
in just one model's review**. Requiring two models to agree would have dropped
all 20, including the serious CI issue. Investigate high-impact findings
even when only one reviewer raises them.

### For developers

The reviewer that found both serious defects still missed six of the 34.
Use the report to choose the next check. For a test-result reader, feed it
an incomplete result and confirm it fails. For a CI decision, trace which
revision supplies the rule that skips tests. A passing job can still leave
the change unchecked.

In the study, one model found all six test defects and four found none.
A second review provides another opportunity to catch mistakes, but a
regression test gives the team a check it can keep running.
[Walk through a finding and its test](ai-assisted-development.md#turn-a-finding-into-a-test).

## How much does the scoring method matter?

A model that contributed many unique findings helped define the pool. For
example, GPT alone reported 15 defects. Removing those leaves 19 found by at
least one other reviewer. GPT found 13 of those. The last column repeats this
calculation for each model, so its denominator varies. Subtracting each
denominator from 34 gives the number unique to that reviewer. Together
those counts sum to 20 (15 + 3 + 1 + 0 + 1 + 0 + 0).

| Reviewer | Code and scripts / 16 | Tests / 6 | Documents and process / 12 | Also found / found by others |
| --- | ---: | ---: | ---: | ---: |
| GPT 6.2 Sol | 15 | 6 | 7 | 13/19 |
| GLM 5.4 | 4 | 0 | 6 | 7/31 |
| Opus 5.6 | 3 | 1 | 5 | 8/33 |
| Grok 4.7 | 3 | 1 | 3 | 7/34 |
| Kimi K3 | 5 | 0 | 0 | 4/33 |
| DeepSeek V4 Pro | 3 | 0 | 0 | 3/34 |
| Gemini 4 Hydrogen | 2 | 0 | 0 | 2/34 |

Comparing only files completed by both reviewers also changes the denominator.
On Grok's completed files, Grok found 7 of 24 and GPT found 20. On Gemini's,
Gemini found 2 of 28 and GPT found 22.

## What this case cannot establish

**Authorship remains an open question.** The author model found 3 of 16
code and script defects. Five other reviewers found between 2 and 5 each.
A different provider alone did not ensure better coverage. A stronger test
would alternate authors across changes and have each model review its own
and others' work under matched conditions.

- Each model had one measured attempt, with no estimate of run-to-run
  variation. The maintainer excluded manually stopped runs. GLM and Gemini
  hit token limits. Grok returned truncated responses.
- Effort was medium (two rounds) except for DeepSeek at high (three).
  Budgets varied from 6M to 20M tokens where reported. Reviewer context
  varied between 2,126 and 2,954 characters.
- Only Claude retried timed-out files. Ten files, including both serious
  cases, received a longer timeout and shorter context. A spending cap
  cut some other files short of their second round.
- Claude sessions assessed correctness. A separate session checked GPT's
  comments while fixing the code and running tests. Publication filtering
  hid one GLM comment whose contents remain unknown.

On a **second change** written by Opus 5.5, none of four OCR runs reported
any of eight later-confirmed defects in visible comments. Opus 5.6 at medium
and high effort and DeepSeek V4 Pro at high completed 22/22 files. Gemini 4
Neon at high completed 14/22. One comment was hidden in each Opus run and
the Gemini run. GPT was absent. A separate agent received hints about likely
failure cases, so its results cannot be compared directly.

## Try it on your own code

1. Choose a change with independently confirmed defects. Pin the base and head
   commits before the fixes. Keep the answer key and fixes outside the reviewed
   checkout. Include a clean change to check false alarms.
2. [Configure an approved model](ai-assisted-development.md#choose-the-reviewer).
   Hold rules, context, effort, limits and versions constant where possible.
   Record unavoidable differences. Check provider access and cost first.
3. Replace BASE and HEAD below with the same commit IDs for every run.
   Run from the repository root. Omit reuse and keep Analysis off.

   ```sh
   ocr-ci preflight --local
   ocr-ci local range BASE HEAD --analysis=off
   ```

4. Save each private report separately. Record exclusions, unfinished files
   and filtered comments. Match findings to the hidden list, counting each
   defect once. Verify new findings separately. Record false alarms, serious
   misses, time and whole-run cost.
5. Repeat across changes and trials. Prefer a reviewer that reliably finishes
   your workload and finds the failures that matter within your budget.

## Keep checking after rollout

In a [private GitLab sample assessment](telemetry.md#check-the-findings-independently),
inspect both published findings and completed reviews with no findings.
A useful comment sample tells you little about the bugs that generated no
comment. When you confirm a miss, keep a regression test and consider using
the original change in the next evaluation. Leave uncertain cases unscored.

Every run in the main case used Toolkit. To evaluate a Toolkit change,
keep the model and OCR version fixed and vary just that change. Compare
what reached the reviewer with what reached the reader. A finding withheld
by publication checks and a defect missed during review need different fixes.
