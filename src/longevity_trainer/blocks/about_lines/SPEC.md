# Block: `about_lines`

> **In plain words:** Write the 'What this is' line for cards that have none, keeping only lines the card checker passes.

## Goal
Write the "What this is" line (LEARNING_GOALS rule 9, ADR 0016) for cards that have none, keeping only lines the card checker passes.

New cards get their line from the card writer. The 239 cards written before ADR 0016 have none, so after a learner answers "GDF11" they still don't know what GDF11 is (user, 2026-12-06: "i dont even know what gdf11 is"). This block fills that gap. It never changes a card's question, answers or receipt: only `about`.

**Not in scope:** fixing cards the checker fails on other rules (it lists them; `check-bank` and a rewrite deal with them); new "What is X?" cards (PLAN step 2c).

## Kind
**agent.** Saying in plain words what a thing is needs judgment. One Claude call (`claude -p`, no tools, ADR 0008) per topic (at most 20 cards per call), reply forced by a JSON schema; then a script checks each line's length, and the card checker (Haiku) judges each card with its line, as it does for new cards.

The line rules are the card writer's own: `card_writer.ABOUT_RULE` (the text of the writer's "about" bullet, which `card_writer.SYSTEM` includes unchanged), so the two can't drift apart.

## Inputs
| Input | Type | Plain meaning |
|---|---|---|
| `cards` | `list[LongevityCard]` | 1–20 cards, all with the same `topic` |
| `ask` | callable | How to reach Claude (default quizkit's `ask_claude`). Tests pass a fake |
| `model` | `str` | The writer's model (default `"sonnet"`) |
| `check` | `Callable[[LongevityCard], CardVerdict]` | The card checker (default `card_checker.check_card`, Haiku). Tests pass a fake |

**How it's called:**
```python
result = write_about(cards)  # AboutResult
```
From the command line: `uv run longevity fill-about [--topic T] [--limit N] [--model sonnet] [--dry-run]`.

## Outputs
| Output | Type | Plain meaning |
|---|---|---|
| `write_about` | `AboutResult` | The lines that passed, and why the others didn't |
| `AboutResult` | pydantic model (frozen) | `lines: dict[str, str]` (card id → its new line, in the order of `cards`), `dropped: dict[str, str]` (card id → why it got no line), `flagged: dict[str, str]` (card id → `"rules [..]: <reason>"` for a card whose line passed but which the checker failed on other rules), `checker_errors: int`, `model: str`, `prompt_version: str` |
| `PROMPT_VERSION` | `str` | `"2"`; bumped when the prompt changes |
| `SYSTEM` | `str` | The system prompt |
| `SCHEMA` | `dict` | The reply schema: `{"lines": [{"id": str, "about": str}, ...]}`, both fields required, no others |

**What the prompt contains:**
- **System:** you write the "What this is" line for existing quiz cards for someone learning longevity science; the line is shown after the learner answers, so they learn what the answer is; `card_writer.ABOUT_RULE` word for word; **(v2, after the rapamycin trial wrote "Mice are small rodents…" for a how-sure card)** the line is about the card's key named thing: the answer when it names a thing (a drug, protein, test, process, side effect), otherwise (a population, an amount, a judgement of the evidence) the main thing the question names, e.g. rapamycin, not mice; never repeat the question's answer as the whole line or add facts the card doesn't need; reply with one line per card, using each card's id.
- **Prompt:** `Topic: <topic>`, then `topic_map.shelf_line(topic)` (as the writer and checker get it), then for each card: a blank line, `Card <id>`, `Question: <question>`, `Accepted answers:` with one `- <answer>` per answer, `Quote: <receipt quote>`.

**What happens to each card** (in the order of `cards`):
1. The reply's line for its id (the first if Claude repeats an id; ids not asked for are ignored), with spaces trimmed. None → dropped `"no line written"`; blank → `"blank line"`; over `ABOUT_MAX_CHARS` (300) → `"line too long (<n> characters)"`. These cards aren't sent to the checker.
2. `check(card with that about)`. A `ClaudeError` → dropped `"checker error: <message>"`, `checker_errors` + 1, the rest go on. A verdict whose `rules` include 9 → dropped `"rule 9: <reason>"`. Otherwise the line is kept; and if the verdict is not ok (other rules), the card is also in `flagged`.

**The CLI, `fill-about`:**
- Reads every `data/cards/*.jsonl` (the whole bank must load; a bad line or repeated id → one line, exit 1, no Claude call). The cards to fill are those with `about == ""`, in file order then line order.
- `--topic T`: only cards whose `topic` is exactly `T`; no card in the bank has that topic → `fill-about: no cards for topic 'T'`, exit 1. `--limit N` (a positive whole number): the first N cards to fill (after `--topic`). A topic whose cards all have a line is "nothing to fill" (below), not an unknown topic.
- Nothing to fill → `nothing to fill: every card has a line`, exit 0, no Claude call.
- `--dry-run`: prints `<id>: <question>` per card to fill, then `<n> cards without a line; no Claude calls (dry run)`, exit 0. Nothing is written.
- Otherwise, per card file, the cards to fill grouped by topic, in chunks of 20, each through `write_about` (looked up on the `cli` module, with a counting `ask`, the `--model`, and a `check` that runs `check_card` with the same counting `ask`, so the checker's calls are in the cost line). It prints `<id>: <line>` for each line kept, `<id>: no line (<reason>)` for each dropped, `<id>: card flagged (<rules and reason>)` for each flagged (after its `<id>: <line>`: a flagged card's line is kept). A `ClaudeError` from `write_about` → `<topic>: not filled (<the error's text before its first ':'>)`, and the run goes on.
- After each card file's chunks, that file is rewritten if any line was kept: only those cards' lines change (`about` set), every other line stays byte for byte; a temp file then swapped in (a failed write keeps the old file: one line `couldn't write <file>: <error>`). If the file changed since it was read → `<file> changed during the run (another run or an edit): run again`, not written. So a killed run keeps every file already done.
- Ends with `filled <k>, no line <d>, flagged <f>` (`filled` counts flagged cards too; file names in messages are bare names, e.g. `rapamycin.jsonl`), then `model: <model>; about-lines prompt v<PROMPT_VERSION>`, then the cost line (`… Claude calls …`).
- If any checker call failed, the summary adds `, checker errors <n>`.
- Exit 1 if any topic was not filled, a file was not written, or a checker call failed (an outage must not look like a clean run); otherwise dropped and flagged cards don't change the exit code (dropped ones are tried again on the next run).

## Tools
- `quizkit.claude.ask_claude`, `ClaudeError`
- `longevity_trainer.blocks.card_bank`: `LongevityCard`, `ABOUT_MAX_CHARS`
- `longevity_trainer.blocks.card_checker`: `check_card`, `CardVerdict`
- `longevity_trainer.blocks.card_writer.ABOUT_RULE`
- `longevity_trainer.blocks.topic_map.shelf_line`

## Failure modes
| Situation | What it does |
|---|---|
| `cards` empty, more than 20, or with more than one topic | Raises `ValueError` before any Claude call |
| Claude can't be reached, or its reply isn't valid JSON or breaks the schema | Raises `ClaudeError` (`"bad reply: …"` for a bad reply) |
| Claude leaves a card out, or writes a blank or too-long line | That card is dropped with the reason; the rest go on |
| The checker errors on one card | That card is dropped (`checker error`); the rest go on |
| The checker fails the line (rule 9) | That card is dropped; its card keeps no line and is tried again on a later run |
| The checker fails the card on other rules only | The line is kept and the card is listed as flagged |
| CLI: a card file can't be written, or changed during the run | One line; that file is unchanged; exit 1 |

## How to test
Automatic tests in `tests/blocks/test_about_lines.py`, with a fake `ask` (returns an object with `.text`, plus `cost_usd`, `input_tokens`, `output_tokens` for the CLI) and a fake `check` (never real Claude):
- **Prompt:** the system prompt contains `card_writer.ABOUT_RULE`; `card_writer.SYSTEM` contains it too; the prompt has the topic, the shelf line for a Foundations topic, each card's id, question, every answer and quote; the schema and model are passed; `PROMPT_VERSION == "2"`; the system prompt says what the line is about when the answer is a population
- **Lines:** a good reply → `lines` has each id → its trimmed line, in the order of `cards`, and the checker saw each card with that `about` (and its question, answers and receipt unchanged); a card left out → dropped `"no line written"`, checker not called for it; blank → `"blank line"`; 301 characters → `"line too long (301 characters)"`; exactly 300 → kept; a repeated id → the first line used; an id not asked for → ignored
- **Checker:** rules `[9]` → dropped with `"rule 9: <reason>"`; rules `[3, 9]` → dropped; rules `[3]` (not ok) → line kept and in `flagged` as `"rules [3]: <reason>"`; ok → kept, not flagged; `ClaudeError` on one card → dropped `"checker error: …"`, `checker_errors == 1`, the next card still checked
- **Errors:** `[]`, 21 cards, two topics → `ValueError`, no Claude call; reply not JSON, or missing `lines` → `ClaudeError`; `ask` raising `ClaudeError` → raised
- **CLI** (fake `write_about` on `cli`; temporary `CARDS_DIR`, monkeypatched as `longevity_trainer.cli.CARDS_DIR`):
  - only cards with `about == ""` are passed; cards from two topics in one file → two calls; 25 cards in one topic → calls of 20 and 5; `--model haiku` is passed on
  - kept lines are written; other lines (a card that already had a line, a dropped card) are byte for byte unchanged; the written file loads back with `load_cards`; no `.tmp` file is left
  - `--dry-run` lists `<id>: <question>` and the count line, calls nothing, writes nothing, exit 0
  - `--topic` only that topic's cards; an unknown topic → exit 1, nothing called; `--limit 2` → only the first 2; `--limit 0` → exit 2
  - every card already has a line → the nothing-to-fill line, exit 0, nothing called
  - `write_about` raising `ClaudeError` for one topic → the `not filled` line, the other topic still filled and written, exit 1
  - a result with `checker_errors=1` → the summary has `, checker errors 1`, exit 1 (the kept lines are still written)
  - dropped and flagged cards printed, exit 0; the summary, model and `Claude calls` lines printed
  - the file edited during the run (the fake edits it) → the `changed during the run` line, not written, exit 1
  - a bank file with a bad line → exit 1, nothing called
- **tag-levels still works** after sharing its file rewrite (its existing tests)
- **Contract test:** folder parts exist and `BLOCK_SPEC` matches this SPEC
