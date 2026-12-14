"""study: Deal the cards to study (due and new mixed) by topic group, save each answer and its Leitner box, and summarise progress per group.

See SPEC.md in this folder (ADR 0003).
"""

import random
from collections.abc import Callable, Collection, Sequence
from datetime import UTC, datetime

from longevity_trainer.blocks.card_bank import LongevityCard
from quizkit.blocks.base import BlockSpec
from quizkit.blocks.deck_builder import build_deck
from quizkit.blocks.engine import Attempt
from quizkit.blocks.leitner import DEFAULT_RULE, LeitnerRule, next_box
from quizkit.blocks.progress_store import BoxState, ProgressFileError, ProgressStore
from quizkit.modes import Mode
from quizkit.progress import save_attempt, skill_stats, who_decided

BLOCK_SPEC = BlockSpec(
    name="study",
    kind="script",
    goal="Deal the cards to study (due and new mixed) by topic group, save each answer and its Leitner box, and summarise progress per group.",
    inputs=[
        "cards",
        "n",
        "topic",
        "schedule",
        "now",
        "seed",
        "practise",
        "avoid",
        "weights",
        "store",
    ],
    outputs=[
        "SKILL",
        "group_of",
        "groups",
        "deal",
        "RULE",
        "LEARNING_SLOTS",
        "learning",
        "miss_weights",
        "MISS_STEP",
        "MAX_WEIGHT",
        "DUE_WEIGHT",
        "next_due",
        "schedule",
        "Saver",
        "stats_lines",
    ],
)

SKILL = "recall"  # every card asks you to recall a fact: one Leitner box per card
_DEAL_MODE = Mode(name="recall", show=["question"], skill=SKILL)  # only the order
MOST_MISSED = 5
# A due card (e.g. one you missed) is this many times as likely to be dealt as a new
# one, so a round mixes both (ADR 0013). Was 5: easy mode's small pool made rounds
# about 45% repeats (ADR 0014, 2026-12-06).
DUE_WEIGHT = 2.0
# Two right answers before a new card spaces out (ADR 0017; user, 2026-12-06: "as soon
# as I've answered a question right once it seems to really disappear"): a new card
# answered right stays in box 1 (no wait) and comes back in a later round.
RULE = LeitnerRule(waits=DEFAULT_RULE.waits, new_right_box=1)
# Places per round kept for box-1 cards that are due (right once, or just missed),
# so they really come back in the session instead of being lost among new cards;
# capped so a round never fills with repeats (ADR 0014, 0017).
LEARNING_SLOTS = 2
# The quiz's draw (ADR 0020; user, 2026-12-11: "next card should be randomly selected
# from all cards but the randomness should have slight skew to ones we frequently get
# wrong (slight)"). Every card can come up; each one's chance is its weight: 1, plus
# MISS_STEP for every time it was missed more often than answered right, at most
# MAX_WEIGHT. So a card missed once and never right is 1.25× as likely; 2+ net misses
# 1.5× (capped there: user, 2026-12-14, ADR 0021).
MISS_STEP = 0.25
MAX_WEIGHT = 1.5


def _now() -> datetime:
    return datetime.now(UTC)


def _check_aware(now: datetime) -> None:
    if now.utcoffset() is None:
        raise ValueError("now must have a timezone (e.g. datetime.now(UTC))")


Topics = str | Sequence[str] | None  # one text, several (match any), or all


def group_of(topic: str) -> str:
    """'hallmarks: dysbiosis' -> 'hallmarks'; a topic without ':' is its own group."""
    return topic.split(":", 1)[0].strip()


def deal(
    cards: list[LongevityCard],
    n: int,
    topic: Topics = None,
    schedule: dict[str, datetime] | None = None,
    now: datetime | None = None,
    seed: int | None = None,
    practise: bool = False,
    avoid: Collection[str] = (),
    learning: Collection[str] = (),
    weights: dict[str, float] | None = None,
) -> list[LongevityCard]:
    """With `weights` (the quiz, ADR 0020): up to `n` cards drawn at random from every
    card matching `topic`, each as likely as its weight (missing = 1), no card twice;
    `schedule`, `now`, `practise` and `learning` are ignored. Cards in `avoid` (the
    last round's) only if the others don't fill `n`, and after them.

    Without `weights`, up to `n` cards: first up to LEARNING_SLOTS due cards from `learning` (box 1:
    right once or just missed; ADR 0017), in `learning`'s order (most recently
    answered first); then due and new mixed at random (each due card DUE_WEIGHT
    times as likely as a new one), the whole lot shuffled. Cards not due yet only
    with `practise` (answering one early would move it up a box early). Cards in
    `avoid` (the last round's) only if the others don't fill `n`, and after them."""
    if n < 1:
        raise ValueError(f"n must be at least 1, not {n}")
    if weights is not None:
        return _weighted(_matching(cards, topic), n, weights, set(avoid), seed)
    avoid = set(avoid)
    fresh = [c for c in cards if c.id not in avoid]
    order = [i for i in dict.fromkeys(learning) if i not in avoid]
    first: list[LongevityCard] = []
    if order:
        pool = [c for c in fresh if c.id in set(order)]
        dealable = _deal(pool, len(pool), topic, schedule, now, seed, practise)
        ok = {c.id for c in dealable}  # matching the topic, and due (or practise)
        by_id = {c.id: c for c in pool}
        first = [by_id[i] for i in order if i in ok][: min(LEARNING_SLOTS, n)]
        taken = {c.id for c in first}
        fresh = [c for c in fresh if c.id not in taken]
    if len(first) < n:
        first += _deal(fresh, n - len(first), topic, schedule, now, seed, practise)
    if order:
        random.Random(seed).shuffle(first)  # repeats don't always come first
    if len(first) >= n or not avoid:
        return first
    held = [c for c in cards if c.id in avoid]
    return first + _deal(held, n - len(first), topic, schedule, now, seed, practise)


def _weighted(
    cards: list[LongevityCard],
    n: int,
    weights: dict[str, float],
    avoid: set[str],
    seed: int | None,
) -> list[LongevityCard]:
    """A weighted draw without replacement (each card's key is u ** (1 / weight),
    highest first), the `avoid` cards after the rest."""
    rng = random.Random(seed)
    firsts: dict[str, LongevityCard] = {}
    for c in cards:
        firsts.setdefault(c.id, c)  # first copy wins: no card twice
    cards = list(firsts.values())

    def draw(pool: list[LongevityCard]) -> list[LongevityCard]:
        keyed = []
        for c in pool:
            w = weights.get(c.id, 1.0)
            if not w > 0:
                raise ValueError(f"weight for {c.id!r} must be above 0, not {w}")
            keyed.append((rng.random() ** (1 / w), c))
        keyed.sort(key=lambda kc: kc[0], reverse=True)
        return [c for _, c in keyed]

    first = draw([c for c in cards if c.id not in avoid])[:n]
    if len(first) < n:
        first += draw([c for c in cards if c.id in avoid])[: n - len(first)]
    return first


def miss_weights(store: ProgressStore) -> dict[str, float]:
    """Each answered card's weight for `deal`: 1 + MISS_STEP × (times wrong − times
    right, if above 0), at most MAX_WEIGHT. Unanswered cards are left out (weight 1)."""
    return {
        card_id: min(MAX_WEIGHT, 1 + MISS_STEP * max(0, b.wrong - b.right))
        for card_id, b in store.boxes(SKILL).items()
    }


def _deal(
    cards: list[LongevityCard],
    n: int,
    topic: Topics,
    schedule: dict[str, datetime] | None,
    now: datetime | None,
    seed: int | None,
    practise: bool,
) -> list[LongevityCard]:
    """`deal` without `avoid`."""
    if n < 1:
        raise ValueError(f"n must be at least 1, not {n}")
    if now is not None:
        _check_aware(now)
    cards = _matching(cards, topic)
    if schedule is not None:
        now = now or _now()
        if not practise:
            cards = [c for c in cards if c.id not in schedule or schedule[c.id] <= now]
    if not cards:
        return []
    by_id = {c.id: c for c in cards}
    questions = build_deck(
        [c.to_quizkit() for c in cards],
        _DEAL_MODE,
        n,
        seed=seed,
        schedule=schedule,
        now=now,
        due_weight=DUE_WEIGHT,
    )
    return [by_id[q.card_id] for q in questions]


def _matching(cards: list[LongevityCard], topic: Topics) -> list[LongevityCard]:
    texts = [topic] if isinstance(topic, str) else list(topic or ())
    texts = [t.lower() for t in texts if t]  # blank texts are ignored
    if not texts:
        return list(cards)
    return [c for c in cards if any(t in c.topic.lower() for t in texts)]


def next_due(
    cards: list[LongevityCard], schedule: dict[str, datetime], topic: Topics = None
) -> datetime | None:
    """The soonest due time among the matching cards in the schedule."""
    times = [schedule[c.id] for c in _matching(cards, topic) if c.id in schedule]
    return min(times, default=None)


def groups(cards: list[LongevityCard]) -> list[str]:
    """The distinct topic groups, sorted."""
    return sorted({group_of(c.topic) for c in cards})


def learning(store: ProgressStore) -> list[str]:
    """The cards in box 1 (right once, or just missed), most recently answered first
    (box 1 has no wait, so its due time is when it was answered): `deal`'s
    `learning`."""
    ones = [(b.due, card_id) for card_id, b in store.boxes(SKILL).items() if b.box == 1]
    return [card_id for _, card_id in sorted(ones, reverse=True)]


def schedule(store: ProgressStore) -> dict[str, datetime]:
    """When each answered card is next due."""
    return {card_id: box.due for card_id, box in store.boxes(SKILL).items()}


class Saver:
    """Saves each finally-marked answer and the card's new box; never raises on a
    progress-file problem: it warns once and tries again on the next answer (a busy
    file is often free a moment later), so the quiz goes on."""

    def __init__(
        self,
        store: ProgressStore,
        now: Callable[[], datetime] = _now,
        warn: Callable[[str], None] = print,
    ) -> None:
        self.store = store
        self.now = now
        self.warn = warn
        self.saved = 0
        self.unsaved = 0
        # card id -> (box note before its last saved answer, that answer's time if
        # it was wrong and not yet overruled)
        self._last: dict[str, tuple[BoxState | None, datetime | None]] = {}

    def __call__(self, attempt: Attempt) -> None:
        try:
            at = self.now()
            old, _ = save_attempt(self.store, attempt, SKILL, at, rule=RULE)
        except ProgressFileError as err:
            self.unsaved += 1
            if self.unsaved == 1:
                self.warn(
                    f"progress not saved: {err}. "
                    "The quiz goes on; later answers are still tried."
                )
            return
        self.saved += 1
        # What overrule needs to redo the box. Nothing to undo for a right answer, or
        # one nobody could check (its box was deliberately left alone).
        undo = not attempt.correct and who_decided(attempt) != "not_checked"
        self._last[attempt.question.card_id] = (old, at if undo else None)

    def overrule(self, card_id: str) -> bool:
        """ "I was right": the wrong answer this Saver last saved for `card_id`
        becomes right, its box worked out again as if it had been right. False if
        there is nothing to overrule. A progress-file problem is passed on."""
        old, at = self._last.get(card_id, (None, None))
        if at is None:
            return False
        box = next_box(old, card_id, SKILL, True, at, RULE)
        assert box is not None  # correct=True always gives a note
        self.store.overrule_last(card_id, SKILL, box)
        self._last[card_id] = (old, None)  # once only
        return True


def _boxes(by_box: dict[int, int]) -> list[str]:
    return [f"box {box}: {count}" for box, count in by_box.items()]


def stats_lines(
    cards: list[LongevityCard], store: ProgressStore | None, now: datetime
) -> list[str]:
    """The stats screen: per group, then all cards, the last 7 days, most missed."""
    _check_aware(now)
    groups: dict[str, list[LongevityCard]] = {}
    for c in cards:
        groups.setdefault(group_of(c.topic), []).append(c)
    if store is None:
        lines = [f"{len(cards)} cards, all new (no progress saved yet):"]
        lines += [f"  {g}: {len(group)} cards" for g, group in sorted(groups.items())]
        return lines

    def summary(ids: list[str], top: int = MOST_MISSED):
        s = skill_stats(store, ids, SKILL, now, top=top)
        parts = [
            f"{s.cards} cards",
            f"new {s.new}",
            *_boxes(s.by_box),
            f"due now: {s.due}",
        ]
        return s, " · ".join(parts)

    lines = [
        f"  {g}: {summary([c.id for c in group])[1]}"
        for g, group in sorted(groups.items())
    ]
    every, line = summary([c.id for c in cards])
    lines.append(f"All: {line}")
    lines.append(f"Last 7 days: {every.recent_right} / {every.recent_answered} right")
    by_id = {c.id: c for c in cards}  # most_missed only has these cards' ids
    if every.most_missed:
        lines.append("Most missed:")
        lines += [f"{times}× {by_id[cid].question}" for cid, times in every.most_missed]
    return lines
