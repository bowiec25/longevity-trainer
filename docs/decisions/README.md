# Decision records (ADRs)

> **In plain words:** short notes that say *"we decided X, because Y"*. Code shows **what** was built. These notes show **why**, so nobody "fixes" something that was done on purpose.

One file per big decision, numbered in order. Never deleted or rewritten: if a decision changes, write a new ADR and mark the old one **Superseded by 00XX**.

## All decisions
| # | Decision | Status |
|---|---|---|
| [0001](0001-scope.md) | A quiz for longevity knowledge; the primer is the syllabus; v1 = name & recall + science | Accepted |
| [0002](0002-script-vs-agent.md) | Script if code can check it; agent if it needs judgment, always checked by a script | Accepted |
| [0003](0003-quizkit-copied.md) | quizkit is copied from mandarin-hsk-trainer (`caa969a`), not installed | Accepted |
| [0004](0004-every-card-carries-a-receipt.md) | Every card carries a receipt: a pinned trusted source + a quote a script finds in it | Accepted |
| [0005](0005-testable-and-kinds-of-card.md) | What counts as testable, and the kinds of card | Accepted |
| [0006](0006-the-build-loop-enforced.md) | The build loop (SPEC → test-writer → build → reviewers → PR), enforced by CI | Accepted |
| [0007](0007-trusted-sources-and-licences.md) | Trusted sources: guidelines (A), major-journal reviews (B), a study only for itself (C); commit records + short quotes, never documents | Accepted |
| [0008](0008-card-writer-uses-claude-p.md) | The card writer uses `claude -p` (one call, JSON reply, no tools), not the Agent SDK; replaces 0002 guardrail 5 | Accepted |
| [0009](0009-web-page-on-one-quiz-brain.md) | A local Streamlit web page on one shared quiz brain (`quiz_round`); HSK ADR 0014 pattern | Accepted |
| [0010](0010-primer-as-checker-easy-and-hard.md) | The primer as a checker: each card tagged easy (the primer states it) or hard (beyond it), proven by a primer quote (`primer_check`) | Accepted |
| [0011](0011-every-agent-has-an-exam.md) | Every agent has an exam with a held-out part; prompt changes go through it (run, read failures, Claude proposes, exam decides) | Accepted |
| [0012](0012-plain-words-and-whole-bank-checks.md) | Plain words in question and answer (rule 8); when the rules change, re-check the whole bank (`check-bank`) and the marker's strictness (`make-short-answers`, `check-marking-eval --short`) | Accepted |
| [0013](0013-mix-due-and-new-cards.md) | A round mixes due and new cards: a weighted random draw, each due card 5× as likely as a new one (`DUE_WEIGHT`), instead of due strictly first (weight now 2, see 0014) | Accepted |
| [0014](0014-unstick-cards.md) | Unstick cards: due weight 5 → 2; the last round's cards sit out the next; "I was right" counts it right (`overrule_last`) | Accepted |
| [0015](0015-foundations-and-clinic-syllabus.md) | The syllabus grows past the primer: a Foundations shelf (basic biology, open textbooks) first, then In the clinic (US + European guidelines) | Accepted |
| [0016](0016-what-this-is-line.md) | Every card has a "What this is" line (plain definition, shown after answering; teaching, never evidence claims); single-study findings are trivia | Accepted |
| [0017](0017-two-rights-before-spacing.md) | A new card needs two right answers before it spaces out (first right: back later in the session) | Superseded by 0020 |
| [0020](0020-weighted-random-draw.md) | The quiz draws at random from all cards, slightly skewed to often-missed ones (1 + 0.25 per net miss, at most 2×); no waits (supersedes 0017) | Accepted |
| [0021](0021-skew-capped-at-1-5.md) | The skew to missed cards is capped at 1.5× (was 2×) | Accepted |

## Template
```markdown
# 00XX: <decision title>

- **Status:** Proposed | Accepted (YYYY-MM-DD) | Superseded by 00YY
- **In plain words:** one or two sentences.

## Context
## Decision
## Why / alternatives considered
## Consequences
```
