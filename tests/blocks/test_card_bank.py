"""Tests for the card_bank block: the contract (ID card + SPEC.md) and the behaviour.

The behaviour tests are written from SPEC.md alone (test-first). They reach the block
through the module (`block.load_cards`, `block.LongevityCard`, `block.CARDS_DIR`, the
same names as `from longevity_trainer.blocks.card_bank import ...`) so each test fails
on its own until the code exists, instead of the whole file failing at import.
"""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

import longevity_trainer.blocks.card_bank as block
from quizkit.blocks.base import missing_spec_sections, spec_section
from quizkit.models import Card, Question
from quizkit.modes import Mode, build_question

SPEC_MD = Path(block.__file__).parent / "SPEC.md"
PROJECT_ROOT = Path(__file__).resolve().parents[2]
REAL_CARDS = PROJECT_ROOT / "data" / "cards"
KINDS = {"name", "fact", "term", "explain"}


# Contract


def test_block_spec_matches():
    assert block.BLOCK_SPEC.name == "card_bank"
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
    for name in ["MONTHS", "month_name", "AS_OF_DATE"]:  # revised 2026-12-07
        assert name in block.BLOCK_SPEC.outputs
        assert hasattr(block, name)


# Helpers


def card(id="c1", **changes) -> dict:
    """A valid card as a dict; `changes` override fields (None removes one)."""
    data = {
        "id": id,
        "kind": "name",
        "topic": "telomere attrition",
        "question": "Which hallmark is the shortening of chromosome ends?",
        "answers": ["telomere attrition", "telomere shortening"],
        "receipt": {
            "source": "hallmarks-of-aging-2023",
            "quote": "telomeres undergo a substantial shortening",
            "page": 9,
        },
    }
    data.update(changes)
    return {k: v for k, v in data.items() if v is not None}


def receipt(**changes) -> dict:
    data = {"source": "s", "quote": "telomeres undergo shortening", "page": 9}
    data.update(changes)
    return data


def write(path: Path, *lines) -> Path:
    """Write lines (dicts become JSON, strings go in as-is) to a .jsonl file."""
    text = "\n".join(json.dumps(x) if isinstance(x, dict) else x for x in lines)
    path.write_text(text + "\n", encoding="utf-8")
    return path


# Loads


def test_loads_files_in_name_order_then_line_order(tmp_path):
    write(tmp_path / "b.jsonl", card("b1"), card("b2"))
    write(tmp_path / "a.jsonl", card("a1"), card("a2"))
    cards = block.load_cards(tmp_path)
    assert [c.id for c in cards] == ["a1", "a2", "b1", "b2"]
    assert all(isinstance(c, block.LongevityCard) for c in cards)


def test_blank_lines_are_skipped(tmp_path):
    write(tmp_path / "a.jsonl", "", card("a1"), "   ", "", card("a2"), "")
    assert [c.id for c in block.load_cards(tmp_path)] == ["a1", "a2"]


def test_only_jsonl_files_are_read(tmp_path):
    write(tmp_path / "a.jsonl", card("a1"))
    (tmp_path / "notes.txt").write_text("not a card\n", encoding="utf-8")
    (tmp_path / "old.json").write_text("{broken", encoding="utf-8")
    assert [c.id for c in block.load_cards(tmp_path)] == ["a1"]


def test_subfolders_are_ignored(tmp_path):
    write(tmp_path / "a.jsonl", card("a1"))
    sub = tmp_path / "drafts"
    sub.mkdir()
    write(sub / "b.jsonl", card("a1"), "{broken")  # repeat + bad line, never read
    (tmp_path / "folder.jsonl").mkdir()  # a folder named like a card file
    assert [c.id for c in block.load_cards(tmp_path)] == ["a1"]


def test_file_starting_with_utf8_bom_loads(tmp_path):
    path = tmp_path / "a.jsonl"
    path.write_bytes(b"\xef\xbb\xbf" + (json.dumps(card("a1")) + "\n").encode())
    (c,) = block.load_cards(tmp_path)
    assert c.id == "a1"


def test_non_utf8_file_raises_value_error_naming_file(tmp_path):
    write(tmp_path / "a.jsonl", card("a1"))
    line = json.dumps(card("b1", topic="café"), ensure_ascii=False)
    (tmp_path / "latin.jsonl").write_bytes(line.encode("latin-1") + b"\n")  # é = 0xE9
    with pytest.raises(ValueError, match=r"latin\.jsonl"):
        block.load_cards(tmp_path)


def test_card_fields_are_loaded(tmp_path):
    write(tmp_path / "a.jsonl", card("a1"))
    (c,) = block.load_cards(tmp_path)
    assert c.kind == "name"
    assert c.topic == "telomere attrition"
    assert c.question == "Which hallmark is the shortening of chromosome ends?"
    assert c.answers == ["telomere attrition", "telomere shortening"]
    assert c.receipt.source == "hallmarks-of-aging-2023"
    assert c.receipt.quote == "telomeres undergo a substantial shortening"
    assert c.receipt.page == 9


def test_receipt_is_the_quizkit_receipt(tmp_path):
    from quizkit.blocks.receipts import Receipt

    write(tmp_path / "a.jsonl", card("a1"))
    (c,) = block.load_cards(tmp_path)
    assert isinstance(c.receipt, Receipt)


def test_surrounding_spaces_are_stripped(tmp_path):
    write(
        tmp_path / "a.jsonl",
        card(
            "  a1 ",
            kind=" fact ",
            topic="  sleep  ",
            question="  What does sleep clear from the brain?  ",
            answers=["  waste  ", " amyloid"],
        ),
    )
    (c,) = block.load_cards(tmp_path)
    assert c.id == "a1"
    assert c.kind == "fact"
    assert c.topic == "sleep"
    assert c.question == "What does sleep clear from the brain?"
    assert c.answers == ["waste", "amyloid"]


@pytest.mark.parametrize("kind", sorted(KINDS))
def test_every_allowed_kind_loads(tmp_path, kind):
    write(tmp_path / "a.jsonl", card("a1", kind=kind))
    assert block.load_cards(tmp_path)[0].kind == kind


def test_card_is_frozen(tmp_path):
    write(tmp_path / "a.jsonl", card("a1"))
    (c,) = block.load_cards(tmp_path)
    with pytest.raises(ValidationError):  # frozen: no changes after loading
        c.id = "changed"


def test_root_and_cards_dir_are_exported():
    from longevity_trainer.blocks.card_bank import CARDS_DIR, ROOT

    assert isinstance(ROOT, Path)
    assert isinstance(CARDS_DIR, Path)
    assert CARDS_DIR == ROOT / "data" / "cards"
    assert ROOT.resolve() == PROJECT_ROOT


def test_default_folder_is_the_project_cards():
    assert Path(block.CARDS_DIR).resolve() == REAL_CARDS.resolve()
    assert [c.id for c in block.load_cards()] == [
        c.id for c in block.load_cards(REAL_CARDS)
    ]


# to_quizkit


def test_to_quizkit_makes_a_quizkit_card(tmp_path):
    write(tmp_path / "a.jsonl", card("a1", kind="term", topic="autophagy"))
    (c,) = block.load_cards(tmp_path)
    q = c.to_quizkit()
    assert isinstance(q, Card)
    assert q.id == "a1"
    assert q.answers == ["telomere attrition", "telomere shortening"]
    assert q.fields == {
        "question": "Which hallmark is the shortening of chromosome ends?",
        "kind": "term",
        "topic": "autophagy",
    }
    assert q.level == 1


# difficulty


def test_line_without_difficulty_loads_as_none(tmp_path):
    write(tmp_path / "a.jsonl", card("a1"))
    (c,) = block.load_cards(tmp_path)
    assert c.difficulty is None


@pytest.mark.parametrize("level", ["easy", "hard"])
def test_easy_and_hard_difficulty_load(tmp_path, level):
    write(tmp_path / "a.jsonl", card("a1", difficulty=level))
    (c,) = block.load_cards(tmp_path)
    assert c.difficulty == level


def test_difficulty_null_loads_as_none(tmp_path):
    write(tmp_path / "a.jsonl", '{"difficulty": null, ' + json.dumps(card("a1"))[1:])
    (c,) = block.load_cards(tmp_path)
    assert c.difficulty is None


def test_other_difficulty_raises_value_error_with_file_and_line(tmp_path):
    write(tmp_path / "hallmarks.jsonl", card("ok1"), card("x", difficulty="medium"))
    with pytest.raises(ValueError) as err:
        block.load_cards(tmp_path)
    assert "hallmarks.jsonl" in str(err.value)
    assert "line 2" in str(err.value)


@pytest.mark.parametrize("level", ["easy", "hard", None])
def test_card_dumped_with_model_dump_json_loads_back_the_same(tmp_path, level):
    write(tmp_path / "a.jsonl", card("a1", difficulty=level))
    (c,) = block.load_cards(tmp_path)
    (tmp_path / "a.jsonl").write_text(c.model_dump_json() + "\n", encoding="utf-8")
    (again,) = block.load_cards(tmp_path)
    assert again == c
    assert again.difficulty == level


# to_question


@pytest.mark.parametrize("kind", ["name", "fact", "term", "explain"])
def test_to_question_is_the_card_as_the_quiz_asks_it(tmp_path, kind):
    write(tmp_path / "a.jsonl", card("a1", kind=kind, topic="autophagy"))
    (c,) = block.load_cards(tmp_path)
    q = c.to_question()
    assert isinstance(q, Question)
    assert q.card_id == "a1"
    assert q.mode == kind
    assert q.shown == {
        "question": "Which hallmark is the shortening of chromosome ends?"
    }
    assert q.accepted_answers == ["telomere attrition", "telomere shortening"]


def test_to_question_matches_build_question_on_to_quizkit(tmp_path):
    """SPEC: built by build_question(card.to_quizkit(), Mode(kind, ["question"]))."""
    write(tmp_path / "a.jsonl", card("a1", kind="explain", answers=[" x ", "y"]))
    (c,) = block.load_cards(tmp_path)
    expected = build_question(c.to_quizkit(), Mode(name="explain", show=["question"]))
    assert c.to_question() == expected
    assert c.to_question().accepted_answers == ["x", "y"]


def test_every_real_card_becomes_a_question():
    for c in block.load_cards():
        q = c.to_question()
        assert (q.card_id, q.mode, q.shown) == (c.id, c.kind, {"question": c.question})


# Failure modes: a bad line -> ValueError naming the file and the line number

BAD_LINES = {
    "bad JSON": '{"id": "x", "kind": ',
    "not an object": '["a", "list"]',
    "missing field": card("x", question=None),
    "missing receipt": card("x", receipt=None),
    "unknown field": card("x", difficulty=3),
    "unknown kind": card("x", kind="trivia"),
    "blank answer": card("x", answers=["telomere attrition", "   "]),
    "no answers": card("x", answers=[]),
    "blank id": card("   "),
    "blank topic": card("x", topic="  "),
    "short question": card("x", question="Why age?"),
    "short quote": card("x", receipt=receipt(quote="telomeres")),
    "empty source": card("x", receipt=receipt(source="")),
    "spaces-only source": card("x", receipt=receipt(source="   ")),
    "page zero": card("x", receipt=receipt(page=0)),
    "receipt unknown field": card("x", receipt=receipt(url="https://example.org")),
}


@pytest.mark.parametrize("bad", BAD_LINES.values(), ids=BAD_LINES.keys())
def test_bad_line_raises_value_error_with_file_and_line(tmp_path, bad):
    write(tmp_path / "a.jsonl", card("ok1"))
    write(tmp_path / "hallmarks.jsonl", card("ok2"), card("ok3"), bad)
    with pytest.raises(ValueError) as err:
        block.load_cards(tmp_path)
    message = str(err.value)
    assert "hallmarks.jsonl" in message
    assert "line 3" in message


def test_line_number_counts_blank_lines(tmp_path):
    """Line numbers are the file's own (as in an editor), so blank lines count."""
    write(tmp_path / "a.jsonl", card("ok1"), "", card("x", kind="trivia"))
    with pytest.raises(ValueError, match=r"a\.jsonl line 3"):
        block.load_cards(tmp_path)


def test_question_needs_at_least_ten_characters(tmp_path):
    write(tmp_path / "a.jsonl", card("a1", question="Name it?!!"))  # exactly 10
    assert block.load_cards(tmp_path)[0].question == "Name it?!!"
    write(tmp_path / "a.jsonl", card("a1", question="Name it?!"))  # 9
    with pytest.raises(ValueError, match="line 1"):
        block.load_cards(tmp_path)


def test_model_rejects_unknown_fields_directly():
    with pytest.raises(ValueError):
        block.LongevityCard(**card("x", difficulty=3))


# Failure modes: repeated ids, empty folder, missing folder


def test_repeated_id_in_one_file_raises(tmp_path):
    write(tmp_path / "a.jsonl", card("dup"), card("ok"), card("dup"))
    with pytest.raises(ValueError, match="dup"):
        block.load_cards(tmp_path)


def test_repeated_id_across_files_raises(tmp_path):
    write(tmp_path / "a.jsonl", card("dup-1"), card("dup-2"))
    write(tmp_path / "b.jsonl", card("ok"), card("dup-2"), card("dup-1"))
    with pytest.raises(ValueError) as err:
        block.load_cards(tmp_path)
    assert "dup-1" in str(err.value)
    assert "dup-2" in str(err.value)


def test_empty_folder_raises(tmp_path):
    with pytest.raises(ValueError, match="no cards found"):
        block.load_cards(tmp_path)


def test_folder_without_jsonl_files_raises(tmp_path):
    (tmp_path / "readme.txt").write_text("hello\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no cards found"):
        block.load_cards(tmp_path)


def test_folder_with_only_blank_lines_raises(tmp_path):
    write(tmp_path / "a.jsonl", "", "   ", "")
    (tmp_path / "b.jsonl").write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="no cards found"):
        block.load_cards(tmp_path)


def test_missing_folder_raises_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        block.load_cards(tmp_path / "nope")


# The real bank (a guard on the committed data)


def test_real_bank_loads_at_least_15_valid_cards():
    cards = block.load_cards(REAL_CARDS)
    assert len(cards) >= 15
    assert {c.kind for c in cards} <= KINDS
    assert len({c.id for c in cards}) == len(cards)
    assert all(isinstance(c.to_quizkit(), Card) for c in cards)


# ---- Added for the "What this is" line (SPEC revised 2026-12-06, ADR 0016) --------


def test_about_max_chars_is_300():
    assert block.ABOUT_MAX_CHARS == 300


def test_about_defaults_to_blank():
    assert block.LongevityCard.model_validate(card()).about == ""


def test_about_is_read_and_stripped():
    c = block.LongevityCard.model_validate(card(about="  A hormone made in fat.  "))
    assert c.about == "A hormone made in fat."


def test_about_of_300_chars_is_fine_301_is_rejected():
    assert len(block.LongevityCard.model_validate(card(about="a" * 300)).about) == 300
    with pytest.raises(ValidationError):
        block.LongevityCard.model_validate(card(about="a" * 301))


def test_old_card_file_without_about_still_loads(tmp_path):
    write(tmp_path / "a.jsonl", card("a1"), card("a2", about="A protein."))
    old, new = block.load_cards(tmp_path)
    assert (old.about, new.about) == ("", "A protein.")


# as_of (SPEC revised 2026-12-07, ADR 0018)

MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
DATED_Q = "As of December 2026, which hallmark is the shortening of chromosome ends?"


def _dated_q(month: str) -> str:
    year, number = month.split("-")
    return f"As of {MONTHS[int(number) - 1]} {year}, which hallmark is shortening?"


def test_as_of_needs_its_month_at_the_start_of_the_question():
    with pytest.raises(ValidationError):  # date set, question undated
        block.LongevityCard.model_validate(card(as_of="2026-12"))
    with pytest.raises(ValidationError):  # wrong month in the question
        block.LongevityCard.model_validate(card(as_of="2026-11", question=DATED_Q))
    with pytest.raises(ValidationError):  # dated question, no as_of
        block.LongevityCard.model_validate(card(question=DATED_Q))


def test_as_of_defaults_to_none():
    assert block.LongevityCard.model_validate(card()).as_of is None


@pytest.mark.parametrize("month", ["2026-12", "2026-01", "1999-09"])
def test_valid_as_of_month_loads(month):
    assert (
        block.LongevityCard.model_validate(
            card(as_of=month, question=_dated_q(month))
        ).as_of
        == month
    )


@pytest.mark.parametrize(
    "bad", ["2026-13", "2026-00", "2026-1", "Dec 2026", "2026-12-01", "26-12", ""]
)
def test_invalid_as_of_is_rejected(bad):
    with pytest.raises(ValidationError):
        block.LongevityCard.model_validate(card(as_of=bad))


def test_bad_as_of_in_a_file_raises_value_error_with_file_and_line(tmp_path):
    write(tmp_path / "a.jsonl", card("a1"), card("a2", as_of="2026-13"))
    with pytest.raises(ValueError, match=r"a\.jsonl line 2"):
        block.load_cards(tmp_path)


def test_old_card_file_without_as_of_still_loads(tmp_path):
    write(
        tmp_path / "a.jsonl", card("a1"), card("a2", as_of="2026-12", question=DATED_Q)
    )
    old, new = block.load_cards(tmp_path)
    assert (old.as_of, new.as_of) == (None, "2026-12")


def test_as_of_is_saved_with_the_card(tmp_path):
    c = block.LongevityCard.model_validate(
        card("a1", as_of="2026-12", question=DATED_Q)
    )
    assert json.loads(c.model_dump_json())["as_of"] == "2026-12"
    (tmp_path / "a.jsonl").write_text(c.model_dump_json() + "\n", encoding="utf-8")
    assert block.load_cards(tmp_path) == [c]


def test_months_are_january_to_december():
    assert list(block.MONTHS) == MONTHS


@pytest.mark.parametrize(
    ("month", "name"), [("2026-12", "December 2026"), ("2027-01", "January 2027")]
)
def test_month_name(month, name):
    assert block.month_name(month) == name


@pytest.mark.parametrize(
    "question",
    [
        "As of December 2026, x",
        "What, as of May 2026, x",
        "AS OF DECEMBER 2026",
        "As of 2026-11, x",
    ],
)
def test_as_of_date_finds_a_date_anywhere_in_any_case(question):
    assert block.AS_OF_DATE.search(question)


@pytest.mark.parametrize(
    "question", ["Why is X regarded as of little benefit?", "As often as not, x"]
)
def test_as_of_date_ignores_as_of_not_followed_by_a_date(question):
    assert not block.AS_OF_DATE.search(question)


def test_undated_card_with_an_as_of_date_inside_the_question_is_invalid():
    question = "What, as of May 2026, is the main approved use of rapamycin?"
    with pytest.raises(ValidationError):
        block.LongevityCard.model_validate(card(question=question))


def test_undated_card_saying_regarded_as_of_little_benefit_is_valid():
    question = "Why is taurine regarded as of little benefit in people?"
    assert block.LongevityCard.model_validate(card(question=question)).as_of is None
