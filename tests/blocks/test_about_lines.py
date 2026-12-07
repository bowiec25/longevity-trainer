"""Tests for the about_lines block: contract (ID card + SPEC) and behaviour (from SPEC.md).

The real `claude` never runs: write_about gets a fake `ask` and `check`; the CLI tests
replace `write_about` on the `cli` module.
"""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

import longevity_trainer.blocks.about_lines as block
from longevity_trainer.blocks import card_writer, topic_map
from longevity_trainer.blocks.card_bank import (
    ABOUT_MAX_CHARS,
    LongevityCard,
    load_cards,
)
from longevity_trainer.blocks.card_checker import CardVerdict
from quizkit.blocks.base import missing_spec_sections, spec_section
from quizkit.claude import ClaudeError, ClaudeReply

SPEC_MD = Path(block.__file__).parent / "SPEC.md"


def test_block_spec_matches():
    assert block.BLOCK_SPEC.name == "about_lines"
    assert block.BLOCK_SPEC.kind == "agent"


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


# ---- Behaviour (from SPEC.md) ----------------------------------------------------
# The block's names are used as block.write_about / block.AboutResult / ... (not
# imported at the top), so the contract tests above still run before it is built.

TOPIC = "basics-cells"  # on the Foundations shelf in data/topics.jsonl


def make_card(card_id: str, topic: str = TOPIC, **changes) -> LongevityCard:
    data = {
        "id": card_id,
        "kind": "fact",
        "topic": topic,
        "question": f"What does the card {card_id} ask about?",
        "answers": [f"Answer one for {card_id}", f"Answer two for {card_id}"],
        "receipt": {
            "source": "cells-source",
            "quote": f"the quote from the source that backs {card_id}",
            "page": 2,
        },
    }
    return LongevityCard.model_validate({**data, **changes})


CARDS = [make_card("c-one"), make_card("c-two"), make_card("c-three")]


def reply(text: str) -> ClaudeReply:
    return ClaudeReply(
        text=text,
        model="claude-sonnet-test",
        input_tokens=100,
        output_tokens=10,
        cost_usd=0.001,
    )


def lines_json(pairs: list[tuple[str, str]]) -> str:
    return json.dumps({"lines": [{"id": i, "about": a} for i, a in pairs]})


def fake_ask(text: str | None = None, raises: Exception | None = None):
    calls: list[dict] = []

    def ask(prompt, **kwargs):
        calls.append({"prompt": prompt, **kwargs})
        if raises is not None:
            raise raises
        return reply(text if text is not None else lines_json([]))

    return ask, calls


def fake_check(answers: dict | None = None):
    """A `check` keyed by card id: "ok" (default), a list of rules, or an exception."""
    answers = answers or {}
    seen: list[LongevityCard] = []

    def check(card, **kwargs):
        seen.append(card)
        answer = answers.get(card.id, "ok")
        if isinstance(answer, Exception):
            raise answer
        if answer == "ok":
            return CardVerdict(ok=True, rules=[], reason="fine")
        return CardVerdict(ok=False, rules=answer, reason=f"breaks {answer}")

    check.seen = seen
    return check


def run(text=None, cards=CARDS, check=None, **kwargs):
    ask, calls = fake_ask(text)
    check = check or fake_check()
    result = block.write_about(cards, ask=ask, check=check, **kwargs)
    return result, calls, check


GOOD = lines_json(
    [
        ("c-one", "  Line for one.  "),
        ("c-two", "Line for two."),
        ("c-three", "Line for three."),
    ]
)


# -- Constants and prompt ------------------------------------------------------------


def test_prompt_version_is_2():
    assert block.PROMPT_VERSION == "2"


def test_about_rule_is_shared_word_for_word_with_the_writer():
    assert isinstance(card_writer.ABOUT_RULE, str) and card_writer.ABOUT_RULE.strip()
    assert card_writer.ABOUT_RULE in card_writer.SYSTEM
    assert card_writer.ABOUT_RULE in block.SYSTEM


def test_schema_has_lines_of_id_and_about_only():
    lines = block.SCHEMA["properties"]["lines"]
    item = lines["items"]
    assert set(item["properties"]) == {"id", "about"}
    assert set(item.get("required", [])) == {"id", "about"}
    assert item.get("additionalProperties") is False
    assert "lines" in block.SCHEMA.get("required", [])


def test_prompt_has_topic_shelf_and_every_card_part():
    _, calls, _ = run(GOOD)
    assert len(calls) == 1
    prompt = calls[0]["prompt"]
    assert f"Topic: {TOPIC}" in prompt
    shelf = topic_map.shelf_line(TOPIC)
    assert shelf.strip() == "Shelf: Foundations"
    assert shelf.strip() in prompt
    for card in CARDS:
        assert f"Card {card.id}" in prompt
        assert f"Question: {card.question}" in prompt
        assert "Accepted answers:" in prompt
        for a in card.answers:
            assert f"- {a}" in prompt
        assert f"Quote: {card.receipt.quote}" in prompt


def test_ask_gets_system_schema_and_default_sonnet():
    _, calls, _ = run(GOOD)
    assert calls[0].get("system") == block.SYSTEM
    assert calls[0].get("json_schema") == block.SCHEMA
    assert calls[0].get("model") == "sonnet"


def test_model_is_passed_on_and_recorded():
    result, calls, _ = run(GOOD, model="haiku")
    assert calls[0].get("model") == "haiku"
    assert result.model == "haiku"
    assert result.prompt_version == block.PROMPT_VERSION


# -- Lines ---------------------------------------------------------------------------


def test_good_reply_keeps_trimmed_lines_in_card_order():
    text = lines_json(
        [("c-three", "Line for three."), ("c-one", "  Line for one.  "), ("c-two", "2")]
    )
    result, _, _ = run(text)
    assert result.lines == {
        "c-one": "Line for one.",
        "c-two": "2",
        "c-three": "Line for three.",
    }
    assert list(result.lines) == ["c-one", "c-two", "c-three"]
    assert result.dropped == {} and result.flagged == {}
    assert result.checker_errors == 0


def test_result_is_frozen():
    result, _, _ = run(GOOD)
    with pytest.raises(ValidationError):
        result.model = "other"


def test_checker_sees_each_card_with_its_line_and_nothing_else_changed():
    _, _, check = run(GOOD)
    assert [c.id for c in check.seen] == ["c-one", "c-two", "c-three"]
    want = {
        "c-one": "Line for one.",
        "c-two": "Line for two.",
        "c-three": "Line for three.",
    }
    for seen, card in zip(check.seen, CARDS, strict=True):
        assert seen.about == want[card.id]
        assert seen.question == card.question
        assert seen.answers == card.answers
        assert seen.receipt == card.receipt
        assert seen.model_copy(update={"about": ""}) == card


def test_card_left_out_is_dropped_and_not_checked():
    text = lines_json([("c-one", "Line one."), ("c-three", "Line three.")])
    result, _, check = run(text)
    assert result.dropped == {"c-two": "no line written"}
    assert list(result.lines) == ["c-one", "c-three"]
    assert "c-two" not in [c.id for c in check.seen]


@pytest.mark.parametrize("blank", ["", "   "])
def test_blank_line_is_dropped_and_not_checked(blank):
    text = lines_json([("c-one", blank), ("c-two", "Two."), ("c-three", "Three.")])
    result, _, check = run(text)
    assert result.dropped == {"c-one": "blank line"}
    assert "c-one" not in result.lines
    assert "c-one" not in [c.id for c in check.seen]


def test_line_of_301_characters_is_dropped_and_not_checked():
    assert ABOUT_MAX_CHARS == 300
    text = lines_json([("c-one", "x" * 301), ("c-two", "Two."), ("c-three", "Three.")])
    result, _, check = run(text)
    assert result.dropped == {"c-one": "line too long (301 characters)"}
    assert "c-one" not in [c.id for c in check.seen]


def test_line_of_exactly_300_characters_is_kept():
    text = lines_json([("c-one", "x" * 300)])
    result, _, _ = run(text, cards=CARDS[:1])
    assert result.lines == {"c-one": "x" * 300}


def test_length_is_counted_after_trimming():
    text = lines_json([("c-one", "  " + "x" * 300 + "  ")])
    result, _, _ = run(text, cards=CARDS[:1])
    assert result.lines == {"c-one": "x" * 300}


def test_repeated_id_uses_the_first_line():
    text = lines_json([("c-one", "First."), ("c-one", "Second.")])
    result, _, check = run(text, cards=CARDS[:1])
    assert result.lines == {"c-one": "First."}
    assert [c.about for c in check.seen] == ["First."]


def test_id_not_asked_for_is_ignored():
    text = lines_json([("c-one", "One."), ("ghost", "Boo.")])
    result, _, check = run(text, cards=CARDS[:1])
    assert result.lines == {"c-one": "One."}
    assert "ghost" not in result.dropped and "ghost" not in result.flagged
    assert [c.id for c in check.seen] == ["c-one"]


# -- Checker -------------------------------------------------------------------------


def test_rule_9_drops_the_line_with_the_reason():
    result, _, _ = run(GOOD, check=fake_check({"c-two": [9]}))
    assert result.dropped == {"c-two": "rule 9: breaks [9]"}
    assert "c-two" not in result.lines and "c-two" not in result.flagged
    assert list(result.lines) == ["c-one", "c-three"]


def test_rule_9_with_other_rules_still_drops():
    result, _, _ = run(GOOD, check=fake_check({"c-two": [3, 9]}))
    assert "c-two" in result.dropped
    assert result.dropped["c-two"].startswith("rule 9: ")
    assert "c-two" not in result.lines and "c-two" not in result.flagged


def test_other_rules_only_keep_the_line_and_flag_the_card():
    result, _, _ = run(GOOD, check=fake_check({"c-two": [3]}))
    assert result.lines["c-two"] == "Line for two."
    assert result.flagged == {"c-two": "rules [3]: breaks [3]"}
    assert result.dropped == {}


def test_ok_verdict_keeps_and_does_not_flag():
    result, _, _ = run(GOOD)
    assert set(result.lines) == {"c-one", "c-two", "c-three"}
    assert result.flagged == {}


def test_checker_error_drops_one_card_and_the_rest_go_on():
    check = fake_check({"c-one": ClaudeError("timed out")})
    result, _, _ = run(GOOD, check=check)
    assert result.dropped == {"c-one": "checker error: timed out"}
    assert result.checker_errors == 1
    assert [c.id for c in check.seen] == ["c-one", "c-two", "c-three"]
    assert list(result.lines) == ["c-two", "c-three"]


# -- Errors --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "cards",
    [
        [],
        [make_card(f"c-{i}") for i in range(21)],
        [make_card("c-one"), make_card("c-two", topic="ampk")],
    ],
    ids=["empty", "21-cards", "two-topics"],
)
def test_bad_card_list_raises_value_error_before_claude(cards):
    ask, calls = fake_ask(GOOD)
    check = fake_check()
    with pytest.raises(ValueError):
        block.write_about(cards, ask=ask, check=check)
    assert calls == [] and check.seen == []


def test_twenty_cards_are_accepted():
    cards = [make_card(f"c-{i}") for i in range(20)]
    result, calls, _ = run(lines_json([]), cards=cards)
    assert len(calls) == 1
    assert len(result.dropped) == 20


@pytest.mark.parametrize("bad", ["not json at all", '{"nope": []}'])
def test_bad_reply_raises_claude_error(bad):
    check = fake_check()
    with pytest.raises(ClaudeError, match="bad reply"):
        run(bad, check=check)
    assert check.seen == []


def test_ask_raising_claude_error_is_raised():
    ask, _ = fake_ask(raises=ClaudeError("not logged in"))
    with pytest.raises(ClaudeError, match="not logged in"):
        block.write_about(CARDS, ask=ask, check=fake_check())


# -- CLI: fill-about -----------------------------------------------------------------


def raw_line(card: LongevityCard) -> str:
    """A card line in a spacing the code wouldn't write, to catch needless rewrites."""
    return json.dumps(card.model_dump(mode="json", exclude_none=True))


@pytest.fixture
def fill(tmp_path, monkeypatch):
    """Run `fill-about` with a fake write_about on the cli module and a temp CARDS_DIR.

    `fill.plan` maps a card id to: a line (kept), ("drop", reason) or
    ("flag", line, reason); a topic in `fill.errors` raises that error;
    `fill.on_call(cards)` runs inside each call; `fill.calls` holds (ids, kwargs).
    """
    from types import SimpleNamespace

    from longevity_trainer import cli as cli_module

    cards_dir = tmp_path / "cards"
    cards_dir.mkdir()
    monkeypatch.setattr(cli_module, "CARDS_DIR", cards_dir)
    state = SimpleNamespace(dir=cards_dir, calls=[], plan={}, errors={}, on_call=None)

    def fake_write_about(cards, **kwargs):
        cards = list(cards)
        state.calls.append(([c.id for c in cards], kwargs))
        if state.on_call is not None:
            state.on_call(cards)
        if cards[0].topic in state.errors:
            raise state.errors[cards[0].topic]
        lines, dropped, flagged = {}, {}, {}
        for c in cards:
            plan = state.plan.get(c.id, f"About {c.id}.")
            if isinstance(plan, tuple) and plan[0] == "drop":
                dropped[c.id] = plan[1]
            elif isinstance(plan, tuple):
                lines[c.id], flagged[c.id] = plan[1], plan[2]
            else:
                lines[c.id] = plan
        return block.AboutResult(
            lines=lines,
            dropped=dropped,
            flagged=flagged,
            checker_errors=getattr(state, "checker_errors", 0),
            model=kwargs.get("model", "sonnet"),
            prompt_version=block.PROMPT_VERSION,
        )

    monkeypatch.setattr(cli_module, "write_about", fake_write_about, raising=False)

    def write(name: str, cards: list[LongevityCard]) -> Path:
        path = cards_dir / name
        text = "".join(raw_line(c) + "\n" for c in cards)
        path.write_text(text, "utf-8", newline="\n")
        return path

    state.write = write
    state.main = lambda *args: cli_module.main(["fill-about", *args])
    return state


HAS_LINE = make_card("has-line", about="Already has a line.")


def test_cli_passes_only_cards_without_a_line(fill):
    fill.write("cells.jsonl", [make_card("a1"), HAS_LINE, make_card("a2")])
    assert fill.main() == 0
    assert [ids for ids, _ in fill.calls] == [["a1", "a2"]]


def test_cli_two_topics_in_one_file_make_two_calls(fill):
    fill.write("mix.jsonl", [make_card("a1"), make_card("b1", topic="ampk")])
    assert fill.main() == 0
    assert sorted(ids for ids, _ in fill.calls) == [["a1"], ["b1"]]


def test_cli_25_cards_in_one_topic_go_in_chunks_of_20_and_5(fill):
    fill.write("cells.jsonl", [make_card(f"a{i}") for i in range(25)])
    assert fill.main() == 0
    assert [len(ids) for ids, _ in fill.calls] == [20, 5]
    assert [i for ids, _ in fill.calls for i in ids] == [f"a{i}" for i in range(25)]


def test_cli_passes_model_and_an_ask(fill):
    fill.write("cells.jsonl", [make_card("a1")])
    assert fill.main("--model", "haiku") == 0
    ((_, kwargs),) = fill.calls
    assert kwargs.get("model") == "haiku"
    assert callable(kwargs.get("ask"))


def test_cli_checker_uses_the_same_counting_ask(fill, monkeypatch):
    """The checker's calls are in the cost line: its check runs check_card with the
    counting ask given to write_about."""
    seen = {}

    def fake_check_card(card, ask=None, **kwargs):
        seen["ask"] = ask

    from longevity_trainer import cli

    monkeypatch.setattr(cli, "check_card", fake_check_card)
    fill.write("cells.jsonl", [make_card("a1")])
    assert fill.main() == 0
    ((_, kwargs),) = fill.calls
    kwargs["check"](make_card("a1"))
    assert seen["ask"] is kwargs["ask"]


def test_cli_checker_errors_are_reported_and_exit_1(fill, capsys):
    """A checker outage must not look like a clean run."""
    path = fill.write("cells.jsonl", [make_card("a1")])
    fill.checker_errors = 1
    assert fill.main() == 1
    assert ", checker errors 1" in capsys.readouterr().out
    assert {c.id: c.about for c in load_cards(path.parent)}["a1"] == "About a1."


def test_system_prompt_says_which_thing_when_the_answer_is_a_population():
    assert "population" in block.SYSTEM
    assert "not what mice are" in block.SYSTEM


def test_cli_rewrite_keeps_a_line_holding_u2028_whole(fill):
    """The rewrite splits on newlines only, like the loader: a line holding U+2028
    (valid unescaped in JSON) survives a second rewrite."""
    odd = make_card("a1").model_copy(update={"about": "A cell\u2028part."})
    path = fill.write("cells.jsonl", [odd, make_card("a2")])
    raw = path.read_text("utf-8").replace("\\u2028", "\u2028")
    path.write_text(raw, "utf-8", newline="\n")  # unescaped, as pydantic writes it
    fill.plan = {"a2": "Cells are the units of life."}
    assert fill.main() == 0
    assert {c.id: c.about for c in load_cards(path.parent)}["a1"] == "A cell\u2028part."


def test_cli_writes_kept_lines_and_leaves_other_lines_byte_for_byte(fill):
    dropped = make_card("a2")
    path = fill.write("cells.jsonl", [make_card("a1"), HAS_LINE, dropped])
    before = path.read_text("utf-8").splitlines()
    fill.plan = {"a1": "Cells are the units of life.", "a2": ("drop", "rule 9: x")}
    assert fill.main() == 0
    after = path.read_text("utf-8").splitlines()
    assert len(after) == 3
    assert after[1:] == before[1:]  # the card with a line, and the dropped card
    loaded = load_cards(fill.dir)
    assert loaded[0] == make_card("a1", about="Cells are the units of life.")
    assert [c.id for c in loaded] == ["a1", "has-line", "a2"]
    assert list(fill.dir.glob("*.tmp")) == []


def test_cli_file_with_no_kept_line_is_not_rewritten(fill):
    path = fill.write("cells.jsonl", [make_card("a1")])
    before = path.read_bytes()
    fill.plan = {"a1": ("drop", "no line written")}
    assert fill.main() == 0
    assert path.read_bytes() == before


def test_cli_dry_run_lists_cards_and_calls_nothing(fill, capsys):
    a1, a2 = make_card("a1"), make_card("a2")
    path = fill.write("cells.jsonl", [a1, HAS_LINE, a2])
    before = path.read_bytes()
    assert fill.main("--dry-run") == 0
    out = capsys.readouterr().out
    assert f"a1: {a1.question}" in out
    assert f"a2: {a2.question}" in out
    assert "has-line:" not in out
    assert "2 cards without a line; no Claude calls (dry run)" in out
    assert fill.calls == []
    assert path.read_bytes() == before


def test_cli_topic_fills_only_that_topic(fill):
    fill.write("mix.jsonl", [make_card("a1"), make_card("b1", topic="ampk")])
    assert fill.main("--topic", "ampk") == 0
    assert [ids for ids, _ in fill.calls] == [["b1"]]


def test_cli_unknown_topic_exits_1_and_calls_nothing(fill, capsys):
    fill.write("cells.jsonl", [make_card("a1")])
    assert fill.main("--topic", "nope") == 1
    assert "fill-about: no cards for topic 'nope'" in capsys.readouterr().out
    assert fill.calls == []


def test_cli_limit_takes_the_first_cards_in_file_then_line_order(fill):
    fill.write("a.jsonl", [make_card("a1")])
    fill.write("b.jsonl", [make_card("b1"), make_card("b2")])
    assert fill.main("--limit", "2") == 0
    assert sorted(i for ids, _ in fill.calls for i in ids) == ["a1", "b1"]


def test_cli_limit_0_is_a_usage_error(fill):
    fill.write("cells.jsonl", [make_card("a1")])
    with pytest.raises(SystemExit) as exc:
        fill.main("--limit", "0")
    assert exc.value.code == 2
    assert fill.calls == []


def test_cli_nothing_to_fill_exits_0_and_calls_nothing(fill, capsys):
    fill.write("cells.jsonl", [HAS_LINE])
    assert fill.main() == 0
    assert "nothing to fill: every card has a line" in capsys.readouterr().out
    assert fill.calls == []


def test_cli_claude_error_for_one_topic_still_fills_the_other(fill, capsys):
    path = fill.write("mix.jsonl", [make_card("a1"), make_card("b1", topic="ampk")])
    fill.errors = {"ampk": ClaudeError("timed out: raw reply text")}
    assert fill.main() == 1
    out = capsys.readouterr().out
    assert "ampk: not filled (timed out)" in out
    assert "raw reply text" not in out
    loaded = {c.id: c for c in load_cards(fill.dir)}
    assert loaded["a1"].about == "About a1."
    assert loaded["b1"].about == ""
    assert path.exists()


def test_cli_prints_each_outcome_and_the_summary(fill, capsys):
    fill.write("cells.jsonl", [make_card("a1"), make_card("a2"), make_card("a3")])
    fill.plan = {
        "a1": "Line one.",
        "a2": ("drop", "rule 9: says too much"),
        "a3": ("flag", "Line three.", "rules [3]: two answers"),
    }
    assert fill.main("--model", "haiku") == 0
    out = capsys.readouterr().out
    assert "a1: Line one." in out
    assert "a2: no line (rule 9: says too much)" in out
    assert "a3: card flagged (rules [3]: two answers)" in out
    assert "filled 2, no line 1, flagged 1" in out
    assert f"model: haiku; about-lines prompt v{block.PROMPT_VERSION}" in out
    assert "Claude calls" in out


def test_cli_file_changed_during_the_run_is_not_written(fill, capsys):
    path = fill.write("cells.jsonl", [make_card("a1")])

    def edit(cards):
        with path.open("a", encoding="utf-8", newline="\n") as f:
            f.write(raw_line(make_card("new-card", about="Added by hand.")) + "\n")

    fill.on_call = edit
    assert fill.main() == 1
    edited = path.read_text("utf-8")
    assert "cells.jsonl changed during the run (another run or an edit): run again" in (
        capsys.readouterr().out
    )
    assert path.read_text("utf-8") == edited
    assert [c.about for c in load_cards(fill.dir)] == ["", "Added by hand."]


def test_cli_failed_write_keeps_the_old_file_and_exits_1(fill, capsys, monkeypatch):
    import os

    path = fill.write("cells.jsonl", [make_card("a1")])
    before = path.read_bytes()

    def refuse(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", refuse)
    monkeypatch.setattr(Path, "replace", refuse)
    assert fill.main() == 1
    assert "couldn't write cells.jsonl: " in capsys.readouterr().out
    assert path.read_bytes() == before


@pytest.mark.parametrize("bad", ["not json", "repeat"])
def test_cli_bad_bank_exits_1_and_calls_nothing(fill, bad):
    fill.write("cells.jsonl", [make_card("a1")])
    if bad == "not json":
        (fill.dir / "broken.jsonl").write_text("{not json\n", "utf-8")
    else:
        fill.write("other.jsonl", [make_card("a1")])  # the same id twice
    assert fill.main() == 1
    assert fill.calls == []
