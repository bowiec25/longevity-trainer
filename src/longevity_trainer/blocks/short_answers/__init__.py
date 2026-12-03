"""short_answers: For every card, have Claude write the short correct answer a learner would type, so the marker's strictness can be tested across the whole bank.

See SPEC.md in this folder (ADR 0003).
"""

import json
import re
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from longevity_trainer.blocks.card_bank import ROOT, LongevityCard
from longevity_trainer.blocks.marking import MarkingCase
from quizkit.blocks.base import BlockSpec
from quizkit.blocks.jsonl_loader import load_jsonl_file
from quizkit.claude import ClaudeError, ask_claude

BLOCK_SPEC = BlockSpec(
    name="short_answers",
    kind="agent",
    goal="For every card, have Claude write the short correct answer a learner would type, so the marker's strictness can be tested across the whole bank.",
    inputs=["cards", "have", "ask", "show"],
    outputs=[
        "make_short_answers",
        "ShortReport",
        "SHORT_FILE",
        "load_short_cases",
        "matches_an_answer",
        "MAX_CHARS",
        "PROMPT_VERSION",
        "SYSTEM",
        "SCHEMA",
    ],
)

SHORT_FILE = ROOT / "tests" / "data" / "marking_short.jsonl"
MAX_CHARS = 120
PROMPT_VERSION = "2"

SYSTEM = """\
You help test a quiz's marker. For each card you get its id, question, accepted \
answers and the source quote. Write the short answer a well-read learner would \
actually type:
- plain everyday words, only what the question asks, nothing extra, and at most \
120 characters;
- correct according to the quote and the accepted answers;
- not word for word one of the accepted answers: say it the way a person would, \
usually shorter;
- for a "name one" question, give one item.
Reply with one answer per card, using each card's id."""

SCHEMA = {
    "type": "object",
    "properties": {
        "answers": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "card_id": {"type": "string"},
                    "short": {"type": "string"},
                },
                "required": ["card_id", "short"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["answers"],
    "additionalProperties": False,
}


class _Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    card_id: str
    short: str


class _Reply(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: list[_Answer]


class ShortReport(BaseModel):
    """What a run produced: new cases, refused answers, failed topics."""

    cases: list[MarkingCase] = Field(default_factory=list)
    dropped: list[str] = Field(default_factory=list)
    failed_topics: list[str] = Field(default_factory=list)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().rstrip(".!?;:,").strip().casefold()


def matches_an_answer(typed: str, card: LongevityCard) -> bool:
    """True if `typed` is one of the card's accepted answers, word for word
    (ignoring case, spaces and end punctuation): such a case skips the marker."""
    return _norm(typed) in {_norm(a) for a in card.answers}


def _prompt(cards: list[LongevityCard]) -> str:
    blocks = [
        f"<card id={c.id!r}>\nQuestion: {c.question}\nAccepted answers: "
        + " | ".join(c.answers)
        + f"\nQuote: {c.receipt.quote}\n</card>"
        for c in cards
    ]
    return "\n\n".join(blocks)


def make_short_answers(
    cards: list[LongevityCard],
    have: set[str],
    ask: Callable[..., object] = ask_claude,
    show: Callable[[str], None] = print,
) -> ShortReport:
    """Ask Claude, one call per topic, for a short answer to each card not in `have`."""
    todo = [c for c in cards if c.id not in have]
    topics: dict[str, list[LongevityCard]] = {}
    for card in todo:
        topics.setdefault(card.topic, []).append(card)
    found: dict[str, str] = {}
    dropped: list[str] = []
    failed: list[str] = []
    for topic, group in topics.items():
        show(f"{topic}: {len(group)} cards")
        try:
            reply = ask(
                _prompt(group), model="sonnet", system=SYSTEM, json_schema=SCHEMA
            )
            parsed = _Reply.model_validate(json.loads(reply.text))
        except (ClaudeError, ValueError, TypeError, ValidationError) as err:
            lines = [x.strip() for x in str(err).splitlines() if x.strip()]
            failed.append(f"{topic}: {lines[0] if lines else type(err).__name__}")
            continue
        by_id = {c.id: c for c in group}
        for item in parsed.answers:
            card = by_id.get(item.card_id)
            short = item.short.strip()
            if card is None:
                dropped.append(f"{item.card_id}: unknown card")
            elif item.card_id in found:
                dropped.append(f"{item.card_id}: a second answer for the same card")
            elif not short:
                dropped.append(f"{item.card_id}: blank")
            elif len(short) > MAX_CHARS:
                dropped.append(f"{item.card_id}: too long ({len(short)} characters)")
            elif matches_an_answer(short, card):
                dropped.append(f"{item.card_id}: same as an accepted answer")
            else:
                found[item.card_id] = short
    why = f"short learner answer (generated, prompt v{PROMPT_VERSION})"
    cases = [
        MarkingCase(card_id=c.id, typed=found[c.id], expected=True, why=why)
        for c in todo
        if c.id in found
    ]
    return ShortReport(cases=cases, dropped=dropped, failed_topics=failed)


def load_short_cases(path: Path = SHORT_FILE) -> list[MarkingCase]:
    """The saved strictness test; a missing file means none yet."""
    path = Path(path)
    if not path.exists() or not path.read_text("utf-8").strip():
        return []
    return load_jsonl_file(path, MarkingCase, id_field="card_id", what="short answers")
