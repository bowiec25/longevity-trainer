# 0018: Dated cards for topics that change

- **Status:** Accepted (2026-12-07)
- **In plain words:** some topics change within months (companies, trials, money, rules, prices). Their cards may now state a fact that can change, as long as the question starts "As of December 2026," and the quote states it. Like a newspaper fact: fine with its date, quietly wrong without it.

## Context
- The user's focus is "everything longevity related" (2026-12-07); the landscape is step 4 of ADR 0015's order of work.
- Until now every card had to stay true for about 2 years (ADR 0005, LEARNING_GOALS rule 3), and dated industry facts waited for "M5 freshness" (ADR 0001, 0004). So the checker rejected, and the writer avoided, anything about a company's status, a trial underway or a current rule.

## Decision
- **Dated topics.** A topic-map line may carry `"dated": true`. The 9 parked `after-m5` topics are marked dated now (unparking them is a later step). History (`wins-and-failures`) stays undated.
- **Rule 7 rewritten** (it was "trend questions carry a date"): on a dated topic, a changeable fact needs a question starting "As of <Month YYYY>,"; an "As of" date off a dated topic breaks the rule; lasting facts need no date. Rule 3's two-year test gives way to rule 7 for dated cards. The checker now judges rule 7 (`CHECKED_RULES` gains 7; prompt v13).
- **The month is the source's checked date** (`retrieved` in its record), not the writer's guess. So "As of December 2026" means "stated in a source we checked then": a 2025 paper's claim can carry a 2026 date. Pick recent sources for dated topics. `write-cards` tells the writer the month (prompt v15), a script gate drops a draft with a wrong or misplaced "As of", and a kept dated card records `as_of: "YYYY-MM"`.
- **Freshness, kept small:** a later command lists dated cards older than N months to re-check or retire. No automatic pulling yet.

## Why / alternatives
- **A flag per topic, not per shelf:** the pipeline's companies sit on the Evidence & trials shelf, not Industry, so a shelf rule would miss them.
- **The date in the question,** not only in a field: the learner sees it, so a card is never read as timeless; the field lets a script find old cards.
- **Auto-expiring cards** (the full M5 idea) turned down for now: a re-check list is enough at this size.

## Consequences
- Both agents' exams gained dated cases (labelled by an independent agent, ADR 0012), and both prompts go through the ADR 0011 loop (scores in SETUP_LOG).
- Writing a dated topic now needs a source record with a valid `retrieved` date.
