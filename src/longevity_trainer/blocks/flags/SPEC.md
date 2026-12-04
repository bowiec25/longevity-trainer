# Block: `flags`

> **In plain words:** two buttons on the quiz's result screen. **"I was right"** says the marker was too harsh; **"Bad card"** says the question or answer is bad. Each click saves the card, what you typed and the marker's reason to an inbox file, so you never copy-paste examples into the chat again. `longevity flags` lists the inbox; `longevity flags --add-to-exams` turns every "I was right" into a labelled case in the marker's exam (your label is the answer key). Bad cards are triaged in a session: a new rule if it's a new pattern, a checker exam case, then the card is fixed (ADR 0011/0012). User, 2026-12-04: "I'm trying to give you examples of things wrong so you can adjust the whole process."

## Goal
Save the user's 'I was right' and 'bad card' clicks from the quiz page, and turn 'I was right' clicks into labelled cases in the marker's exam. The exams then grow from real play, not from copy-paste.

## Kind
**script.** Saving a click and turning it into an exam case needs no judgment: the user's click is the label. Deciding *which rule* a bad card breaks does need judgment, so bad cards are only listed, never turned into exam cases automatically.

## Inputs
- `Flag` (pydantic, frozen, `extra="forbid"`): `kind: Literal["i_was_right", "bad_card"]`; `card_id: str` (non-empty); `question: str`; `answers: list[str]` (the card's accepted answers when flagged); `typed: str` (may be blank for a bad card); `reason: str = ""` (the marker's lines, joined with " / "); `note: str = ""` (the user's optional words); `at: str` (ISO date-time).
- The inbox file: `FLAG_FILE = data/flags.jsonl` (gitignored: personal play data, like `progress.db`), one `Flag` per line.

## Outputs
- `add_flag(flag, path=FLAG_FILE) -> None`: appends one JSON line (creates the folder and file if missing). An existing file is never rewritten.
- `load_flags(path=FLAG_FILE) -> list[Flag]`: every flag in file order; a missing or empty file → `[]`; a bad line → `ValueError` naming its line number (quizkit's `load_jsonl_file`, `id_field=None`: the same card may be flagged many times).
- `to_marking_case(flag) -> MarkingCase`: for an `i_was_right` flag: `card_id`, `typed`, `expected=True`, `why="user: I was right (<YYYY-MM-DD>)"`, plus `": <note>"` when there is a note. Raises `ValueError` for a `bad_card` flag or a blank `typed`.
- `new_marking_cases(flags, have) -> list[MarkingCase]`: `to_marking_case` for each `i_was_right` flag whose `(card_id, typed)` isn't already in `have` (a list of `MarkingCase`; `typed` compared ignoring case, repeated spaces and end punctuation) and isn't repeated earlier in `flags`. Blank-typed ones are skipped. File order kept.
- **Quiz screen** (`quiz_round.QuizScreen`):
  - `RoundFiles.flags: Path` (default `FLAG_FILE`, read when built so tests can point it elsewhere).
  - `QuizScreen.flag(kind, card_id, note="") -> None`: only in the `result` phase and for the card shown; saves a `Flag` (question and answers from the card, `typed` and `reason` from the result, `at` from `now()`), then adds `kind` to `QuizScreen.flagged` (a set, emptied when the next question comes). Clicking the same kind twice for one card saves once. `i_was_right` is ignored when the answer was marked right. A save error (e.g. the file can't be written) goes to `QuizScreen.flag_error` as one line and never stops the quiz. Works with "Save progress" off too (it is feedback, not progress). It does **not** change the score or the card's box (FUTURE: count it right as well).
- **Page** (`web_pages/quiz.py`), result screen, under the receipt: "I was right" (only when marked wrong) and "Bad card" buttons; once clicked, the button is replaced by "Saved ✓". No note box: a text box would take Enter away from "Next →" (block-reviewer, 2026-12-04); `note` stays in the API for the terminal later. A failed save is retried by clicking again; a successful save clears the old error.
- **CLI:** `uv run longevity flags [--add-to-exams]`:
  - lists each flag on one line: `<kind> <card_id>: "<typed>" <note>`; then a total (`N flags: R I was right, B bad card`). No flags → `no flags yet` (exit 0).
  - `--add-to-exams`: appends `new_marking_cases(load_flags(), load_marking_cases())` to `MARKING_EVAL_FILE` (an atomic write of the whole file) and prints `added N cases to the marker's exam`; flags for cards no longer in the bank are skipped with one line naming them. Bad cards are listed under `to triage (bad cards):`. Running it twice adds nothing the second time.

**Clarified after the test-writer (2026-12-04):** `RoundFiles.flags` defaults to `flags.FLAG_FILE`, read when built. The CLI passes `cli.FLAG_FILE` and `cli.MARKING_EVAL_FILE` to the loaders explicitly. `reason` is all of the result's lines joined with " / ". Repeats within the flags are matched loosely, like the check against `have`. "added N" counts only cases actually written (cut cards excluded). `flag_error` starts as `None`.

**Revised after /code-review (2026-12-04):**
- `add_flag(flag, path=None)` / `load_flags(path=None)`: `None` means `FLAG_FILE`, read at call time (so the test safety net's patch applies). a missing file, or one with only blanks (a byte-order mark included), → `[]`.
- The loose match (`typed` ignoring case, spaces, end punctuation) is `short_answers`' one rule, not a copy.
- `disputed_labels(flags, have) -> list[MarkingCase]`: the exam cases labelled `expected=False` whose `(card_id, typed)` an "I was right" flag matches loosely. `--add-to-exams` prints each as `disputed: <card_id> "<typed>" is labelled wrong in the exam; settle it by hand` and never flips it.
- `--add-to-exams` also skips (one line each) a flag whose typed answer is now one of the card's accepted answers (`short_answers.matches_an_answer`: `skipped <card_id>: now an accepted answer (tests nothing)`).
- The CLI prints typed answers, notes and questions on one line (runs of whitespace, newlines included, become one space).
- **"I was right" only disputes Claude:** `ResultView.disputable` is true when the answer was typed (not blank), marked wrong, and the verdict came from Claude (`source` "claude" or "cache"). Not for your own Yes/No mark, a blank answer, or a wrong answer Claude never saw. `QuizScreen.flag("i_was_right", …)` is ignored unless `disputable`; the page shows the button only then.

## Tools
pydantic, `quizkit.blocks.jsonl_loader.load_jsonl_file`, `quizkit.files.write_atomically`, `marking.MarkingCase` / `load_marking_cases` / `MARKING_EVAL_FILE`, `card_bank.load_cards`.

## Failure modes
- Inbox missing → `[]`, `no flags yet`.
- A bad inbox line → `ValueError` with its line number (the CLI prints it and exits 1).
- The inbox can't be written while playing → `flag_error` line on the page; the quiz goes on.
- A flag for a card that has been cut → skipped by `--add-to-exams` with a line naming it.
- The same answer flagged twice, or already in the exam → added once.

## How to test
`tests/blocks/test_flags.py` (no real Claude, temp files only):
- `add_flag` then `load_flags` round-trips; two adds → two lines, the first unchanged; missing or empty file → `[]`; a bad line → `ValueError` naming the line.
- `to_marking_case`: expected True, the date and note in `why`; a bad card or blank typed → `ValueError`.
- `new_marking_cases`: skips bad cards, blank typed, answers already in `have` (case, spaces, end full stop ignored) and repeats within the flags.
- `QuizScreen.flag`: saves in the result phase only, for the shown card only; `i_was_right` ignored on a right answer; twice → one line; `flagged` cleared on the next question; a write error → `flag_error`, no exception; works with save off.
- CLI: lists flags and totals; `no flags yet`; `--add-to-exams` appends to a temp marking eval, skips cut cards, lists bad cards, a second run adds 0.
