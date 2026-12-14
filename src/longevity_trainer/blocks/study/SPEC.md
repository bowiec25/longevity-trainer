# Block: `study`

> **In plain words:** Deal the cards to study (due and new mixed) by topic group, save each answer and its Leitner box, and summarise progress per group.

## Goal
Deal the cards to study (due and new mixed) by topic group, save each answer and its Leitner box, and summarise progress per group.

**Since ADR 0020 the quiz deals with `weights`:** a random draw from every card, often-missed ones slightly likelier; the boxes below are still saved for the stats screen. Before that: flashcards in boxes: a card you get right moves to a box you check less often; one you miss goes back to box 1 and is due again at once, mixed in with new cards and more likely to be dealt than each of them. This block is the longevity glue around quizkit's generic parts (`deck_builder` deals, `leitner` moves boxes, `progress_store` saves, `quizkit.progress` saves and counts), so `cli.py` only reads the keyboard and prints.

**Not in scope:** asking and marking questions (`quizkit.blocks.engine`, `marking`, the CLI's `play`); the box waits themselves (quizkit's `DEFAULT_RULE`: 0, 1, 3, 7, 21 days; `RULE` reuses them, ADR 0017).

## Kind
**script.** Dealing, saving and counting can all be checked in code (ADR 0002).

## Inputs
| Input | Type | Plain meaning |
|---|---|---|
| `cards` | `list[LongevityCard]` | The bank (from `card_bank.load_cards`) |
| `n` | `int` | How many cards to deal (at least 1) |
| `topic` | `str \| Sequence[str] \| None` | Only cards whose topic contains this text, ignoring case (e.g. `"hallmarks"`, `"rapa"`). Several texts (a list or tuple, e.g. `("hallmarks", "metformin")`, from the web page's multi-pick) = cards matching **any** of them. Blank texts in a list are ignored. `None`, `""` or an empty list = all (user, 2026-11-14: pick several topics at once) |
| `schedule` | `dict[str, datetime] \| None` | When each answered card is next due (from `schedule(store)`); `None` = no progress (shuffled) |
| `now` | `datetime \| None` | The time to compare due dates with (timezone-aware; default: now, UTC) |
| `seed` | `int \| None` | Same seed → same order (tests) |
| `practise` | `bool` | Also deal cards that aren't due yet (a review the caller doesn't save; default `False`) |
| `weights` | `dict[str, float] \| None` | The quiz's draw (ADR 0020): card id → how likely it is (missing = 1; from `miss_weights(store)`). Given, `deal` draws from every matching card and ignores `schedule`, `now`, `practise` and `learning` (default `None`: the older due/new deal below) |
| `avoid` | `Collection[str]` | Card ids to hold back (the last round's): dealt only if the others don't fill `n`, and after them (default none) |
| `store` | `quizkit.blocks.progress_store.ProgressStore \| None` | Where progress is saved; `None` for `stats_lines` = nothing saved yet |

**How it's called** (importable from `longevity_trainer.blocks.study`):
```python
store = ProgressStore(PROGRESS_FILE)
cards = deal(load_cards(), 10, topic="hallmarks", schedule=schedule(store))
play(cards, on_answer=Saver(store))  # the CLI's quiz loop
for line in stats_lines(load_cards(), store, datetime.now(UTC)):
    print(line)
```

## Outputs
| Output | Type | Plain meaning |
|---|---|---|
| `SKILL` | `str` | `"recall"`: the one skill every card practises, so each card has one Leitner box |
| `group_of(topic)` | `str` | A topic's group: the text before the first `:`, stripped (`"hallmarks: dysbiosis"` → `"hallmarks"`; `"rapamycin"` → `"rapamycin"`) |
| `deal(cards, n, topic=None, schedule=None, now=None, seed=None, practise=False, avoid=())` | `list[LongevityCard]` | Up to `n` cards, no card twice, through quizkit's `build_deck`. Cards whose id is in `avoid` (the last round's, ADR 0014) are dealt only if the others don't fill `n`, and then after them (dealt the same way among themselves). With a schedule: **due** and **new** cards (not in the schedule) **mixed** in a weighted random draw, each due card `DUE_WEIGHT` (2) times as likely as a new one (ADR 0013), so a round isn't only the cards you missed; cards **not due yet are left out**, so a quiz never fills up with them (answering one early would move it up a box early and break the spacing). `practise=True` also deals not-due cards after those (soonest first), for a review the caller doesn't save. Without a schedule: shuffled, all cards. No card matches `topic` (or nothing is due or new) → `[]` (the caller says why) |
| `DUE_WEIGHT` | `float` | How many times likelier a due card is to be dealt than a new one: 2 (was 5; lowered 2026-12-06 because easy mode's small pool made rounds about 45% repeats, ADR 0014) |
| `next_due(cards, schedule, topic=None)` | `datetime \| None` | The soonest due time among the matching cards in the schedule (for "nothing due; next card due …"); `None` if none of them is in the schedule |
| `groups(cards)` | `list[str]` | The distinct groups (`group_of` each topic), sorted: what to list when a `--topic` matches nothing |
| `schedule(store)` | `dict[str, datetime]` | Card id → next due time, for the `SKILL` boxes in `store` |
| `Saver(store, now=..., warn=print)` | callable | Called with each finally-marked `Attempt`: saves the answer and the card's new box with quizkit's `save_attempt` (skill `SKILL`, time `now()`). Right: box up (a new card answered right goes to box 1, a second right to box 2; ADR 0017); wrong: box 1, due again at once. Attributes: `saved` (answers saved), `unsaved` (answers that couldn't be saved). **`overrule(card_id)`** ("I was right", ADR 0014): the answer this Saver last saved for `card_id` becomes right: its box is worked out again from the note **before** that answer, as if it had been right (`leitner.next_box`, time = that answer's time), and saved with the store's `overrule_last`. Returns `True` when done; `False` (nothing changed) if this Saver saved no answer for that card (or saving it failed), or it was right, nobody could check it (`not_checked`: its box was left alone on purpose), or it was already overruled. A progress-file problem → `ProgressFileError` passed on (the caller shows it) |
| `stats_lines(cards, store, now)` | `list[str]` | The stats screen. With `store=None`: `"<N> cards, all new (no progress saved yet):"` and one `"  <group>: <k> cards"` line per group (sorted). With a store: one line per group, `"  <group>: <k> cards · new <x> · box 1: <a> · box 2: <b> … · due now: <d>"` (only boxes in use), then `"All: …"` in the same shape for every card, `"Last 7 days: <right> / <answered> right"`, and, if any, `"Most missed:"` and up to 5 lines `"<times>× <question>"` (most first). Counts come from quizkit's `skill_stats` |

**Revised (2026-12-11, ADR 0020): the quiz draws from every card.** User: "next card should be randomly selected from all cards but the randomness should have slight skew to ones we frequently get wrong (slight)". `deal(..., weights=...)` draws up to `n` cards at random from **every** card matching `topic` (answered right, not due, new: all of them), no card twice (a repeated id counts once, first copy wins), each card as likely as its weight (missing = 1; a weighted draw without replacement, key = u^(1/weight)); a weight that isn't above 0 → `ValueError`. Cards in `avoid` come after the others, only if needed. `schedule`, `now`, `practise` and `learning` are ignored then. **`miss_weights(store) -> dict[str, float]`** (exported): for each answered card, `min(MAX_WEIGHT, 1 + MISS_STEP × max(0, wrong − right))` from its box note, with `MISS_STEP` = 0.25 and `MAX_WEIGHT` = 1.5 (both exported; was 2.0 until ADR 0021): missed once and never right → 1.25; 2 or more net misses → 1.5; right at least as often as wrong → 1. `quiz_round.setup` passes `weights=miss_weights(store)` (empty with no progress file). The Saver, boxes and stats are unchanged (boxes no longer decide what's dealt). The paragraphs below describe `deal` without `weights`.

**Revised (2026-12-06, ADR 0017):** `RULE` (exported) is quizkit's `LeitnerRule` with `DEFAULT_RULE`'s waits and `new_right_box=1`: a new card answered right goes to box 1 (no wait, due again at once; the last round's cards still sit out the next round), and only a second right answer moves it to box 2. The saver passes `rule=RULE` to `save_attempt` and `overrule` uses `RULE` too (an overruled new card lands in box 1). Wrong still means box 1; boxes already saved are left as they are. **Learning places:** `learning(store) -> list[str]` (exported) = the card ids in box 1, most recently answered first (box 1's due time = when it was answered). `deal(..., learning=())` first deals up to `LEARNING_SLOTS` (exported, 2) cards that are in `learning`, due (or any, with `practise`), matching `topic` and not in `avoid`, in `learning`'s order; then fills the rest of `n` as before (due and new mixed) from the other cards; when `learning` was given, that list is shuffled (seeded); then the held (`avoid`) cards. A card missed and then answered right goes to box 2 as before (standard Leitner: it has now seen the answer). `n < 1` still raises `ValueError`. Without `learning`, nothing changes. `quiz_round.setup` passes `learning(store)` (empty with no progress file).

## Tools
- `quizkit.blocks.deck_builder.build_deck` (with a one-mode `Mode(name="recall", show=["question"], skill=SKILL)` only to choose the order; the CLI builds each card's own question)
- `quizkit.blocks.progress_store`: `ProgressStore`, `ProgressFileError`
- `quizkit.progress`: `save_attempt`, `skill_stats`
- `longevity_trainer.blocks.card_bank.LongevityCard`

## Failure modes
| Situation | What it does |
|---|---|
| `n < 1` | `deal` raises `ValueError` |
| No card matches `topic` | `deal` returns `[]` |
| A schedule entry for a card not in `cards` | Ignored |
| Saving fails mid-quiz (`ProgressFileError`: the file is busy, too new, not a database) | `Saver` counts it in `unsaved`, calls `warn` the first time only (`"progress not saved: <reason>. The quiz goes on; later answers are still tried."`), and tries again on the next answer (a busy file is often free a moment later); it never raises |
| `now` without a timezone | `ValueError` (from quizkit) |

The CLI (not this block) turns a `ProgressFileError` (opening the store, or reading it for the schedule or stats) into one line and exit 1. It creates the progress file only once a quiz is about to start (a mistyped `--topic` creates nothing), opens none for `--no-save`, `--practise`, or `stats` with no file yet. An answer left unmarked because you quit at the "count it as right?" prompt isn't saved.

## How to test
Automatic tests in `tests/blocks/test_study.py` with real bank cards or small `LongevityCard`s made in the test, and a `ProgressStore` in a temp folder:
- **group_of:** `"hallmarks: dysbiosis"` → `"hallmarks"`, `"rapamycin"` → `"rapamycin"`, `"  sleep :  naps"` → `"sleep"`
- **deal:** due and new cards mixed (with a fixed `seed`, every due and new card dealt when `n` is big enough; over many seeds a new card is sometimes dealt before a due one, and a due card is in a round more often than a new one), and **not-due cards left out** (even when that gives fewer than `n`), with a fixed `now` and `seed`; with `practise=True` the not-due cards come after (soonest first); everything not due and nothing new → `[]`; without a schedule all cards can be dealt; `n` limits and no repeats; `topic` is case-insensitive and matches part of a topic (`"HALLMARKS"` picks every `hallmarks: …` card); a list of two topics deals cards from both and none from others; an empty list deals from all; a list where nothing matches → `[]`; blank texts in a list are ignored (`["", "rapa"]` deals only rapamycin cards, `[""]` deals from all; `next_due` likewise); no match → `[]`; `n=0` → `ValueError`; returns the `LongevityCard`s (receipts intact); same seed → same order
- **schedule:** after saving, has the card ids and their due times
- **next_due:** the soonest due among matching cards; `topic` narrows it (a list too: the soonest among cards matching any); no matching card in the schedule → `None`
- **groups:** the four writer `hallmarks: …` sections and the hand-made `hallmarks: …` cards give one `hallmarks`; sorted, no repeats
- **Saver:** right on a new card → box 1, due at once (a second right → box 2); wrong → box 1 and due == the saved time; `saved` counts; the store's answers have skill `"recall"`; a store whose `record` raises `ProgressFileError` → `warn` called once with "progress not saved", `unsaved` 1; a second failing call doesn't raise or warn again (`unsaved` 2); if `record` works again on a third call, that answer is saved (`saved` 1)
- **avoid:** with enough other cards, no `avoid` card is dealt; with too few, the others come first and `avoid` cards fill the rest; `avoid` ids not in the bank are ignored; same seed → same order
- **Two rights (ADR 0017):** a second right → box 2, due a day later; wrong after a first right → box 1, due now; a card already in box 3 answered right → box 4.
- **Learning places:** with many new cards and 3 due box-1 cards, a round of 10 holds the 2 most recently answered for any seed, not always first; one in `avoid` isn't given a place; one not due isn't dealt (unless `practise`); `n=1` → one learning card.
- **Saver.overrule:** after a wrong answer on a card in box 3, `overrule` → `True`, the store's latest answer is right with `decided_by` "self", and the box is 4 (as if right; a new card → box 1), `right`/`wrong` counts as if it had been right; a second `overrule` → `False`; a card this Saver never saved, or saved right → `False`, nothing changed; a store error → `ProgressFileError`
- **A missed card comes back:** save a wrong answer, then `deal` with `schedule(store)` and `n` covering the bank deals it
- **stats_lines:** with `None`: the total and one line per group (the four writer `hallmarks: …` sections and the hand-made ones count under one `hallmarks` line); with a store after one right and one wrong answer on new cards: `box 1: 2`, `due now: 2`, `1 / 2 right`, and the missed card's question under "Most missed"
- **Weighted draw (ADR 0020):** `MISS_STEP` 0.25, `MAX_WEIGHT` 1.5 (ADR 0021); `miss_weights` of an empty store is `{}`; box notes (right, wrong) (0, 1) → 1.25, (1, 4) → 1.5, (0, 9) → 1.5, (3, 1) → 1; with `weights={}` every card is dealt even when none is due; over many seeds a card of weight 2 turns up clearly more often than one of weight 1, which still turns up; an `avoid` card comes last; `topic` (case-insensitive) and `n` limit it, same seed → same order, no match → `[]`, `n=0` → `ValueError`; a weight of 0 → `ValueError`; the same card twice in `cards` is dealt once
- **Contract test:** folder parts exist and `BLOCK_SPEC` matches this SPEC
