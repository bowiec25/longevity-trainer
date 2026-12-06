# Block: `quiz_round`

> **In plain words:** Run one quiz round for any screen: set it up (deal, progress, judge), mark each answer, and say what to show after it (verdict, model answer, receipt)

## Goal
Run one quiz round for any screen: set it up (deal, progress, judge), mark each answer, and say what to show after it (verdict, model answer, receipt).

It exists so the terminal (`longevity quiz`) and the web page (M4 Step 3b) are two screens on **one** brain: the same cards dealt, the same marking order, the same words after each answer, the same saving. Before this block that logic lived in `cli.py` and a web page would have had to copy it (ADR 0009). The web half, `QuizScreen`, copies HSK's `WebQuiz` pattern (HSK ADR 0014): a page that reruns on every click only passes the click in and draws what the brain says.

**Not in scope:** reading the keyboard or drawing (the screens); dealing, boxes and saving themselves (`study`); marking itself (quizkit grader + `marking`'s judge).

## Kind
**script.** Every output (what's dealt, what's shown, what's saved) is checkable by code; the only judgment (Claude's marking) is the `marking` block's, passed in.

## Inputs
| Input | Type | Plain meaning |
|---|---|---|
| `options` | `RoundOptions` (frozen dataclass) | `topic: str \| tuple[str, ...] \| None = None` (a topic or group, or several (a tuple: cards matching any), matched as `study.deal` matches; an empty tuple = all), `areas: tuple[str, ...] = ()` (a plain string is taken as one shelf; shelves from `topic_map.AREAS`, e.g. `("Drugs & treatments",)`: only cards on any of them, by `topic_map.area_of`; empty = every shelf; applied before `topic`, and both can be given; user, 2026-11-18: the web page picks shelves, not single topics), `n: int = 10` (≥1), `practise: bool = False` (deal cards not due yet too; nothing saved), `judge: bool = True` (Claude marks answers the answer list rejects), `save: bool = True`, `seed: int \| None = None` (fixed order, for tests), `easy: bool = False` (only cards whose `difficulty` is `"easy"`: facts the user's primer states, ADR 0010; untagged cards count as hard; `False` = every card. The screens start in easy mode: the web page's "Hard mode" checkbox is off by default and the terminal's `quiz` takes `--hard`; user, 2026-11-18) |
| `files` | `RoundFiles` (frozen dataclass) | `progress: Path` (default `PROGRESS_FILE` = `data/progress.db`), `judge_cache: Path` (default `JUDGE_CACHE` = `data/judge_cache.jsonl`). Screens pass their own (tests pass temp paths) |
| `bank` | `list[LongevityCard]` | The cards to deal from (default: `card_bank.load_cards()` when the round starts) |
| `now` | `datetime` (timezone-aware) | When "due" is judged (default: now, UTC) |
| `make_judge` | callable | Builds the judge, called as `make_judge(cache_file=..., before_asking=...)` (default `marking.make_judge`; tests pass a fake). Not called when `options.judge` is False |
| `before_asking` | `Callable[[], None] \| None` | Passed to `make_judge` (the terminal prints "asking Claude…"; the web page shows a spinner instead) |
| `warn` | `Callable[[str], None]` | Where the `Saver`'s one "progress not saved" warning goes (terminal: `print`) |
| `clock` | `Callable[[], datetime] \| None` | Stamps each saved answer (default: the real time, UTC). `QuizScreen` passes its own `now` |
| `topics` | `list[topic_map.Topic] \| None` | The topic map for `areas` (default `None`: `topic_map.load_topic_map()`, read only when `areas` isn't empty) |
| `practise_hint` | `str` | How the screen says "review anyway" in the nothing-due line (terminal: `"--practise"`, web: `"turn on Practise"`) |
| `hard_hint` | `str` | How the screen says "all cards" in the no-easy-cards line (terminal: `"--hard"`, web: `WEB_HARD_HINT` = `"turn on Hard mode"`) |
| *per answer:* `attempt`, `card` | quizkit `Attempt`, `LongevityCard` | For the wording functions |

**How it's called** (importable from `longevity_trainer.blocks.quiz_round`):
```python
# Terminal: set up, then its own loop using the wording functions
round_ = setup(RoundOptions(topic="hallmarks"), RoundFiles(progress, cache),
               bank=load_cards(), before_asking=..., practise_hint="--practise")
# -> Round(cards, judge, saver); raises SetupProblem(lines, nothing_due)
feedback(attempt, card) -> list[str]; own_mark_line(True) -> "✓ Counted"
receipt_line(card) -> 'Receipt: "…" (source, p. 3)'; score_line(result) -> "Score: 3 / 5"

# Web: one object per browser tab, kept between reruns
screen = QuizScreen(files=..., bank=None, make_judge=make_judge)
screen.start(RoundOptions(...)); screen.submit(typed, card_id)
screen.mark(got_it, card_id); screen.next(card_id); screen.stop(); screen.new_quiz()
```

## Outputs
| Output | Type | Plain meaning |
|---|---|---|
| `RoundOptions`, `RoundFiles` | frozen dataclasses | As in Inputs. `RoundOptions(n=0)` raises `ValueError` |
| `PROGRESS_FILE`, `JUDGE_CACHE` | `Path` | `ROOT / "data" / "progress.db"`, `ROOT / "data" / "judge_cache.jsonl"` (both gitignored). `RoundFiles()` reads these module names **when it is built** (not when the class is defined), so `tests/conftest.py` can point them at temp files for every test |
| `setup(options, files, bank=None, now=None, make_judge=marking.make_judge, before_asking=None, warn=print, practise_hint="--practise", clock=None, topics=None, hard_hint="--hard")` | `Round` | Keeps only the cards on `options.areas` (if any), then (if `options.easy`) only the easy cards, then opens the progress file **only if it exists** (to read when cards are due), deals with `study.deal` (due and new mixed; `practise` adds not-due cards; `avoid` = the card ids of the last `options.n` saved answers, so last round's cards don't come straight back unless nothing else is left, ADR 0014), then, only if a quiz will start and saving is on (`save` and not `practise`), creates/opens the progress store; builds the judge if `options.judge`. `Round` (frozen dataclass): `cards: list[LongevityCard]` (in quiz order), `judge: Judge \| None`, `saver: study.Saver \| None` (None when not saving; stamps answers with `clock`) |
| `SetupProblem` | `Exception` with `lines: list[str]`, `nothing_due: bool` | Why no quiz starts (see Failure modes). `nothing_due=True` only for "Nothing due" (the terminal exits 0 then, 1 otherwise) |
| `SELF_YES`, `SELF_NO` | quizkit `Verdict` (`source="self"`) | Your own mark: reasons `"you marked it right"` / `"you marked it wrong"` |
| `OWN_MARK_QUESTION` | `str` | `"Count it as right?"` |
| `feedback(attempt, card)` | `list[str]` | What to say right after an answer, before any own mark (no indent, no wrapping). Claude's verdict "checked" = a verdict whose source isn't `not_checked`. **Right and checked:** `"✓ Right (Claude: <reason>)"`, `"Model answer: <first answer>"`. **Right, not checked** (answer list): `"✓ Right"`. **Wrong:** `"✗ Claude: <reason>"` if checked, or `"(Claude: <reason>)"` if Claude couldn't check, nothing if not asked; then `"Answer: <first answer>"`. Only for an answer before your own mark (a `self` verdict is outside its contract: screens add `own_mark_line` instead) |
| `own_mark_line(got_it)` | `str` | `"✓ Counted"` / `"✗ Not this time"` |
| `WEB_HARD_HINT` | `str` | `"turn on Hard mode"`: the web page's `hard_hint` |
| `NOT_THIS_TIME` | `str` | `"✗ Not this time"`: the last line for a wrong answer that can't take your mark (blank, or Claude said no) |
| `receipt_line(card)` | `str` | `'Receipt: "<quote>" (<source>, p. <page>)'` |
| `score_line(result, extra_right=0)` | `str` | `"Score: <correct + extra_right> / <answered>"` (quizkit `QuizResult`; `extra_right` = answers counted right afterwards by "I was right") |
| `QuizScreen` | class (below) | The quiz for a screen that redraws on every click |

**`QuizScreen`** (one per browser tab). Constructor: `QuizScreen(files=RoundFiles(), bank=None, make_judge=marking.make_judge, now=None, topics=None)` (`topics` is passed to `setup`); `now` is a `Callable[[], datetime]` (default: now, UTC), read at `start` and when saving.
- **Phases** (`phase`): `"setup"` → `start` → `"asking"` → `submit` → `"own_mark"` (exactly when `QuizSession.can_own_mark`: wrong by the answer list, typed, nobody could check; the terminal asks "count it as right?" on the same rule) or `"result"` → `mark` → `"result"` → `next` → `"asking"` … → `"ended"` (no questions left, or `stop`) → `new_quiz` → `"setup"`.
- **Clicks:** `start(options)` (only in setup or ended; a `SetupProblem` puts its lines in `problems`, `nothing_due` in `nothing_due`, and stays in setup; the judge gets `before_asking=None`, the Saver warns into the screen, `practise_hint="turn on Practise"`, `hard_hint=WEB_HARD_HINT`), `submit(typed, card_id)`, `mark(got_it, card_id)`, `next(card_id)`, `stop()`, `new_quiz()`. **A click in the wrong phase, or naming a card that isn't the current one (a double or late click), does nothing.**
- **What to draw** (reading these never moves the quiz on):
  - `view: QuestionView | None`: `card_id`, `number` (1-based), `total`, `question` (the card's text), `topic`: the card's **shelf** (`topic_map.area_of`, e.g. "How we age", "Drugs & treatments"), never its sub-topic, because a sub-topic like "hallmarks: telomere attrition" can be the answer (user, 2026-12-04). A card whose topic isn't in the map shows its group (`study.group_of`).
  - `marking: MarkView | None` (phase own_mark): `card_id`, `typed`, `lines` (= `feedback(...)`), `question` (= `OWN_MARK_QUESTION`).
  - `result: ResultView | None` (phase result): `card_id`, `typed`, `right` (bool), `lines` (= `feedback(...)`, then `own_mark_line(...)` if you marked it, or `NOT_THIS_TIME` if wrong and not markable), `receipt` (the card's `Receipt`: `quote`, `source`, `page`), `warning` (the save warning, if this answer's save failed and it's the first failure; else None).
  - `summary: list[str]` (phase ended): `score_line(...)`, then, when saving, `"<saved> answers saved"` (always, even 0) and `"<unsaved> answers not saved"` if any; `"Practise: nothing saved"` when practising; only the score line with `save=False`. An answer stopped at its own mark counts as answered and not right in the score (as in the terminal), but isn't saved.
  - Outside their phases `problems` is `[]`, `nothing_due` False, `summary` `[]`.
  - `problems: list[str]`, `nothing_due: bool` (after a failed start).
- **Saving:** an answer is saved (through `study.Saver`) the moment it's final: at `submit` when no own mark is needed, or at `mark`. `stop()` in own_mark **doesn't** save the unmarked answer (as the terminal: quitting at the y/n prompt saves nothing).

The terminal's `play()` keeps its own loop (read, write, quit words) but takes every line from the wording functions, and `longevity quiz` uses `setup`; its output is unchanged.

**Revised for the flag buttons (2026-12-04; detail in `flags/SPEC.md`):**
- `RoundFiles.flags: Path` (default `flags.FLAG_FILE`, read when built).
- `ResultView.disputable: bool = False`: the answer was typed, marked wrong, and Claude (`claude` or `cache`) gave the verdict.
- `QuizScreen.flag(kind, card_id, note="")`: in the `result` phase, for the card shown, saves a `flags.Flag` to `files.flags`; `i_was_right` only when `disputable`; each kind once per card (`QuizScreen.flagged`, emptied on the next question). A save error → `QuizScreen.flag_error` (one line, cleared by the next try; starts `None`); never raises.

**Revised: "I was right" counts it right (2026-12-06, ADR 0014):**
- `flag("i_was_right", ...)`, when the round is saving, also calls the Saver's `overrule(card_id)`: the saved answer becomes right and the card's box moves as if it had been right. `result` is replaced by the same view with `right=True`, `disputable=False`, and `lines` = `COUNTED_RIGHT` first (the headline), then the old lines without `NOT_THIS_TIME` (Claude's reason stays below) (`"✓ Counted as right (you said you were right)."`). The round's score counts it: `QuizScreen.overruled` (starts 0, reset by `start`) goes up by one, and the summary's score line is `score_line(result, extra_right=overruled)`. If the flag saved but `overrule` raises `ProgressFileError` or `ValueError` (e.g. the progress file was replaced), or returns `False`, `flag_error` says the mark couldn't be changed; the flag stays saved, and the result, the score and `overruled` stay as they were. `"i_was_right"` is then **not** in `flagged`, so the button stays and a second click tries the overrule again **without saving the flag twice**. `"i_was_right"` goes into `flagged` once it is counted right. If saving the flag fails, nothing is overruled. Not saving (practise, `save=False`): the flag is saved, the result is replaced and the score counts it as above; there's no progress file to change.
- "Bad card" is unchanged: it never changes the score or the box.

**Revised (2026-12-06, ADR 0016):** `feedback` ends with `about_line(card)` (`"What this is: <about>"`) when the card has an `about`, in every case (right or wrong, checked or not); nothing is added when `about` is `""`. `about_line` is exported. The line stays last on both screens (the terminal `quiz` too): "✗ Not this time" (after a wrong answer) and the own-mark line go just before it. A saved flag's `reason` (the marker's lines joined with " / ") leaves out the "What this is" line.

## Tools
- `longevity_trainer.blocks.study`: `deal`, `schedule`, `next_due`, `groups`, `Saver`
- `longevity_trainer.blocks.marking.make_judge` (default)
- `longevity_trainer.blocks.topic_map`: `load_topic_map`, `area_of`, `areas_in`, `Topic`
- `longevity_trainer.blocks.card_bank`: `LongevityCard` (`to_question()`), `load_cards`, `ROOT`
- quizkit: `QuizSession` (`answer`, `can_own_mark`, `own_mark`, `result`), `ProgressStore`, `ProgressFileError`, `Verdict`

## Failure modes
`setup` (and `QuizScreen.start`, into `problems`) never lets a progress-file error escape; each case is a `SetupProblem`:
| Situation | `lines` |
|---|---|
| The progress file exists but can't be opened | `["can't use progress.db: <why>"]` |
| It opens but can't be read | `["can't read progress.db: <why>"]` |
| Nothing to deal, but some matching card is due later | `["Nothing due. Next card due <Thu 13 Nov 09:00, local time>. (<practise_hint> to review anyway)"]`, `nothing_due=True`; in easy mode the bracket ends `…to review anyway, or <hard_hint> for all cards)`, since hard cards may be due |
| `areas` given and no card is on any of them | `["no cards on the shelf '<area>'. Shelves:", "  <area>", …]` (the bank's shelves, `topic_map.areas_in`, in `AREAS` order); for several, `"no cards on the shelf 'a' or 'b'. Shelves:"`. Checked before anything is dealt. **No progress file is created** |
| `areas` given, `topics` not given, and the topic map can't be read (missing, bad line) | `["can't read the topic map: <first line of the error>"]`; no file created |
| `easy`, and the chosen shelves / topic have cards but none of them is easy (none due or new, and none due later either) | `["no easy cards there yet (easy = facts your primer states). (<hard_hint> for all cards)"]`. Checked after the shelf check and before the topic lines: a topic that has only hard cards gets this line, not "no cards on a topic". **No progress file is created** |
| `areas` and a `topic` that isn't on those shelves | The "no cards on a topic containing …" lines below, listing only the chosen shelves' groups (a shelf name not in `AREAS` simply holds no cards: the shelf lines above) |
| Nothing matches the topic | `["no cards on a topic containing '<topic>'. Topics:", "  <group>", …]` (each group of the bank, sorted); for several topics the first line names each, joined by " or " (`"no cards on a topic containing 'a' or 'b'. Topics:"`). **No progress file is created** |
| The bank is empty (no topic given) | `["no cards in the bank"]` |
| The progress file can't be created when saving starts | `["can't use progress.db: <why>"]` |

(The file name shown is `files.progress.name`.) A save that fails mid-quiz: the `Saver` warns once and the quiz goes on (study's rule). `RoundOptions` with `n < 1` → `ValueError`. A `make_judge` that raises is not caught (a bug, loud).

## How to test
Automatic tests in `tests/blocks/test_quiz_round.py`: real cards from the bank or small hand-made `LongevityCard`s, a **fake judge** (never real Claude), progress in `tmp_path`, a fixed `now`.
- **Wording:** each `feedback` case (right by the list; right by Claude with the model answer; wrong by Claude; wrong and Claude couldn't check; wrong, not asked); `own_mark_line`; `receipt_line`; `score_line`
- **setup:** deals due then new; `practise` deals not-due cards and gives no saver; `save=False` → no saver and no file; each failure mode's lines (nothing due with the hint, unknown topic lists groups and creates no file, a tuple of topics deals from each of them and an unknown pair names both, `areas=("Drugs & treatments",)` deals only cards on that shelf (with a small `topics` list passed in), two shelves deal from both, an empty-handed shelf gives the shelf lines and creates no file, `areas` and `topic` together narrow both ways, with `areas=()` the topic map isn't needed (`topics` not read), `QuizScreen(topics=...)` passes them on, blank texts are left out of the message (an empty bank with `("",)` says "no cards in the bank"), unusable file); `judge=False` → `make_judge` not called; `before_asking` passed through
- **easy:** `easy=True` deals only `difficulty == "easy"` cards (a bank of easy, hard and untagged cards: never a hard or untagged one); `easy=False` (the default) deals all three; easy works with `areas` and `topic`; a topic (or shelf) with only hard cards → the no-easy line with the `hard_hint` (default `"--hard"`, and `QuizScreen` uses `WEB_HARD_HINT`) and no progress file; nothing due among the easy cards but one due later → the nothing-due line (from the easy cards only), ending `, or <hard_hint> for all cards)`; with `easy=False` the line has no hard hint; a topic with no cards at all still gets the topic lines, **listing every group in the chosen shelves, hard-only ones included** (a misspelt `metformin` must still show `metformin`, even when it has no easy cards); `easy` with `practise` deals only easy cards, not-due ones included; the no-easy line with a progress file already there leaves the file as it was
- **Web page** (`tests/test_web_app.py`): a "Hard mode" checkbox (key `hard`, off by default, locked while a quiz runs, kept across pages like the other settings: in `web_app.KEPT`); off → only easy cards are dealt; on → hard cards too; only hard cards available and Hard mode off → the no-easy line saying "turn on Hard mode". Existing page tests that play a hard card turn Hard mode on (or use an easy card)
- **Terminal** (`tests/test_cli.py`): `longevity quiz` deals only easy cards; `--hard` deals all; only hard cards → the no-easy line saying `--hard`. Existing quiz tests that play a hard or untagged card pass `--hard`
- **QuizScreen:** a full round right/wrong to `ended` with the summary; own mark yes/no lands in `result.lines` and is saved; stop in own_mark saves nothing; stale and double clicks (wrong phase, old card id) change nothing; a failed start shows `problems`; `new_quiz` back to setup; the result carries the card's receipt; a save failure shows `warning` once
- **The terminal still says the same:** `tests/test_cli.py` and `tests/test_cli_progress.py` pass (one test there patches `quiz_round.schedule` instead of `cli.schedule`, since setup moved here)
- **Contract test:** folder parts exist and `BLOCK_SPEC` matches this SPEC
