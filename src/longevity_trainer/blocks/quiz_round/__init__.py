"""quiz_round: Run one quiz round for any screen: set it up (deal, progress, judge), mark each answer, and say what to show after it (verdict, model answer, receipt)

See SPEC.md in this folder (ADR 0003, ADR 0009).
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from longevity_trainer.blocks import flags as flag_inbox
from longevity_trainer.blocks.card_bank import ROOT, LongevityCard, load_cards
from longevity_trainer.blocks.marking import make_judge as default_make_judge
from longevity_trainer.blocks.study import (
    SKILL,
    Saver,
    deal,
    group_of,
    groups,
    learning,
    next_due,
    schedule,
)
from longevity_trainer.blocks.topic_map import Topic, area_of, areas_in, load_topic_map
from quizkit.blocks.base import BlockSpec
from quizkit.blocks.engine import Attempt, QuizResult, QuizSession
from quizkit.blocks.progress_store import ProgressFileError, ProgressStore
from quizkit.blocks.receipts import Receipt
from quizkit.models import Judge, Verdict

BLOCK_SPEC = BlockSpec(
    name="quiz_round",
    kind="script",
    goal="Run one quiz round for any screen: set it up (deal, progress, judge), mark each answer, and say what to show after it (verdict, model answer, receipt)",
    inputs=[
        "options",
        "files",
        "bank",
        "now",
        "make_judge",
        "before_asking",
        "warn",
        "practise_hint",
        "clock",
        "topics",
        "hard_hint",
    ],
    outputs=[
        "RoundOptions",
        "RoundFiles",
        "PROGRESS_FILE",
        "JUDGE_CACHE",
        "setup",
        "SetupProblem",
        "SELF_YES",
        "SELF_NO",
        "OWN_MARK_QUESTION",
        "feedback",
        "own_mark_line",
        "about_line",
        "NOT_THIS_TIME",
        "WEB_HARD_HINT",
        "COUNTED_RIGHT",
        "receipt_line",
        "score_line",
        "QuizScreen",
    ],
)

PROGRESS_FILE = ROOT / "data" / "progress.db"  # gitignored: your own progress
JUDGE_CACHE = ROOT / "data" / "judge_cache.jsonl"  # gitignored: your answers

SELF_YES = Verdict(correct=True, reason="you marked it right", source="self")
SELF_NO = Verdict(correct=False, reason="you marked it wrong", source="self")
OWN_MARK_QUESTION = "Count it as right?"
NOT_THIS_TIME = "✗ Not this time"
COUNTED_RIGHT = "✓ Counted as right (you said you were right)."
WEB_PRACTISE_HINT = "turn on Practise"
WEB_HARD_HINT = "turn on Hard mode"


# --- settings ----------------------------------------------------------------------


@dataclass(frozen=True)
class RoundOptions:
    """What kind of round: which topic, how many, practise, Claude, saving."""

    topic: str | tuple[str, ...] | None = None  # several: cards matching any
    areas: tuple[str, ...] = ()  # shelves (topic_map.AREAS); empty = all
    n: int = 10
    practise: bool = False
    judge: bool = True
    save: bool = True
    seed: int | None = None
    easy: bool = False  # only cards your primer states (ADR 0010); False = all

    def __post_init__(self) -> None:
        if self.n < 1:
            raise ValueError(f"n must be at least 1, not {self.n}")
        if isinstance(self.areas, str):  # one shelf, not its letters
            object.__setattr__(self, "areas", (self.areas,))


def _progress_default() -> Path:
    return PROGRESS_FILE  # read when built, so tests can point it elsewhere


def _cache_default() -> Path:
    return JUDGE_CACHE


def _flags_default() -> Path:
    return flag_inbox.FLAG_FILE  # read when built, so tests can point it elsewhere


@dataclass(frozen=True)
class RoundFiles:
    """Where progress and Claude's verdicts are saved."""

    progress: Path = field(default_factory=_progress_default)
    judge_cache: Path = field(default_factory=_cache_default)
    flags: Path = field(default_factory=_flags_default)  # "I was right" / "Bad card"


# --- setting up --------------------------------------------------------------------


class SetupProblem(Exception):
    """Why no quiz starts: lines to show; nothing_due = "come back later" (not an
    error)."""

    def __init__(self, lines: list[str], nothing_due: bool = False) -> None:
        super().__init__("\n".join(lines))
        self.lines = list(lines)
        self.nothing_due = nothing_due


@dataclass(frozen=True)
class Round:
    """A round ready to play: the cards in order, the judge, and the saver."""

    cards: list[LongevityCard]
    judge: Judge | None
    saver: Saver | None


def _now() -> datetime:
    return datetime.now(UTC)


def _open(path: Path) -> ProgressStore:
    try:
        return ProgressStore(path)
    except ProgressFileError as err:
        raise SetupProblem([f"can't use {path.name}: {err}"]) from err


def setup(
    options: RoundOptions,
    files: RoundFiles | None = None,
    bank: list[LongevityCard] | None = None,
    now: datetime | None = None,
    make_judge: Callable[..., Judge] = default_make_judge,
    before_asking: Callable[[], None] | None = None,
    warn: Callable[[str], None] = print,
    practise_hint: str = "--practise",
    clock: Callable[[], datetime] | None = None,
    topics: list[Topic] | None = None,
    hard_hint: str = "--hard",
) -> Round:
    """Deal a round (due and new mixed) and get its judge and saver ready."""
    files = files or RoundFiles()
    bank = load_cards() if bank is None else bank
    if options.areas:  # shelves first, before anything is dealt or opened
        if topics is None:
            try:
                topics = load_topic_map()
            except (OSError, ValueError) as err:
                first = str(err).splitlines()[0]
                raise SetupProblem([f"can't read the topic map: {first}"]) from err
        on_shelves = [c for c in bank if area_of(c.topic, topics) in options.areas]
        if not on_shelves:
            names = " or ".join(repr(a) for a in options.areas)
            raise SetupProblem(
                [f"no cards on the shelf {names}. Shelves:"]
                + [f"  {area}" for area in areas_in(bank, topics)]
            )
        bank = on_shelves
    all_cards = bank
    if options.easy:  # untagged cards count as hard
        bank = [c for c in bank if c.difficulty == "easy"]
    now = now or _now()
    saving = options.save and not options.practise
    store = None
    plan = None  # no progress yet: every card is new
    in_box_1: list[str] = []  # cards still being learned (ADR 0017)
    if files.progress.exists():
        store = _open(files.progress)
        try:
            plan = schedule(store)
            in_box_1 = learning(store)
        except ProgressFileError as err:
            raise SetupProblem([f"can't read {files.progress.name}: {err}"]) from err
    recent: list[str] = []  # the last round's cards: not straight back (ADR 0014)
    if store is not None:
        try:
            recent = [a.card_id for a in store.answers(skill=SKILL)[-options.n :]]
        except ProgressFileError as err:
            raise SetupProblem([f"can't read {files.progress.name}: {err}"]) from err
    cards = deal(
        bank,
        options.n,
        topic=options.topic,
        schedule=plan,
        now=now,
        seed=options.seed,
        practise=options.practise,
        avoid=recent,
        learning=in_box_1,
    )
    if not cards:
        soonest = next_due(bank, plan or {}, topic=options.topic)
        if soonest is not None:
            when = soonest.astimezone().strftime("%a %d %b %H:%M")
            more = f", or {hard_hint} for all cards" if options.easy else ""
            raise SetupProblem(
                [
                    f"Nothing due. Next card due {when}. ({practise_hint} to review anyway{more})"
                ],
                nothing_due=True,
            )
        if options.easy and deal(
            all_cards, 1, topic=options.topic, now=now, practise=True
        ):  # there are cards here, just no easy ones
            hint = f"({hard_hint} for all cards)"
            raise SetupProblem(
                [f"no easy cards there yet (easy = facts your primer states). {hint}"]
            )
        texts = [options.topic] if isinstance(options.topic, str) else options.topic
        wanted = [t for t in texts or () if t]  # blanks are ignored, as in study
        if wanted:
            names = " or ".join(repr(t) for t in wanted)
            raise SetupProblem(
                [f"no cards on a topic containing {names}. Topics:"]
                + [f"  {group}" for group in groups(all_cards)]
            )
        raise SetupProblem(["no cards in the bank"])
    saver = None
    if saving:
        if store is None:  # created only now that a quiz starts
            store = _open(files.progress)
        saver = Saver(store, now=clock or _now, warn=warn)
    judge = None
    if options.judge:
        judge = make_judge(cache_file=files.judge_cache, before_asking=before_asking)
    return Round(cards=cards, judge=judge, saver=saver)


# --- what to say -------------------------------------------------------------------


def feedback(attempt: Attempt, card: LongevityCard) -> list[str]:
    """What to say right after an answer, before any own mark."""
    about = [about_line(card)] if card.about else []  # ADR 0016: teach, even on a miss
    verdict = attempt.verdict
    checked = verdict is not None and verdict.source != "not_checked"
    if attempt.correct:
        if checked:
            return [
                f"✓ Right (Claude: {verdict.reason})",
                f"Model answer: {card.answers[0]}",
                *about,
            ]
        return ["✓ Right", *about]
    lines = []
    if checked:
        lines.append(f"✗ Claude: {verdict.reason}")
    elif verdict is not None:  # Claude was asked but couldn't check
        lines.append(f"(Claude: {verdict.reason})")
    lines.append(f"Answer: {card.answers[0]}")
    return [*lines, *about]


def about_line(card: LongevityCard) -> str:
    """The card's "What this is" line, as shown after an answer."""
    return f"What this is: {card.about}"


def _before_about(lines: list[str], card: LongevityCard, verdict: str) -> list[str]:
    """Add a verdict line, keeping the "What this is" line last (it's the lesson)."""
    if card.about and lines and lines[-1] == about_line(card):
        return [*lines[:-1], verdict, lines[-1]]
    return [*lines, verdict]


def own_mark_line(got_it: bool) -> str:
    return "✓ Counted" if got_it else NOT_THIS_TIME


def receipt_line(card: LongevityCard) -> str:
    r = card.receipt
    return f'Receipt: "{r.quote}" ({r.source}, p. {r.page})'


def score_line(result: QuizResult, extra_right: int = 0) -> str:
    """`extra_right`: answers counted right afterwards ("I was right")."""
    return f"Score: {result.correct + extra_right} / {result.answered}"


# --- the quiz for a screen that redraws on every click -----------------------------

Phase = Literal["setup", "asking", "own_mark", "result", "ended"]


@dataclass(frozen=True)
class QuestionView:
    card_id: str
    number: int  # 1-based
    total: int
    question: str
    topic: str


@dataclass(frozen=True)
class MarkView:
    card_id: str
    typed: str
    lines: list[str]
    question: str = OWN_MARK_QUESTION


@dataclass(frozen=True)
class ResultView:
    card_id: str
    typed: str
    right: bool
    lines: list[str]
    receipt: Receipt
    warning: str | None = None
    # Claude marked a typed answer wrong: "I was right" can dispute it (flags block)
    disputable: bool = False


@dataclass
class QuizScreen:
    """One quiz in one browser tab, kept between reruns of the page. Only the click
    methods move it on; the page just draws `view` / `marking` / `result` /
    `summary` / `problems`."""

    files: RoundFiles = field(default_factory=RoundFiles)
    bank: list[LongevityCard] | None = None
    make_judge: Callable[..., Judge] = default_make_judge
    now: Callable[[], datetime] = _now
    topics: list[Topic] | None = None  # the topic map, for shelves
    phase: Phase = "setup"
    problems: list[str] = field(default_factory=list)
    nothing_due: bool = False
    view: QuestionView | None = None
    marking: MarkView | None = None
    result: ResultView | None = None
    summary: list[str] = field(default_factory=list)
    flagged: set[str] = field(default_factory=set)  # kinds clicked for this card
    flag_error: str | None = None
    overruled: int = 0  # answers turned right by "I was right" this round
    _options: RoundOptions | None = field(default=None, init=False)
    _session: QuizSession | None = field(default=None, init=False)
    _saver: Saver | None = field(default=None, init=False)
    _cards: dict[str, LongevityCard] = field(default_factory=dict, init=False)
    _warnings: list[str] = field(default_factory=list, init=False)
    _flag_saved: set[str] = field(default_factory=set, init=False)  # this card's

    # --- clicks -------------------------------------------------------------------

    def start(self, options: RoundOptions) -> None:
        """Start a round (Start button); a setup problem goes to `problems`."""
        if self.phase not in ("setup", "ended"):
            return
        self._reset()
        try:
            round_ = setup(
                options,
                self.files,
                bank=self.bank,
                now=self.now(),
                make_judge=self.make_judge,
                before_asking=None,
                warn=self._warnings.append,
                practise_hint=WEB_PRACTISE_HINT,
                hard_hint=WEB_HARD_HINT,
                clock=self.now,
                topics=self.topics,
            )
        except SetupProblem as problem:
            self.problems, self.nothing_due = problem.lines, problem.nothing_due
            self.phase = "setup"
            return
        self._options = options
        self._saver = round_.saver
        self._cards = {c.id: c for c in round_.cards}
        self._session = QuizSession(
            [c.to_question() for c in round_.cards], judge=round_.judge
        )
        self._advance()

    def submit(self, typed: str, card_id: str) -> None:
        """Check an answer for the question `card_id`."""
        if self.phase != "asking" or self.view is None or card_id != self.view.card_id:
            return
        session = self._quiz
        attempt = session.answer(typed)
        card = self._cards[card_id]
        lines = feedback(attempt, card)
        if session.can_own_mark:  # wrong, typed, and nobody could check it
            self.marking = MarkView(card_id=card_id, typed=typed, lines=lines)
            self.phase = "own_mark"
            return
        if not attempt.correct:
            lines = _before_about(lines, card, NOT_THIS_TIME)
        self._final(attempt, lines)

    def mark(self, got_it: bool, card_id: str) -> None:
        """Your own mark (Yes / No) on the answer waiting for it."""
        if self.phase != "own_mark" or self.marking is None:
            return
        if card_id != self.marking.card_id:
            return
        card = self._cards[card_id]
        lines = _before_about(self.marking.lines, card, own_mark_line(got_it))
        attempt = self._quiz.own_mark(SELF_YES if got_it else SELF_NO, card_id=card_id)
        self._final(attempt, lines)

    def next(self, card_id: str) -> None:
        """Go on from the result of `card_id` (Next button)."""
        if self.phase != "result" or self.result is None:
            return
        if card_id != self.result.card_id:
            return
        self._advance()

    def flag(self, kind: flag_inbox.FlagKind, card_id: str, note: str = "") -> None:
        """ "I was right" / "Bad card" on the result shown: saved to the inbox for the
        exams (flags block). "I was right" also counts it right (ADR 0014); "Bad card"
        never changes the score. A save error never stops the quiz."""
        if self.phase != "result" or self.result is None:
            return
        res = self.result
        if card_id != res.card_id or kind in self.flagged:
            return
        if kind == "i_was_right" and not res.disputable:
            return  # only Claude's wrong marks on a typed answer can be disputed
        card = self._cards[card_id]
        self.flag_error = None
        if kind in self._flag_saved:  # a retry after the mark couldn't be changed
            self._count_right(card_id)
            return
        try:
            flag_inbox.add_flag(
                flag_inbox.Flag(
                    kind=kind,
                    card_id=card_id,
                    question=card.question,
                    answers=list(card.answers),
                    typed=res.typed,
                    reason=" / ".join(  # the marker's reason, not the lesson
                        x for x in res.lines if x != about_line(card)
                    ),
                    note=note.strip(),
                    at=self.now().isoformat(timespec="seconds"),
                ),
                self.files.flags,
            )
        except (OSError, ValueError) as err:
            self.flag_error = f"Couldn't save that flag: {err}"
            return
        if kind == "i_was_right":
            self._flag_saved.add(kind)  # never saved twice, even if retried
            self._count_right(card_id)
        else:
            self.flagged.add(kind)

    def _count_right(self, card_id: str) -> None:
        """ "I was right" counts it right: the score now, and the saved answer and
        box when saving (ADR 0014). The flag is already saved. If the mark can't be
        changed, the button stays so it can be tried again."""
        assert self.result is not None
        if self._saver is not None:
            try:
                changed = self._saver.overrule(card_id)
            except (ProgressFileError, ValueError) as err:  # e.g. busy, or replaced
                self.flag_error = f"Saved the flag, but couldn't change the mark: {err}"
                return
            if not changed:
                self.flag_error = "Saved the flag, but couldn't change the mark."
                return
        self.flagged.add("i_was_right")
        self.overruled += 1
        self.result = replace(
            self.result,
            right=True,
            disputable=False,
            lines=[
                COUNTED_RIGHT,
                *(x for x in self.result.lines if x != NOT_THIS_TIME),
            ],
        )

    def stop(self) -> None:
        """Stop now: the score so far. An answer waiting for your mark isn't saved."""
        if self.phase not in ("asking", "own_mark", "result"):
            return
        self._finish()

    def new_quiz(self) -> None:
        """Back to the settings, after a round has ended."""
        if self.phase == "ended":
            self._reset()
            self.phase = "setup"

    # --- inside ---------------------------------------------------------------------

    @property
    def _quiz(self) -> QuizSession:
        assert self._session is not None, "no quiz running"
        return self._session

    def _reset(self) -> None:
        self.problems, self.summary, self._warnings = [], [], []
        self.nothing_due = False
        self.overruled = 0
        self.view = self.marking = self.result = None
        self._options = self._session = self._saver = None
        self._cards = {}

    def _advance(self) -> None:
        session = self._quiz
        self.marking = self.result = None
        self.flagged, self.flag_error = set(), None
        self._flag_saved = set()
        question = session.current
        if question is None:
            self._finish()
            return
        done = session.result()
        card = self._cards[question.card_id]
        self.view = QuestionView(
            card_id=card.id,
            number=done.answered + done.skipped + 1,
            total=done.total,
            question=card.question,
            topic=self._label(card),
        )
        self.phase = "asking"

    def _label(self, card: LongevityCard) -> str:
        """The shelf shown above a question: never the sub-topic, which can be the
        answer ("hallmarks: telomere attrition")."""
        topics = self.topics if self.topics is not None else load_topic_map()
        return area_of(card.topic, topics) or group_of(card.topic)

    def _final(self, attempt: Attempt, lines: list[str]) -> None:
        """An answer is final: save it first, then show it."""
        warning = None
        if self._saver is not None:
            warned = len(self._warnings)  # the Saver warns on its first failure only
            self._saver(attempt)
            if len(self._warnings) > warned:
                warning = self._warnings[-1]
        card = self._cards[attempt.question.card_id]
        self.marking = None
        self.result = ResultView(
            card_id=card.id,
            typed=attempt.typed,
            right=attempt.correct,
            lines=lines,
            receipt=card.receipt,
            warning=warning,
            disputable=(
                not attempt.correct
                and bool(attempt.typed.strip())
                and attempt.verdict is not None
                and attempt.verdict.source in ("claude", "cache")
            ),
        )
        self.phase = "result"

    def _finish(self) -> None:
        result = self._quiz.result()
        summary = [score_line(result, extra_right=self.overruled)]
        if self._saver is not None:
            summary.append(f"{self._saver.saved} answers saved")
            if self._saver.unsaved:
                summary.append(f"{self._saver.unsaved} answers not saved")
        elif self._options is not None and self._options.practise:
            summary.append("Practise: nothing saved")
        self.summary = summary
        self.view = self.marking = self.result = None
        self.phase = "ended"
