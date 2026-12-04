# Block: `short_answers`

> **In plain words:** a strictness test for the marker. For every card, a separate Claude writes the short, correct answer a learner would actually type ("amino acids"). The marker must accept all of them. Each one it rejects points at a card or a marking rule that is too strict. User, 2026-12-03, after three correct answers were marked wrong: "I'm trying to give you examples of things wrong so you can adjust the whole process."

## Goal
For every card, have Claude write the short correct answer a learner would type, so the marker's strictness can be tested across the whole bank. When new cards are added, `make-short-answers` adds answers only for the new ones, so the test grows with the bank.

## Kind
**agent.** Writing the answer a learner would give needs judgment. A script checks the output: each answer is for a card that exists, isn't blank, is at most `MAX_CHARS` long, and isn't word for word one of the card's accepted answers (an exact match would pass on the answer list without testing the marker).

## Inputs
- `cards: list[LongevityCard]`: the bank.
- `have: set[str]`: card ids that already have a short answer (from `SHORT_FILE`); they are skipped.
- `ask`: the Claude call (`quizkit.claude.ask_claude` by default; tests pass a fake). One call per topic, with that topic's cards still missing an answer: each card's id, question, accepted answers and quote. `model="sonnet"`, `system=SYSTEM`, `json_schema=SCHEMA` (`{"answers": [{"card_id": str, "short": str}]}`).
- `show`: where progress lines go (default `print`).

## Outputs
- `make_short_answers(cards, have, ask=ask_claude, show=print) -> ShortReport`:
  - `ShortReport.cases: list[MarkingCase]` (from `marking`): one per accepted answer, `expected=True`, `why="short learner answer (generated, prompt vN)"`, in the cards' order.
  - `ShortReport.dropped: list[str]`: one line per answer the script refused (`<card_id>: <reason>`: unknown card, blank, too long, same as an accepted answer, a second answer for the same card).
  - `ShortReport.failed_topics: list[str]`: topics whose Claude call failed (`<topic>: <first line of the error>`).
- `SHORT_FILE = tests/data/marking_short.jsonl`: the saved test, the same line format as `marking_eval.jsonl`.
- `load_short_cases(path=SHORT_FILE) -> list[MarkingCase]`: reads it (quizkit's `load_jsonl_file`: a bad line raises `ValueError` with its line number, a repeated card id raises); a missing or empty file → `[]`.
- `matches_an_answer(typed, card) -> bool`: `typed` equals one of the card's accepted answers, ignoring case, repeated spaces and end punctuation (. ! ? ; : ,).
- Constants: `MAX_CHARS = 120`, `PROMPT_VERSION = "2"` (v2: the prompt states the 120-character limit), `SYSTEM`, `SCHEMA`.
- **The prompt:** write, for each card, the short answer a well-read learner would type: plain words, only what the question asks, correct according to the quote, different from the accepted answers' exact wording; for a "name one" question, one item.
- **CLI:**
  - `uv run longevity make-short-answers [--dry-run] [--limit N]`: finds the cards without a short answer (`--limit N`: the first N of them, ADR 0002); `--dry-run` lists them and calls no Claude; otherwise calls Claude, appends the new cases to `SHORT_FILE` (an atomic write of the whole file), and prints one line per dropped answer or failed topic, a total (`added N short answers; dropped D; topics failed F`), `model: sonnet; short-answers prompt vN` and the cost line. Exit code 0, or 1 if any topic failed.
  - `uv run longevity check-marking-eval --short`: runs the marker on `SHORT_FILE` instead of `marking_eval.jsonl` (every case expects right, so each "wrong no" is a strict mark). Cases whose card is no longer in the bank are skipped with one line naming them, not an error; so are cases whose answer has since become one of the card's accepted answers (`matches_an_answer`: they would pass without asking the marker). If no cases are left it prints `no short answers to mark yet: run make-short-answers` and exits 1.

**Revised after /code-review (2026-12-03):**
- `ShortCase(MarkingCase)`: adds `written_for: str = ""`, the card's `card_fingerprint()` when the answer was written. `card_fingerprint(card) -> str`: first 12 hex characters of SHA-256 of the question and accepted answers (joined with newlines); it changes when either changes. `is_fresh(case, card) -> bool`: `case.written_for == card_fingerprint(card)`. `load_short_cases` returns `ShortCase`s; a line without `written_for` loads with `""` (so it counts as stale).
- `make_short_answers(..., on_topic=None)`: the cases are `ShortCase`s with `written_for` set; `on_topic(cases)` is called after each topic that produced at least one case, with that topic's new cases. Any exception from a topic's call or reply (not only `ClaudeError`) puts the topic in `failed_topics`; the other topics still run. `cases` stay in the cards' order.
- `make-short-answers` writes an answer for every card with no fresh case (missing, or stale because the card changed); `--limit N` takes the first N of those; `--dry-run` lists them. It saves after each topic (via `on_topic`, with quizkit's `write_atomically`), replacing a card's stale case with its new one and keeping other cases, so a killed run keeps finished topics. If no topic produced a case, the file is not written at all.
- `check-marking-eval --short` also skips stale cases (one line naming them: "written for an older version of the card; run make-short-answers").

## Tools
`quizkit.claude.ask_claude` (one call per topic, JSON schema, no tools), `marking.MarkingCase`, `card_bank.load_cards`, pydantic.

## Failure modes
- A topic's Claude call raises `ClaudeError` or returns bad JSON → that topic is listed in `failed_topics`; the other topics still run.
- A reply names an unknown card, gives a blank or too-long answer, repeats an accepted answer word for word (`matches_an_answer`), or gives a second answer for a card → dropped with its reason.
- A card the reply leaves out → simply no case (it is picked up on the next run).

## How to test
`tests/blocks/test_short_answers.py`, with a fake `ask` (never real Claude):
- one call per topic, only for cards not in `have`; the prompt holds each card's id, question, answers and quote; model sonnet, the schema passed.
- good answers become `MarkingCase`s with `expected=True` and the prompt version in `why`, in card order.
- each refusal: unknown id, blank, over `MAX_CHARS`, same as an accepted answer (case, spaces, a final full stop ignored), a second answer for the same card → in `dropped` with the card id.
- a topic whose `ask` raises → in `failed_topics`, other topics still produce cases; bad JSON likewise.
- `load_short_cases` on a missing or empty file → `[]`; on a good file → the cases; a bad line → `ValueError` naming the line; a repeated card id → `ValueError`.
- `matches_an_answer`: case, spaces and end punctuation ignored; a different answer → False.
- CLI: `make-short-answers --dry-run` lists missing cards, no `ask`; a real run appends to the file without duplicating existing card ids; `make-short-answers --limit 1` passes only one missing card on; `check-marking-eval --short` loads `SHORT_FILE`, skips cases for cards not in the bank and cases that now match an accepted answer, and with nothing left exits 1 with the hint.
