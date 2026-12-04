"""Tests for the short_answers block: contract (ID card + SPEC) and behaviour (from SPEC.md).

The real `claude` never runs: make_short_answers gets a fake `ask`; the CLI tests
replace the functions it looks up on the `cli` module.
"""

import json
from pathlib import Path

import pytest

import longevity_trainer.blocks.short_answers as block
from longevity_trainer import cli
from longevity_trainer.blocks.card_bank import ROOT, LongevityCard
from longevity_trainer.blocks.marking import MarkingCase
from quizkit.blocks.base import missing_spec_sections, spec_section
from quizkit.blocks.judge.eval import EvalReport
from quizkit.claude import ClaudeError, ClaudeReply

SPEC_MD = Path(block.__file__).parent / "SPEC.md"


def test_block_spec_matches():
    assert block.BLOCK_SPEC.name == "short_answers"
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


def test_block_spec_lists_spec_inputs_and_outputs():
    assert set(block.BLOCK_SPEC.inputs) == {"cards", "have", "ask", "show"}
    assert set(block.BLOCK_SPEC.outputs) == {
        "make_short_answers",
        "ShortReport",
        "SHORT_FILE",
        "load_short_cases",
        "matches_an_answer",
        "ShortCase",
        "card_fingerprint",
        "is_fresh",
        "MAX_CHARS",
        "PROMPT_VERSION",
        "SYSTEM",
        "SCHEMA",
    }


# ---- Behaviour (from SPEC.md) ----------------------------------------------------
# Called as block.make_short_answers / block.MAX_CHARS / ... (not imported at the
# top), so the contract tests above still run before the block is built.


def make_card(card_id: str, topic: str, **changes) -> LongevityCard:
    data = {
        "id": card_id,
        "kind": "fact",
        "topic": topic,
        "question": f"What does {card_id} ask about in {topic}?",
        "answers": [f"Accepted answer for {card_id}", f"Other wording {card_id}"],
        "receipt": {
            "source": "harrison-2009",
            "quote": f"the quote that backs {card_id}",
            "page": 3,
        },
    }
    return LongevityCard.model_validate({**data, **changes})


# Card order mixes the two topics, so "card order" and "topic order" differ.
CARDS = [
    make_card("alpha-one", "rapamycin"),
    make_card("beta-one", "sleep"),
    make_card("alpha-two", "rapamycin"),
]
TOPIC_OF = {c.id: c.topic for c in CARDS}


def why() -> str:
    return f"short learner answer (generated, prompt v{block.PROMPT_VERSION})"


def reply(text: str) -> ClaudeReply:
    return ClaudeReply(
        text=text,
        model="claude-sonnet-test",
        input_tokens=100,
        output_tokens=10,
        cost_usd=0.0,
    )


def fake_ask(by_topic: dict[str, object]):
    """An `ask` that records each call and answers by the topic whose cards it sees.

    by_topic maps a topic to: a list of {card_id, short} dicts (sent as JSON), a raw
    reply string, or an exception to raise.
    """
    calls: list[dict] = []

    def ask(prompt, **kwargs):
        topics = {t for cid, t in TOPIC_OF.items() if cid in prompt}
        calls.append({"prompt": prompt, "topics": set(topics), **kwargs})
        assert len(topics) == 1, f"one call per topic, saw {topics}"
        answer = by_topic.get(topics.pop(), [])
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, str):
            return reply(answer)
        return reply(json.dumps({"answers": answer}))

    return ask, calls


def run(by_topic, cards=CARDS, have=frozenset(), on_topic=None):
    ask, calls = fake_ask(by_topic)
    shown: list[str] = []
    report = block.make_short_answers(
        cards, set(have), ask=ask, show=shown.append, on_topic=on_topic
    )
    return report, calls, shown


CARD = {c.id: c for c in CARDS}


def fp(card_id: str) -> str:
    return block.card_fingerprint(CARD[card_id])


def ans(card_id: str, short: str) -> dict:
    return {"card_id": card_id, "short": short}


# -- Constants ---------------------------------------------------------------------


def test_constants():
    assert block.MAX_CHARS == 120
    assert isinstance(block.PROMPT_VERSION, str) and block.PROMPT_VERSION.strip()
    assert isinstance(block.SYSTEM, str) and block.SYSTEM.strip()


def test_schema_asks_for_card_id_and_short():
    items = block.SCHEMA["properties"]["answers"]["items"]
    assert {"card_id", "short"} <= set(items["properties"])


def test_short_file_path():
    assert block.SHORT_FILE == ROOT / "tests" / "data" / "marking_short.jsonl"


# -- Calls to Claude ---------------------------------------------------------------


def test_one_call_per_topic():
    _, calls, _ = run({})
    assert sorted(t for c in calls for t in c["topics"]) == ["rapamycin", "sleep"]
    assert len(calls) == 2


def test_cards_in_have_are_skipped():
    _, calls, _ = run({}, have={"alpha-one", "beta-one"})
    assert len(calls) == 1
    assert "alpha-two" in calls[0]["prompt"]
    assert "alpha-one" not in calls[0]["prompt"]


def test_no_call_when_every_card_has_an_answer():
    report, calls, _ = run({}, have={c.id for c in CARDS})
    assert calls == []
    assert report.cases == [] and report.dropped == [] and report.failed_topics == []


def test_prompt_holds_id_question_answers_and_quote():
    _, calls, _ = run({})
    for card in CARDS:
        (call,) = [c for c in calls if card.id in c["prompt"]]
        prompt = call["prompt"]
        assert card.question in prompt
        for a in card.answers:
            assert a in prompt
        assert card.receipt.quote in prompt


def test_ask_gets_sonnet_system_and_schema():
    _, calls, _ = run({})
    for call in calls:
        assert call.get("model") == "sonnet"
        assert call.get("system") == block.SYSTEM
        assert call.get("json_schema") == block.SCHEMA


# -- Outputs: cases ----------------------------------------------------------------


def test_good_answers_become_expected_true_cases_in_card_order():
    report, _, _ = run(
        {
            "rapamycin": [ans("alpha-two", "longer life"), ans("alpha-one", "mTOR")],
            "sleep": [ans("beta-one", "deep sleep")],
        }
    )
    assert report.cases == [
        block.ShortCase(
            card_id=cid, typed=typed, expected=True, why=why(), written_for=fp(cid)
        )
        for cid, typed in [
            ("alpha-one", "mTOR"),
            ("beta-one", "deep sleep"),
            ("alpha-two", "longer life"),
        ]
    ]
    assert all(isinstance(c, MarkingCase) for c in report.cases)
    assert report.dropped == [] and report.failed_topics == []


def test_on_topic_gets_each_topics_new_cases():
    got: list[list[str]] = []
    run(
        {
            "rapamycin": [ans("alpha-two", "longer life"), ans("alpha-one", "mTOR")],
            "sleep": [ans("beta-one", "deep sleep")],
        },
        on_topic=lambda cases: got.append(sorted(c.card_id for c in cases)),
    )
    assert sorted(got) == [["alpha-one", "alpha-two"], ["beta-one"]]


def test_on_topic_not_called_for_a_topic_with_no_case():
    got: list[list[str]] = []
    run(
        {
            "rapamycin": ClaudeError("offline"),
            "sleep": [ans("beta-one", "Accepted answer for beta-one")],  # dropped
        },
        on_topic=lambda cases: got.append([c.card_id for c in cases]),
    )
    assert got == []


@pytest.mark.parametrize("err", [RuntimeError("boom"), KeyError("x"), TypeError("t")])
def test_any_exception_from_a_topic_lists_it_and_others_still_run(err):
    report, _, _ = run({"rapamycin": err, "sleep": [ans("beta-one", "deep sleep")]})
    assert [c.card_id for c in report.cases] == ["beta-one"]
    assert len(report.failed_topics) == 1
    assert report.failed_topics[0].startswith("rapamycin:")


# -- card_fingerprint / is_fresh -----------------------------------------------------


def test_card_fingerprint_is_12_hex_and_stable():
    card = CARD["beta-one"]
    f = block.card_fingerprint(card)
    assert len(f) == 12 and all(ch in "0123456789abcdef" for ch in f)
    assert block.card_fingerprint(make_card("beta-one", "sleep")) == f


@pytest.mark.parametrize(
    "changes",
    [
        {"question": "A different question about deep sleep?"},
        {"answers": ["Accepted answer for beta-one"]},
        {"answers": ["Accepted answer for beta-one", "A new wording"]},
    ],
)
def test_card_fingerprint_changes_with_question_or_answers(changes):
    old = block.card_fingerprint(CARD["beta-one"])
    assert block.card_fingerprint(make_card("beta-one", "sleep", **changes)) != old


def test_is_fresh_true_until_the_card_changes():
    case = short_case("beta-one", "deep sleep")
    assert block.is_fresh(case, CARD["beta-one"]) is True
    changed = make_card("beta-one", "sleep", question="A new question on sleep?")
    assert block.is_fresh(case, changed) is False


def test_case_without_written_for_is_stale():
    case = short_case("beta-one", "deep sleep", fresh=False)
    assert case.written_for == ""
    assert block.is_fresh(case, CARD["beta-one"]) is False


def test_why_names_the_prompt_version():
    report, _, _ = run({"sleep": [ans("beta-one", "deep sleep")]})
    assert f"prompt v{block.PROMPT_VERSION}" in report.cases[0].why


def test_card_left_out_of_the_reply_simply_has_no_case():
    report, _, _ = run({"rapamycin": [ans("alpha-one", "mTOR")]})
    assert [c.card_id for c in report.cases] == ["alpha-one"]
    assert report.dropped == [] and report.failed_topics == []


def test_answer_of_exactly_max_chars_is_kept():
    short = "x" * block.MAX_CHARS
    report, _, _ = run({"sleep": [ans("beta-one", short)]})
    assert [c.typed for c in report.cases] == [short]


def test_progress_goes_to_show():
    _, _, shown = run({"sleep": [ans("beta-one", "deep sleep")]})
    assert shown


# -- Outputs: dropped (the script's refusals) --------------------------------------


def assert_dropped(report, card_id: str) -> None:
    assert card_id not in [c.card_id for c in report.cases]
    assert len(report.dropped) == 1
    assert report.dropped[0].startswith(f"{card_id}:")


def test_unknown_card_is_dropped():
    report, _, _ = run({"sleep": [ans("beta-one", "deep sleep"), ans("ghost", "x")]})
    assert_dropped(report, "ghost")
    assert [c.card_id for c in report.cases] == ["beta-one"]


@pytest.mark.parametrize("short", ["", "   "])
def test_blank_answer_is_dropped(short):
    report, _, _ = run({"sleep": [ans("beta-one", short)]})
    assert_dropped(report, "beta-one")


def test_too_long_answer_is_dropped():
    report, _, _ = run({"sleep": [ans("beta-one", "x" * (block.MAX_CHARS + 1))]})
    assert_dropped(report, "beta-one")


@pytest.mark.parametrize(
    "short",
    [
        "Accepted answer for beta-one",
        "accepted ANSWER for beta-one",
        "  Accepted   answer for beta-one  ",
        "Accepted answer for beta-one.",
        "other wording beta-one",
    ],
)
def test_answer_same_as_an_accepted_one_is_dropped(short):
    """Case, spaces and a final full stop are ignored when comparing."""
    report, _, _ = run({"sleep": [ans("beta-one", short)]})
    assert_dropped(report, "beta-one")


def test_second_answer_for_a_card_is_dropped():
    report, _, _ = run(
        {"sleep": [ans("beta-one", "deep sleep"), ans("beta-one", "slow waves")]}
    )
    assert [c.typed for c in report.cases] == ["deep sleep"]
    assert len(report.dropped) == 1
    assert report.dropped[0].startswith("beta-one:")


# -- Outputs: failed_topics --------------------------------------------------------


def test_topic_whose_ask_raises_is_listed_and_others_still_run():
    report, _, _ = run(
        {
            "rapamycin": ClaudeError("timed out\nsecond line of detail"),
            "sleep": [ans("beta-one", "deep sleep")],
        }
    )
    assert [c.card_id for c in report.cases] == ["beta-one"]
    assert len(report.failed_topics) == 1
    line = report.failed_topics[0]
    assert line.startswith("rapamycin:")
    assert "timed out" in line
    assert "second line of detail" not in line


@pytest.mark.parametrize("bad", ["not json at all", '{"nope": 1}'])
def test_topic_with_bad_json_is_listed_and_others_still_run(bad):
    report, _, _ = run({"rapamycin": bad, "sleep": [ans("beta-one", "deep sleep")]})
    assert [c.card_id for c in report.cases] == ["beta-one"]
    assert len(report.failed_topics) == 1
    assert report.failed_topics[0].startswith("rapamycin:")


# -- load_short_cases --------------------------------------------------------------


def write_cases(path: Path, cases: list[MarkingCase]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(json.dumps(c.model_dump()) + "\n" for c in cases), encoding="utf-8"
    )


def short_case(card_id: str, typed: str = "a short answer", fresh: bool = True):
    """A ShortCase; fresh = written for the current version of the CARDS card."""
    written_for = fp(card_id) if fresh and card_id in CARD else ""
    return block.ShortCase(
        card_id=card_id,
        typed=typed,
        expected=True,
        why="short",
        written_for=written_for,
    )


def test_load_missing_file_gives_empty_list(tmp_path):
    assert block.load_short_cases(tmp_path / "nope.jsonl") == []


def test_load_good_file_gives_the_cases(tmp_path):
    path = tmp_path / "short.jsonl"
    cases = [short_case("alpha-one", "mTOR"), short_case("beta-one", "deep sleep")]
    write_cases(path, cases)
    loaded = block.load_short_cases(path)
    assert loaded == cases
    assert all(isinstance(c, block.ShortCase) for c in loaded)


def test_load_line_without_written_for_is_stale(tmp_path):
    path = tmp_path / "short.jsonl"
    row = {"card_id": "beta-one", "typed": "deep sleep", "expected": True, "why": ""}
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    (case,) = block.load_short_cases(path)
    assert case.written_for == ""
    assert block.is_fresh(case, CARD["beta-one"]) is False


# -- CLI: longevity make-short-answers ---------------------------------------------


def no_claude(*args, **kwargs):
    raise AssertionError("must not call Claude here")


def read_lines(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text("utf-8").splitlines() if x.strip()]


@pytest.fixture
def short_file(tmp_path, monkeypatch):
    """SHORT_FILE in tmp_path holding one case (for alpha-one); bank = CARDS."""
    path = tmp_path / "data" / "marking_short.jsonl"
    write_cases(path, [short_case("alpha-one", "mTOR")])
    monkeypatch.setattr(cli, "SHORT_FILE", path)
    monkeypatch.setattr(cli, "load_cards", lambda *a, **k: list(CARDS))
    monkeypatch.setattr(cli, "ask_claude", no_claude)
    return path


def run_cli(capsys, *args) -> tuple[int, str]:
    code = cli.main(list(args))
    captured = capsys.readouterr()
    return code, captured.out + captured.err


def test_cli_dry_run_lists_missing_cards_and_calls_nothing(
    short_file, monkeypatch, capsys
):
    monkeypatch.setattr(cli, "make_short_answers", no_claude)
    before = short_file.read_text("utf-8")
    code, out = run_cli(capsys, "make-short-answers", "--dry-run")
    assert code == 0
    assert "beta-one" in out and "alpha-two" in out
    assert "alpha-one" not in out
    assert short_file.read_text("utf-8") == before


def test_cli_dry_run_lists_stale_cards_too(short_file, monkeypatch, capsys):
    write_cases(short_file, [short_case("alpha-one", "mTOR", fresh=False)])
    monkeypatch.setattr(cli, "make_short_answers", no_claude)
    code, out = run_cli(capsys, "make-short-answers", "--dry-run")
    assert code == 0
    assert all(cid in out for cid in ["alpha-one", "beta-one", "alpha-two"])


def report_of(cases=(), dropped=(), failed_topics=()):
    return block.ShortReport(
        cases=list(cases), dropped=list(dropped), failed_topics=list(failed_topics)
    )


def fake_maker(topics: list[list], seen: list | None = None, **report):
    """A make_short_answers that records the cards it got, then hands each topic's
    cases to on_topic (as the real one saves per topic) and returns a report."""

    def make(cards, have, *args, on_topic=None, **kwargs):
        if seen is not None:
            seen.append([c.id for c in cards])
        for cases in topics:
            if on_topic is not None:
                on_topic(list(cases))
        return report_of(cases=[c for t in topics for c in t], **report)

    return make


@pytest.fixture
def writes(monkeypatch):
    """Count calls to cli.write_atomically (still really writing)."""
    calls: list = []
    real = cli.write_atomically

    def counting(dest, data):
        calls.append(dest)
        return real(dest, data)

    monkeypatch.setattr(cli, "write_atomically", counting)
    return calls


def by_id(path: Path) -> dict[str, dict]:
    return {row["card_id"]: row for row in read_lines(path)}


def test_cli_run_saves_each_topic_and_passes_only_missing_cards(
    short_file, monkeypatch, capsys, writes
):
    seen: list[list[str]] = []
    topics = [[short_case("beta-one", "deep sleep")], [short_case("alpha-two", "x")]]
    monkeypatch.setattr(
        cli,
        "make_short_answers",
        fake_maker(topics, seen, dropped=["ghost: unknown card"]),
    )
    code, out = run_cli(capsys, "make-short-answers")
    assert code == 0
    assert seen == [["beta-one", "alpha-two"]]
    assert len(writes) == 2  # once per topic
    rows = by_id(short_file)
    assert sorted(rows) == ["alpha-one", "alpha-two", "beta-one"]
    assert len(read_lines(short_file)) == 3  # no duplicates
    assert rows["beta-one"]["written_for"] == fp("beta-one")
    assert "ghost: unknown card" in out
    assert "added 2 short answers; dropped 1; topics failed 0" in out
    assert "Claude calls" in out  # the cost line


def test_cli_run_replaces_a_stale_case_and_keeps_others(
    short_file, monkeypatch, capsys
):
    write_cases(
        short_file,
        [
            short_case("alpha-one", "old answer", fresh=False),
            short_case("beta-one", "deep sleep"),
        ],
    )
    seen: list[list[str]] = []
    topics = [[short_case("alpha-one", "new answer"), short_case("alpha-two", "y")]]
    monkeypatch.setattr(cli, "make_short_answers", fake_maker(topics, seen))
    assert run_cli(capsys, "make-short-answers")[0] == 0
    assert seen == [["alpha-one", "alpha-two"]]
    lines = read_lines(short_file)
    assert sorted(r["card_id"] for r in lines) == ["alpha-one", "alpha-two", "beta-one"]
    rows = by_id(short_file)
    assert rows["alpha-one"]["typed"] == "new answer"
    assert rows["alpha-one"]["written_for"] == fp("alpha-one")
    assert rows["beta-one"]["typed"] == "deep sleep"


def test_cli_run_leaves_no_temp_file_behind(short_file, monkeypatch, capsys):
    topics = [[short_case("beta-one", "deep sleep")]]
    monkeypatch.setattr(cli, "make_short_answers", fake_maker(topics))
    assert run_cli(capsys, "make-short-answers")[0] == 0
    assert [p.name for p in short_file.parent.iterdir()] == [short_file.name]


def test_cli_run_exits_1_when_a_topic_failed_and_keeps_finished_topics(
    short_file, monkeypatch, capsys
):
    topics = [[short_case("beta-one", "deep sleep")]]
    monkeypatch.setattr(
        cli,
        "make_short_answers",
        fake_maker(topics, failed_topics=["rapamycin: timed out"]),
    )
    code, out = run_cli(capsys, "make-short-answers")
    assert code == 1
    assert "rapamycin: timed out" in out
    assert "added 1 short answers; dropped 0; topics failed 1" in out
    assert sorted(by_id(short_file)) == ["alpha-one", "beta-one"]


def test_cli_run_with_no_case_writes_nothing(short_file, monkeypatch, capsys, writes):
    before = short_file.read_bytes()
    monkeypatch.setattr(
        cli, "make_short_answers", fake_maker([], failed_topics=["sleep: offline"])
    )
    run_cli(capsys, "make-short-answers")
    assert writes == []
    assert short_file.read_bytes() == before


def test_cli_run_with_no_case_and_no_file_creates_none(
    tmp_path, monkeypatch, capsys, writes
):
    path = tmp_path / "marking_short.jsonl"
    monkeypatch.setattr(cli, "SHORT_FILE", path)
    monkeypatch.setattr(cli, "load_cards", lambda *a, **k: list(CARDS))
    monkeypatch.setattr(cli, "make_short_answers", fake_maker([]))
    run_cli(capsys, "make-short-answers")
    assert writes == []
    assert not path.exists()


def test_cli_run_with_missing_short_file_creates_it(tmp_path, monkeypatch, capsys):
    path = tmp_path / "marking_short.jsonl"
    monkeypatch.setattr(cli, "SHORT_FILE", path)
    monkeypatch.setattr(cli, "load_cards", lambda *a, **k: list(CARDS))
    seen: list[list[str]] = []
    topics = [[short_case("beta-one", "deep sleep")]]
    monkeypatch.setattr(cli, "make_short_answers", fake_maker(topics, seen))
    assert run_cli(capsys, "make-short-answers")[0] == 0
    assert seen == [["alpha-one", "beta-one", "alpha-two"]]
    assert [r["card_id"] for r in read_lines(path)] == ["beta-one"]


# -- CLI: longevity check-marking-eval --short -------------------------------------


def test_cli_check_marking_eval_short_uses_short_file_and_skips_gone_cards(
    short_file, monkeypatch, capsys
):
    write_cases(
        short_file,
        [short_case("alpha-one", "mTOR"), short_case("card-gone-from-bank", "x")],
    )
    seen: list[list] = []

    def fake_run(cases, cards, judge, *args, **kwargs):
        seen.append(list(cases))
        return EvalReport(
            total=1, right=1, wrong_yes=0, wrong_no=0, not_checked=0, seconds=0.1
        )

    def not_the_main_eval(*a, **k):
        raise AssertionError("--short must not read marking_eval.jsonl")

    monkeypatch.setattr(cli, "load_marking_cases", not_the_main_eval)
    monkeypatch.setattr(cli, "make_judge", lambda *a, **k: lambda q, typed: None)
    monkeypatch.setattr(cli, "run_marking_eval", fake_run)
    code, out = run_cli(capsys, "check-marking-eval", "--short")
    assert code == 0
    assert [[c.card_id for c in cases] for cases in seen] == [["alpha-one"]]
    assert "card-gone-from-bank" in out
    assert "Traceback" not in out


def short_eval_setup(monkeypatch, short_file, cases):
    """--short on these cases; returns the list of case lists run_marking_eval saw."""
    write_cases(short_file, cases)
    seen: list[list] = []

    def fake_run(cases, cards, judge, *args, **kwargs):
        seen.append(list(cases))
        n = len(seen[-1])
        return EvalReport(
            total=n, right=n, wrong_yes=0, wrong_no=0, not_checked=0, seconds=0.1
        )

    monkeypatch.setattr(cli, "make_judge", lambda *a, **k: lambda q, typed: None)
    monkeypatch.setattr(cli, "run_marking_eval", fake_run)
    return seen


def test_cli_check_marking_eval_short_skips_cases_that_now_match_an_answer(
    short_file, monkeypatch, capsys
):
    seen = short_eval_setup(
        monkeypatch,
        short_file,
        [
            short_case("alpha-one", "mTOR"),
            short_case("beta-one", "accepted answer for BETA-ONE."),
        ],
    )
    code, out = run_cli(capsys, "check-marking-eval", "--short")
    assert code == 0
    assert [[c.card_id for c in cases] for cases in seen] == [["alpha-one"]]
    assert "beta-one" in out


def test_cli_check_marking_eval_short_skips_stale_cases(
    short_file, monkeypatch, capsys
):
    seen = short_eval_setup(
        monkeypatch,
        short_file,
        [
            short_case("alpha-one", "mTOR"),
            short_case("beta-one", "deep sleep", fresh=False),
        ],
    )
    code, out = run_cli(capsys, "check-marking-eval", "--short")
    assert code == 0
    assert [[c.card_id for c in cases] for cases in seen] == [["alpha-one"]]
    (line,) = [x for x in out.splitlines() if "older version of the card" in x]
    assert "beta-one" in line and "make-short-answers" in line


@pytest.mark.parametrize(
    "cases",
    [
        [short_case("card-gone-from-bank", "x")],
        [short_case("beta-one", "Accepted answer for beta-one")],
        [short_case("beta-one", "deep sleep", fresh=False)],
        [],
    ],
    ids=["all-gone", "all-match", "all-stale", "empty-file"],
)
def test_cli_check_marking_eval_short_with_nothing_left_exits_1_with_hint(
    short_file, monkeypatch, capsys, cases
):
    seen = short_eval_setup(monkeypatch, short_file, cases)
    code, out = run_cli(capsys, "check-marking-eval", "--short")
    assert code == 1
    assert "no short answers to mark yet: run make-short-answers" in out
    assert seen == []
    assert "Traceback" not in out


# -- matches_an_answer -------------------------------------------------------------

MATCH_CARD = make_card("beta-one", "sleep", answers=["Deep sleep", "Slow-wave sleep"])


@pytest.mark.parametrize(
    "typed",
    [
        "Deep sleep",
        "deep SLEEP",
        "  deep    sleep  ",
        "slow-wave sleep",
        *[f"deep sleep{p}" for p in ".!?;:,"],
    ],
)
def test_matches_an_answer_ignores_case_spaces_and_end_punctuation(typed):
    assert block.matches_an_answer(typed, MATCH_CARD) is True


@pytest.mark.parametrize("typed", ["light sleep", "deep", "deep sleep stage"])
def test_matches_an_answer_false_for_a_different_answer(typed):
    assert block.matches_an_answer(typed, MATCH_CARD) is False


@pytest.mark.parametrize("p", list("!?;:,"))
def test_answer_matching_with_other_end_punctuation_is_dropped(p):
    report, _, _ = run({"sleep": [ans("beta-one", f"Accepted answer for beta-one{p}")]})
    assert_dropped(report, "beta-one")


# -- load_short_cases: more ---------------------------------------------------------


def test_load_empty_file_gives_empty_list(tmp_path):
    path = tmp_path / "short.jsonl"
    path.write_text("", encoding="utf-8")
    assert block.load_short_cases(path) == []


def test_load_bad_line_raises_naming_the_line(tmp_path):
    path = tmp_path / "short.jsonl"
    good = json.dumps(short_case("alpha-one").model_dump())
    path.write_text(f"{good}\n{{not json\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"\b2\b"):
        block.load_short_cases(path)


def test_load_repeated_card_id_raises(tmp_path):
    path = tmp_path / "short.jsonl"
    write_cases(path, [short_case("alpha-one", "a"), short_case("alpha-one", "b")])
    with pytest.raises(ValueError, match="alpha-one"):
        block.load_short_cases(path)


# -- CLI: make-short-answers --limit and the model line ----------------------------


def test_cli_limit_passes_only_one_missing_card_on(short_file, monkeypatch, capsys):
    seen: list[list[str]] = []
    monkeypatch.setattr(cli, "make_short_answers", fake_maker([], seen))
    assert run_cli(capsys, "make-short-answers", "--limit", "1")[0] == 0
    assert seen == [["beta-one"]]


def test_cli_dry_run_limit_lists_only_the_first_missing_card(
    short_file, monkeypatch, capsys
):
    monkeypatch.setattr(cli, "make_short_answers", no_claude)
    code, out = run_cli(capsys, "make-short-answers", "--dry-run", "--limit", "1")
    assert code == 0
    assert "beta-one" in out and "alpha-two" not in out


def test_cli_run_prints_the_model_and_prompt_version(short_file, monkeypatch, capsys):
    monkeypatch.setattr(cli, "make_short_answers", fake_maker([]))
    code, out = run_cli(capsys, "make-short-answers")
    assert code == 0
    assert f"model: sonnet; short-answers prompt v{block.PROMPT_VERSION}" in out
