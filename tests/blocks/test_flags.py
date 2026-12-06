"""Tests for the flags block: its contract (ID card + SPEC.md) and its behaviour.

Written from SPEC.md alone, before the code. Names are reached through
`block.<name>` so the contract tests still run while the code isn't built. Also
covers the SPEC's changes to quiz_round.QuizScreen (flag, flagged, flag_error,
RoundFiles.flags) and `longevity flags [--add-to-exams]`. No real Claude; every
file in tmp_path.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

import longevity_trainer.blocks.flags as block
import longevity_trainer.blocks.quiz_round as qr
from longevity_trainer import cli
from longevity_trainer.blocks import study
from longevity_trainer.blocks.card_bank import LongevityCard
from longevity_trainer.blocks.marking import MarkingCase, load_marking_cases
from quizkit.blocks.base import missing_spec_sections, spec_section
from quizkit.blocks.progress_store import ProgressFileError, ProgressStore
from quizkit.blocks.receipts import Receipt
from quizkit.models import Verdict

SPEC_MD = Path(block.__file__).parent / "SPEC.md"
NOW = datetime(2026, 12, 4, 9, 30, tzinfo=UTC)
AT = "2026-12-04T09:30:00+00:00"
REAL_FLAG_FILE = getattr(block, "FLAG_FILE", None)
QUOTE = "A word-for-word quote that is long enough to count as a receipt."


# --- contract --------------------------------------------------------------------


def test_block_spec_matches():
    assert block.BLOCK_SPEC.name == "flags"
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


# --- safety net: never the real data/flags.jsonl -------------------------------------


@pytest.fixture(autouse=True)
def no_real_flags(tmp_path, monkeypatch):
    guard = tmp_path / "flags-guard.jsonl"
    for module in (block, qr, cli):
        monkeypatch.setattr(module, "FLAG_FILE", guard, raising=False)


# --- helpers ---------------------------------------------------------------------


def flag(kind="i_was_right", card_id="c-1", typed="my answer", **changes):
    fields = {
        "kind": kind,
        "card_id": card_id,
        "question": f"What is question {card_id}?",
        "answers": ["the answer"],
        "typed": typed,
        "reason": "✗ Claude: different idea / Answer: the answer",
        "note": "",
        "at": AT,
    } | changes
    return block.Flag(**fields)


def case(card_id="c-1", typed="my answer", expected=True, why="labelled"):
    return MarkingCase(card_id=card_id, typed=typed, expected=expected, why=why)


def lines_of(path):
    return [x for x in path.read_text(encoding="utf-8").split("\n") if x.strip()]


# --- Flag ----------------------------------------------------------------------------


def test_flag_holds_the_spec_fields_with_defaults():
    f = block.Flag(
        kind="bad_card",
        card_id="c-1",
        question="Q?",
        answers=["a", "b"],
        typed="",
        at=AT,
    )
    assert (f.kind, f.card_id, f.question, f.answers, f.typed, f.at) == (
        "bad_card",
        "c-1",
        "Q?",
        ["a", "b"],
        "",
        AT,
    )
    assert (f.reason, f.note) == ("", "")


def test_flag_rejects_an_unknown_kind():
    with pytest.raises(ValidationError):
        flag(kind="too_easy")


def test_flag_rejects_an_empty_card_id():
    with pytest.raises(ValidationError):
        flag(card_id="")


def test_flag_rejects_extra_fields():
    with pytest.raises(ValidationError):
        flag(extra="nope")


def test_flag_is_frozen():
    f = flag()
    with pytest.raises(ValidationError):
        f.note = "changed"


# --- add_flag / load_flags -------------------------------------------------------------


def test_add_then_load_round_trips(tmp_path):
    path = tmp_path / "flags.jsonl"
    f = flag(note="spelled differently")
    block.add_flag(f, path)
    assert block.load_flags(path) == [f]


def test_add_creates_the_folder_and_file(tmp_path):
    path = tmp_path / "new" / "folder" / "flags.jsonl"
    block.add_flag(flag(), path)
    assert path.is_file()
    assert len(lines_of(path)) == 1


def test_two_adds_give_two_lines_and_the_first_is_unchanged(tmp_path):
    path = tmp_path / "flags.jsonl"
    block.add_flag(flag(typed="first"), path)
    first_line = lines_of(path)[0]
    block.add_flag(flag(kind="bad_card", typed="second"), path)
    lines = lines_of(path)
    assert len(lines) == 2
    assert lines[0] == first_line
    assert json.loads(lines[1])["typed"] == "second"


def test_load_keeps_file_order_and_allows_the_same_card_many_times(tmp_path):
    path = tmp_path / "flags.jsonl"
    flags = [flag(typed="a"), flag(typed="b"), flag(kind="bad_card", typed="a")]
    for f in flags:
        block.add_flag(f, path)
    assert block.load_flags(path) == flags


def test_load_missing_file_gives_empty_list(tmp_path):
    assert block.load_flags(tmp_path / "nothing.jsonl") == []


def test_load_empty_file_gives_empty_list(tmp_path):
    path = tmp_path / "flags.jsonl"
    path.write_text("", encoding="utf-8")
    assert block.load_flags(path) == []


def test_load_bad_line_raises_naming_the_line(tmp_path):
    path = tmp_path / "flags.jsonl"
    block.add_flag(flag(), path)
    with path.open("a", encoding="utf-8") as fh:
        fh.write('{"kind": "i_was_right"}\n')
    with pytest.raises(ValueError, match="line 2"):
        block.load_flags(path)


def test_flag_file_default_is_data_flags_jsonl():
    """The real default (read before the safety net patches it)."""
    assert isinstance(REAL_FLAG_FILE, Path)
    assert REAL_FLAG_FILE.name == "flags.jsonl"
    assert REAL_FLAG_FILE.parent.name == "data"


# --- to_marking_case -------------------------------------------------------------------


def test_to_marking_case_is_expected_true_with_the_date():
    c = block.to_marking_case(flag(card_id="c-7", typed="my words"))
    assert c == MarkingCase(
        card_id="c-7",
        typed="my words",
        expected=True,
        why="user: I was right (2026-12-04)",
    )


def test_to_marking_case_adds_the_note():
    c = block.to_marking_case(flag(note="same thing, other words"))
    assert c.why == "user: I was right (2026-12-04): same thing, other words"


def test_to_marking_case_bad_card_raises():
    with pytest.raises(ValueError):
        block.to_marking_case(flag(kind="bad_card"))


@pytest.mark.parametrize("typed", ["", "   "])
def test_to_marking_case_blank_typed_raises(typed):
    with pytest.raises(ValueError):
        block.to_marking_case(flag(typed=typed))


# --- new_marking_cases -----------------------------------------------------------------


def test_new_marking_cases_turns_i_was_right_flags_into_cases_in_order():
    flags = [flag(card_id="c-2", typed="b"), flag(card_id="c-1", typed="a")]
    got = block.new_marking_cases(flags, [])
    assert got == [block.to_marking_case(f) for f in flags]


def test_new_marking_cases_skips_bad_cards():
    flags = [flag(kind="bad_card", typed="x"), flag(typed="y")]
    assert [c.typed for c in block.new_marking_cases(flags, [])] == ["y"]


def test_new_marking_cases_skips_blank_typed():
    flags = [flag(typed=""), flag(typed="  "), flag(typed="kept")]
    assert [c.typed for c in block.new_marking_cases(flags, [])] == ["kept"]


@pytest.mark.parametrize(
    "typed", ["telomere attrition", "Telomere Attrition", "telomere   attrition."]
)
def test_new_marking_cases_skips_answers_already_in_have(typed):
    have = [case(card_id="c-1", typed="telomere attrition", expected=False)]
    assert block.new_marking_cases([flag(card_id="c-1", typed=typed)], have) == []


def test_new_marking_cases_same_typed_on_another_card_is_new():
    have = [case(card_id="c-1", typed="telomere attrition")]
    got = block.new_marking_cases(
        [flag(card_id="c-2", typed="telomere attrition")], have
    )
    assert [(c.card_id, c.typed) for c in got] == [("c-2", "telomere attrition")]


def test_new_marking_cases_adds_a_repeat_within_the_flags_once():
    flags = [flag(typed="a", note="first"), flag(typed="a", note="second")]
    got = block.new_marking_cases(flags, [])
    assert len(got) == 1
    assert got[0].why.endswith(": first")


# --- QuizScreen.flag ---------------------------------------------------------------------


def make_card(card_id, answers=("first answer",)):
    return LongevityCard(
        id=card_id,
        kind="name",
        topic="alpha",
        question=f"What is the answer to question {card_id}?",
        answers=list(answers),
        receipt=Receipt(source="src-1", quote=QUOTE, page=3),
    )


def two_cards():
    return [
        make_card("c-1", answers=("first answer",)),
        make_card("c-2", answers=("second answer",)),
    ]


class FakeJudge:
    def __init__(self, correct=False, reason="different idea", source="claude"):
        self.verdict = Verdict(correct=correct, reason=reason, source=source)

    def __call__(self, question, typed):
        return self.verdict


@pytest.fixture
def files(tmp_path):
    return qr.RoundFiles(
        progress=tmp_path / "progress.db",
        judge_cache=tmp_path / "cache.jsonl",
        flags=tmp_path / "flags.jsonl",
    )


def started(files, cards, judge=None, **options):
    screen = qr.QuizScreen(
        files=files,
        bank=cards,
        make_judge=lambda **_kw: judge or FakeJudge(),
        now=lambda: NOW,
    )
    options = {"seed": 1, "judge": judge is not None} | options
    screen.start(qr.RoundOptions(**options))
    return screen


def card_of(screen, cards):
    return next(c for c in cards if c.id == screen.view.card_id)


def wrong_result(files, cards, **options):
    """A screen in the result phase with the shown card marked wrong by Claude."""
    screen = started(files, cards, judge=FakeJudge(correct=False), **options)
    c = card_of(screen, cards)
    screen.submit("a wrong guess", c.id)
    assert screen.phase == "result"
    assert screen.result.right is False
    return screen, c


def right_result(files, cards):
    screen = started(files, cards)
    c = card_of(screen, cards)
    screen.submit(c.answers[0], c.id)
    assert screen.phase == "result" and screen.result.right is True
    return screen, c


def saved_flags(files):
    return block.load_flags(files.flags)


def test_round_files_flags_reads_flags_flag_file_when_built(tmp_path, monkeypatch):
    """Revised SPEC: the default is flags.FLAG_FILE, read when built."""
    monkeypatch.setattr(block, "FLAG_FILE", tmp_path / "late-flags.jsonl")
    assert qr.RoundFiles().flags == tmp_path / "late-flags.jsonl"


def test_a_new_screen_has_no_flags_and_no_flag_error(files):
    screen = qr.QuizScreen(
        files=files, bank=two_cards(), make_judge=lambda **_kw: FakeJudge()
    )
    assert screen.flagged == set()
    assert not screen.flag_error


def test_i_was_right_saves_a_flag_from_the_card_and_result(files):
    cards = two_cards()
    screen, c = wrong_result(files, cards)
    screen.flag("i_was_right", c.id, note="same idea")
    [f] = saved_flags(files)
    assert (f.kind, f.card_id, f.question, f.answers, f.typed, f.note) == (
        "i_was_right",
        c.id,
        c.question,
        list(c.answers),
        "a wrong guess",
        "same idea",
    )
    assert "different idea" in f.reason
    assert datetime.fromisoformat(f.at) == NOW
    assert screen.flagged == {"i_was_right"}
    assert not screen.flag_error


def test_reason_is_the_result_lines_joined(files):
    """SPEC: reason = the marker's lines (the result's lines), joined with ' / '."""
    screen, c = wrong_result(files, two_cards())
    screen.flag("bad_card", c.id)
    [f] = saved_flags(files)
    assert f.reason == " / ".join(screen.result.lines)


def test_bad_card_saves_even_on_a_right_answer(files):
    screen, c = right_result(files, two_cards())
    screen.flag("bad_card", c.id)
    [f] = saved_flags(files)
    assert (f.kind, f.card_id, f.typed) == ("bad_card", c.id, c.answers[0])
    assert screen.flagged == {"bad_card"}


def test_i_was_right_is_ignored_on_a_right_answer(files):
    screen, c = right_result(files, two_cards())
    screen.flag("i_was_right", c.id)
    assert saved_flags(files) == []
    assert screen.flagged == set()


def test_both_kinds_on_one_card_save_two_flags(files):
    screen, c = wrong_result(files, two_cards())
    screen.flag("i_was_right", c.id)
    screen.flag("bad_card", c.id)
    assert [f.kind for f in saved_flags(files)] == ["i_was_right", "bad_card"]
    assert screen.flagged == {"i_was_right", "bad_card"}


def test_clicking_the_same_kind_twice_saves_once(files):
    screen, c = wrong_result(files, two_cards())
    screen.flag("i_was_right", c.id)
    screen.flag("i_was_right", c.id, note="again")
    assert len(lines_of(files.flags)) == 1


def test_flag_while_asking_does_nothing(files):
    cards = two_cards()
    screen = started(files, cards)
    c = card_of(screen, cards)
    screen.flag("bad_card", c.id)
    assert not files.flags.exists() or saved_flags(files) == []
    assert screen.flagged == set()


def test_flag_in_own_mark_does_nothing(files):
    cards = two_cards()
    screen = started(files, cards)  # no Claude: a wrong answer asks for your mark
    c = card_of(screen, cards)
    screen.submit("not it at all", c.id)
    assert screen.phase == "own_mark"
    screen.flag("i_was_right", c.id)
    screen.flag("bad_card", c.id)
    assert not files.flags.exists() or saved_flags(files) == []
    assert screen.flagged == set()


def test_flag_naming_another_card_does_nothing(files):
    screen, c = wrong_result(files, two_cards())
    other = "c-2" if c.id == "c-1" else "c-1"
    screen.flag("bad_card", other)
    screen.flag("i_was_right", "not-a-card")
    assert not files.flags.exists() or saved_flags(files) == []
    assert screen.flagged == set()


def test_flag_after_ended_does_nothing(files):
    screen, c = wrong_result(files, two_cards())
    screen.stop()
    assert screen.phase == "ended"
    screen.flag("bad_card", c.id)
    assert not files.flags.exists() or saved_flags(files) == []


def test_flagged_is_emptied_on_the_next_question(files):
    cards = two_cards()
    screen, c = wrong_result(files, cards)
    screen.flag("bad_card", c.id)
    assert screen.flagged == {"bad_card"}
    screen.next(c.id)
    assert screen.phase == "asking"
    assert screen.flagged == set()


def test_the_next_card_can_be_flagged_again(files):
    cards = two_cards()
    screen, first = wrong_result(files, cards)
    screen.flag("i_was_right", first.id)
    screen.next(first.id)
    second = card_of(screen, cards)
    screen.submit("another wrong guess", second.id)
    screen.flag("i_was_right", second.id)
    assert [f.card_id for f in saved_flags(files)] == [first.id, second.id]


def test_a_write_error_goes_to_flag_error_and_the_quiz_goes_on(tmp_path):
    blocker = tmp_path / "a-file"
    blocker.write_text("not a folder", encoding="utf-8")
    files = qr.RoundFiles(
        progress=tmp_path / "progress.db",
        judge_cache=tmp_path / "cache.jsonl",
        flags=blocker / "flags.jsonl",  # its folder is a file: can't be written
    )
    cards = two_cards()
    screen, c = wrong_result(files, cards)
    screen.flag("bad_card", c.id)  # must not raise
    assert isinstance(screen.flag_error, str) and screen.flag_error
    assert "\n" not in screen.flag_error.strip()
    assert screen.phase == "result"
    screen.next(c.id)
    assert screen.phase == "asking"


def test_a_retry_that_saves_clears_the_old_flag_error(tmp_path):
    blocker = tmp_path / "a-file"
    blocker.write_text("not a folder", encoding="utf-8")
    files = qr.RoundFiles(
        progress=tmp_path / "progress.db",
        judge_cache=tmp_path / "cache.jsonl",
        flags=blocker / "flags.jsonl",
    )
    screen, c = wrong_result(files, two_cards())
    screen.flag("bad_card", c.id)
    assert screen.flag_error
    screen.files = qr.RoundFiles(
        progress=files.progress,
        judge_cache=files.judge_cache,
        flags=tmp_path / "f.jsonl",
    )
    screen.flag("bad_card", c.id)
    assert screen.flag_error is None
    assert "bad_card" in screen.flagged


def test_flag_works_with_save_off(files):
    screen, c = wrong_result(files, two_cards(), save=False)
    screen.flag("i_was_right", c.id)
    assert [f.kind for f in saved_flags(files)] == ["i_was_right"]
    assert not files.progress.exists()


def test_bad_card_does_not_change_the_score_or_the_saved_answer(files):
    """Revised (ADR 0014): only "Bad card" leaves the score and box alone now."""
    cards = two_cards()[:1]
    screen, c = wrong_result(files, cards)
    before = screen.result
    store = ProgressStore(files.progress)
    box_before = store.box(c.id, "recall")
    screen.flag("bad_card", c.id)
    assert screen.result == before
    [saved] = store.answers()
    assert saved.correct is False
    assert store.box(c.id, "recall") == box_before
    assert screen.overruled == 0
    screen.next(c.id)
    assert screen.summary[0] == "Score: 0 / 1"


# --- "I was right" counts it right (ADR 0014) ---------------------------------------------


def test_counted_right_wording():
    assert qr.COUNTED_RIGHT == "✓ Counted as right (you said you were right)."


def test_i_was_right_overrules_the_saved_answer_and_moves_the_box(files):
    cards = two_cards()[:1]
    screen, c = wrong_result(files, cards)
    store = ProgressStore(files.progress)
    assert store.box(c.id, "recall").box == 1
    screen.flag("i_was_right", c.id)
    [saved] = store.answers()  # changed in place, not a second answer
    assert saved.correct is True
    assert saved.decided_by == "self"
    assert saved.typed == "a wrong guess"
    note = store.box(c.id, "recall")
    assert note.box == 1  # a new card counted right stays in box 1 (ADR 0017)
    assert note.due == saved.at  # no wait: due again at once
    assert (note.right, note.wrong) == (1, 0)
    assert not screen.flag_error
    assert "i_was_right" in screen.flagged  # in once counted right
    assert [f.kind for f in saved_flags(files)] == ["i_was_right"]


def test_i_was_right_replaces_the_result_with_counted_right_first(files):
    screen, c = wrong_result(files, two_cards())
    before = screen.result
    assert before.disputable is True
    screen.flag("i_was_right", c.id)
    after = screen.result
    assert screen.phase == "result"
    assert after.right is True
    assert after.disputable is False
    assert after.lines[0] == qr.COUNTED_RIGHT
    assert any("different idea" in line for line in after.lines[1:])  # Claude below
    assert qr.NOT_THIS_TIME in before.lines
    assert after.lines == [
        qr.COUNTED_RIGHT,
        *[line for line in before.lines if line != qr.NOT_THIS_TIME],
    ]
    assert (after.card_id, after.typed, after.receipt, after.warning) == (
        before.card_id,
        before.typed,
        before.receipt,
        before.warning,
    )


def test_i_was_right_counts_in_the_rounds_score(files):
    cards = two_cards()[:1]
    screen, c = wrong_result(files, cards)
    assert screen.overruled == 0
    screen.flag("i_was_right", c.id)
    assert screen.overruled == 1
    screen.next(c.id)
    assert screen.phase == "ended"
    assert screen.summary[0] == "Score: 1 / 1"


def test_overruled_starts_at_zero_and_is_reset_by_start(files):
    cards = two_cards()[:1]
    fresh = qr.QuizScreen(files=files, bank=cards, make_judge=lambda **_kw: None)
    assert fresh.overruled == 0
    screen, c = wrong_result(files, cards, save=False)
    screen.flag("i_was_right", c.id)
    assert screen.overruled == 1
    screen.next(c.id)
    screen.new_quiz()
    screen.start(qr.RoundOptions(seed=1, judge=True, save=False))
    assert screen.overruled == 0


@pytest.mark.parametrize(
    ("options", "last_line"),
    [({"save": False}, None), ({"practise": True}, "Practise: nothing saved")],
    ids=["save-off", "practise"],
)
def test_i_was_right_when_not_saving_saves_the_flag_and_counts_the_score(
    files, options, last_line
):
    cards = two_cards()[:1]
    screen, c = wrong_result(files, cards, **options)
    before = screen.result
    screen.flag("i_was_right", c.id)
    assert [f.kind for f in saved_flags(files)] == ["i_was_right"]
    assert not screen.flag_error
    after = screen.result  # replaced as when saving
    assert (after.right, after.disputable) == (True, False)
    assert after.lines == [
        qr.COUNTED_RIGHT,
        *[line for line in before.lines if line != qr.NOT_THIS_TIME],
    ]
    assert screen.overruled == 1
    assert "i_was_right" in screen.flagged
    assert not files.progress.exists()
    screen.next(c.id)
    assert screen.summary[0] == "Score: 1 / 1"
    if last_line:
        assert last_line in screen.summary
    else:
        assert screen.summary == ["Score: 1 / 1"]


def _overrule_raises(self, card_id):
    raise ProgressFileError("the progress file is busy")


def _overrule_value_error(self, card_id):
    raise ValueError("no saved answer for that card")


@pytest.mark.parametrize(
    "overrule",
    [_overrule_raises, _overrule_value_error, lambda self, card_id: False],
    ids=["progress-file-error", "value-error", "returns-false"],
)
def test_overrule_failing_sets_flag_error_and_keeps_the_flag(
    files, monkeypatch, overrule
):
    monkeypatch.setattr(study.Saver, "overrule", overrule)
    cards = two_cards()[:1]
    screen, c = wrong_result(files, cards)
    before = screen.result
    screen.flag("i_was_right", c.id)  # must not raise
    assert isinstance(screen.flag_error, str) and screen.flag_error
    assert "mark" in screen.flag_error.lower()
    assert [f.kind for f in saved_flags(files)] == ["i_was_right"]
    [saved] = ProgressStore(files.progress).answers()
    assert saved.correct is False
    assert screen.result == before  # result, score and overruled unchanged
    assert screen.overruled == 0
    assert "i_was_right" not in screen.flagged  # the button stays for a retry
    screen.next(c.id)
    assert screen.summary[0] == "Score: 0 / 1"


def test_a_second_click_after_a_failed_overrule_retries_without_a_second_flag(
    files, monkeypatch
):
    calls = []
    real = study.Saver.overrule

    def flaky(self, card_id):
        calls.append(card_id)
        if len(calls) == 1:
            raise ProgressFileError("the progress file is busy")
        return real(self, card_id)

    monkeypatch.setattr(study.Saver, "overrule", flaky)
    screen, c = wrong_result(files, two_cards()[:1])
    screen.flag("i_was_right", c.id)
    assert screen.flag_error
    assert "i_was_right" not in screen.flagged
    screen.flag("i_was_right", c.id)  # retry
    assert calls == [c.id, c.id]
    assert not screen.flag_error
    assert [f.kind for f in saved_flags(files)] == ["i_was_right"]  # saved once
    assert "i_was_right" in screen.flagged
    assert screen.result.right is True and screen.overruled == 1
    [saved] = ProgressStore(files.progress).answers()
    assert saved.correct is True
    screen.flag("i_was_right", c.id)  # a third click does nothing
    assert calls == [c.id, c.id]
    assert len(saved_flags(files)) == 1


def test_a_failed_flag_save_overrules_nothing(tmp_path):
    blocker = tmp_path / "a-file"
    blocker.write_text("not a folder", encoding="utf-8")
    files = qr.RoundFiles(
        progress=tmp_path / "progress.db",
        judge_cache=tmp_path / "cache.jsonl",
        flags=blocker / "flags.jsonl",  # can't be written
    )
    screen, c = wrong_result(files, two_cards()[:1])
    before = screen.result
    store = ProgressStore(files.progress)
    box_before = store.box(c.id, "recall")
    screen.flag("i_was_right", c.id)  # must not raise
    assert screen.flag_error
    [saved] = store.answers()
    assert saved.correct is False
    assert store.box(c.id, "recall") == box_before
    assert screen.result == before
    assert screen.overruled == 0
    assert "i_was_right" not in screen.flagged
    screen.next(c.id)
    assert screen.summary[0] == "Score: 0 / 1"


# --- CLI: longevity flags [--add-to-exams] ---------------------------------------------


@pytest.fixture
def cli_files(tmp_path, monkeypatch):
    """Inbox, marking eval and bank all temp; the CLI never sees the real ones."""
    inbox = tmp_path / "flags.jsonl"
    eval_file = tmp_path / "marking_eval.jsonl"
    eval_file.write_text(
        case(card_id="c-1", typed="already labelled", expected=False).model_dump_json()
        + "\n",
        encoding="utf-8",
    )
    # load_flags() with no path reads flags.FLAG_FILE at call time (revised SPEC)
    for module in (block, cli):
        monkeypatch.setattr(module, "FLAG_FILE", inbox, raising=False)
    monkeypatch.setattr(cli, "MARKING_EVAL_FILE", eval_file, raising=False)
    monkeypatch.setattr(
        cli, "load_marking_cases", lambda *_a, **_k: load_marking_cases(eval_file)
    )
    monkeypatch.setattr(cli, "load_cards", lambda *_a, **_k: two_cards())
    return inbox, eval_file


def run_cli(capsys, *args):
    code = cli.main(list(args))
    captured = capsys.readouterr()
    return code, captured.out + captured.err


def test_cli_no_flags_yet(cli_files, capsys):
    code, out = run_cli(capsys, "flags")
    assert code == 0
    assert "no flags yet" in out


def test_cli_lists_each_flag_and_the_totals(cli_files, capsys):
    inbox, _ = cli_files
    block.add_flag(flag(card_id="c-1", typed="my words", note="same idea"), inbox)
    block.add_flag(flag(card_id="c-2", typed="other words"), inbox)
    block.add_flag(flag(kind="bad_card", card_id="c-2", typed=""), inbox)
    code, out = run_cli(capsys, "flags")
    assert code == 0
    lines = out.splitlines()
    assert 'i_was_right c-1: "my words" same idea' in lines
    assert any(x.startswith('i_was_right c-2: "other words"') for x in lines)
    assert any(x.startswith('bad_card c-2: ""') for x in lines)
    assert "3 flags: 2 I was right, 1 bad card" in out


def test_cli_listing_changes_no_file(cli_files, capsys):
    inbox, eval_file = cli_files
    block.add_flag(flag(), inbox)
    before = (inbox.read_bytes(), eval_file.read_bytes())
    run_cli(capsys, "flags")
    assert (inbox.read_bytes(), eval_file.read_bytes()) == before


def test_cli_bad_inbox_line_prints_it_and_exits_1(cli_files, capsys):
    inbox, _ = cli_files
    block.add_flag(flag(), inbox)
    with inbox.open("a", encoding="utf-8") as fh:
        fh.write("not json\n")
    code, out = run_cli(capsys, "flags")
    assert code == 1
    assert "line 2" in out


def test_cli_add_to_exams_appends_new_cases(cli_files, capsys):
    inbox, eval_file = cli_files
    old_lines = lines_of(eval_file)
    block.add_flag(flag(card_id="c-2", typed="my words", note="same idea"), inbox)
    block.add_flag(flag(card_id="c-1", typed="Already  labelled."), inbox)  # in exam
    code, out = run_cli(capsys, "flags", "--add-to-exams")
    assert code == 0
    assert "added 1 cases to the marker's exam" in out
    cases = load_marking_cases(eval_file)  # the whole file may be rewritten
    old = [MarkingCase.model_validate_json(x) for x in old_lines]
    assert cases[: len(old)] == old  # the old cases kept, first
    new = cases[len(old) :]
    assert new == [
        MarkingCase(
            card_id="c-2",
            typed="my words",
            expected=True,
            why="user: I was right (2026-12-04): same idea",
        )
    ]


def test_cli_add_to_exams_twice_adds_nothing_the_second_time(cli_files, capsys):
    inbox, eval_file = cli_files
    block.add_flag(flag(card_id="c-2", typed="my words"), inbox)
    assert run_cli(capsys, "flags", "--add-to-exams")[0] == 0
    after_first = eval_file.read_bytes()
    code, out = run_cli(capsys, "flags", "--add-to-exams")
    assert code == 0
    assert "added 0 cases to the marker's exam" in out
    assert eval_file.read_bytes() == after_first


def test_cli_add_to_exams_skips_cut_cards_naming_them(cli_files, capsys):
    inbox, eval_file = cli_files
    block.add_flag(flag(card_id="gone-card", typed="my words"), inbox)
    block.add_flag(flag(card_id="c-2", typed="kept words"), inbox)
    code, out = run_cli(capsys, "flags", "--add-to-exams")
    assert code == 0
    assert any("gone-card" in x for x in out.splitlines())
    cases = load_marking_cases(eval_file)
    assert "gone-card" not in {c.card_id for c in cases}
    assert ("c-2", "kept words") in {(c.card_id, c.typed) for c in cases}


def test_cli_add_to_exams_lists_bad_cards_to_triage_and_never_adds_them(
    cli_files, capsys
):
    inbox, eval_file = cli_files
    before = eval_file.read_bytes()
    block.add_flag(
        flag(kind="bad_card", card_id="c-2", typed="", note="two answers"), inbox
    )
    code, out = run_cli(capsys, "flags", "--add-to-exams")
    assert code == 0
    assert "to triage (bad cards):" in out
    after_header = out.split("to triage (bad cards):", 1)[1]
    assert "c-2" in after_header
    assert "added 0 cases to the marker's exam" in out
    assert eval_file.read_bytes() == before


def test_cli_add_to_exams_with_no_flags_says_so(cli_files, capsys):
    _, eval_file = cli_files
    before = eval_file.read_bytes()
    code, out = run_cli(capsys, "flags", "--add-to-exams")
    assert code == 0
    assert "no flags yet" in out
    assert eval_file.read_bytes() == before


def test_cli_add_to_exams_bad_inbox_line_exits_1_and_writes_nothing(cli_files, capsys):
    inbox, eval_file = cli_files
    before = eval_file.read_bytes()
    inbox.write_text("{broken\n", encoding="utf-8")
    code, out = run_cli(capsys, "flags", "--add-to-exams")
    assert code == 1
    assert "line 1" in out
    assert eval_file.read_bytes() == before


# --- revised after /code-review (2026-12-04) --------------------------------------------


def test_add_and_load_with_no_path_use_the_patched_flag_file(tmp_path, monkeypatch):
    path = tmp_path / "patched" / "flags.jsonl"
    monkeypatch.setattr(block, "FLAG_FILE", path)
    f = flag()
    block.add_flag(f)
    assert path.is_file()
    assert block.load_flags() == [f]


def test_load_bom_only_or_blank_file_gives_empty_list(tmp_path):
    path = tmp_path / "flags.jsonl"
    path.write_bytes("\ufeff".encode())
    assert block.load_flags(path) == []
    path.write_bytes("\ufeff\n  \n".encode())
    assert block.load_flags(path) == []


def test_disputed_labels_finds_wrong_labelled_cases_an_i_was_right_matches():
    have = [
        case(card_id="c-1", typed="telomere attrition", expected=False),
        case(card_id="c-1", typed="other", expected=False),
        case(card_id="c-2", typed="labelled right", expected=True),
    ]
    flags = [
        flag(card_id="c-1", typed="Telomere   Attrition."),
        flag(card_id="c-2", typed="labelled right"),
        flag(kind="bad_card", card_id="c-1", typed="other"),
    ]
    assert block.disputed_labels(flags, have) == [have[0]]


def test_disputed_labels_needs_the_same_card():
    have = [case(card_id="c-1", typed="telomere attrition", expected=False)]
    flags = [flag(card_id="c-2", typed="telomere attrition")]
    assert block.disputed_labels(flags, have) == []


def test_cli_add_to_exams_prints_disputed_and_never_flips_it(cli_files, capsys):
    inbox, eval_file = cli_files  # the exam has c-1 "already labelled" -> False
    before = load_marking_cases(eval_file)
    block.add_flag(flag(card_id="c-1", typed="Already labelled"), inbox)
    code, out = run_cli(capsys, "flags", "--add-to-exams")
    assert code == 0
    assert (
        'disputed: c-1 "already labelled" is labelled wrong in the exam; '
        "settle it by hand" in out
    )
    assert load_marking_cases(eval_file) == before


def test_cli_add_to_exams_skips_a_now_accepted_answer(cli_files, capsys):
    inbox, eval_file = cli_files
    before = load_marking_cases(eval_file)
    block.add_flag(flag(card_id="c-2", typed="Second  Answer."), inbox)
    code, out = run_cli(capsys, "flags", "--add-to-exams")
    assert code == 0
    assert "skipped c-2: now an accepted answer (tests nothing)" in out
    assert "added 0 cases to the marker's exam" in out
    assert load_marking_cases(eval_file) == before


def test_cli_prints_multi_line_typed_and_note_on_one_line(cli_files, capsys):
    inbox, _ = cli_files
    block.add_flag(
        flag(card_id="c-1", typed="line one\n  line\ttwo", note="a\n\nnote"), inbox
    )
    code, out = run_cli(capsys, "flags")
    assert code == 0
    [line] = [x for x in out.splitlines() if x.startswith("i_was_right c-1")]
    assert '"line one line two"' in line
    assert line.endswith("a note") or "a note" in line
    assert "line two" not in out.replace(line, "")  # nothing spilled to a new line


def test_cli_bad_card_triage_prints_on_one_line(cli_files, capsys):
    inbox, _ = cli_files
    block.add_flag(
        flag(kind="bad_card", card_id="c-2", typed="", note="two\nright answers"),
        inbox,
    )
    code, out = run_cli(capsys, "flags", "--add-to-exams")
    assert code == 0
    assert "two right answers" in out
    assert not any(x.strip() == "right answers" for x in out.splitlines())


# --- ResultView.disputable / "I was right" only disputes Claude ---------------------------


@pytest.mark.parametrize("source", ["claude", "cache"])
def test_disputable_when_claude_marked_a_typed_answer_wrong(files, source):
    cards = two_cards()
    screen = started(files, cards, judge=FakeJudge(correct=False, source=source))
    c = card_of(screen, cards)
    screen.submit("a wrong guess", c.id)
    assert screen.phase == "result"
    assert screen.result.disputable is True


@pytest.mark.parametrize("got_it", [True, False])
def test_not_disputable_after_your_own_mark(files, got_it):
    cards = two_cards()
    screen = started(files, cards)  # judge off: a wrong answer asks for your mark
    c = card_of(screen, cards)
    screen.submit("not it at all", c.id)
    assert screen.phase == "own_mark"
    screen.mark(got_it, c.id)
    assert screen.result.disputable is False
    screen.flag("i_was_right", c.id)
    assert not files.flags.exists() or saved_flags(files) == []
    assert "i_was_right" not in screen.flagged


def test_not_disputable_when_claude_couldnt_check_and_you_marked(files):
    cards = two_cards()
    judge = FakeJudge(correct=False, reason="offline", source="not_checked")
    screen = started(files, cards, judge=judge)
    c = card_of(screen, cards)
    screen.submit("a guess", c.id)
    assert screen.phase == "own_mark"
    screen.mark(False, c.id)
    assert screen.result.disputable is False


def test_not_disputable_for_a_blank_answer(files):
    cards = two_cards()
    screen = started(files, cards, judge=FakeJudge(correct=False))
    c = card_of(screen, cards)
    screen.submit("", c.id)
    assert screen.phase == "result"
    assert screen.result.disputable is False
    screen.flag("i_was_right", c.id)
    assert not files.flags.exists() or saved_flags(files) == []


def test_not_disputable_for_a_right_answer(files):
    screen, _ = right_result(files, two_cards())
    assert screen.result.disputable is False


def test_not_disputable_when_claude_said_right(files):
    cards = two_cards()
    screen = started(files, cards, judge=FakeJudge(correct=True, reason="same idea"))
    c = card_of(screen, cards)
    screen.submit("the same in other words", c.id)
    assert screen.result.right is True
    assert screen.result.disputable is False


def test_bad_card_still_saves_when_not_disputable(files):
    cards = two_cards()
    screen = started(files, cards)
    c = card_of(screen, cards)
    screen.submit("not it at all", c.id)
    screen.mark(False, c.id)
    screen.flag("bad_card", c.id)
    assert [f.kind for f in saved_flags(files)] == ["bad_card"]


def test_result_view_disputable_defaults_to_false():
    fields = (
        qr.ResultView.__dataclass_fields__
        if hasattr(qr.ResultView, "__dataclass_fields__")
        else qr.ResultView.model_fields
    )
    assert fields["disputable"].default is False


def test_flag_error_starts_none_and_is_cleared_by_the_next_try(tmp_path):
    blocker = tmp_path / "a-file"
    blocker.write_text("not a folder", encoding="utf-8")
    files = qr.RoundFiles(
        progress=tmp_path / "progress.db",
        judge_cache=tmp_path / "cache.jsonl",
        flags=blocker / "flags.jsonl",
    )
    cards = two_cards()
    screen, c = wrong_result(files, cards)
    assert screen.flag_error is None
    screen.flag("bad_card", c.id)
    assert screen.flag_error
    blocker.unlink()  # now the folder can be made
    screen.flag("i_was_right", c.id)
    assert screen.flag_error is None
    assert [f.kind for f in saved_flags(files)] == ["i_was_right"]


# --- the "What this is" line stays out of a flag's reason (quiz_round, ADR 0016) -----


def test_reason_leaves_out_the_what_this_is_line(files):
    about = "Telomeres are the protective caps on the ends of chromosomes."
    cards = [c.model_copy(update={"about": about}) for c in two_cards()]
    screen, c = wrong_result(files, cards)
    assert screen.result.lines[-1] == f"What this is: {about}"
    screen.flag("bad_card", c.id)
    [f] = saved_flags(files)
    assert "What this is" not in f.reason
    assert f.reason == " / ".join(screen.result.lines[:-1])
    assert "different idea" in f.reason
