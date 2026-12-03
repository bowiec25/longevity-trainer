# 0012: Plain words, and whole-bank checks when the rules change

- **Status:** Accepted (2026-12-03)
- **In plain words:** questions and answers use everyday words, and the model answer is the short answer to what's asked. When the rules for a good card change, two checks run over the whole bank, not just new cards: the card checker re-checks every card, and a "short answer" test makes sure the marker accepts the short right answer a learner would type. Like re-inspecting every house in a street when the building code changes, not only the new builds.

## Context
- While playing, the user met a question they couldn't read ("uses NAD as a substrate to deacetylate lysine residues") and three correct answers marked wrong ("amino acids" for "what are peptides made of?", rejected because the model answer was "a series of well-ordered amino acids").
- User, 2026-12-03: "I'm fine with jargon in the explanation part but it shouldn't be required in the question or answer", and "I'm not trying to fix them one at a time, I'm trying to give you examples of things wrong so you can adjust the whole process with the agents we have."
- The root cause was in how cards were made (the writer copied the paper's sentence as the model answer) and how they were marked (every word of the model answer treated as required). Fixing cards one by one would never end.

## Decision
1. **Rule 8 in `docs/LEARNING_GOALS.md`:** plain words in the question and answer; a technical term only when it's the thing being learned, with a plain bracket; the first answer is the short answer to exactly what's asked; extras in brackets are never required; the population (in mice, in people) is never padding. The writer (prompt v11) and checker (v6) read it; the marker (both rubrics) judges against what the question asks.
2. **`longevity check-bank`:** runs the card checker over every card already in the bank. Run it whenever the rules change; the cards it fails are rewritten (or cut, the user deciding) and it runs again.
3. **The marker's strictness test (`short_answers` block):** `make-short-answers` has Claude write the short right answer a learner would type for every card (only for cards that don't have one yet, so it grows with the bank); `check-marking-eval --short` marks them all. Every rejection points at a too-strict card or marking rule.
4. **Exams follow the rules:** when a rule changes, the exams' answer keys are re-labelled against it by an independent agent that never sees the checker's verdicts (held-out cases stay unseen by whoever writes the prompt change), then the ADR 0011 loop decides the prompt change.

## Why / alternatives considered
- **Fix cards as the user finds them:** what we were doing; it made the user the filter and never ends.
- **Only fix new cards:** leaves 175 old cards below the standard the user now plays against.
- **An "I was right" button:** still useful for the odd fringe case, but it catches problems after they annoy the user; the strictness test catches them before.

## Consequences
- First run: the checker failed 175 of 249 cards under the new rule; 179 were rewritten, 6 cut (with the user), receipts unchanged.
- The first rule-8 wording (checker v5) made the checker too strict on held-out cards (4–5 of 8 good cards failed, against 1 before); a separate Claude's rewording (v6: only words the learner must read or say, not everyday health words or bracketed detail) brought it to 0–1, with more bad cards caught than before the rule.
- Whole-bank checks cost real Claude calls (about $0.30 for check-bank, about $1 for a full short-answer run), so they run by hand when the rules change, not in CI.
