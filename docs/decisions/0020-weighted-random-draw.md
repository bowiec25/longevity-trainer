# 0020: The next cards are a random draw from all cards, slightly skewed to the ones you often miss

- **Status:** Accepted (2026-12-11). Supersedes 0017 and the dealing part of 0013 (due cards, waits, learning places) for the quiz.
- **In plain words:** every card is always in play. Each round picks cards at random from the whole deck (or the topics you chose); a card you've missed more often than you've got it right is a little more likely to be picked, at most twice as likely.

## Context
- User, 2026-12-11: "the balance of questions coming up is still garbage ... they still seem to be all the time so I'm not rotating through questions very fast", then, made precise: "next card should be randomly selected from all cards but the randomness should have slight skew to ones we frequently get wrong (slight)".
- A first try that retired a card after one right answer was the opposite of what was meant and was dropped before merging.
- Why rounds felt stuck before: Leitner boxes brought cards answered right back after 1, 3 and 7 days, a new card needed two right answers (ADR 0017), 2 places a round were kept for those, and every due card was twice as likely as a new one.

## Decision
- `study.deal(..., weights=...)` draws from every card matching the topics, no card twice, each as likely as its weight (a weighted draw without replacement). Due times, `practise` and learning places don't decide what's dealt any more.
- `study.miss_weights(store)`: weight = 1 + 0.25 × (times wrong − times right, if above 0), at most 2 (`MISS_STEP`, `MAX_WEIGHT`). Missed once and never right: 1.25×; four or more net misses: 2×; right at least as often as wrong: 1×. Getting a card right wears its boost down.
- The last round's cards still sit out the next unless nothing else is left (ADR 0014).
- Practise now only means "don't save this round". Boxes are still saved and shown on the stats screen, but no longer decide anything.
- The "Nothing due" message is gone: something can always be dealt.

## Why / alternatives
- "Slight" is a judgement: on the user's progress (258 cards, 72 answered, 26 with a boost) a round of 10 holds about 1.4 boosted cards against 1.0 for a plain random draw (500 simulated rounds). Raise `MISS_STEP` or `MAX_WEIGHT` for more skew.
- Weighting by misses minus rights, not misses alone, so a card you missed once long ago and have since got right several times isn't boosted for ever.
- Keeping spaced repetition with shorter waits: still brings some cards back on a timer, which isn't what was asked for.

## Consequences
- You move through the whole deck quickly; often-missed cards come round a bit more often; known cards still come back now and then at random.
- The stats screen's boxes and "due now" no longer match what a round deals (noted in FUTURE).
