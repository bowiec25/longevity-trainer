"""Tests for the freshness block: the contract (ID card + SPEC.md) and the behaviour.

Written from SPEC.md alone (test-first). The block is reached through the module
(`block.stale_cards`, ...) so each test fails on its own until the code exists.
"""

import json
from datetime import date
from pathlib import Path

import pytest

import longevity_trainer.blocks.freshness as block
from longevity_trainer.blocks.card_bank import LongevityCard, month_name
from longevity_trainer.blocks.topic_map import AREAS, Topic
from quizkit.blocks.base import missing_spec_sections, spec_section
from quizkit.blocks.receipts import Receipt

SPEC_MD = Path(block.__file__).parent / "SPEC.md"


# Contract


def test_block_spec_matches():
    assert block.BLOCK_SPEC.name == "freshness"
    assert block.BLOCK_SPEC.kind == "script"


def test_spec_md_has_every_section():
    assert missing_spec_sections(SPEC_MD) == []


def test_inputs_and_outputs_match_spec():
    """The code's ID card (BLOCK_SPEC) and the job description (SPEC.md) agree."""
    for field, section in [("inputs", "Inputs"), ("outputs", "Outputs")]:
        listed = getattr(block.BLOCK_SPEC, field)
        text = spec_section(SPEC_MD, section)
        for item in listed:
            assert item in text, (
                f"BLOCK_SPEC.{field} has {item!r}, not in SPEC.md {section}"
            )
        if "TODO" not in text:  # once the SPEC section is filled in...
            assert listed, (
                f"SPEC.md {section} is filled in: copy it into BLOCK_SPEC.{field}"
            )


def test_block_spec_lists_every_spec_input_and_output():
    assert set(block.BLOCK_SPEC.inputs) == {"cards", "today", "months", "topics"}
    assert set(block.BLOCK_SPEC.outputs) == {
        "STALE_AFTER_MONTHS",
        "age_in_months",
        "stale_cards",
        "misdated_cards",
        "freshness_lines",
    }
    for name in block.BLOCK_SPEC.outputs:
        assert hasattr(block, name), name


# Helpers

DATED_TOPIC = "longevity-companies"
PLAIN_TOPIC = "rapamycin"


def topics() -> list[Topic]:
    common = {"group": "g", "area": AREAS[0], "status": "v1", "priority": "core"}
    return [
        Topic(id=DATED_TOPIC, topic="Longevity companies", dated=True, **common),
        Topic(id=PLAIN_TOPIC, topic="Rapamycin", **common),
    ]


def make_card(id="c1", as_of=None, topic=DATED_TOPIC) -> LongevityCard:
    body = "which company leads the field?"
    question = f"As of {month_name(as_of)}, {body}" if as_of else f"Which drug is {id}?"
    return LongevityCard(
        id=id,
        kind="fact",
        topic=topic,
        question=question,
        answers=["acme"],
        receipt=Receipt(
            source="s", quote="acme leads the longevity field today", page=1
        ),
        as_of=as_of,
    )


def ids(cards) -> list[str]:
    return [c.id for c in cards]


# STALE_AFTER_MONTHS


def test_default_is_six_months():
    assert block.STALE_AFTER_MONTHS == 6


# age_in_months


@pytest.mark.parametrize(
    "as_of, today, age",
    [
        ("2026-12", date(2027, 6, 1), 6),
        ("2026-12", date(2026, 12, 31), 0),
        ("2026-12", date(2026, 12, 1), 0),
        ("2026-11", date(2027, 1, 1), 2),  # across a year boundary
        ("2025-03", date(2027, 2, 15), 23),
        ("2027-01", date(2026, 12, 31), -1),  # future: negative
        ("2028-12", date(2026, 12, 7), -24),
    ],
)
def test_age_in_months_whole_months(as_of, today, age):
    assert block.age_in_months(as_of, today) == age


# stale_cards

TODAY = date(2026, 12, 7)


def test_exactly_n_months_is_stale_n_minus_one_is_not():
    six = make_card("six", "2026-06")  # 6 months before December 2026
    five = make_card("five", "2026-07")
    assert ids(block.stale_cards([six, five], TODAY, months=6)) == ["six"]


def test_default_months_is_six():
    six = make_card("six", "2026-06")
    five = make_card("five", "2026-07")
    assert ids(block.stale_cards([six, five], TODAY)) == ["six"]


def test_stale_across_a_year_boundary():
    card = make_card("old", "2026-11")
    assert ids(block.stale_cards([card], date(2027, 1, 3), months=2)) == ["old"]
    assert block.stale_cards([card], date(2027, 1, 3), months=3) == []


def test_months_zero_gives_every_dated_card_not_in_the_future():
    cards = [
        make_card("now", "2026-12"),
        make_card("past", "2025-01"),
        make_card("future", "2027-01"),
        make_card("plain", None, PLAIN_TOPIC),
    ]
    assert ids(block.stale_cards(cards, TODAY, months=0)) == ["past", "now"]


def test_future_card_is_never_stale():
    future = make_card("future", "2030-05")
    assert block.stale_cards([future], TODAY, months=0) == []


def test_undated_cards_are_ignored():
    plain = make_card("plain", None, PLAIN_TOPIC)
    assert block.stale_cards([plain], TODAY, months=0) == []


def test_stale_cards_oldest_first_then_by_id():
    cards = [
        make_card("b", "2025-01"),
        make_card("z", "2024-06"),
        make_card("a", "2025-01"),
        make_card("m", "2026-01"),
    ]
    assert ids(block.stale_cards(cards, TODAY)) == ["z", "a", "b", "m"]


def test_stale_cards_returns_the_card_objects():
    card = make_card("old", "2020-01")
    assert block.stale_cards([card], TODAY) == [card]


@pytest.mark.parametrize("months", [-1, -12])
def test_negative_months_raises_naming_the_value(months):
    with pytest.raises(ValueError, match=str(months)):
        block.stale_cards([make_card("old", "2020-01")], TODAY, months=months)


@pytest.mark.parametrize("months", [-1, -7])
def test_freshness_lines_negative_months_raises(months):
    with pytest.raises(ValueError, match=str(months)):
        block.freshness_lines([], topics(), TODAY, months=months)


def test_stale_cards_does_not_change_the_list():
    cards = [make_card("b", "2025-01"), make_card("a", "2024-01")]
    before = list(cards)
    block.stale_cards(cards, TODAY)
    assert cards == before


# misdated_cards


def test_dated_card_on_dated_topic_is_fine():
    assert block.misdated_cards([make_card("ok", "2026-12")], topics()) == []


def test_dated_card_on_undated_topic_is_misdated():
    bad = make_card("bad", "2026-12", PLAIN_TOPIC)
    assert block.misdated_cards([bad], topics()) == [bad]


def test_dated_card_on_unknown_topic_is_misdated():
    bad = make_card("lost", "2026-12", "gardening")
    assert ids(block.misdated_cards([bad], topics())) == ["lost"]


def test_undated_card_on_any_topic_is_not_misdated():
    cards = [
        make_card("p1", None, PLAIN_TOPIC),
        make_card("p2", None, DATED_TOPIC),
        make_card("p3", None, "gardening"),
    ]
    assert block.misdated_cards(cards, topics()) == []


def test_future_dated_card_is_still_checked_for_its_topic():
    bad = make_card("future", "2030-01", PLAIN_TOPIC)
    assert ids(block.misdated_cards([bad], topics())) == ["future"]


def test_misdated_cards_in_bank_order():
    cards = [
        make_card("z", "2026-01", PLAIN_TOPIC),
        make_card("ok", "2026-01"),
        make_card("a", "2020-01", "gardening"),
        make_card("m", "2025-01", PLAIN_TOPIC),
    ]
    assert ids(block.misdated_cards(cards, topics())) == ["z", "a", "m"]


# freshness_lines


def stale_line(card, age):
    return f"{card.id} (as of {month_name(card.as_of)}, {age} months): {card.question}"


def misdated_line(card):
    return f"{card.id}: dated, but topic {card.topic} isn't dated (ADR 0018)"


def test_no_dated_cards_only_the_summary():
    cards = [make_card("plain", None, PLAIN_TOPIC)]
    assert block.freshness_lines(cards, topics(), TODAY) == [
        "0 of 0 dated cards are 6+ months old; 0 on topics that aren't dated"
    ]


def test_empty_bank_only_the_summary():
    assert block.freshness_lines([], topics(), TODAY, months=3) == [
        "0 of 0 dated cards are 3+ months old; 0 on topics that aren't dated"
    ]


def test_report_lines_stale_then_misdated_then_summary():
    old = make_card("old", "2025-12")  # 12 months
    older = make_card("older", "2024-12")  # 24 months
    fresh = make_card("fresh", "2026-11")  # 1 month: not stale
    bad = make_card("bad", "2026-10", PLAIN_TOPIC)  # 2 months, misdated
    plain = make_card("plain", None, PLAIN_TOPIC)
    cards = [old, plain, bad, fresh, older]
    assert block.freshness_lines(cards, topics(), TODAY) == [
        stale_line(older, 24),
        stale_line(old, 12),
        misdated_line(bad),
        "2 of 4 dated cards are 6+ months old; 1 on topics that aren't dated",
    ]


def test_exact_stale_line_text():
    card = make_card("co-lead", "2026-06")
    lines = block.freshness_lines([card], topics(), TODAY)
    assert lines[0] == (
        "co-lead (as of June 2026, 6 months): "
        "As of June 2026, which company leads the field?"
    )


def test_exact_misdated_line_text():
    card = make_card("rapa-co", "2026-12", PLAIN_TOPIC)
    lines = block.freshness_lines([card], topics(), TODAY)
    assert lines == [
        "rapa-co: dated, but topic rapamycin isn't dated (ADR 0018)",
        "0 of 1 dated cards are 6+ months old; 1 on topics that aren't dated",
    ]


def test_card_both_stale_and_misdated_shows_in_both():
    card = make_card("both", "2020-12", "gardening")
    assert block.freshness_lines([card], topics(), TODAY) == [
        stale_line(card, 72),
        misdated_line(card),
        "1 of 1 dated cards are 6+ months old; 1 on topics that aren't dated",
    ]


def test_report_months_changes_the_stale_set_and_summary():
    cards = [make_card("a", "2026-10"), make_card("b", "2026-12")]
    assert block.freshness_lines(cards, topics(), TODAY, months=2) == [
        stale_line(cards[0], 2),
        "1 of 2 dated cards are 2+ months old; 0 on topics that aren't dated",
    ]
    assert block.freshness_lines(cards, topics(), TODAY, months=0) == [
        stale_line(cards[0], 2),
        stale_line(cards[1], 0),
        "2 of 2 dated cards are 0+ months old; 0 on topics that aren't dated",
    ]


def test_future_card_counts_as_dated_but_not_stale():
    future = make_card("future", "2027-03")
    assert block.freshness_lines([future], topics(), TODAY, months=0) == [
        "0 of 1 dated cards are 0+ months old; 0 on topics that aren't dated"
    ]


# CLI: `longevity stale [--months N]` (uses today's date)


@pytest.fixture
def stale_cli(monkeypatch):
    """Point the CLI at hand-made cards and topics; returns (cli, set_cards)."""
    from longevity_trainer import cli

    bank: list[LongevityCard] = []
    monkeypatch.setattr(cli, "load_cards", lambda *a, **k: list(bank))
    monkeypatch.setattr(cli, "load_topic_map", lambda *a, **k: topics())

    def set_cards(cards):
        bank[:] = cards

    return cli, set_cards


def run_stale(cli, capsys, *args):
    code = cli.main(["stale", *args])
    return code, capsys.readouterr().out.splitlines()


def test_cli_stale_with_only_stale_cards_exits_0(stale_cli, capsys):
    cli, set_cards = stale_cli
    cards = [make_card("old", "2000-01"), make_card("plain", None, PLAIN_TOPIC)]
    set_cards(cards)
    code, out = run_stale(cli, capsys)
    assert code == 0
    assert out == block.freshness_lines(cards, topics(), date.today())
    assert out[0].startswith("old (as of January 2000, ")
    assert out[-1] == (
        "1 of 1 dated cards are 6+ months old; 0 on topics that aren't dated"
    )


def test_cli_stale_with_a_misdated_card_exits_1(stale_cli, capsys):
    cli, set_cards = stale_cli
    bad = make_card("bad", "2999-01", PLAIN_TOPIC)  # future: misdated, not stale
    set_cards([bad])
    code, out = run_stale(cli, capsys)
    assert code == 1
    assert out == [
        misdated_line(bad),
        "0 of 1 dated cards are 6+ months old; 1 on topics that aren't dated",
    ]


def test_cli_stale_with_nothing_dated_exits_0(stale_cli, capsys):
    cli, set_cards = stale_cli
    set_cards([make_card("plain", None, PLAIN_TOPIC)])
    code, out = run_stale(cli, capsys)
    assert code == 0
    assert out == [
        "0 of 0 dated cards are 6+ months old; 0 on topics that aren't dated"
    ]


def test_cli_stale_months_option(stale_cli, capsys):
    cli, set_cards = stale_cli
    cards = [make_card("old", "2000-01"), make_card("future", "2999-01")]
    set_cards(cards)
    code, out = run_stale(cli, capsys, "--months", "0")
    assert code == 0
    assert out == block.freshness_lines(cards, topics(), date.today(), months=0)
    assert out[-1] == (
        "1 of 2 dated cards are 0+ months old; 0 on topics that aren't dated"
    )


def test_cli_stale_large_months_lists_nothing_stale(stale_cli, capsys):
    cli, set_cards = stale_cli
    set_cards([make_card("old", "2000-01")])
    code, out = run_stale(cli, capsys, "--months", "100000")
    assert code == 0
    assert out == [
        "0 of 1 dated cards are 100000+ months old; 0 on topics that aren't dated"
    ]


def test_cli_stale_negative_months_is_a_parser_error(stale_cli):
    cli, _ = stale_cli
    with pytest.raises(SystemExit) as exc:
        cli.main(["stale", "--months", "-1"])
    assert exc.value.code != 0


def raise_bad(*_a, **_k):
    raise ValueError("bad\nmore")


@pytest.mark.parametrize("loader", ["load_cards", "load_topic_map"])
def test_cli_stale_unreadable_bank_or_map_prints_first_line_exits_1(
    stale_cli, capsys, monkeypatch, loader
):
    cli, _ = stale_cli
    monkeypatch.setattr(cli, loader, raise_bad)
    code = cli.main(["stale"])
    captured = capsys.readouterr()
    assert code == 1
    assert (captured.out + captured.err).splitlines() == ["bad"]


# CLI: write_dated_notes (notes after write-cards keeps dated cards; never fails)

NOTE_SOURCE = "src-1"
NOTE_TODAY = date(2026, 12, 7)


@pytest.fixture
def notes_env(tmp_path, monkeypatch):
    """Point cli.SOURCES_DIR at tmp; returns (cli, write_record, run)."""
    from longevity_trainer import cli

    monkeypatch.setattr(cli, "SOURCES_DIR", tmp_path)

    def write_record(record=None, raw=None):
        path = tmp_path / f"{NOTE_SOURCE}.json"
        path.write_text(raw if raw is not None else json.dumps(record), "utf-8")

    def run(kept, today=NOTE_TODAY):
        lines: list[str] = []
        cli.write_dated_notes(kept, NOTE_SOURCE, lines.append, today=today)
        return lines

    return cli, write_record, run


def published_notes(lines):
    return [n for n in lines if "published" in n.lower()]


def test_notes_no_published_key_writes_a_published_note(notes_env):
    _, write_record, run = notes_env
    write_record({"id": NOTE_SOURCE, "retrieved": "2026-12-07"})
    lines = run([make_card("c1", as_of="2026-12")])
    assert len(published_notes(lines)) == 1
    assert all(n.startswith("note:") for n in lines)


def test_notes_with_published_and_fresh_cards_writes_nothing(notes_env):
    _, write_record, run = notes_env
    write_record({"id": NOTE_SOURCE, "retrieved": "2026-12-07", "published": "2026-11"})
    assert run([make_card("c1", as_of="2026-11")]) == []


def test_notes_stale_kept_cards_write_a_note_with_the_count(notes_env):
    _, write_record, run = notes_env
    write_record({"id": NOTE_SOURCE, "retrieved": "2026-12-07", "published": "2026-01"})
    old = "2026-06"  # exactly STALE_AFTER_MONTHS (6) before 2026-12
    assert block.STALE_AFTER_MONTHS == 6
    kept = [make_card("c1", as_of=old), make_card("c2", as_of=old)]
    lines = run(kept)
    assert len(lines) == 1
    assert lines[0].startswith("note:")
    assert "2" in lines[0]
    assert published_notes(lines) == []


def test_notes_one_month_short_of_stale_writes_nothing(notes_env):
    _, write_record, run = notes_env
    write_record({"id": NOTE_SOURCE, "retrieved": "2026-12-07", "published": "2026-07"})
    assert run([make_card("c1", as_of="2026-07")]) == []


def test_notes_both_missing_published_and_stale(notes_env):
    _, write_record, run = notes_env
    write_record({"id": NOTE_SOURCE, "retrieved": "2026-12-07"})
    lines = run([make_card("c1", as_of="2025-01")])
    assert len(lines) == 2
    assert all(n.startswith("note:") for n in lines)
    assert len(published_notes(lines)) == 1


def test_notes_nothing_when_no_kept_card_is_dated(notes_env):
    _, write_record, run = notes_env
    write_record({"id": NOTE_SOURCE, "retrieved": "2026-12-07"})
    assert run([make_card("c1"), make_card("c2", topic=PLAIN_TOPIC)]) == []
    assert run([]) == []


@pytest.mark.parametrize("raw", [None, "{not json", "[1, 2]"])
def test_notes_unreadable_record_skips_published_note_never_raises(notes_env, raw):
    _, write_record, run = notes_env
    if raw is not None:
        write_record(raw=raw)
    # fresh card: no stale note either, so nothing at all
    assert published_notes(run([make_card("c1", as_of="2026-12")])) == []
    # stale card: the stale note still comes
    lines = run([make_card("c1", as_of="2025-01")])
    assert published_notes(lines) == []
    assert len(lines) == 1 and lines[0].startswith("note:")


def test_notes_today_defaults_to_now(notes_env):
    """With today omitted it still runs (uses the real date) without raising."""
    cli, write_record, _ = notes_env
    write_record({"id": NOTE_SOURCE, "retrieved": "2026-12-07", "published": "2026-12"})
    lines: list[str] = []
    cli.write_dated_notes([make_card("c1", as_of="2000-01")], NOTE_SOURCE, lines.append)
    assert len(lines) == 1 and lines[0].startswith("note:")
