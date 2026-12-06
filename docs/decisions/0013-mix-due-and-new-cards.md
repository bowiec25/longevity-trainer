# 0013: A round mixes due and new cards (weighted random draw)

- **Status:** Accepted (2026-12-06); the weight was lowered to 2 by 0014
- **In plain words:** a round no longer deals every card you missed before any new card. It draws at random from both piles, with each missed (due) card 5 times as likely as a new one. Like a teacher who mostly brings new flashcards but keeps slipping the ones you got wrong back into the stack.

## Context
- quizkit's dealer (copied from HSK, its ADR 0013; quizkit's own "ADR" notes mean HSK's records) dealt due cards strictly first, then new ones. Box 1 (a wrong answer) is due again at once.
- After 59 answers the user had seen 25 of 239 cards, with 12 in box 1. Those 12 opened almost every round; one card had come up 6 times.
- User, 2026-12-06: "I feel like I'm only training a subset of questions", wanting "a somewhat random mix of cards I've seen and got wrong and new cards (with like a scaling factor that adjusts)". They turned down a 10-minute wait before a missed card can come back.

## Decision
1. quizkit's `build_deck` gains an optional `due_weight`. With it, due and new cards are dealt by a weighted random draw (due cards weight `due_weight`, new cards weight 1). Without it, nothing changes (generic: another quiz keeps the old order).
2. The longevity quiz (`study.deal`) uses `DUE_WEIGHT = 5`, a guess to tune after use.
3. The "scaling factor that adjusts" is built in: the share of due cards follows how many are waiting. Today 12 due and 214 new gives about 2 due cards in a 10-card round; with 50 due and 100 new it would be about 7.
4. Cards not due yet are still left out (except in practise), and Leitner boxes are unchanged.

## Why / alternatives considered
- **A wait before a missed card returns:** the user didn't want it.
- **A fixed split (half due, half new):** doesn't adjust; with few due cards it would repeat them every round.
- **Weight by box or how overdue:** more parts to tune for little gain now; easy to add later if wanted.

## Consequences
- A missed card is no longer guaranteed to come back in the next round. With today's numbers (12 due, 214 new, weight 5) one particular missed card is in a 10-card round about 1 time in 6 (about 17%), against about 1 in 22 for one particular new card. Raise `DUE_WEIGHT` if that feels too rare.
- A replay with the same `--seed` gives the same deck; with no due card the deck is the same as before.
