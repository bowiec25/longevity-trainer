"""Tests for the study block: its contract (ID card + SPEC.md) and its behaviour.

The behaviour tests were written from SPEC.md "How to test", before the code.
"""

import itertools
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

import longevity_trainer.blocks.study as block
from longevity_trainer.blocks.card_bank import ROOT, load_cards
from longevity_trainer.blocks.study import (
    DUE_WEIGHT,
    LEARNING_SLOTS,
    MAX_WEIGHT,
    MISS_STEP,
    RULE,
    SKILL,
    Saver,
    deal,
    group_of,
    learning,
    miss_weights,
    schedule,
    stats_lines,
)
from quizkit.blocks.base import missing_spec_sections, spec_section
from quizkit.blocks.engine import Attempt, QuizSession
from quizkit.blocks.leitner import DEFAULT_RULE, LeitnerRule
from quizkit.blocks.progress_store import (
    AnswerRecord,
    BoxState,
    ProgressFileError,
    ProgressStore,
)
from quizkit.models import Verdict
from quizkit.modes import Mode, build_question

SPEC_MD = Path(block.__file__).parent / "SPEC.md"
NOW = datetime(2026, 11, 12, 9, 0, tzinfo=UTC)
RIGHT_ID, WRONG_ID = "hm-telomeres-name", "hm-dysbiosis-name"


# --- contract --------------------------------------------------------------------


def test_block_spec_matches():
    assert block.BLOCK_SPEC.name == "study"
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


@pytest.mark.parametrize(
    "name",
    [
        "practise",
        "next_due",
        "groups",
        "DUE_WEIGHT",
        "RULE",
        "LEARNING_SLOTS",
        "learning",
        "miss_weights",
        "MISS_STEP",
        "MAX_WEIGHT",
    ],
)
def test_block_spec_lists_the_new_spec_items(name):
    """BLOCK_SPEC was updated with the SPEC's new input and outputs."""
    listed = [*block.BLOCK_SPEC.inputs, *block.BLOCK_SPEC.outputs]
    assert any(name in item for item in listed), f"{name!r} not in BLOCK_SPEC"


# --- helpers ---------------------------------------------------------------------


def card(card_id):
    # the live bank first (stats read live text); frozen copies of cut cards after
    frozen = load_cards(ROOT / "tests" / "data" / "frozen_cards")
    return next(c for c in [*load_cards(), *frozen] if c.id == card_id)


def attempt(c, typed):
    """A real, finally-marked Attempt for one card (no judge)."""
    question = build_question(c.to_quizkit(), Mode(name=c.kind, show=["question"]))
    return QuizSession([question]).answer(typed)


@pytest.fixture
def store(tmp_path):
    return ProgressStore(tmp_path / "progress.db", busy_seconds=0.1)


def answer_right_and_wrong(store):
    """Save one right answer (new card) and one wrong one, both at NOW."""
    saver = Saver(store, now=lambda: NOW, warn=lambda _m: None)
    saver(attempt(card(RIGHT_ID), "telomere attrition"))
    saver(attempt(card(WRONG_ID), "no idea"))
    return saver


# --- SKILL and group_of ----------------------------------------------------------


def test_skill_is_recall():
    assert SKILL == "recall"


def test_due_weight_is_2():
    assert DUE_WEIGHT == 2


def test_rule_has_default_waits_and_new_right_box_1():
    """ADR 0017: RULE = quizkit's DEFAULT_RULE waits, but a new right card -> box 1."""
    assert isinstance(RULE, LeitnerRule)
    assert RULE.waits == DEFAULT_RULE.waits
    assert RULE.new_right_box == 1
    assert "RULE" in block.BLOCK_SPEC.outputs


@pytest.mark.parametrize(
    ("topic", "group"),
    [
        ("hallmarks: dysbiosis", "hallmarks"),
        ("rapamycin", "rapamycin"),
        ("  sleep :  naps", "sleep"),
    ],
)
def test_group_of_is_the_text_before_the_first_colon(topic, group):
    assert group_of(topic) == group


# --- deal ------------------------------------------------------------------------


SEEDS = range(200)


def five_cards_and_schedule():
    """a, e not due (e sooner); b due; c more overdue; d new."""
    a, b, c, d = (
        card("hm-telomeres-name"),
        card("hm-dysbiosis-name"),
        card("hm-il6-marker"),
        card("hm-telomeres-why"),
    )
    e = b.model_copy(update={"id": "extra-not-due"})
    sched = {
        a.id: NOW + timedelta(days=3),  # not due, later
        e.id: NOW + timedelta(days=1),  # not due, sooner
        b.id: NOW - timedelta(days=1),  # due, overdue by a day
        c.id: NOW - timedelta(days=5),  # due, more overdue
    }  # d is new
    return [a, b, c, d, e], sched


def test_deal_mixes_due_and_new_and_leaves_out_not_due():
    cards, sched = five_cards_and_schedule()
    _, b, c, d, _ = cards
    for seed in range(20):
        dealt = deal(cards, 5, schedule=sched, now=NOW, seed=seed)
        assert len(dealt) == 3  # fewer than n: no fill-up with not-due cards
        assert {x.id for x in dealt} == {b.id, c.id, d.id}


def test_deal_sometimes_deals_a_new_card_before_a_due_one():
    cards, sched = five_cards_and_schedule()
    _, _, _, d, _ = cards
    firsts = [deal(cards, 5, schedule=sched, now=NOW, seed=s)[0].id for s in SEEDS]
    assert d.id in firsts  # P(new first) = 1/5 per seed at DUE_WEIGHT 2
    assert any(f != d.id for f in firsts)


def test_deal_a_due_card_is_in_a_round_more_often_than_a_new_one():
    """n=1: each due card weighs DUE_WEIGHT (2), the new one 1.

    Re-margined from "> 2x" (tuned to weight 5) to "more often": at weight 2 the
    expected ratio is exactly 2x (2/5 vs 1/5), so "> 2x" would be a coin toss.
    """
    cards, sched = five_cards_and_schedule()
    _, b, c, d, _ = cards
    picks = [deal(cards, 1, schedule=sched, now=NOW, seed=s)[0].id for s in SEEDS]
    assert picks.count(b.id) > picks.count(d.id)
    assert picks.count(c.id) > picks.count(d.id)


def test_deal_practise_adds_not_due_cards_after_soonest_first():
    cards, sched = five_cards_and_schedule()
    a, b, c, d, e = cards
    for seed in range(20):
        dealt = deal(cards, 5, schedule=sched, now=NOW, seed=seed, practise=True)
        assert {x.id for x in dealt[:3]} == {b.id, c.id, d.id}
        assert [x.id for x in dealt[3:]] == [e.id, a.id]


def test_deal_practise_still_respects_n():
    cards, sched = five_cards_and_schedule()
    _, b, c, d, e = cards
    dealt = deal(cards, 4, schedule=sched, now=NOW, seed=1, practise=True)
    assert {x.id for x in dealt[:3]} == {b.id, c.id, d.id}
    assert [x.id for x in dealt[3:]] == [e.id]


def test_deal_everything_not_due_and_nothing_new_returns_empty_list():
    a, b = card("hm-telomeres-name"), card("hm-dysbiosis-name")
    sched = {a.id: NOW + timedelta(days=3), b.id: NOW + timedelta(days=1)}
    assert deal([a, b], 5, schedule=sched, now=NOW, seed=1) == []


def test_deal_practise_deals_not_due_cards_when_nothing_else_is_left():
    a, b = card("hm-telomeres-name"), card("hm-dysbiosis-name")
    sched = {a.id: NOW + timedelta(days=3), b.id: NOW + timedelta(days=1)}
    dealt = deal([a, b], 5, schedule=sched, now=NOW, seed=1, practise=True)
    assert [x.id for x in dealt] == [b.id, a.id]


def test_deal_n_limits_and_never_repeats():
    dealt = deal(load_cards(), 5, seed=3)
    assert len(dealt) == 5
    assert len({x.id for x in dealt}) == 5


def test_deal_gives_every_card_once_when_n_is_bigger_than_the_bank():
    cards = load_cards()
    dealt = deal(cards, len(cards) + 50, seed=3)
    assert sorted(x.id for x in dealt) == sorted(c.id for c in cards)


def test_deal_topic_is_case_insensitive_and_matches_part_of_a_topic():
    cards = load_cards()
    dealt = deal(cards, 1000, topic="HALLMARKS", seed=1)
    expected = {c.id for c in cards if "hallmarks" in c.topic.lower()}
    assert {x.id for x in dealt} == expected
    assert len({x.topic for x in dealt}) > 1  # every "hallmarks: ..." section


def test_deal_topic_matches_a_fragment():
    dealt = deal(load_cards(), 1000, topic="rapa", seed=1)
    assert dealt
    assert all("rapamycin" in x.topic.lower() for x in dealt)


def test_deal_no_matching_topic_returns_empty_list():
    assert deal(load_cards(), 10, topic="zzz-nothing", seed=1) == []


@pytest.mark.parametrize("make", [list, tuple])
def test_deal_several_topics_deals_from_each_and_none_from_others(make):
    """Several topic texts (list or tuple) = cards matching any of them."""
    cards = load_cards()
    dealt = deal(cards, 1000, topic=make(["METFORMIN", "senolytic"]), seed=1)
    expected = {
        c.id
        for c in cards
        if "metformin" in c.topic.lower() or "senolytic" in c.topic.lower()
    }
    assert {x.id for x in dealt} == expected
    assert any("metformin" in x.topic.lower() for x in dealt)
    assert any("senolytic" in x.topic.lower() for x in dealt)


@pytest.mark.parametrize("empty", [[], ()])
def test_deal_empty_list_of_topics_deals_from_all(empty):
    cards = load_cards()
    dealt = deal(cards, len(cards) + 50, topic=empty, seed=3)
    assert sorted(x.id for x in dealt) == sorted(c.id for c in cards)


def test_deal_list_of_topics_where_nothing_matches_returns_empty_list():
    assert deal(load_cards(), 10, topic=["zzz-nothing", "yyy-none"], seed=1) == []


def test_deal_list_with_one_unknown_topic_still_deals_the_known_one():
    cards = load_cards()
    dealt = deal(cards, 1000, topic=["zzz-nothing", "rapa"], seed=1)
    assert dealt
    assert {x.id for x in dealt} == {c.id for c in cards if "rapa" in c.topic.lower()}


def test_deal_blank_texts_in_a_list_are_ignored():
    cards = load_cards()
    dealt = deal(cards, 1000, topic=["", "rapa"], seed=1)
    assert {x.id for x in dealt} == {
        c.id for c in cards if "rapamycin" in c.topic.lower()
    }


def test_deal_list_of_only_a_blank_text_deals_from_all():
    cards = load_cards()
    dealt = deal(cards, len(cards) + 50, topic=[""], seed=3)
    assert sorted(x.id for x in dealt) == sorted(c.id for c in cards)


@pytest.mark.parametrize("n", [0, -1])
def test_deal_n_below_1_raises_value_error(n):
    with pytest.raises(ValueError):
        deal(load_cards(), n, seed=1)


def test_deal_returns_the_longevity_cards_with_receipts_intact():
    cards = {c.id: c for c in load_cards()}
    dealt = deal(list(cards.values()), 3, seed=1)
    assert dealt
    for x in dealt:
        assert x == cards[x.id]
        assert x.receipt.quote


def test_deal_same_seed_gives_same_order():
    cards = load_cards()
    first = [x.id for x in deal(cards, 10, seed=5)]
    assert first == [x.id for x in deal(cards, 10, seed=5)]


def test_deal_ignores_schedule_entries_for_cards_not_in_the_bank():
    a, b = card("hm-telomeres-name"), card("hm-dysbiosis-name")
    sched = {"no-such-card": NOW - timedelta(days=9), b.id: NOW - timedelta(days=1)}
    dealt = deal([a, b], 5, schedule=sched, now=NOW, seed=1)
    assert sorted(x.id for x in dealt) == sorted([a.id, b.id])


def test_deal_now_without_timezone_raises_value_error():
    a = card("hm-telomeres-name")
    with pytest.raises(ValueError):
        deal([a], 1, schedule={a.id: NOW}, now=datetime(2026, 11, 12, 9, 0), seed=1)


# --- next_due ---------------------------------------------------------------------


def test_next_due_is_the_soonest_due_among_matching_cards():
    cards, sched = five_cards_and_schedule()
    _, _, c, _, _ = cards
    assert block.next_due(cards, sched) == sched[c.id]


def test_next_due_topic_narrows_it():
    a = card("hm-telomeres-name")  # "hallmarks: telomere attrition"
    b = card("hm-dysbiosis-name")  # "hallmarks: dysbiosis"
    sched = {a.id: NOW + timedelta(days=3), b.id: NOW + timedelta(days=1)}
    assert block.next_due([a, b], sched) == sched[b.id]
    assert block.next_due([a, b], sched, topic="TELOMERE") == sched[a.id]


def test_next_due_list_of_topics_is_the_soonest_among_cards_matching_any():
    a = card("hm-telomeres-name")  # "hallmarks: telomere attrition"
    b = card("hm-dysbiosis-name")  # "hallmarks: dysbiosis"
    c = card("hm-il6-marker")
    sched = {
        a.id: NOW + timedelta(days=3),
        b.id: NOW + timedelta(days=2),
        c.id: NOW + timedelta(days=1),
    }
    assert c.topic != a.topic and c.topic != b.topic  # c is outside both picks
    picked = ["TELOMERE", "dysbiosis"]
    assert block.next_due([a, b, c], sched, topic=picked) == sched[b.id]
    assert block.next_due([a, b, c], sched, topic=("telomere",)) == sched[a.id]
    assert block.next_due([a, b, c], sched, topic=["zzz", "yyy"]) is None
    assert block.next_due([a, b, c], sched, topic=[]) == sched[c.id]


def test_next_due_ignores_blank_texts_in_a_list():
    a = card("hm-telomeres-name")  # "hallmarks: telomere attrition"
    b = card("hm-dysbiosis-name")  # "hallmarks: dysbiosis"
    sched = {a.id: NOW + timedelta(days=3), b.id: NOW + timedelta(days=1)}
    assert block.next_due([a, b], sched, topic=["", "telomere"]) == sched[a.id]
    assert block.next_due([a, b], sched, topic=[""]) == sched[b.id]


def test_next_due_ignores_schedule_entries_for_cards_not_given():
    a = card("hm-telomeres-name")
    sched = {"no-such-card": NOW - timedelta(days=9), a.id: NOW + timedelta(days=2)}
    assert block.next_due([a], sched) == sched[a.id]


def test_next_due_with_no_matching_card_in_the_schedule_is_none():
    a, b = card("hm-telomeres-name"), card("hm-dysbiosis-name")
    assert block.next_due([a, b], {}) is None
    assert block.next_due([a, b], {a.id: NOW}, topic="dysbiosis") is None
    assert block.next_due([a, b], {a.id: NOW}, topic="zzz-nothing") is None


# --- groups -----------------------------------------------------------------------


def test_groups_are_distinct_sorted_and_hallmarks_is_one_group():
    cards = load_cards()
    result = block.groups(cards)
    assert result == sorted({group_of(c.topic) for c in cards})
    assert len(result) == len(set(result))
    assert result.count("hallmarks") == 1
    assert not any(g.startswith("hallmarks:") for g in result)


def test_groups_of_no_cards_is_empty():
    assert block.groups([]) == []


# --- schedule --------------------------------------------------------------------


def test_schedule_of_an_empty_store_is_empty(store):
    assert schedule(store) == {}


def test_schedule_after_saving_has_the_card_ids_and_due_times(store):
    answer_right_and_wrong(store)
    assert schedule(store) == {
        RIGHT_ID: store.box(RIGHT_ID, SKILL).due,
        WRONG_ID: store.box(WRONG_ID, SKILL).due,
    }
    assert schedule(store)[WRONG_ID] == NOW


def test_schedule_only_reads_the_recall_skill(store):
    store.record(
        AnswerRecord(
            at=NOW,
            card_id="other-card",
            skill="some-other-skill",
            mode="name",
            typed="x",
            correct=True,
            decided_by="grader",
        ),
        BoxState(
            card_id="other-card",
            skill="some-other-skill",
            box=2,
            due=NOW,
            last_seen=NOW,
            right=1,
            wrong=0,
        ),
    )
    assert schedule(store) == {}


# --- Saver -----------------------------------------------------------------------


def test_saver_right_on_new_card_goes_to_box_1_wrong_to_box_1_due_now(store):
    """ADR 0017: a new card answered right stays in box 1, due again at once."""
    saver = answer_right_and_wrong(store)
    right = store.box(RIGHT_ID, SKILL)
    assert (right.box, right.due) == (1, NOW)
    assert (right.right, right.wrong) == (1, 0)
    wrong = store.box(WRONG_ID, SKILL)
    assert wrong.box == 1
    assert wrong.due == NOW
    assert saver.saved == 2
    assert saver.unsaved == 0


def test_saver_second_right_moves_a_card_to_box_2(store):
    """ADR 0017: only a second right answer spaces a new card out."""
    later = NOW + timedelta(hours=1)
    saver = Saver(store, now=clock(NOW, later), warn=lambda _m: None)
    saver(attempt(card(RIGHT_ID), "telomere attrition"))
    assert store.box(RIGHT_ID, SKILL).box == 1
    saver(attempt(card(RIGHT_ID), "telomere attrition"))
    note = store.box(RIGHT_ID, SKILL)
    assert note.box == 2
    assert note.due == later + RULE.waits[1]
    assert (note.right, note.wrong) == (2, 0)


def test_saver_wrong_after_a_first_right_goes_back_to_box_1_due_now(store):
    later = NOW + timedelta(hours=1)
    saver = Saver(store, now=clock(NOW, later), warn=lambda _m: None)
    saver(attempt(card(WRONG_ID), "dysbiosis"))
    saver(attempt(card(WRONG_ID), "no idea"))
    note = store.box(WRONG_ID, SKILL)
    assert (note.box, note.due) == (1, later)
    assert (note.right, note.wrong) == (1, 1)


def test_saver_leaves_boxes_already_saved_as_they_are(store):
    """A card already in box 3 still moves up one box on a right answer."""
    seed_box(store, RIGHT_ID)  # box 3
    Saver(store, now=lambda: NOW, warn=lambda _m: None)(
        attempt(card(RIGHT_ID), "telomere attrition")
    )
    note = store.box(RIGHT_ID, SKILL)
    assert (note.box, note.due) == (4, NOW + DEFAULT_RULE.waits[3])


def test_a_new_card_answered_right_comes_back_next_time_unless_avoided(store):
    """A round far smaller than the bank still brings it back (a learning place)."""
    saver = Saver(store, now=lambda: NOW, warn=lambda _m: None)
    saver(attempt(card(RIGHT_ID), "telomere attrition"))
    cards = load_cards()
    sched, box_1 = schedule(store), learning(store)
    assert len(cards) > 3 * 10
    for seed in range(20):
        dealt = deal(cards, 3, schedule=sched, now=NOW, seed=seed, learning=box_1)
        assert RIGHT_ID in {x.id for x in dealt}  # box 1: due again at once
        held = deal(
            cards,
            3,
            schedule=sched,
            now=NOW,
            seed=seed,
            avoid=[RIGHT_ID],
            learning=box_1,
        )
        assert RIGHT_ID not in {x.id for x in held}  # sits out the next round


def test_saver_saves_answers_under_the_recall_skill_at_now(store):
    answer_right_and_wrong(store)
    answers = store.answers()
    assert [(a.card_id, a.correct) for a in answers] == [
        (RIGHT_ID, True),
        (WRONG_ID, False),
    ]
    assert all(a.skill == "recall" for a in answers)
    assert all(a.at == NOW for a in answers)


class FlakyStore(ProgressStore):
    """A store whose file is busy for the first `fails` saves, then works."""

    def __init__(self, *args, fails, **kwargs):
        super().__init__(*args, **kwargs)
        self.fails = fails

    def record(self, answer, box=None):
        if self.fails > 0:
            self.fails -= 1
            raise ProgressFileError("the progress file is busy")
        return super().record(answer, box)


def test_saver_failure_warns_once_counts_unsaved_and_never_raises(tmp_path):
    warnings = []
    saver = Saver(
        FlakyStore(tmp_path / "progress.db", busy_seconds=0.1, fails=99),
        now=lambda: NOW,
        warn=warnings.append,
    )
    saver(attempt(card(RIGHT_ID), "telomere attrition"))  # must not raise
    assert len(warnings) == 1
    assert "progress not saved" in warnings[0]
    assert saver.unsaved == 1
    assert saver.saved == 0
    saver(attempt(card(WRONG_ID), "no idea"))  # still no raise, no second warning
    assert len(warnings) == 1
    assert saver.unsaved == 2
    assert saver.saved == 0


def test_saver_keeps_trying_and_saves_once_record_works_again(tmp_path):
    warnings = []
    flaky = FlakyStore(tmp_path / "progress.db", busy_seconds=0.1, fails=2)
    saver = Saver(flaky, now=lambda: NOW, warn=warnings.append)
    saver(attempt(card(RIGHT_ID), "telomere attrition"))
    saver(attempt(card(WRONG_ID), "no idea"))
    saver(attempt(card(RIGHT_ID), "telomere attrition"))  # the file is free now
    assert saver.saved == 1
    assert saver.unsaved == 2
    assert len(warnings) == 1
    assert [(a.card_id, a.correct) for a in flaky.answers()] == [(RIGHT_ID, True)]
    assert flaky.box(RIGHT_ID, SKILL).box == 1  # saved as a new card answered right


# --- a missed card comes back -----------------------------------------------------


def test_a_missed_card_comes_back(store):
    saver = Saver(store, now=lambda: NOW, warn=lambda _m: None)
    saver(attempt(card(WRONG_ID), "no idea"))
    cards = load_cards()
    dealt = deal(cards, len(cards), schedule=schedule(store), now=NOW, seed=7)
    assert WRONG_ID in {x.id for x in dealt}


# --- stats_lines -----------------------------------------------------------------


def test_stats_lines_without_store_gives_total_and_one_line_per_group():
    cards = load_cards()
    lines = stats_lines(cards, None, NOW)
    assert lines[0] == f"{len(cards)} cards, all new (no progress saved yet):"
    groups = sorted({group_of(c.topic) for c in cards})
    expected = [
        f"  {g}: {sum(group_of(c.topic) == g for c in cards)} cards" for g in groups
    ]
    assert lines[1:] == expected
    hallmark_lines = [ln for ln in lines if ln.startswith("  hallmarks")]
    assert len(hallmark_lines) == 1  # writer sections + hand-made set in one group


def test_stats_lines_with_store_counts_boxes_due_and_accuracy(store):
    answer_right_and_wrong(store)
    cards = load_cards()
    lines = stats_lines(cards, store, NOW)
    text = "\n".join(lines)

    k = sum(group_of(c.topic) == "hallmarks" for c in cards)
    hallmarks = next(ln for ln in lines if ln.startswith("  hallmarks:"))
    assert hallmarks == (
        f"  hallmarks: {k} cards · new {k - 2} · box 1: 2 · due now: 2"
    )  # the right new card is in box 1 too, due at once (ADR 0017)
    rapamycin = next(ln for ln in lines if ln.startswith("  rapamycin:"))
    assert "new" in rapamycin
    assert "box 1" not in rapamycin  # only boxes in use

    every = next(ln for ln in lines if ln.startswith("All:"))
    assert f"{len(cards)} cards" in every
    assert f"new {len(cards) - 2}" in every
    assert "box 1: 2" in every
    assert "due now: 2" in every
    assert "box 2" not in text and "box 3" not in text

    assert "Last 7 days: 1 / 2 right" in lines
    missed_at = lines.index("Most missed:")
    assert lines[missed_at + 1] == f"1× {card(WRONG_ID).question}"
    assert len(lines) == missed_at + 2  # only the one missed card


def test_stats_lines_with_no_misses_has_no_most_missed(store):
    saver = Saver(store, now=lambda: NOW, warn=lambda _m: None)
    saver(attempt(card(RIGHT_ID), "telomere attrition"))
    lines = stats_lines(load_cards(), store, NOW)
    assert "Most missed:" not in lines
    assert "Last 7 days: 1 / 1 right" in lines


def test_stats_lines_now_without_timezone_raises_value_error(store):
    with pytest.raises(ValueError):
        stats_lines(load_cards(), store, datetime(2026, 11, 12, 9, 0))


# --- avoid (ADR 0014) --------------------------------------------------------------


def five_new_cards():
    ids = [
        "hm-telomeres-name",
        "hm-dysbiosis-name",
        "hm-il6-marker",
        "hm-telomeres-why",
    ]
    cards = [card(i) for i in ids]
    return [*cards, cards[0].model_copy(update={"id": "extra-card"})]


def test_deal_avoid_cards_are_left_out_when_the_others_fill_n():
    cards = five_new_cards()
    avoid = (cards[0].id, cards[1].id)
    for seed in range(20):
        dealt = deal(cards, 3, seed=seed, avoid=avoid)
        assert len(dealt) == 3
        assert not {x.id for x in dealt} & set(avoid)


def test_deal_avoid_cards_fill_the_rest_after_the_others():
    cards = five_new_cards()
    avoid = (cards[0].id, cards[1].id)
    for seed in range(20):
        dealt = deal(cards, 5, seed=seed, avoid=avoid)
        assert {x.id for x in dealt[:3]} == {c.id for c in cards[2:]}
        assert {x.id for x in dealt[3:]} == set(avoid)


def test_deal_avoid_with_a_schedule_still_leaves_out_not_due_cards():
    cards, sched = five_cards_and_schedule()
    a, b, c, d, _ = cards
    for seed in range(20):
        dealt = deal(cards, 5, schedule=sched, now=NOW, seed=seed, avoid=(b.id, a.id))
        assert {x.id for x in dealt[:2]} == {c.id, d.id}
        assert [x.id for x in dealt[2:]] == [b.id]  # a is not due: still left out


def test_deal_avoid_ids_not_in_the_bank_are_ignored():
    cards = five_new_cards()
    dealt = deal(cards, 10, seed=4, avoid=("no-such-card", "another-ghost"))
    assert sorted(x.id for x in dealt) == sorted(c.id for c in cards)


def test_deal_avoid_same_seed_gives_same_order():
    cards = load_cards()
    avoid = tuple(c.id for c in cards[:5])
    first = [x.id for x in deal(cards, len(cards), seed=9, avoid=avoid)]
    assert first == [x.id for x in deal(cards, len(cards), seed=9, avoid=avoid)]
    assert set(first[-5:]) == set(avoid)


# --- Saver.overrule (ADR 0014) -------------------------------------------------------


def seed_box(store, card_id, box=3, right=2, wrong=0, at=NOW - timedelta(days=5)):
    """An earlier answer that left the card in `box` (due by NOW)."""
    store.record(
        AnswerRecord(
            at=at,
            card_id=card_id,
            skill=SKILL,
            mode="name",
            typed="earlier",
            correct=True,
            decided_by="grader",
        ),
        BoxState(
            card_id=card_id,
            skill=SKILL,
            box=box,
            due=NOW - timedelta(days=1),
            last_seen=at,
            right=right,
            wrong=wrong,
        ),
    )


def clock(first, then):
    """`first` on the first call, `then` on every later one."""
    it = itertools.chain([first], itertools.repeat(then))
    return lambda: next(it)


def test_overrule_after_wrong_answer_in_box_3_counts_it_right(tmp_path):
    store = ProgressStore(tmp_path / "a.db", busy_seconds=0.1)
    twin = ProgressStore(tmp_path / "b.db", busy_seconds=0.1)  # answered right
    seed_box(store, WRONG_ID)
    seed_box(twin, WRONG_ID)
    later = NOW + timedelta(hours=2)
    saver = Saver(store, now=clock(NOW, later), warn=lambda _m: None)
    saver(attempt(card(WRONG_ID), "no idea"))
    assert store.box(WRONG_ID, SKILL).box == 1
    assert saver.overrule(WRONG_ID) is True

    latest = store.answers()[-1]
    assert latest.card_id == WRONG_ID
    assert latest.correct is True and latest.decided_by == "self"
    assert latest.at == NOW and latest.typed == "no idea"  # time kept, not `later`
    assert len(store.answers()) == 2  # changed in place

    Saver(twin, now=lambda: NOW, warn=lambda _m: None)(
        attempt(card(WRONG_ID), "dysbiosis")
    )
    got, expected = store.box(WRONG_ID, SKILL), twin.box(WRONG_ID, SKILL)
    assert got.box == 4
    assert got == expected  # box, due, last_seen, right/wrong as if right
    assert (got.right, got.wrong) == (3, 0)


def test_overrule_on_a_new_card_goes_to_box_1_due_at_once(store):
    """ADR 0017: overrule uses RULE, so an overruled new card lands in box 1."""
    later = NOW + timedelta(hours=2)
    saver = Saver(store, now=clock(NOW, later), warn=lambda _m: None)
    saver(attempt(card(WRONG_ID), "no idea"))
    assert saver.overrule(WRONG_ID) is True
    note = store.box(WRONG_ID, SKILL)
    assert (note.box, note.due) == (1, NOW)  # that answer's time, no wait
    assert (note.right, note.wrong) == (1, 0)


def test_overrule_twice_is_false_the_second_time(store):
    saver = Saver(store, now=lambda: NOW, warn=lambda _m: None)
    saver(attempt(card(WRONG_ID), "no idea"))
    assert saver.overrule(WRONG_ID) is True
    answers, note = store.answers(), store.box(WRONG_ID, SKILL)
    assert saver.overrule(WRONG_ID) is False
    assert store.answers() == answers
    assert store.box(WRONG_ID, SKILL) == note


def test_overrule_a_card_this_saver_never_saved_is_false(store):
    seed_box(store, WRONG_ID, box=1, right=0, wrong=1)  # saved by someone else
    saver = Saver(store, now=lambda: NOW, warn=lambda _m: None)
    saver(attempt(card(RIGHT_ID), "telomere attrition"))
    answers, note = store.answers(), store.box(WRONG_ID, SKILL)
    assert saver.overrule(WRONG_ID) is False
    assert saver.overrule("no-such-card") is False
    assert store.answers() == answers
    assert store.box(WRONG_ID, SKILL) == note


def test_overrule_a_card_saved_right_is_false(store):
    saver = Saver(store, now=lambda: NOW, warn=lambda _m: None)
    saver(attempt(card(RIGHT_ID), "telomere attrition"))
    answers, note = store.answers(), store.box(RIGHT_ID, SKILL)
    assert saver.overrule(RIGHT_ID) is False
    assert store.answers() == answers
    assert store.box(RIGHT_ID, SKILL) == note


def test_overrule_uses_the_last_answer_this_saver_saved_for_the_card(store):
    """Right then wrong on the same card: the wrong (latest) one is overruled."""
    saver = Saver(store, now=lambda: NOW, warn=lambda _m: None)
    saver(attempt(card(WRONG_ID), "dysbiosis"))
    saver(attempt(card(WRONG_ID), "no idea"))
    assert saver.overrule(WRONG_ID) is True
    assert [a.correct for a in store.answers()] == [True, True]
    # new -> box 1 (first right, ADR 0017) -> box 2: as if right twice
    assert store.box(WRONG_ID, SKILL).box == 2


class BrokenOverruleStore(ProgressStore):
    def overrule_last(self, card_id, skill, box):
        raise ProgressFileError("the progress file is busy")


def test_overrule_store_error_is_passed_on(tmp_path):
    store = BrokenOverruleStore(tmp_path / "progress.db", busy_seconds=0.1)
    saver = Saver(store, now=lambda: NOW, warn=lambda _m: None)
    saver(attempt(card(WRONG_ID), "no idea"))
    with pytest.raises(ProgressFileError):
        saver.overrule(WRONG_ID)


def test_overrule_after_an_answer_whose_save_failed_is_false(tmp_path):
    flaky = FlakyStore(tmp_path / "progress.db", busy_seconds=0.1, fails=1)
    saver = Saver(flaky, now=lambda: NOW, warn=lambda _m: None)
    saver(attempt(card(WRONG_ID), "no idea"))  # not saved
    assert saver.unsaved == 1
    assert saver.overrule(WRONG_ID) is False
    assert flaky.answers() == []
    assert flaky.box(WRONG_ID, SKILL) is None


def test_overrule_after_a_not_checked_answer_is_false(store):
    seed_box(store, WRONG_ID)  # box 3
    wrong = attempt(card(WRONG_ID), "no idea")
    not_checked = Attempt(
        question=wrong.question,
        typed=wrong.typed,
        grade=wrong.grade,
        verdict=Verdict(correct=False, reason="offline", source="not_checked"),
    )
    saver = Saver(store, now=lambda: NOW, warn=lambda _m: None)
    saver(not_checked)
    answers, note = store.answers(), store.box(WRONG_ID, SKILL)
    assert answers[-1].decided_by == "not_checked"
    assert saver.overrule(WRONG_ID) is False
    assert store.answers() == answers
    assert store.box(WRONG_ID, SKILL) == note


# --- learning places (ADR 0017) ------------------------------------------------------


def test_learning_slots_is_2():
    assert LEARNING_SLOTS == 2


def test_learning_of_an_empty_store_is_empty(store):
    assert list(learning(store)) == []


@pytest.mark.parametrize("first", [RIGHT_ID, WRONG_ID])
def test_learning_is_box_1_ids_most_recently_answered_first(store, first):
    """Box 1 only (not box 3), the latest answer first, whatever the order."""
    second = WRONG_ID if first == RIGHT_ID else RIGHT_ID
    seed_box(store, "hm-il6-marker", box=3)
    saver = Saver(store, now=clock(NOW - timedelta(hours=2), NOW), warn=lambda _m: 0)
    saver(attempt(card(first), "no idea"))  # wrong: box 1
    saver(attempt(card(second), "no idea"))  # wrong, later: box 1
    assert list(learning(store)) == [second, first]


def test_saver_missed_then_right_goes_to_box_2(store):
    """A box-1 card that was missed moves to box 2 on a right answer (not new)."""
    later = NOW + timedelta(hours=1)
    saver = Saver(store, now=clock(NOW, later), warn=lambda _m: None)
    saver(attempt(card(WRONG_ID), "no idea"))
    saver(attempt(card(WRONG_ID), "dysbiosis"))
    note = store.box(WRONG_ID, SKILL)
    assert note.box == 2
    assert note.due == later + RULE.waits[1]


def bank_with_three_learning_cards():
    """The real bank, all new except three due box-1 cards. `learning`'s order is
    deliberately not the most-overdue order: its first card is the least overdue."""
    cards = load_cards()
    l1, l2, l3 = (c.id for c in cards[:3])
    sched = {
        l1: NOW - timedelta(hours=1),
        l2: NOW - timedelta(hours=3),
        l3: NOW - timedelta(days=2),  # most overdue, but last in `learning`
    }
    return cards, sched, [l1, l2, l3]


def test_deal_gives_the_learning_places_in_learnings_order_for_any_seed():
    cards, sched, box_1 = bank_with_three_learning_cards()
    for seed in SEEDS:
        dealt = deal(cards, 10, schedule=sched, now=NOW, seed=seed, learning=box_1)
        ids = [x.id for x in dealt]
        assert {box_1[0], box_1[1]} <= set(ids)
        assert len(ids) == 10
        assert len(set(ids)) == 10


def test_deal_learning_cards_are_not_always_first():
    """With `learning` given the round is shuffled, so they don't always open it."""
    cards, sched, box_1 = bank_with_three_learning_cards()
    fronts = {
        tuple(
            x.id
            for x in deal(cards, 10, schedule=sched, now=NOW, seed=s, learning=box_1)
        )[:2]
        for s in range(50)
    }
    assert any(set(front) != {box_1[0], box_1[1]} for front in fronts)


def test_deal_with_learning_same_seed_gives_same_order():
    cards, sched, box_1 = bank_with_three_learning_cards()
    first = deal(cards, 10, schedule=sched, now=NOW, seed=5, learning=box_1)
    again = deal(cards, 10, schedule=sched, now=NOW, seed=5, learning=box_1)
    assert [x.id for x in first] == [x.id for x in again]


def test_deal_without_learning_nothing_changes():
    cards, sched, _ = bank_with_three_learning_cards()
    for seed in range(20):
        plain = deal(cards, 10, schedule=sched, now=NOW, seed=seed)
        empty = deal(cards, 10, schedule=sched, now=NOW, seed=seed, learning=())
        assert [x.id for x in plain] == [x.id for x in empty]


def test_deal_learning_cards_in_avoid_are_not_given_the_places():
    cards, sched, box_1 = bank_with_three_learning_cards()
    for seed in range(50):
        dealt = deal(
            cards,
            10,
            schedule=sched,
            now=NOW,
            seed=seed,
            avoid=[box_1[0]],
            learning=box_1,
        )
        ids = {x.id for x in dealt}
        assert {box_1[1], box_1[2]} <= ids
        assert box_1[0] not in ids  # the others fill n


def test_deal_with_learning_held_cards_still_come_after():
    cards = five_new_cards()
    sched = {cards[0].id: NOW - timedelta(hours=1)}  # due, box 1
    held = cards[1].id
    for seed in range(20):
        dealt = deal(
            cards,
            5,
            schedule=sched,
            now=NOW,
            seed=seed,
            avoid=[held],
            learning=[cards[0].id],
        )
        assert len(dealt) == 5
        assert dealt[-1].id == held


def test_deal_a_learning_card_not_due_is_not_dealt_without_practise():
    cards = load_cards()
    later = cards[0].id
    sched = {later: NOW + timedelta(days=1)}
    for seed in range(20):
        dealt = deal(cards, 10, schedule=sched, now=NOW, seed=seed, learning=[later])
        assert later not in {x.id for x in dealt}
        assert len(dealt) == 10


def test_deal_with_practise_a_learning_card_not_due_gets_a_place():
    cards = load_cards()
    later = cards[0].id
    sched = {later: NOW + timedelta(days=1)}
    for seed in range(20):
        dealt = deal(
            cards,
            10,
            schedule=sched,
            now=NOW,
            seed=seed,
            practise=True,
            learning=[later],
        )
        assert later in {x.id for x in dealt}


def test_deal_n_1_gives_the_first_learning_card():
    cards, sched, box_1 = bank_with_three_learning_cards()
    for seed in range(20):
        dealt = deal(cards, 1, schedule=sched, now=NOW, seed=seed, learning=box_1)
        assert [x.id for x in dealt] == [box_1[0]]


def test_deal_learning_cards_off_the_topic_get_no_place():
    cards = load_cards()
    off = next(c for c in cards if "hallmarks" not in c.topic.lower())
    sched = {off.id: NOW - timedelta(days=2)}
    for seed in range(20):
        dealt = deal(
            cards,
            5,
            topic="hallmarks",
            schedule=sched,
            now=NOW,
            seed=seed,
            learning=[off.id],
        )
        assert off.id not in {x.id for x in dealt}
        assert all("hallmarks" in x.topic.lower() for x in dealt)


def test_deal_with_learning_n_below_1_still_raises():
    cards, sched, box_1 = bank_with_three_learning_cards()
    with pytest.raises(ValueError):
        deal(cards, 0, schedule=sched, now=NOW, learning=box_1)


# --- the weighted draw (ADR 0020) ----------------------------------------------------


def test_miss_step_and_max_weight():
    assert (MISS_STEP, MAX_WEIGHT) == (0.25, 2.0)


def test_miss_weights_of_an_empty_store_is_empty(store):
    assert miss_weights(store) == {}


def test_miss_weights_counts_net_misses_capped(store):
    seed_box(store, "a", box=1, right=0, wrong=1)
    seed_box(store, "b", box=1, right=1, wrong=4)
    seed_box(store, "c", box=1, right=0, wrong=9)
    seed_box(store, "d", box=3, right=3, wrong=1)
    assert miss_weights(store) == {"a": 1.25, "b": 1.75, "c": 2.0, "d": 1.0}


def test_deal_with_weights_draws_from_every_card_ignoring_the_schedule():
    """Answered-right and not-due cards are dealt too; no card twice."""
    cards = load_cards()
    later = {c.id: NOW + timedelta(days=30) for c in cards}
    dealt = deal(cards, len(cards), schedule=later, now=NOW, seed=1, weights={})
    assert sorted(c.id for c in dealt) == sorted(c.id for c in cards)


def test_deal_with_weights_skews_to_heavier_cards():
    cards = load_cards()[:20]
    heavy = cards[0].id
    hits = {heavy: 0, cards[1].id: 0}
    for seed in range(2000):
        for c in deal(cards, 2, seed=seed, weights={heavy: 2.0}):
            if c.id in hits:
                hits[c.id] += 1
    assert hits[cards[1].id] > 0
    assert hits[heavy] > hits[cards[1].id] * 1.5


def test_deal_with_weights_avoid_cards_come_last():
    cards = load_cards()[:5]
    for seed in range(20):
        dealt = deal(cards, 5, seed=seed, avoid=[cards[0].id], weights={})
        assert dealt[-1].id == cards[0].id
        assert len({c.id for c in dealt}) == 5


def test_deal_with_weights_topic_seed_and_n():
    cards = load_cards()
    one = deal(cards, 3, topic="HALLMARKS", seed=4, weights={})
    assert len(one) == 3 and all("hallmarks" in c.topic.lower() for c in one)
    assert one == deal(cards, 3, topic="HALLMARKS", seed=4, weights={})
    assert deal(cards, 3, topic="zzz-nothing", weights={}) == []
    with pytest.raises(ValueError):
        deal(cards, 0, weights={})


def test_deal_with_a_weight_of_zero_raises():
    cards = load_cards()[:3]
    with pytest.raises(ValueError):
        deal(cards, 2, seed=1, weights={cards[0].id: 0})


def test_deal_with_weights_deals_a_repeated_id_once():
    c = load_cards()[0]
    assert len(deal([c, c], 2, seed=1, weights={})) == 1
