"""freshness: List dated cards whose 'as of' month is old enough to re-check, and dated cards on topics that aren't dated

See SPEC.md in this folder (ADR 0003).
"""

from datetime import date

from longevity_trainer.blocks.card_bank import LongevityCard, month_name
from longevity_trainer.blocks.topic_map import Topic, is_dated
from quizkit.blocks.base import BlockSpec

BLOCK_SPEC = BlockSpec(
    name="freshness",
    kind="script",
    goal="List dated cards whose 'as of' month is old enough to re-check, and dated cards on topics that aren't dated",
    inputs=["cards", "today", "months", "topics"],
    outputs=[
        "STALE_AFTER_MONTHS",
        "age_in_months",
        "stale_cards",
        "misdated_cards",
        "freshness_lines",
    ],
)

STALE_AFTER_MONTHS = 6


def age_in_months(as_of: str, today: date) -> int:
    """Whole months from the 'YYYY-MM' month to today's month (negative if later)."""
    year, month = (int(part) for part in as_of.split("-"))
    return (today.year * 12 + today.month) - (year * 12 + month)


def stale_cards(
    cards: list[LongevityCard], today: date, months: int = STALE_AFTER_MONTHS
) -> list[LongevityCard]:
    """Dated cards at least `months` old, oldest first, then by id."""
    if months < 0:
        raise ValueError(f"months must be 0 or more, not {months}")
    old = [
        card
        for card in cards
        if card.as_of is not None and age_in_months(card.as_of, today) >= months
    ]
    return sorted(old, key=lambda card: (card.as_of, card.id))


def misdated_cards(
    cards: list[LongevityCard], topics: list[Topic]
) -> list[LongevityCard]:
    """Dated cards whose topic the map doesn't mark dated, in bank order."""
    return [
        card
        for card in cards
        if card.as_of is not None and not is_dated(card.topic, topics)
    ]


def freshness_lines(
    cards: list[LongevityCard],
    topics: list[Topic],
    today: date,
    months: int = STALE_AFTER_MONTHS,
) -> list[str]:
    """The report: stale cards, misdated cards, then a one-line summary."""
    stale = stale_cards(cards, today, months)
    wrong = misdated_cards(cards, topics)
    dated = sum(card.as_of is not None for card in cards)
    lines = [
        f"{card.id} (as of {month_name(card.as_of)}, "
        f"{age_in_months(card.as_of, today)} months): {card.question}"
        for card in stale
        if card.as_of is not None
    ]
    lines += [
        f"{card.id}: dated, but topic {card.topic} isn't dated (ADR 0018)"
        for card in wrong
    ]
    lines.append(
        f"{len(stale)} of {dated} dated cards are {months}+ months old; "
        f"{len(wrong)} on topics that aren't dated"
    )
    return lines
