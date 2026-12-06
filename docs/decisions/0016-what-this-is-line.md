# 0016: Every card says what its answer is ("What this is")

- **Status:** Accepted (2026-12-06)
- **In plain words:** each card carries one or two plain sentences, shown after you answer, saying what the answer's named thing is ("GDF11: a growth-control protein in the blood"). It's the teacher's aside after a quiz question: you learn even when you couldn't answer.

## Context
- User, 2026-12-06, after a card whose answer was "GDF11": "I don't even know what GDF11 is." The result screen showed only the answer and the source quote, so a miss taught nothing.
- The user is a beginner on purpose learning the field (ADR 0015); cards often name things they've never met.
- ADR 0004: every quizzed fact needs a receipt, a quote from a trusted source. A definition of a term ("a protein in the blood") is often not in the card's quote.

## Decision
1. `LongevityCard.about` (≤ 300 characters, `""` = none), shown after every answer as "What this is: …".
2. LEARNING_GOALS rule 9: the line says what the named thing is (what kind of thing, what it does in general), in everyday words. It is **teaching, not tested**, so plain general knowledge may define a term; it **never** claims an effect, a result or how strong the evidence is beyond what the quote says. That keeps ADR 0004's promise for everything that is claimed about evidence.
3. The writer (prompt v13) writes it for every new card; the checker (prompt v12) judges it as rule 9; existing cards get it in the next step (one Claude call each, then the checker).
4. Single-study findings are trivia unless the study is the topic (rule 4), so cards like "which factor did one study report…" are cut; the GDF11 card became a checker exam case.

## Why / alternatives considered
- **A second quote for the line:** the card's source often doesn't define the term (the GDF11 review names it, never says what it is), so most lines couldn't be written.
- **Only "What is X?" cards, no line:** those come too (the core-knowledge step), but a learner meets the name first on another card; the line explains it there.

## Consequences
- The checker judges the line (rule 9). In the writer, a card that fails on its line alone is kept without the line (the line is teaching, not tested) and refilled later; a card must not be lost for its explanation.
- A definition comes from Claude's general knowledge, checked by the checker, not proven by a quote. It is labelled as an explanation, and never carries evidence claims.
