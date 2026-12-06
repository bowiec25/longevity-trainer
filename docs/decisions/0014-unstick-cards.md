# 0014: Unstick cards: a lower weight, no straight repeats, and "I was right" counts

- **Status:** Accepted (2026-12-06)
- **In plain words:** three small changes so the quiz cycles through cards instead of getting stuck on a few. Missed cards are now twice as likely as new ones (not 5 times); the cards from your last round sit out the next one; and when the marker wrongly marks you wrong, "I was right" now counts it right.

## Context
- The day ADR 0013 shipped, the user said: "I still feel like we're not cycling through cards very well and get stuck on some."
- The numbers: all 14 answers since the change were in easy mode (76 cards, 49 unseen). With 7 due cards at weight 5, about 42% of each round were repeats (hard mode: about 16%). A missed card could also come up in the very next round ("off-label" twice in 4 minutes).
- Separately, the marker kept rejecting right answers on one card (creatine, wrong 4 times: "it builds muscle and we are sure"). Each wrong mark sent it back to box 1, so it kept returning. "I was right" only fed the marker's exam; it didn't change the mark.

## Decision
1. `DUE_WEIGHT` 5 → 2 (ADR 0013's weighted draw stays). Easy mode now about 22% repeats, hard about 7%.
2. **The last round sits out:** `quiz_round.setup` passes the card ids of the last `n` saved answers to `study.deal(avoid=...)`; those cards are dealt only if nothing else fills the round. Not a timer (the user turned that down), just "not straight back".
3. **"I was right" counts it right:** quizkit's `ProgressStore.overrule_last` changes that one saved answer to right (`decided_by` "self") and saves the box worked out as if it had been right (`study.Saver.overrule`). The round's score counts it too. The flag is still saved for the marker's exam (ADR 0011), so the marker still gets fixed, not just the card's box.

## Why / alternatives considered
- **Keep weight 5 and only add the sit-out:** easy mode would still be over 40% repeats.
- **A second answer row for the overrule:** would count one answer twice in the stats; changing the row keeps the record true.
- **Only fix the marker:** right, and done too (the creatine case through ADR 0011), but there will always be the odd miss; the button unsticks those at once.

## Consequences
- "The last round" is approximated as the last `n` saved answers (this round's `n`), with no time limit: simple, and close enough for one learner.
- A missed card comes back less often; the share still grows when more cards are due.
- "I was right" can be clicked on any answer Claude marked wrong, so it trusts the user; each click is also an exam case, so misuse would show up there.
