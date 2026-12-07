"""card_bank: Load the longevity cards (question, answers, receipt) from data/cards and turn them into quizkit cards.

See SPEC.md in this folder (ADR 0003).
"""

import calendar
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from quizkit.blocks.base import BlockSpec
from quizkit.blocks.jsonl_loader import load_jsonl_dir
from quizkit.blocks.receipts import Receipt
from quizkit.models import Card, Question
from quizkit.modes import Mode, build_question

BLOCK_SPEC = BlockSpec(
    name="card_bank",
    kind="script",
    goal="Load the longevity cards (question, answers, receipt) from data/cards and turn them into quizkit cards.",
    inputs=["cards_dir"],
    outputs=[
        "LongevityCard",
        "load_cards",
        "to_quizkit",
        "to_question",
        "ROOT",
        "CARDS_DIR",
        "ABOUT_MAX_CHARS",
        "MONTHS",
        "AS_OF_DATE",
        "month_name",
    ],
)

ROOT = Path(__file__).resolve().parents[4]
CARDS_DIR = ROOT / "data" / "cards"

# Kinds of card (ADR 0005). "term" and "explain" will be marked by the Claude judge.
Kind = Literal["name", "fact", "term", "explain"]


ABOUT_MAX_CHARS = 300  # one or two plain sentences
MONTHS = tuple(calendar.month_name)[1:]  # January ... December
# an "as of <Month or digit>" date anywhere, any case ("What, as of May 2026, ...");
# not "regarded as of little benefit" (ADR 0018)
AS_OF_DATE = re.compile(
    r"\bas\s+of\s+(?:\d|(?:" + "|".join(MONTHS) + r")\b)", re.IGNORECASE
)


def month_name(as_of: str) -> str:
    """'2026-12' -> 'December 2026'."""
    year, month = as_of.split("-")
    return f"{MONTHS[int(month) - 1]} {year}"


class LongevityCard(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    id: str = Field(min_length=1)
    kind: Kind
    topic: str = Field(min_length=1)
    question: str = Field(min_length=10)
    answers: list[str] = Field(min_length=1)
    receipt: Receipt
    difficulty: Literal["easy", "hard"] | None = None  # set by primer_check (ADR 0010)
    # "What this is": 1-2 plain sentences shown after answering (ADR 0016); "" = none
    about: str = Field(default="", max_length=ABOUT_MAX_CHARS)
    # the month a dated card's fact was true ("2026-12"), on dated topics only
    # (ADR 0018); None = not dated
    as_of: str | None = Field(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$")

    @field_validator("kind", mode="before")
    @classmethod
    def strip_kind(cls, kind: object) -> object:
        return (
            kind.strip() if isinstance(kind, str) else kind
        )  # a Literal isn't stripped

    @model_validator(mode="after")
    def as_of_matches_question(self) -> "LongevityCard":
        """A dated card's question starts with its month (ADR 0018), and only a
        dated card's question has an 'as of <Month>' date."""
        if self.as_of is None:
            if AS_OF_DATE.search(self.question):
                raise ValueError("a question with an 'As of' date needs as_of")
            return self
        expected = f"As of {month_name(self.as_of)},"
        if not self.question.startswith(expected):
            raise ValueError(
                f"as_of {self.as_of} needs a question starting {expected!r}"
            )
        return self

    @field_validator("answers")
    @classmethod
    def no_blank_answers(cls, answers: list[str]) -> list[str]:
        if any(not a for a in answers):  # already stripped
            raise ValueError("answers must not be blank")
        return answers

    def to_quizkit(self) -> Card:
        return Card(
            id=self.id,
            fields={"question": self.question, "kind": self.kind, "topic": self.topic},
            answers=self.answers,
            level=1,
        )

    def to_question(self) -> Question:
        """The card as the quiz asks it; its kind (name, fact, term, explain) is the
        mode, so saved progress and the judge can tell kinds apart."""
        return build_question(
            self.to_quizkit(), Mode(name=self.kind, show=["question"])
        )


def load_cards(cards_dir: Path = CARDS_DIR) -> list[LongevityCard]:
    """Every card, in file then line order; a bad line or repeated id fails loudly."""
    return load_jsonl_dir(cards_dir, LongevityCard, what="cards")
