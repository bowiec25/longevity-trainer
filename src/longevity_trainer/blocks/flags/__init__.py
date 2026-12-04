"""flags: Save the user's 'I was right' and 'bad card' clicks from the quiz page, and turn 'I was right' clicks into labelled cases in the marker's exam.

See SPEC.md in this folder (ADR 0003).
"""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from longevity_trainer.blocks.card_bank import ROOT
from longevity_trainer.blocks.marking import MarkingCase
from longevity_trainer.blocks.short_answers import _norm  # one loose-match rule
from quizkit.blocks.base import BlockSpec
from quizkit.blocks.jsonl_loader import load_jsonl_file

BLOCK_SPEC = BlockSpec(
    name="flags",
    kind="script",
    goal="Save the user's 'I was right' and 'bad card' clicks from the quiz page, and turn 'I was right' clicks into labelled cases in the marker's exam.",
    inputs=["Flag", "FLAG_FILE"],
    outputs=[
        "Flag",
        "FLAG_FILE",
        "add_flag",
        "load_flags",
        "to_marking_case",
        "new_marking_cases",
        "disputed_labels",
    ],
)

FLAG_FILE = ROOT / "data" / "flags.jsonl"

FlagKind = Literal["i_was_right", "bad_card"]


class Flag(BaseModel):
    """One click on "I was right" or "Bad card", with what the screen showed."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: FlagKind
    card_id: str = Field(min_length=1)
    question: str
    answers: list[str]
    typed: str = ""
    reason: str = ""
    note: str = ""
    at: str


def add_flag(flag: Flag, path: Path | None = None) -> None:
    """Append one line; the lines already there are never rewritten."""
    path = Path(path if path is not None else FLAG_FILE)  # read now: tests patch it
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(flag.model_dump_json() + "\n")


def load_flags(path: Path | None = None) -> list[Flag]:
    """Every flag in file order; a missing or empty file means none yet."""
    path = Path(path if path is not None else FLAG_FILE)  # read now: tests patch it
    try:
        if not path.read_text("utf-8-sig").strip():
            return []
    except FileNotFoundError:
        return []
    return load_jsonl_file(path, Flag, id_field=None, what="flags")


def to_marking_case(flag: Flag) -> MarkingCase:
    """An "I was right" click as a labelled marker case (the user's label)."""
    if flag.kind != "i_was_right":
        raise ValueError(
            f"{flag.card_id}: only 'I was right' flags become marker cases"
        )
    if not flag.typed.strip():
        raise ValueError(f"{flag.card_id}: nothing typed to label")
    why = f"user: I was right ({flag.at[:10]})"
    if flag.note.strip():
        why += f": {flag.note.strip()}"
    return MarkingCase(card_id=flag.card_id, typed=flag.typed, expected=True, why=why)


def disputed_labels(flags: list[Flag], have: list[MarkingCase]) -> list[MarkingCase]:
    """Exam cases labelled wrong that an "I was right" click now disputes: listed for
    the user to settle, never flipped silently."""
    clicked = {
        (f.card_id, _norm(f.typed))
        for f in flags
        if f.kind == "i_was_right" and f.typed.strip()
    }
    return [
        c for c in have if not c.expected and (c.card_id, _norm(c.typed)) in clicked
    ]


def new_marking_cases(flags: list[Flag], have: list[MarkingCase]) -> list[MarkingCase]:
    """Marker cases for the "I was right" flags not already in `have` (or earlier)."""
    seen = {(c.card_id, _norm(c.typed)) for c in have}
    out: list[MarkingCase] = []
    for flag in flags:
        if flag.kind != "i_was_right" or not flag.typed.strip():
            continue
        key = (flag.card_id, _norm(flag.typed))
        if key in seen:
            continue
        seen.add(key)
        out.append(to_marking_case(flag))
    return out
