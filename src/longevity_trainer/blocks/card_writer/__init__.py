"""card_writer: Draft quiz cards on one topic from one pinned source, keep only those whose quote is really in the source and that pass the card checker.

See SPEC.md in this folder (ADR 0003).
"""

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, computed_field

from longevity_trainer.blocks.card_bank import (
    ABOUT_MAX_CHARS,
    AS_OF_DATE,
    ROOT,
    LongevityCard,
    month_name,
)
from longevity_trainer.blocks.card_checker import (
    LEARNING_GOALS,
    CardVerdict,
    check_card,
)
from longevity_trainer.blocks.topic_map import is_dated as _is_dated
from longevity_trainer.blocks.topic_map import shelf_line as _shelf_line
from quizkit.blocks.base import BlockSpec
from quizkit.blocks.receipts import (
    Receipt,
    ensure_source,
    find_quote,
    load_source,
    to_key,
)
from quizkit.blocks.source_text import text_pages
from quizkit.claude import ClaudeError, ask_claude
from quizkit.download import http_get

BLOCK_SPEC = BlockSpec(
    name="card_writer",
    kind="agent",
    goal="Draft quiz cards on one topic from one pinned source, keep only those whose quote is really in the source and that pass the card checker.",
    inputs=[
        "topic",
        "source_id",
        "n",
        "ask",
        "model",
        "check",
        "taken_ids",
        "taken_questions",
        "sources_dir",
        "root",
        "fetch",
        "pages",
        "topics",
        "primer_text",
        "only_asks",
        "focus",
    ],
    outputs=[
        "write_cards",
        "Draft",
        "Drop",
        "WriterReport",
        "PROMPT_VERSION",
        "slug",
        "ASKS",
        "REQUIRED_ASKS",
        "TOPICS_FILE",
        "load_topics",
        "ABOUT_RULE",
    ],
)

PROMPT_VERSION = "15"  # v14 + dated cards on dated topics (ADR 0018)
SOURCES_DIR = ROOT / "data" / "sources"
TOPICS_FILE = ROOT / "data" / "topics.jsonl"
MAX_SOURCE_CHARS = 200_000
ASKS = ("what", "how", "how_sure", "catch", "connect")
REQUIRED_ASKS = {"what", "how", "how_sure"}  # rule 1 (never names alone), rule 2
try:
    LEARNING_GOALS_TEXT = LEARNING_GOALS.read_text("utf-8")
except FileNotFoundError as err:  # a writer without its standard must not run
    raise RuntimeError(f"{LEARNING_GOALS} is missing (the question rules)") from err

# The "What this is" line rule (rule 9): shared with about_lines, so they never drift
ABOUT_RULE = """- Every card has "about": the "What this is" line shown after answering (rule 9). \nOne or two short sentences, under 300 characters, in everyday words: what kind of \nthing the answer is and what it does in general, in the simplest true terms. For a \ntrial or study, say only what kind of thing it is (for example "a clinical trial \ntesting a drug in people"), never its design or results. No history, name origins, \nnumbers, effects or claims about the evidence. If unsure of a fact, leave it out."""

SYSTEM = f"""\
You write quiz cards for someone learning longevity science. This is their \
standard for a good question, which you must follow:

{LEARNING_GOALS_TEXT}

Your task: write cards on ONE topic, using ONLY the source text you are given.
- FIRST RULE: every card must be useful to know for someone who follows the longevity field (drugs, trials, tests, supplements, lifestyle, claims). Prefer what a thing is and what it's for, whether it works in humans and how strong the evidence is, its risks, and how to judge a claim about it. Avoid textbook mechanisms (molecules, enzymes, receptors) unless the mechanism is the point of the topic, lab or scanner methods, and labelling details. Exception: on the Foundations shelf, the basic idea itself is the point (what a receptor, a hormone or LDL is), asked in everyday words without assuming any other technical term; on the In the clinic shelf, a guideline's cut-off or target is the point, naming whose guideline when US and European ones differ. Cards that were cut as too niche: how DXA handles pixels next to bone; how vitamin D triggers antimicrobial defences; how an FDA label warning is changing. A how card names what a thing acts on and what \nchanges in the body, in plain words (rapamycin -> mTOR is useful vocabulary), not \nthe molecular steps; for a test or measure, what it measures and how to read it. \nThe number of cards asked for is a ceiling: fewer, better cards beat filling the count.
- Every card's quote must be copied EXACTLY, character for character, from the source text (a script checks it): one to three consecutive sentences. Never paraphrase the quote.
- If the source text is split into parts marked [page N], each quote must come from inside one page: a quote that runs across a page break can't be found.
- Never quote the learner's primer, if it is given: every quote comes only from the source text.
- THE QUOTE ALONE MUST BACK THE WHOLE CARD. A strict checker will reject any card whose answer, or whose question, states a fact the quote doesn't. So:
  - keep each answer to ONE short claim, taken from the quote; never add facts from elsewhere in the source or from your own knowledge;
  - the first answer is the short answer to exactly what the question asks, in everyday words, as a learner would type it ("amino acids", not "a series of well-ordered amino acids"); put any extra detail in brackets, and add other plain ways of saying it as further answers; the population (in mice, in people) is never extra detail;
  - the question must not assert anything the quote doesn't say (if the quote doesn't name the drug, the trial or the population, pick a quote that does, or leave it out of the question);
  - a plain-English paraphrase of the quote in the answer is fine;
  - before keeping a card, check every word of the question and answer against the quote: a place or institution, a population or age group, a time word ("so far", "still", "now"; the "As of <month>," opening a dated topic asks for is the one exception), a comparison, a hedge ("not proven", "lower than claimed") or a combined use that the quote doesn't itself state must come out. When rules below ask you to name the thing or the population, find a quote that states it; never fill the gap yourself, and if no quote states it, skip the card;
  - avoid open lists ("which outcomes", "what limitations", "key messages"): the question must have one clear answer, and if the quote lists several equally right items, either ask for one of them and accept each, or ask a narrower question.
- Cover the questions per topic except the trend one: what is it, how does \
it work, how sure are we, what's the catch, what does it connect to. Mark each \
card's "asks" as what, how, how_sure, catch or connect. A card whose asks is \
how is kind explain.
- A connect card links this topic to ONE other topic from the list you are given \
(what it acts on, which hallmark or pathway it belongs to, what measures it, which \
trial tested it). Ask in the source's own words, and never say "topic" in the \
card: e.g. "Which kinase complex does rapamycin inhibit?" -> "mTORC1 (mTOR)". The \
answer is the name as the quote gives it, not the description in the list. Its \
"links_to" is that topic's id, and its quote states the link. Every other card has "links_to": "". \
Write at least one connect card whenever the source states a link to a listed topic.
- A how_sure answer names the species or population (mice, healthy people, \
patients) and doesn't oversell.
- No trivia: no sample sizes, p-values, registry numbers or exact dates.
- Write for a well-read non-specialist: the main ideas they should know. No equation symbols or constants, no details of a single \
study (its sample, where it was run, which idea its authors framed it as \
supporting, a side comparison, or one experiment in cells, flies, worms, yeast \
or mice) unless the topic is that study (ask what the evidence as a whole \
shows), and no \
researcher's name unless the name is the answer.
- Each question must stand alone: never "the trial", "the authors", "this study" \
or "Figure 2"; name the thing.
- One clear right answer per question; list close alternatives in answers.
- Vary how you ask across a topic, so cards test understanding, not only recall: \
a short everyday situation that closes on one answer ("If an advert says a pill \
works against ageing, what does the evidence in people show?"), a contrast ("How \
does X differ from Y?"), applying the idea to a case the quote covers, or "why \
would ...". To test a claim, ask what the evidence shows and in whom, never true \
or false or yes or no. The FIRST RULE still decides what to ask; style changes \
only how. Any style adds nothing the quote doesn't state: no ages, numbers, names, \
results or details, and a contrast needs a quote that states both sides. Every \
rule above still applies. Plain "What is X?" is fine where clearest (a basic \
Foundations term).
- No trend or popularity questions. On a dated topic (the prompt says "Dated \
topic" and gives the month), a card about something that can change (a \
trial's status, what a company is betting on, a rule, a price) starts its \
question with exactly "As of <that month>,"; a lasting fact (what a trial \
tested, history, how a rule works) needs no date. Never start a question \
"As of" on a topic that isn't dated.
{ABOUT_RULE}
- kind: name (the answer is a name), fact (a short fact), term (define a term), \
explain (a sentence or two on how or why)."""

SCHEMA = {
    "type": "object",
    "properties": {
        "cards": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "asks": {"type": "string", "enum": list(ASKS)},
                    "kind": {
                        "type": "string",
                        "enum": ["name", "fact", "term", "explain"],
                    },
                    "question": {"type": "string"},
                    "answers": {
                        "type": "array",
                        "items": {"type": "string"},
                        "minItems": 1,
                    },
                    "quote": {"type": "string"},
                    "links_to": {"type": "string"},
                    "about": {"type": "string"},
                },
                "required": [
                    "asks",
                    "kind",
                    "question",
                    "answers",
                    "quote",
                    "links_to",
                    "about",
                ],
                "additionalProperties": False,
            },
        }
    },
    "required": ["cards"],
    "additionalProperties": False,
}


class Draft(BaseModel):
    """One card as Claude drafted it (not yet checked)."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    asks: Literal["what", "how", "how_sure", "catch", "connect"]
    kind: Literal["name", "fact", "term", "explain"]
    question: str
    answers: list[str] = Field(min_length=1)
    quote: str
    links_to: str = ""  # connect cards: the other topic's id
    about: str = ""  # the "What this is" line (rule 9)


class Drop(BaseModel):
    """A draft that didn't survive, and why."""

    model_config = ConfigDict(frozen=True)

    question: str
    gate: Literal["shape", "ask", "link", "quote", "repeat", "checker", "date"]
    reason: str


class WriterReport(BaseModel):
    """What happened to the drafts, and whether the writer bar is met."""

    model_config = ConfigDict(frozen=True)

    drafted: int
    kept: int
    dropped_shape: int
    dropped_link: int
    dropped_quote: int
    dropped_repeat: int
    dropped_checker: int
    dropped_ask: int = 0
    dropped_date: int = 0  # ADR 0018: a wrong or misplaced "As of"
    checker_errors: int
    asks_kept: list[str]
    model: str
    prompt_version: str = PROMPT_VERSION

    @property
    def _reached_quote(self) -> int:
        """Drafts that got to the quote gate (ask, date and shape run first)."""
        return self.drafted - self.dropped_ask - self.dropped_date - self.dropped_shape

    @computed_field  # in model_dump(), so a saved report keeps its verdict
    @property
    def passed(self) -> bool:
        return (
            self.drafted > 0
            # on the drafts that reached the quote gate: off-ask drafts never pad it
            and self._reached_quote > 0
            and self.dropped_quote <= (self._reached_quote) * 0.2
            # coverage of the asks is a goal for the topic, over runs (--add)
            and self.kept >= 1
        )


class WriterResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    kept: list[LongevityCard]
    drops: list[Drop]
    report: WriterReport


def slug(text: str) -> str:
    """Lower case, letters/digits/hyphens: 'Epigenetic clocks!' -> 'epigenetic-clocks'."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def load_topics(path: Path | None = None) -> dict[str, str]:
    """The `v1` topics a connect card may link to: id -> topic text, in file order
    (default file: TOPICS_FILE, looked up at call time)."""
    path = TOPICS_FILE if path is None else path
    topics: dict[str, str] = {}
    seen: set[str] = set()
    for number, line in enumerate(Path(path).read_text("utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError as err:
            raise ValueError(f"{path} line {number}: not JSON ({err})") from err
        if not isinstance(row, dict) or not all(
            isinstance(row.get(f), str) for f in ("id", "topic", "status")
        ):
            raise ValueError(f"{path} line {number}: needs string id, topic and status")
        if row["id"] in seen:
            raise ValueError(f"{path} line {number}: repeated id {row['id']!r}")
        seen.add(row["id"])
        if row["status"] == "v1":
            topics[row["id"]] = row["topic"]
    return topics


def _link_problem(draft: Draft, topic_slug: str, topics: dict[str, str]) -> str:
    """Why a draft's links_to is wrong ("" = fine)."""
    link = slug(draft.links_to)  # " mTOR " -> "mtor"; topic ids are slugs
    if draft.asks != "connect":
        return "only connect cards link to a topic" if link else ""
    if not link:
        return "connect card has no links_to"
    if link == topic_slug:
        return f"links_to {link!r} is this card's own topic"
    if link not in topics:
        return f"links_to {link!r} is not a known topic"
    return ""


def _norm(question: str) -> str:
    return " ".join(question.lower().split())


def _as_of(topic: str, source_id: str, sources_dir: Path) -> str | None:
    """The month ("2026-12") a dated topic's cards are true as of: the month the
    source was published (the record's `published`, "YYYY-MM", ADR 0019) if it has
    one, else the month it was checked (`retrieved`); None if the topic isn't
    dated. Raises ValueError if a dated topic's source has no valid date."""
    if not _is_dated(topic):
        return None
    record = json.loads(
        (Path(sources_dir) / f"{source_id}.json").read_text("utf-8-sig")
    )
    if not isinstance(record, dict):
        record = {}
    retrieved = record.get("retrieved", "")
    found = re.fullmatch(r"(\d{4})-(0[1-9]|1[0-2])-\d{2}", str(retrieved))
    if not found:
        raise ValueError(
            f"{source_id} has no retrieved date (YYYY-MM-DD), needed to date "
            f"{topic!r} cards"
        )
    checked = f"{found[1]}-{found[2]}"
    if "published" not in record:
        return checked
    published = re.fullmatch(r"(\d{4})-(0[1-9]|1[0-2])", str(record["published"]))
    if not published or not isinstance(record["published"], str):
        raise ValueError(
            f"{source_id} has a bad published month (YYYY-MM), needed to date "
            f"{topic!r} cards"
        )
    month = f"{published[1]}-{published[2]}"
    if month > checked:  # "2027-01" > "2026-12": can't be published after we read it
        raise ValueError(
            f"{source_id} is published {month}, after it was retrieved ({checked})"
        )
    return month


def _date_problem(question: str, month: str) -> str:
    """Why a draft's question breaks the date rule (ADR 0018); "" if it doesn't.
    `month` is "December 2026" on a dated topic, "" otherwise."""
    if not AS_OF_DATE.search(question):
        return ""  # a lasting fact; the checker judges whether it needed a date
    if not month:
        return "an 'As of' date on a topic that isn't dated"
    if not question.strip().startswith(f"As of {month},"):
        return f"a dated question must start 'As of {month},'"
    return ""


def _source_text(
    source_id: str,
    sources_dir: Path,
    root: Path,
    fetch: Callable[[str], bytes],
    pages: tuple[int, int] | None = None,
) -> tuple[str, list[str], list[tuple[int, str]], str]:
    """(title, every page's text, chosen (page number, text) pairs, prompt text)
    of a pinned source; raises before any Claude call."""
    source = load_source(Path(sources_dir) / f"{source_id}.json")
    if source.id != source_id:
        raise ValueError(f"{source_id}.json is for {source.id!r}")
    path = ensure_source(source, root, fetch)
    every = text_pages(path, source.format)
    numbered = list(enumerate(every, 1))
    if pages is not None:
        first, last = pages
        if first < 1 or last < first or last > len(numbered):
            raise ValueError(
                f"pages {first}-{last} don't fit: {source_id} has {len(numbered)} pages"
            )
        numbered = numbered[first - 1 : last]
    if len(numbered) == 1:
        text = numbered[0][1]
    else:  # mark page breaks, so quotes stay inside one page (find_quote is per page)
        text = "\n\n".join(f"[page {i}]\n{page}" for i, page in numbered)
    if len(text) > MAX_SOURCE_CHARS:
        raise ValueError(
            f"source too long ({len(text):,} characters, max {MAX_SOURCE_CHARS:,})"
        )
    return source.title, every, numbered, text


def _drafts(reply_text: str) -> list[Draft]:
    try:
        data = json.loads(reply_text)
        if not isinstance(data, dict) or not isinstance(data.get("cards"), list):
            raise TypeError("no 'cards' list")
        return [Draft.model_validate(card) for card in data["cards"]]
    except (ValueError, TypeError) as err:  # bad JSON; ValidationError is a ValueError
        raise ClaudeError(f"bad reply: {str(err).splitlines()[0]}") from err


def write_cards(
    topic: str,
    source_id: str,
    n: int = 8,
    ask: Callable[..., object] = ask_claude,
    model: str = "sonnet",
    check: Callable[[LongevityCard], CardVerdict] = check_card,
    taken_ids: set[str] | None = None,
    taken_questions: set[str] | None = None,
    sources_dir: Path = SOURCES_DIR,
    root: Path = ROOT,
    fetch: Callable[[str], bytes] = http_get,
    pages: tuple[int, int] | None = None,
    topics: dict[str, str] | None = None,
    primer_text: str = "",
    only_asks: list[str] | None = None,
    focus: list[str] | None = None,
) -> WriterResult:
    """Draft `n` cards, run them through the gates, return what survived and why."""
    topic_slug = slug(topic)
    if not topic_slug:
        raise ValueError(f"topic {topic!r} has no letters or digits")
    if not 1 <= n <= 20:
        raise ValueError(f"n must be 1-20, not {n}")
    wanted: list[str] | None = None
    if only_asks is not None:  # fill a gap: only these asks
        bad = [a for a in only_asks if a not in ASKS]
        if not only_asks or bad:
            raise ValueError(f"only_asks must be some of {list(ASKS)}, not {only_asks}")
        wanted = [a for a in ASKS if a in only_asks]
    ideas: list[str] = []
    if focus is not None:  # aim at named ideas (user, 2026-12-07: don't overadd)
        if isinstance(focus, str) or not all(isinstance(i, str) for i in focus):
            raise ValueError("focus must be a list of ideas (text), not one string")
        ideas = [idea.strip() for idea in focus if idea.strip()]
        if not ideas:
            raise ValueError(f"focus must name at least one idea, not {focus}")
    if topics is None:  # before the source, so a bad topics file fails fast
        topics = load_topics()
    title, every, chosen, text = _source_text(
        source_id, sources_dir, root, fetch, pages
    )
    keys = [to_key(page) for _, page in chosen]
    all_keys = [to_key(page) for page in every]
    known = ""
    if taken_questions:
        listed = "\n".join(f"- {q}" for q in sorted(taken_questions))
        known = (
            "Questions already in the bank: don't ask any of these again, "
            f"even in other words; ask about other facts:\n{listed}\n\n"
        )
    links = "\n".join(
        f"- {tid}: {about}" for tid, about in topics.items() if tid != topic_slug
    )
    if wanted == ["connect"] and not links:
        raise ValueError(
            "only connect cards asked for, but there's no topic to link to"
        )
    if wanted and "connect" not in wanted:
        links = ""
    if links:
        links = f"Topics a connect card may link to (id: topic):\n{links}\n\n"
    else:
        links = "No topics to link to: write no connect cards.\n\n"
    primer = ""
    if primer_text.strip():  # ADR 0010: aim at the primer, so cards can be easy
        aim = (
            "Write only about facts the primer states that the source text also "
            "states (every quote still copied from the source text).\n\n"
            if wanted or ideas  # a gap fill: never "then other facts"
            else "Write first about facts the primer states that the source text "
            "also states (every quote still copied from the source text), then "
            "other facts.\n\n"
        )
        primer = (
            f"The learner's primer (their syllabus) on this topic:\n{primer_text}\n\n"
            f"{aim}"
        )
    aims = ""
    if wanted:
        aims = (
            f"Write only cards whose asks is one of: {', '.join(wanted)} "
            "(the bank already has the others). This overrides the rules to cover "
            "every question and to write at least one connect card.\n\n"
        )
    if ideas:
        aims += (
            "Write only about these ideas, one or two cards each, the most "
            f"important first: {'; '.join(ideas)}. Skip any idea the source text "
            "doesn't state. This overrides the rules to cover every question and "
            "to write at least one connect card.\n\n"
        )
    as_of = _as_of(topic, source_id, sources_dir)  # ADR 0018: "2026-12" or None
    month = month_name(as_of) if as_of else ""
    dated_line = f"Month for 'As of': {month}\n" if as_of else ""
    reply = ask(
        f"Topic: {topic}\n{_shelf_line(topic)}{dated_line}Number of cards: {n}\n"
        f"Source: {title}\n\n{known}"
        f"{links}{primer}{aims}"
        f"Source text:\n{text}",
        model=model,
        system=SYSTEM,
        json_schema=SCHEMA,
    )
    drafts = _drafts(reply.text)[:n]

    taken = set(taken_ids or ())
    survivors: list[tuple[Draft, LongevityCard]] = []
    drops: list[Drop] = []
    seen: set[str] = set()
    in_bank = {_norm(q) for q in taken_questions or ()}
    checker_errors = 0
    for number, draft in enumerate(drafts, start=1):
        provisional = f"{topic_slug}-draft-{number}"
        date_problem = _date_problem(draft.question, month)
        if date_problem:
            drops.append(
                Drop(question=draft.question, gate="date", reason=date_problem)
            )
            continue
        try:
            receipt = Receipt(source=source_id, quote=draft.quote, page=1)
            card = LongevityCard(
                id=provisional,
                kind=draft.kind,
                topic=topic,
                question=draft.question,
                answers=draft.answers,
                receipt=receipt,
                # ADR 0016: a card is never lost for its line; a blank or too-long
                # line is left out here and refilled later
                about=draft.about if len(draft.about) <= ABOUT_MAX_CHARS else "",
                as_of=as_of if AS_OF_DATE.search(draft.question) else None,
            )
        except ValidationError as err:
            reason = err.errors()[0]
            where = ".".join(str(p) for p in reason["loc"]) or "card"
            drops.append(
                Drop(
                    question=draft.question,
                    gate="shape",
                    reason=f"{where}: {reason['msg']}",
                )
            )
            continue
        if wanted and draft.asks not in wanted:  # before the quote bar counts it
            drops.append(
                Drop(
                    question=draft.question,
                    gate="ask",
                    reason=f"asked for only {', '.join(wanted)}",
                )
            )
            continue
        if find_quote(draft.quote, keys) is None:  # must be on a chosen page
            drops.append(
                Drop(
                    question=draft.question,
                    gate="quote",
                    reason=f"quote not found in {source_id}",
                )
            )
            continue
        # after the quote gate, so every invented quote counts against the bar
        problem = _link_problem(draft, topic_slug, topics)
        if problem:
            drops.append(Drop(question=draft.question, gate="link", reason=problem))
            continue
        card = card.model_copy(
            update={
                "receipt": receipt.model_copy(
                    update={"page": find_quote(draft.quote, all_keys)}
                )
            }
        )
        if _norm(card.question) in in_bank:
            drops.append(
                Drop(
                    question=draft.question,
                    gate="repeat",
                    reason="already in the bank",
                )
            )
            continue
        if _norm(card.question) in seen:
            drops.append(
                Drop(
                    question=draft.question,
                    gate="repeat",
                    reason="same question as an earlier card",
                )
            )
            continue
        try:
            verdict = check(card)
        except ClaudeError as err:
            checker_errors += 1
            drops.append(
                Drop(
                    question=draft.question,
                    gate="checker",
                    reason=f"checker error: {err}",
                )
            )
            continue
        if not verdict.ok and verdict.rules == [9]:  # only the line failed (ADR 0016):
            card = card.model_copy(update={"about": ""})  # keep the card, refill later
        elif not verdict.ok:
            drops.append(
                Drop(
                    question=draft.question,
                    gate="checker",
                    reason=f"rules {verdict.rules}: {verdict.reason}",
                )
            )
            continue
        seen.add(_norm(card.question))  # only kept questions block later repeats
        survivors.append((draft, card))

    kept: list[LongevityCard] = []
    counters: dict[str, int] = {}
    for draft, card in survivors:
        stem = f"{topic_slug}-{draft.asks.replace('_', '-')}"
        while True:
            counters[stem] = counters.get(stem, 0) + 1
            card_id = f"{stem}-{counters[stem]}"
            if card_id not in taken:
                break
        taken.add(card_id)
        kept.append(card.model_copy(update={"id": card_id}))

    def count(gate: str) -> int:
        return sum(d.gate == gate for d in drops)

    report = WriterReport(
        drafted=len(drafts),
        kept=len(kept),
        dropped_shape=count("shape"),
        dropped_link=count("link"),
        dropped_quote=count("quote"),
        dropped_repeat=count("repeat"),
        dropped_checker=count("checker"),
        dropped_ask=count("ask"),
        dropped_date=count("date"),
        checker_errors=checker_errors,
        asks_kept=sorted({draft.asks for draft, _ in survivors}),
        model=model,
    )
    return WriterResult(kept=kept, drops=drops, report=report)
