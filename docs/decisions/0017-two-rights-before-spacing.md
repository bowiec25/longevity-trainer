# 0017: Two right answers before a new card spaces out

- **Status:** Accepted (2026-12-06)
- **In plain words:** a new card you get right comes back in the next rounds (2 places in each round are kept for cards you're still learning); only the second right answer sends it away for a day. One lucky answer no longer makes a card vanish.

## Context
- User, 2026-12-06: "as soon as I've answered a question right once then it seems to really disappear and I don't get it again."
- Since 2026-11-10 a new card answered right skipped to box 2 (a day's wait), then 3, 7 and 21 days. With ~170 new cards in the pool, a card that waits a day is then diluted among new ones, so it's rarely seen again soon.

## Decision
- Longevity's study block uses quizkit's `LeitnerRule` with `new_right_box=1` (the setting already existed; quizkit is unchanged): a new card answered right stays in box 1 (no wait) and comes back in a later round (the last round's cards sit out, ADR 0014). A second right answer moves it to box 2.
- **Two places per round** (`LEARNING_SLOTS`) go first to due box-1 cards (right once, or just missed), most recently answered first (so old misses don't take the places from a card just learned), after they've sat out a round; the round is then shuffled. Without this a box-1 card competed with ~170 new cards at weight 2 (about an 11% chance per round; block-reviewer). The cap keeps rounds from filling with repeats (ADR 0014).
- Cards already in a box keep it. A card missed and then answered right still goes to box 2 (a day): standard Leitner, as it has now seen the answer.

## Why / alternatives
- This is the usual "learning step" in flashcard apps: confirm a card once before spacing it.
- A same-session timer (e.g. 10 minutes) was turned down by the user earlier (ADR 0013).
- Raising the due weight again would bring back all due cards, not just new ones learned once, and made rounds repetitive (ADR 0014).

## Consequences
- Rounds hold more repeats: about 3 of 10 in hard mode on the user's progress (was about 1; easy mode is already mostly review, 5 new easy cards left); new cards are met a little more slowly.
- "Due now" on the stats screen counts every card answered right once, so "Nothing due" shows less often.
