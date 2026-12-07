# 0019: Date a card by when its source was published

- **Status:** Accepted (2026-12-07)
- **In plain words:** "As of" now means "when the source said it", not "when we downloaded it". A 2025 paper's claim reads "As of July 2025, ...", so a card never makes an old fact look new.

## Context
- ADR 0018 dated cards by the month the source was checked (`retrieved`). The first dated cards then said "As of December 2026" for claims from papers published in July 2025 and February 2026 (block-reviewer, 2026-12-07): nobody had checked those claims were still true in December 2026.

## Decision
- A source record may carry `published: "YYYY-MM"`. The writer dates a dated topic's cards with it when present, and falls back to `retrieved` only when it's missing. LEARNING_GOALS rule 7 says so.
- The first two dated sources carry `published`; their 8 dated cards are re-dated by hand to match.

## Consequences
- `stale` flags these cards sooner (a 2025 claim is already 17 months old), which is the honest answer: they're due a re-check.
- Records for dated topics should get `published`; older records without it keep working.
