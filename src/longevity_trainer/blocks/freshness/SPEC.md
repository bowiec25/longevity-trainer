# Block: `freshness`

> **In plain words:** a dated card ("As of December 2026, ...") goes stale. This block lists the dated cards old enough to re-check, and any dated card on a topic that isn't dated (a mistake). Like a fridge check: what's past its date, and what shouldn't be in here at all.

## Goal
Find dated cards (ADR 0018) whose `as_of` month is at least N months before today, so they get re-checked or retired, and dated cards on topics the topic map doesn't mark dated. It only lists; it never changes or deletes a card.

## Kind
script. Comparing months and looking up a flag needs no judgment (ADR 0002).

## Inputs
| Input | Type | Plain meaning |
|---|---|---|
| `cards` | `list[LongevityCard]` | The bank (`card_bank.load_cards()`); undated cards (`as_of is None`) are ignored |
| `today` | `datetime.date` | Today's date (passed in, so tests can fix it) |
| `months` | `int`, default `6` | How old (in whole months) a card must be to count as stale; must be `>= 0`, else `ValueError` |
| `topics` | `list[topic_map.Topic]` | The topic map (`topic_map.load_topic_map()`), to know which topics are dated |

## Outputs
| Output | Type | Plain meaning |
|---|---|---|
| `STALE_AFTER_MONTHS` | `int` | `6`, the default |
| `age_in_months(as_of, today)` | `int` | Whole months from the `as_of` month to today's month: `(today.year*12 + today.month) - (year*12 + month)`; e.g. `"2026-12"` on 2027-06-01 is 6, on 2026-12-31 is 0. Can be negative (a date in the future) |
| `stale_cards(cards, today, months=6)` | `list[LongevityCard]` | Dated cards with `age_in_months >= months`, oldest first, then by id. `months=0` gives every dated card not in the future |
| `misdated_cards(cards, topics)` | `list[LongevityCard]` | Dated cards whose topic is not dated (`topic_map.is_dated(card.topic, topics)` is False), in bank order |
| `freshness_lines(cards, topics, today, months=6)` | `list[str]` | The report. First, one line per stale card: `"<id> (as of <Month YYYY>, <n> months): <question>"`; then one line per misdated card: `"<id>: dated, but topic <topic> isn't dated (ADR 0018)"`; last, a summary: `"<s> of <d> dated cards are <months>+ months old; <m> on topics that aren't dated"` (d = all dated cards). With no dated cards, only the summary (`"0 of 0 ..."`) |

The CLI command `longevity stale [--months N]` prints `freshness_lines` for today and exits 1 if any card is misdated (a real mistake), else 0 (stale cards are a to-do, not an error). `--months` below 0 is a parser error. If the bank or topic map can't be read, it prints the first line of the error and exits 1. Stale lines follow `stale_cards` order. After `write-cards` keeps dated cards, the CLI notes (never fails) when the source record has no `published` month (cards dated by the download month) and when any kept card is already `STALE_AFTER_MONTHS`+ old (`write_dated_notes` in cli.py); an unreadable or non-object record skips the published note.

## Tools
`card_bank` (`LongevityCard`, `month_name`), `topic_map` (`is_dated`, `Topic`). No Claude, no network.

## Failure modes
| What goes wrong | What happens |
|---|---|
| `months < 0` | `ValueError` naming the value |
| A card dated in the future (negative age) | Never stale; still checked for its topic |
| A card's topic isn't in the map | `is_dated` is False, so a dated card there is misdated |

## How to test
`tests/blocks/test_freshness.py`: ages across a year boundary; the `months` edge (exactly N is stale, N-1 isn't); `months=0`; future dates; undated cards ignored; ordering; misdated by an unknown or undated topic; the exact report lines and summary; `months < 0` raises. CLI: `stale` exit codes (0 with only stale cards, 1 with a misdated card) and `--months`.
