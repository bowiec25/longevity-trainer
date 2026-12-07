"""about_lines: Write the 'What this is' line for cards that have none, keeping only lines the card checker passes.

See SPEC.md in this folder (ADR 0003).
"""

import json
from collections.abc import Callable

from pydantic import BaseModel, ConfigDict, ValidationError

from longevity_trainer.blocks.card_bank import ABOUT_MAX_CHARS, LongevityCard
from longevity_trainer.blocks.card_checker import CardVerdict, check_card
from longevity_trainer.blocks.card_writer import ABOUT_RULE
from longevity_trainer.blocks.topic_map import shelf_line
from quizkit.blocks.base import BlockSpec
from quizkit.claude import ClaudeError, ask_claude

BLOCK_SPEC = BlockSpec(
    name="about_lines",
    kind="agent",
    goal="Write the 'What this is' line for cards that have none, keeping only lines the card checker passes.",
    inputs=["cards", "ask", "model", "check"],
    outputs=["write_about", "AboutResult", "PROMPT_VERSION", "SYSTEM", "SCHEMA"],
)

PROMPT_VERSION = "2"  # v1 + which thing the line is about (rapamycin trial)
MAX_CARDS = 20  # one call per topic; a bigger topic goes in chunks

SYSTEM = f"""\
You write the "What this is" line for existing quiz cards for someone learning \
longevity science. The line is shown after the learner answers, so they learn what \
the answer is. The card's question, answers and quote are fixed: you only write the \
line. The rule for the line:

{ABOUT_RULE}

The line is about the card's key named thing: the answer, when the answer names a thing (a drug, a protein, a test, a process, a side effect); when the answer is a population, an amount or a judgement of the evidence, the main thing the question names instead (for "In which animal does rapamycin extend lifespan?", say what rapamycin is, not what mice are). Never make the line just the answer repeated, and never add facts the learner \
doesn't need to know what the thing is. Reply with one line per card, using each \
card's id."""

SCHEMA = {
    "type": "object",
    "properties": {
        "lines": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "about": {"type": "string"},
                },
                "required": ["id", "about"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["lines"],
    "additionalProperties": False,
}


class AboutResult(BaseModel):
    """The lines that passed, and why the others didn't."""

    model_config = ConfigDict(frozen=True)

    lines: dict[str, str]  # card id -> its new line, in the order of the cards
    dropped: dict[str, str]  # card id -> why it got no line
    flagged: dict[str, str]  # card id -> other rules the checker failed it on
    checker_errors: int
    model: str
    prompt_version: str = PROMPT_VERSION


class _Line(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    id: str
    about: str


class _Reply(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    lines: list[_Line]


def _prompt(cards: list[LongevityCard]) -> str:
    topic = cards[0].topic
    parts = [f"Topic: {topic}\n{shelf_line(topic)}".rstrip("\n")]
    for card in cards:
        answers = "\n".join(f"- {a}" for a in card.answers)
        parts.append(
            f"Card {card.id}\nQuestion: {card.question}\n"
            f"Accepted answers:\n{answers}\nQuote: {card.receipt.quote}"
        )
    return "\n\n".join(parts)


def _reply_lines(text: str) -> dict[str, str]:
    """Card id -> its line (the first, if Claude repeats an id)."""
    try:
        reply = _Reply.model_validate(json.loads(text))
    except (ValueError, TypeError, ValidationError) as err:
        first = str(err).splitlines()[0] if str(err) else type(err).__name__
        raise ClaudeError(f"bad reply: {first}") from err
    lines: dict[str, str] = {}
    for line in reply.lines:
        lines.setdefault(line.id, line.about.strip())
    return lines


def write_about(
    cards: list[LongevityCard],
    ask: Callable[..., object] = ask_claude,
    model: str = "sonnet",
    check: Callable[[LongevityCard], CardVerdict] = check_card,
) -> AboutResult:
    """Lines for 1-20 cards of one topic: one Claude call, then each line is checked
    for length and by the card checker. Never changes anything but `about`."""
    if not 1 <= len(cards) <= MAX_CARDS:
        raise ValueError(f"give 1-{MAX_CARDS} cards, not {len(cards)}")
    topics = {c.topic for c in cards}
    if len(topics) > 1:
        raise ValueError(f"cards must share one topic, not {sorted(topics)}")
    reply = ask(_prompt(cards), model=model, system=SYSTEM, json_schema=SCHEMA)
    written = _reply_lines(reply.text)

    lines: dict[str, str] = {}
    dropped: dict[str, str] = {}
    flagged: dict[str, str] = {}
    checker_errors = 0
    for card in cards:
        about = written.get(card.id)
        if about is None:
            dropped[card.id] = "no line written"
            continue
        if not about:
            dropped[card.id] = "blank line"
            continue
        if len(about) > ABOUT_MAX_CHARS:
            dropped[card.id] = f"line too long ({len(about)} characters)"
            continue
        try:
            verdict = check(card.model_copy(update={"about": about}))
        except ClaudeError as err:
            checker_errors += 1
            dropped[card.id] = f"checker error: {err}"
            continue
        if 9 in verdict.rules:
            dropped[card.id] = f"rule 9: {verdict.reason}"
            continue
        lines[card.id] = about
        if not verdict.ok:
            flagged[card.id] = f"rules {list(verdict.rules)}: {verdict.reason}"
    return AboutResult(
        lines=lines,
        dropped=dropped,
        flagged=flagged,
        checker_errors=checker_errors,
        model=model,
    )
