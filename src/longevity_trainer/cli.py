"""The terminal front end: `longevity quiz`, `check-receipts` and `check-cards-exam`.

`quiz` plays the cards, with the receipt after each answer: due and new cards mixed,
due ones likelier (spaced repetition: quizkit's deck_builder + leitner); every answer and
each card's box is saved in data/progress.db (quizkit's progress_store), unless
--no-save. `--topic` picks cards whose topic contains the text. `stats` shows, per
topic, new / in each box / due now, the last 7 days' score and the most missed.
`web` opens the same quiz and stats as a page in your browser (this computer only).
`check-receipts` finds every card's quote in its pinned source (downloads it if needed).
`check-marking-eval` scores Claude's marking on answers you labelled (real Claude).
`check-cards-exam` scores the card checker on the labelled exam (real Claude;
--holdout for the never-tuned-on cards, --limit, --dry-run).
`writer-exam` scores the card writer on fixed writing jobs (real Claude; dry runs,
nothing saved; --holdout, --limit, --dry-run).
`write-cards` drafts cards on a topic from a pinned source, gates them (quote found,
no repeats, card checker) and saves the survivors to data/cards/<topic>.jsonl.

Marking:
- name / fact cards: the quizkit grader (small typos forgiven).
- any answer the answer list calls wrong goes to Claude (the `marking` block):
  word-level for names and facts, main idea for explanations. If Claude can't be
  reached, or with --no-judge, you see the model answer and mark it yourself.
  Claude's "no" is final for now (disputing a verdict is in docs/FUTURE.md).
"""

import argparse
import json
import os
import sys
import tempfile
import textwrap
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path

from longevity_trainer.blocks.about_lines import MAX_CARDS as ABOUT_CHUNK
from longevity_trainer.blocks.about_lines import (
    PROMPT_VERSION as ABOUT_PROMPT_VERSION,
)
from longevity_trainer.blocks.about_lines import write_about
from longevity_trainer.blocks.card_bank import (
    CARDS_DIR,
    ROOT,
    LongevityCard,
    load_cards,
)
from longevity_trainer.blocks.card_checker import (
    EXAM_FILE,
    HOLDOUT_FILE,
    check_card,
    load_exam,
    run_exam,
)
from longevity_trainer.blocks.card_checker import (
    PROMPT_VERSION as CHECKER_PROMPT_VERSION,
)
from longevity_trainer.blocks.card_writer import (
    ASKS,
    REQUIRED_ASKS,
    slug,
    write_cards,
)
from longevity_trainer.blocks.flags import (
    FLAG_FILE,
    disputed_labels,
    load_flags,
    new_marking_cases,
)
from longevity_trainer.blocks.freshness import (
    STALE_AFTER_MONTHS,
    freshness_lines,
    misdated_cards,
    stale_cards,
)
from longevity_trainer.blocks.marking import (
    MARKING_EVAL_FILE,
    check_card_ids,
    load_marking_cases,
    make_judge,
    rubric_fingerprints,
    run_marking_eval,
)
from longevity_trainer.blocks.primer_check import load_primer, tag_cards
from longevity_trainer.blocks.quiz_round import (
    JUDGE_CACHE,
    NOT_THIS_TIME,
    OWN_MARK_QUESTION,
    PROGRESS_FILE,
    SELF_NO,
    SELF_YES,
    RoundFiles,
    RoundOptions,
    SetupProblem,
    feedback,
    own_mark_line,
    receipt_line,
    score_line,
    setup,
)
from longevity_trainer.blocks.short_answers import (
    PROMPT_VERSION as SHORT_PROMPT_VERSION,
)
from longevity_trainer.blocks.short_answers import (
    SHORT_FILE,
    is_fresh,
    load_short_cases,
    make_short_answers,
    matches_an_answer,
)
from longevity_trainer.blocks.study import group_of, stats_lines
from longevity_trainer.blocks.topic_map import (
    coverage_lines,
    load_topic_map,
    syllabus_lines,
    todo_lines,
)
from longevity_trainer.blocks.writer_exam import load_jobs, run_writer_exam
from quizkit.blocks.engine import Attempt, QuizSession
from quizkit.blocks.judge import PROMPT_VERSION as JUDGE_PROMPT_VERSION
from quizkit.blocks.progress_store import ProgressFileError, ProgressStore
from quizkit.blocks.receipts import check_all
from quizkit.blocks.web_launch import serve
from quizkit.claude import ClaudeError, ask_claude
from quizkit.download import DownloadError
from quizkit.files import write_atomically
from quizkit.models import Judge

QUIT_WORDS = {"q", "quit", "exit"}
DEFAULT_N = 10

Read = Callable[[str], str | None]  # shows a prompt, returns the line (None = end)


def _read(prompt: str) -> str | None:
    try:
        return input(prompt)
    except EOFError:
        return None


def _wrap(text: str, indent: str = "   ") -> str:
    return textwrap.fill(
        text, width=88, initial_indent=indent, subsequent_indent=indent
    )


def _ask_yes_no(read: Read, prompt: str) -> bool | None:
    while True:
        reply = read(prompt)
        if reply is None:
            return None
        reply = reply.strip().lower()
        if reply in ("y", "yes"):
            return True
        if reply in ("n", "no"):
            return False


def play(
    cards: list[LongevityCard],
    read: Read = _read,
    write: Callable[[str], None] = print,
    judge: Judge | None = None,
    on_answer: Callable[[Attempt], None] | None = None,
) -> tuple[int, int]:
    """Ask every card in order; return (right, answered).

    With a `judge`, Claude marks any answer the answer list calls wrong; if Claude
    can't be reached, you mark it yourself. `on_answer` gets each answer once it's
    finally marked (e.g. a `Saver`); an answer left unmarked by quitting isn't sent."""
    by_id = {c.id: c for c in cards}

    session = QuizSession([c.to_question() for c in cards], judge=judge)
    write(f"Longevity quiz: {len(cards)} questions. Type q to stop.\n")
    number = 0
    while not session.done:
        number += 1
        card = by_id[session.current.card_id]
        write(textwrap.fill(f"{number}. {card.question}", 88, subsequent_indent="   "))
        typed = read("   > ")
        if typed is None or typed.strip().lower() in QUIT_WORDS:
            break
        attempt: Attempt = session.answer(typed)
        lines = feedback(attempt, card)
        lesson = lines.pop() if card.about else None  # "What this is" goes last
        for line in lines:
            write(_wrap(line))
        if not attempt.correct:
            if session.can_own_mark:  # wrong, typed, and nobody could check it
                mark = _ask_yes_no(read, f"   {OWN_MARK_QUESTION} (y/n) ")
                if mark is None:  # quit before marking it: not saved
                    break
                session.own_mark(SELF_YES if mark else SELF_NO, card_id=card.id)
                write(f"   {own_mark_line(mark)}")
            else:
                write(f"   {NOT_THIS_TIME}")
        if lesson is not None:
            write(_wrap(lesson))
        if on_answer is not None:
            on_answer(session.result().attempts[-1])
        write(_wrap(receipt_line(card)) + "\n")
    result = session.result()
    write(score_line(result))
    return result.correct, result.answered


SOURCES_DIR = ROOT / "data" / "sources"
WEB_PAGE = Path(__file__).with_name("web_app.py")


def _open_store() -> ProgressStore | None:
    """The progress store, or None (after one line) if the file can't be used."""
    try:
        return ProgressStore(PROGRESS_FILE)
    except ProgressFileError as err:
        print(f"can't use {PROGRESS_FILE.name}: {err}")
        return None


def stats_command(write: Callable[[str], None] = print) -> int:
    """How you're doing, per topic group (the study block's stats screen). Looking
    creates no progress file."""
    store = None
    if PROGRESS_FILE.exists():
        store = _open_store()
        if store is None:
            return 1
    try:
        lines = stats_lines(load_cards(), store, datetime.now(UTC))
    except ProgressFileError as err:
        write(f"can't read {PROGRESS_FILE.name}: {err}")
        return 1
    for line in lines:
        write(line)
    return 0


def _positive(text: str) -> int:
    try:
        number = int(text)
    except ValueError:
        number = 0
    if number < 1:
        raise argparse.ArgumentTypeError(f"{text!r}: give a whole number, 1 or more")
    return number


def check_all_receipts(write: Callable[[str], None] = print) -> int:
    """Check every card's quote; one line per problem, then a one-line summary."""
    cards = load_cards()
    problems = check_all([(c.id, c.receipt) for c in cards], SOURCES_DIR, ROOT)
    for line in problems:
        write(line)
    write(f"receipts: {len(cards) - len(problems)}/{len(cards)} quotes found")
    return 1 if problems else 0


def _counting_ask() -> tuple[Callable[..., object], list]:
    """ask_claude that keeps every reply, for the calls / tokens / cost line."""
    replies: list = []

    def ask(prompt: str, **kwargs: object) -> object:
        reply = ask_claude(prompt, **kwargs)
        replies.append(reply)
        return reply

    return ask, replies


def _cost_line(replies: list) -> str:
    cost = sum(r.cost_usd or 0 for r in replies)
    tokens = sum(r.input_tokens + r.output_tokens for r in replies)
    return f"{len(replies)} Claude calls, {tokens} tokens, ${cost:.4f}"


def _load_texts(texts: dict[str, str]) -> list[LongevityCard]:
    """Cards from {file name: file text}, through the shared loader (which reads a
    folder). No cards = empty; a bad line or repeated id raises ValueError."""
    if not texts:
        return []
    with tempfile.TemporaryDirectory() as tmp:
        for name, text in texts.items():
            (Path(tmp) / name).write_text(text, "utf-8", newline="")
        try:
            return load_cards(Path(tmp))
        except ValueError as err:
            if str(err).startswith("no cards found"):  # only blank files
                return []
            raise


def _bank(
    out: Path, with_topic: bool
) -> tuple[list[LongevityCard], str | None, list[str]]:
    """(cards in the bank, the topic file's text or None, its card ids), reading each file
    once. The topic file `out` counts only `with_topic` (--add, or a dry run);
    otherwise it's not read, so a broken one can still be replaced."""
    texts = {
        p.name: p.read_text("utf-8-sig")
        for p in sorted(CARDS_DIR.glob("*.jsonl"))
        if p.is_file() and (with_topic or p != out)
    }
    topic_text = texts.get(out.name) if with_topic else None
    bank = _load_texts(texts)
    topic_ids = [c.id for c in _load_texts({out.name: topic_text or ""})]
    return bank, topic_text, topic_ids


def _coverage(topic_slug: str, ids: list[str]) -> str:
    """Which asks a topic's cards cover (read from ids `<slug>-<ask>-<k>`)."""
    found = set()
    for card_id in ids:
        rest = card_id.removeprefix(f"{topic_slug}-")
        ask = rest.rpartition("-")[0].replace("-", "_")
        if rest != card_id and ask in ASKS:
            found.add(ask)
    covered = [a for a in ASKS if a in found]
    missing = [a for a in ASKS if a in REQUIRED_ASKS and a not in found]
    line = f"topic {topic_slug} covers: {', '.join(covered) or 'nothing yet'}; "
    if missing:
        again = " ".join(f"--ask {a}" for a in missing)
        return line + f"missing: {', '.join(missing)} (run again with --add {again})"
    return line + "nothing missing"


def _page_range(text: str) -> tuple[int, int]:
    """`--pages 17-20` -> (17, 20); `--pages 5` -> (5, 5)."""
    first, dash, last = text.partition("-")
    try:
        pages = (int(first), int(last) if dash else int(first))
    except ValueError:
        pages = (0, 0)
    if pages[0] < 1 or pages[1] < pages[0]:
        raise argparse.ArgumentTypeError(f"{text!r}: use A-B (e.g. 17-20) or one page")
    return pages


def _focus(text: str) -> list[str]:
    """`--focus "mitochondria; ATP"` -> ["mitochondria", "ATP"] (blank pieces dropped)."""
    ideas = [idea.strip() for idea in text.split(";") if idea.strip()]
    if not ideas:
        raise argparse.ArgumentTypeError(f"{text!r}: name at least one idea")
    return ideas


def write_cards_command(
    topic: str,
    source: str,
    n: int,
    model: str,
    dry_run: bool,
    replace: bool,
    write: Callable[[str], None] = print,
    pages: tuple[int, int] | None = None,
    add: bool = False,
    primer_pages: tuple[int, int] | None = None,
    only_asks: list[str] | None = None,
    focus: list[str] | None = None,
) -> int:
    """Draft, gate and (unless --dry-run) save cards; exit code 0 = the bar is met."""
    out = CARDS_DIR / f"{slug(topic)}.jsonl"
    if out.exists() and not (replace or add or dry_run):
        write(
            f"{out.name} already exists: use --add to add cards to it, "
            "or --replace to overwrite it"
        )
        return 1
    with_topic = add or (dry_run and not replace)
    try:
        bank, old, topic_ids = _bank(out, with_topic)
    except ValueError as err:  # bad line, repeated id, not UTF-8: ids could clash
        write(f"the card bank has a problem, fix it first: {str(err).splitlines()[0]}")
        return 1
    primer: list[str] | None = None  # read only when needed
    primer_text = ""
    if primer_pages is not None:  # before any Claude call
        primer, problem = _read_primer()
        if primer is None:
            write(f"can't read the primer: {problem}")
            return 1
        first, last = primer_pages
        if last > len(primer):
            write(f"the primer has {len(primer)} pages, not {last}")
            return 1
        chosen = range(first, last + 1)
        if not any(primer[k - 1].strip() for k in chosen):
            write(f"primer pages {first}-{last} have no text")
            return 1
        primer_text = "\n\n".join(f"[primer page {k}]\n{primer[k - 1]}" for k in chosen)
    ask, replies = _counting_ask()
    try:
        result = write_cards(
            topic,
            source,
            n=n,
            model=model,
            taken_ids={c.id for c in bank},
            taken_questions={c.question for c in bank},
            pages=pages,
            ask=ask,
            check=lambda card: check_card(card, ask=ask),
            primer_text=primer_text,
            only_asks=only_asks,
            focus=focus,
        )
    except (OSError, ValueError, DownloadError, ClaudeError) as err:
        write(str(err).splitlines()[0])
        return 1
    for card in result.kept:
        write(_wrap(f"✓ {card.id}: {card.question} → {card.answers[0]}"))
    write_dated_notes(result.kept, source, write)
    for drop in result.drops:
        write(_wrap(f"✗ {drop.gate}: {drop.question} ({drop.reason})"))
    r = result.report
    write(
        f"\n{r.model} (prompt v{r.prompt_version}): kept {r.kept}/{r.drafted}; "
        f"dropped shape {r.dropped_shape}, link {r.dropped_link}, "
        f"quote {r.dropped_quote}, "
        f"repeat {r.dropped_repeat}, checker {r.dropped_checker}"
        f"{f', ask {r.dropped_ask}' if only_asks else ''}"
        f"{f', date {r.dropped_date}' if r.dropped_date else ''}; "
        f"asks kept {r.asks_kept} -> {'PASSED' if r.passed else 'NOT PASSED'}"
    )
    if r.passed and result.kept:  # tag before writing, so easy mode sees them
        problem = ""
        if primer is None:
            primer, problem = _read_primer()
        try:
            if primer is None:
                tags, why = None, f"can't read the primer: {problem}"
            else:
                tags = tag_cards(result.kept, primer, ask=ask)
        except ClaudeError as err:
            tags, why = None, _claude_reason(err)
        if tags is None:
            write(f"not tagged ({why}): run tag-levels later")
        else:
            kept = [
                c.model_copy(update={"difficulty": tags.difficulty[c.id]})
                for c in result.kept
            ]
            result = result.model_copy(update={"kept": kept})
            easy = sum(c.difficulty == "easy" for c in kept)
            write(f"tagged: {easy} easy, {len(kept) - easy} hard")
    write(_cost_line(replies))
    ok = r.passed and bool(result.kept)
    new_ids = [c.id for c in result.kept] if ok else []
    coverage = _coverage(slug(topic), topic_ids + new_ids)
    if not ok:
        write(coverage)
        gates = {
            "shape": r.dropped_shape,
            "ask": r.dropped_ask,
            "link": r.dropped_link,
            "quote": r.dropped_quote,
            "repeat": r.dropped_repeat,
            "checker": r.dropped_checker,
            "date": r.dropped_date,
        }
        dropped = ", ".join(f"{gate} {n}" for gate, n in gates.items() if n)
        reached_quote = r.drafted - r.dropped_ask - r.dropped_date - r.dropped_shape
        if r.drafted == 0:
            why = "no drafts came back: try another source or --pages"
        elif reached_quote > 0 and r.dropped_quote > reached_quote * 0.2:
            why = "too many quotes not found (the bar allows 1 in 5): narrower --pages may help"
        else:
            why = "the ✗ lines above say why: another source may help"
        write(
            f"nothing written: kept {len(result.kept)} of {r.drafted} drafts"
            f"{f' (dropped {dropped})' if dropped else ''}; {why}"
        )
        return 1
    if dry_run:
        write(coverage)
        write("dry run: nothing written")
        return 0
    now = out.read_text("utf-8-sig") if out.exists() else None
    if not replace and now != old:  # old: the text read before the run (None = no file)
        write(f"{out.name} changed during the run (another run or an edit): run again")
        return 1
    old = old or ""
    if old and not old.endswith("\n"):
        old += "\n"
    try:  # write a temp file, then swap it in: a failed write keeps the old cards
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_name(out.name + ".tmp")
        tmp.write_text(
            old + "".join(card.model_dump_json() + "\n" for card in result.kept),
            "utf-8",
            newline="\n",
        )
        os.replace(tmp, out)
    except OSError as err:
        write(f"couldn't write {out.name}: {err}")
        return 1
    write(coverage)
    write(f"wrote {len(result.kept)} cards to {out}")
    return 0


def marking_eval(limit: int | None, dry_run: bool, short: bool = False) -> int:
    """Score Claude's marking on the answers you labelled; exit code 0 = bar met.

    With short=True: the generated short learner answers (all should be right).
    """
    try:
        cards = load_cards()
        if short:
            known = {c.id for c in cards}
            cases = load_short_cases(SHORT_FILE)
            gone = [c.card_id for c in cases if c.card_id not in known]
            if gone:
                print(f"skipped (card no longer in the bank): {', '.join(gone)}")
            cases = [c for c in cases if c.card_id in known]
            by_id = {c.id: c for c in cards}
            old = [c.card_id for c in cases if not is_fresh(c, by_id[c.card_id])]
            if old:
                print(
                    "skipped (written for an older version of the card; run "
                    f"make-short-answers): {', '.join(old)}"
                )
            cases = [c for c in cases if c.card_id not in old]
            stale = [
                c.card_id for c in cases if matches_an_answer(c.typed, by_id[c.card_id])
            ]
            if stale:
                print(
                    "skipped (now an accepted answer, so it wouldn't test the marker): "
                    + ", ".join(stale)
                )
            cases = [c for c in cases if c.card_id not in stale]
            if not cases:
                print("no short answers to mark yet: run make-short-answers")
                return 1
        else:
            cases = load_marking_cases()
        if limit is not None:
            cases = cases[:limit]
        check_card_ids(cases, cards)
    except (ValueError, OSError) as err:
        print(f"check-marking-eval: {err}")
        return 1
    if dry_run:
        for case in cases:
            want = "right" if case.expected else "wrong"
            print(f"{case.card_id}: {case.typed!r} -> {want}")
        print(f"{len(cases)} answers; no Claude calls (dry run)")
        return 0
    ask, replies = _counting_ask()
    report = run_marking_eval(cases, cards, make_judge(ask=ask))
    print(
        f"\n{report.right}/{report.total} agree with you; wrong yes {report.wrong_yes}, "
        f"wrong no {report.wrong_no}, not checked {report.not_checked} -> "
        f"{'PASSED' if report.passed else 'NOT PASSED'}"
    )
    if report.not_checked:
        print(
            f"{report.not_checked} not checked: Claude didn't answer (offline or not "
            "logged in?), so this isn't a result about marking."
        )
    models = ", ".join(sorted({r.model for r in replies})) or "none answered"
    print(
        f"model: {models}; judge prompt v{JUDGE_PROMPT_VERSION}; "
        f"rubrics {rubric_fingerprints()}"
    )
    print(_cost_line(replies))
    return 0 if report.passed else 1


def check_bank_command(topic: str | None, limit: int | None, model: str) -> int:
    """Run the card checker on the cards already in the bank; 0 = all ok."""
    try:
        cards = load_cards()
    except (ValueError, OSError) as err:
        print(f"check-bank: {err}")
        return 1
    if topic is not None:
        cards = [c for c in cards if c.topic == topic]
        if not cards:
            print(f"check-bank: no cards for topic {topic!r}")
            return 1
    if limit is not None:
        cards = cards[:limit]
    ask, replies = _counting_ask()
    ok = failed = errors = line_only = 0
    for card in cards:
        try:
            verdict = check_card(card, ask=ask, model=model)
        except Exception as err:  # noqa: BLE001 - one card failing never stops the run
            errors += 1
            lines = [x.strip() for x in str(err).splitlines() if x.strip()]
            print(
                f"{card.id}: not checked: {lines[0] if lines else type(err).__name__}"
            )
            continue
        if verdict.ok:
            ok += 1
        elif verdict.rules == [9]:  # only the "What this is" line: refill it (ADR 0016)
            line_only += 1
            print(f"{card.id}: line to refill: {verdict.reason}")
        else:
            failed += 1
            print(f"{card.id}: rules {list(verdict.rules)}: {verdict.reason}")
    print(
        f"checked {len(cards)}: ok {ok}, failed {failed}, not checked {errors}"
        + (f", line to refill {line_only}" if line_only else "")
    )
    print(f"model: {model}; checker prompt v{CHECKER_PROMPT_VERSION}")
    print(_cost_line(replies))
    return 0 if failed == 0 and errors == 0 else 1


def short_answers_command(dry_run: bool, limit: int | None = None) -> int:
    """Write a short learner answer for every card that has none, or whose saved
    one was written for an older version of the card (question or answers changed).
    Saves after each topic, so a killed run keeps what it already got."""
    try:
        cards = load_cards()
        existing = load_short_cases(SHORT_FILE)
    except (ValueError, OSError) as err:
        print(f"make-short-answers: {err}")
        return 1
    by_id = {c.id: c for c in cards}
    fresh = {
        c.card_id
        for c in existing
        if c.card_id in by_id and is_fresh(c, by_id[c.card_id])
    }
    missing = [c for c in cards if c.id not in fresh]
    if limit is not None:
        missing = missing[:limit]
    if dry_run:
        for card in missing:
            print(f"{card.id}: {card.question}")
        print(
            f"{len(missing)} cards without a current short answer; "
            "no Claude calls (dry run)"
        )
        return 0
    saved = {c.card_id: c for c in existing}  # stale ones stay until replaced
    out = Path(SHORT_FILE)

    def save(topic_cases: list) -> None:
        for case in topic_cases:
            saved[case.card_id] = case
        out.parent.mkdir(parents=True, exist_ok=True)
        text = "".join(c.model_dump_json() + "\n" for c in saved.values())
        write_atomically(out, text.encode("utf-8"))

    ask, replies = _counting_ask()
    try:
        report = make_short_answers(missing, set(), ask=ask, on_topic=save)
    except OSError as err:
        print(f"couldn't write {out.name}: {err}")
        return 1
    new = report.cases
    for line in [*report.dropped, *report.failed_topics]:
        print(line)
    print(
        f"added {len(new)} short answers; dropped {len(report.dropped)}; "
        f"topics failed {len(report.failed_topics)}"
    )
    print(f"model: sonnet; short-answers prompt v{SHORT_PROMPT_VERSION}")
    print(_cost_line(replies))
    return 1 if report.failed_topics else 0


def flags_command(add_to_exams: bool) -> int:
    """List the "I was right" / "Bad card" clicks; --add-to-exams turns the "I was
    right" ones into marker exam cases (the user's click is the label)."""
    try:
        flags = load_flags(FLAG_FILE)
    except (ValueError, OSError) as err:
        print(f"flags: {err}")
        return 1
    if not flags:
        print("no flags yet")
        return 0
    for f in flags:
        note = f" {_one_line(f.note)}" if f.note else ""
        print(f'{f.kind} {f.card_id}: "{_one_line(f.typed)}"{note}')
    right = sum(f.kind == "i_was_right" for f in flags)
    print(f"{len(flags)} flags: {right} I was right, {len(flags) - right} bad card")
    if not add_to_exams:
        return 0
    try:
        bank = {c.id: c for c in load_cards()}
        have = load_marking_cases(MARKING_EVAL_FILE)
    except (ValueError, OSError) as err:
        print(f"flags: {err}")
        return 1
    new = new_marking_cases(flags, have)
    kept = []
    for case in new:
        if case.card_id not in bank:
            print(f"skipped {case.card_id}: no longer in the bank")
        elif matches_an_answer(case.typed, bank[case.card_id]):
            print(f"skipped {case.card_id}: now an accepted answer (tests nothing)")
        else:
            kept.append(case)
    new = kept
    for case in disputed_labels(flags, have):
        print(
            f'disputed: {case.card_id} "{_one_line(case.typed)}" is labelled wrong '
            "in the exam; settle it by hand"
        )
    if new:
        out = Path(MARKING_EVAL_FILE)
        text = "".join(
            json.dumps(c.model_dump(), ensure_ascii=False) + "\n" for c in [*have, *new]
        )
        try:
            write_atomically(out, text.encode("utf-8"))
        except OSError as err:
            print(f"couldn't write {out.name}: {err}")
            return 1
    print(f"added {len(new)} cases to the marker's exam")
    bad = [f for f in flags if f.kind == "bad_card"]
    if bad:
        print("to triage (bad cards):")
        for f in bad:
            note = f" {_one_line(f.note)}" if f.note else ""
            print(f"  {f.card_id}: {_one_line(f.question)}{note}")
    return 0


def _one_line(text: str) -> str:
    """Typed answers come from a multi-line box: keep one flag per printed line."""
    return " ".join(text.split())


def cards_exam(model: str, holdout: bool, limit: int | None, dry_run: bool) -> int:
    """Score the card checker on the exam; exit code 0 = the bar is met."""
    try:
        cases = load_exam(HOLDOUT_FILE if holdout else EXAM_FILE)
    except ValueError as err:
        print(err)
        return 1
    if limit is not None:
        cases = cases[: max(1, limit)]
    if dry_run:
        for case in cases:
            print(f"{case.id}: expected {case.expected} {case.rules or ''}".rstrip())
        print(f"{len(cases)} cards; no Claude calls (dry run)")
        return 0
    ask, replies = _counting_ask()
    report = run_exam(
        cases, check=lambda card: check_card(card, ask=ask, model=model), model=model
    )
    print(_cost_line(replies))
    return 0 if report.passed else 1


def writer_exam(model: str, holdout: bool, limit: int | None, dry_run: bool) -> int:
    """Score the card writer on its exam jobs; exit code 0 = the bar is met."""
    try:
        jobs = [job for job in load_jobs() if job.holdout == holdout]
    except (OSError, ValueError) as err:
        print(str(err).splitlines()[0])
        return 1
    if limit is not None:
        jobs = jobs[:limit]
    if dry_run:
        for job in jobs:
            print(f"{job.id}: {job.topic} from {job.source} ({job.why})")
        print(f"{len(jobs)} jobs; no Claude calls (dry run)")
        return 0
    primer = None
    if any(job.primer_pages for job in jobs):
        primer, problem = _read_primer()
        if primer is None:
            print(f"can't read the primer ({problem}): its jobs will be errors")
    ask, replies = _counting_ask()
    report = run_writer_exam(
        jobs,
        write=lambda *a, **k: write_cards(*a, ask=ask, **k),
        check=lambda card: check_card(card, ask=ask),
        primer=primer,
        model=model,
    )
    share = f"{100 * report.kept // report.drafted}%" if report.drafted else "-"
    print(
        f"\n{report.model} (writer prompt v{report.prompt_version}, "
        f"checker prompt v{report.checker_prompt_version}): "
        f"kept {report.kept}/{report.drafted} ({share}); niche {report.niche}; "
        f"empty jobs {report.empty_jobs}; quotes not found {report.dropped['quote']}; "
        f"checker errors {report.checker_errors}; "
        f"errors {report.errors} -> {'PASSED' if report.passed else 'NOT PASSED'}"
    )
    print(_cost_line(replies))
    return 0 if report.passed else 1


def _read_primer(path: Path | None = None) -> tuple[list[str] | None, str]:
    """(the primer's pages, "") or (None, why it can't be read): missing, a PDF
    pypdf can't read, or no text on any page (a scan: every card would be hard)."""
    try:
        pages = load_primer(path)
    except Exception as err:  # noqa: BLE001 - pypdf raises its own errors
        return None, (str(err) or type(err).__name__).splitlines()[0]
    if not any(page.strip() for page in pages):
        return None, "it has no text"
    return pages, ""


def _claude_reason(err: ClaudeError) -> str:
    """A Claude error's text before its first ':' (the rest may echo Claude's raw
    reply, which can quote the primer: never printed)."""
    return str(err).split(":", 1)[0].strip() or "Claude error"


def _rewrite_cards(path: Path, original: str, changed: dict[str, LongevityCard]) -> str:
    """Rewrite a card file with only `changed` cards' lines replaced (every other line
    byte for byte), through a temp file swapped in. "" if written, else the one-line
    problem: the file changed since it was read as `original`, or couldn't be written."""
    if path.read_text("utf-8-sig") != original:
        return f"{path.name} changed during the run (another run or an edit): run again"
    lines = []
    # "\n" only, like the loader: splitlines() also breaks on U+2028 etc., which a
    # JSON line can hold unescaped
    for line in original.removesuffix("\n").split("\n"):
        card_id = json.loads(line)["id"].strip() if line.strip() else None
        if card_id in changed:
            line = changed[card_id].model_dump_json()
        lines.append(line)
    tmp = path.with_name(path.name + ".tmp")
    try:  # a temp file, then swap it in: a failed write keeps the old file
        tmp.write_text("\n".join(lines) + "\n", "utf-8", newline="\n")
        os.replace(tmp, path)
    except OSError as err:
        tmp.unlink(missing_ok=True)
        return f"couldn't write {path.name}: {err}"
    return ""


def _bank_files(
    write: Callable[[str], None],
) -> tuple[list[Path], dict[str, str], dict[str, list[LongevityCard]]] | None:
    """(card files, their texts, their cards), the whole bank checked first; None
    (after one line) if a file has a bad line or the bank a repeated id."""
    files = sorted(p for p in CARDS_DIR.glob("*.jsonl") if p.is_file())
    texts = {p.name: p.read_text("utf-8-sig") for p in files}
    try:
        _load_texts(texts)  # the whole bank: bad lines and repeated ids stop here
        per_file = {name: _load_texts({name: text}) for name, text in texts.items()}
    except ValueError as err:
        write(f"the card bank has a problem, fix it first: {str(err).splitlines()[0]}")
        return None
    return files, texts, per_file


def tag_levels_command(
    dry_run: bool,
    retag: bool,
    primer: Path | None = None,
    write: Callable[[str], None] = print,
) -> int:
    """Tag cards easy or hard against the primer (ADR 0010); exit 0 = all tagged."""
    pages, problem = _read_primer(primer)
    if pages is None:
        write(f"can't read the primer: {problem}")
        return 1
    bank = _bank_files(write)
    if bank is None:
        return 1
    files, texts, per_file = bank
    groups: dict[str, list[LongevityCard]] = {}
    for cards in per_file.values():
        for card in cards:
            if retag or card.difficulty is None:
                groups.setdefault(group_of(card.topic), []).append(card)
    ask, replies = _counting_ask()
    tagged: dict[str, str] = {}
    failed = False
    for group, cards in groups.items():
        try:
            result = tag_cards(cards, pages, ask=ask)
        except ClaudeError as err:
            write(f"{group}: not tagged ({_claude_reason(err)})")
            failed = True
            continue
        for card in cards:
            level = result.difficulty[card.id]
            reason = result.reasons.get(card.id)
            write(f"{level} {card.id}" + (f" ({reason})" if reason else ""))
        easy = sum(result.difficulty[c.id] == "easy" for c in cards)
        write(f"{group}: {easy} easy, {len(cards) - easy} hard")
        model_line = f"{result.model} (prompt v{result.prompt_version})"
        tagged.update({c.id: result.difficulty[c.id] for c in cards})
    if groups and tagged:
        write(model_line)
    write(_cost_line(replies))
    if dry_run:
        write("dry run: nothing written")
        return 1 if failed else 0
    for path in files:
        cards = {c.id: c for c in per_file[path.name] if c.id in tagged}
        if not cards:
            continue
        changed = {
            i: c.model_copy(update={"difficulty": tagged[i]}) for i, c in cards.items()
        }
        problem = _rewrite_cards(path, texts[path.name], changed)
        if problem:
            write(problem)
            failed = True
    return 1 if failed else 0


def fill_about_command(
    topic: str | None,
    limit: int | None,
    model: str,
    dry_run: bool,
    write: Callable[[str], None] = print,
) -> int:
    """Write the "What this is" line for cards that have none (ADR 0016). Saves each
    card file when its cards are done, so a killed run keeps what it already got."""
    bank = _bank_files(write)
    if bank is None:
        return 1
    files, texts, per_file = bank
    every = [c for p in files for c in per_file[p.name]]
    if topic is not None and not any(c.topic == topic for c in every):
        write(f"fill-about: no cards for topic {topic!r}")
        return 1
    todo = [c for c in every if not c.about and (topic is None or c.topic == topic)]
    if limit is not None:
        todo = todo[:limit]
    if not todo:
        write("nothing to fill: every card has a line")
        return 0
    if dry_run:
        for card in todo:
            write(f"{card.id}: {card.question}")
        write(f"{len(todo)} cards without a line; no Claude calls (dry run)")
        return 0
    wanted = {c.id for c in todo}
    ask, replies = _counting_ask()
    filled = no_line = flagged = checker_errors = 0
    failed = False
    for path in files:
        by_topic: dict[str, list[LongevityCard]] = {}
        for card in per_file[path.name]:
            if card.id in wanted:
                by_topic.setdefault(card.topic, []).append(card)
        changed: dict[str, LongevityCard] = {}
        for group, cards in by_topic.items():
            for start in range(0, len(cards), ABOUT_CHUNK):
                chunk = cards[start : start + ABOUT_CHUNK]
                try:
                    result = write_about(
                        chunk,
                        ask=ask,
                        model=model,
                        check=lambda c: check_card(c, ask=ask),
                    )
                except ClaudeError as err:
                    write(f"{group}: not filled ({_claude_reason(err)})")
                    failed = True
                    continue
                for card in chunk:
                    if card.id in result.lines:
                        line = result.lines[card.id]
                        changed[card.id] = card.model_copy(update={"about": line})
                        write(f"{card.id}: {line}")
                    else:
                        write(f"{card.id}: no line ({result.dropped.get(card.id)})")
                    if card.id in result.flagged:
                        write(f"{card.id}: card flagged ({result.flagged[card.id]})")
                filled += len(result.lines)
                no_line += len(chunk) - len(result.lines)
                flagged += len(result.flagged)
                checker_errors += result.checker_errors
        if changed:
            problem = _rewrite_cards(path, texts[path.name], changed)
            if problem:
                write(problem)
                failed = True
    write(
        f"filled {filled}, no line {no_line}, flagged {flagged}"
        + (f", checker errors {checker_errors}" if checker_errors else "")
    )
    write(f"model: {model}; about-lines prompt v{ABOUT_PROMPT_VERSION}")
    write(_cost_line(replies))
    return 1 if failed or checker_errors else 0  # an outage is not a clean run


def coverage_command(
    topic_id: str | None = None,
    write: Callable[[str], None] = print,
    todo: bool = False,
) -> int:
    """No topic: the whole syllabus. A topic: each of its parts. --todo: what to
    fill next, core first. What and how cards, gaps."""
    if todo and topic_id is not None:
        write("--todo lists every sub-topic: give no topic with it")
        return 1
    try:
        cards, topics = load_cards(), load_topic_map()
        if todo:
            lines = todo_lines(cards, topics)
        elif topic_id is None:
            lines = syllabus_lines(cards, topics)
        else:
            lines = coverage_lines(cards, topics, topic_id)
    except (OSError, ValueError) as err:
        write(str(err).splitlines()[0])
        return 1
    for line in lines:
        write(line)
    return 0


def write_dated_notes(
    kept: list[LongevityCard],
    source_id: str,
    write: Callable[[str], None] = print,
    today: date | None = None,
) -> None:
    """Notes on dated cards just written (ADR 0019): already stale, or dated by the
    download month because the source record has no published month."""
    dated = [card for card in kept if card.as_of]
    if not dated:
        return
    record_path = SOURCES_DIR / f"{source_id}.json"
    try:
        record = json.loads(record_path.read_text("utf-8-sig"))
    except (OSError, ValueError):
        record = None  # unreadable: skip the published note
    if isinstance(record, dict) and "published" not in record:
        write(
            f"note: {source_id} has no published month, so these cards are dated "
            "by when it was downloaded; add published (YYYY-MM) to its record"
        )
    old = stale_cards(dated, today or date.today())
    if old:
        write(
            f"note: {len(old)} of these dated cards are already "
            f"{STALE_AFTER_MONTHS}+ months old (a fresher source would be better)"
        )


def stale_command(
    months: int = STALE_AFTER_MONTHS,
    write: Callable[[str], None] = print,
    today: date | None = None,
) -> int:
    """Dated cards to re-check (ADR 0018); exit 1 only if a card is misdated."""
    try:
        cards, topics = load_cards(), load_topic_map()
        lines = freshness_lines(cards, topics, today or date.today(), months)
        misdated = bool(misdated_cards(cards, topics))
    except (OSError, ValueError) as err:
        write(str(err).splitlines()[0])
        return 1
    for line in lines:
        write(line)
    return 1 if misdated else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="longevity")
    sub = parser.add_subparsers(dest="command", required=True)
    quiz = sub.add_parser("quiz", help="play the cards")
    quiz.add_argument(
        "-n",
        type=_positive,
        default=DEFAULT_N,
        help=f"how many questions (default {DEFAULT_N})",
    )
    quiz.add_argument("--topic", default=None, help='e.g. "hallmarks" or "rapamycin"')
    quiz.add_argument(
        "--no-save", action="store_true", help="play without saving progress"
    )
    quiz.add_argument(
        "--hard",
        action="store_true",
        help="all cards, not only the facts your primer states",
    )
    quiz.add_argument(
        "--practise",
        action="store_true",
        help="also cards that aren't due yet; nothing is saved",
    )
    quiz.add_argument("--seed", type=int, default=None, help="fixed order (testing)")
    quiz.add_argument(
        "--no-judge", action="store_true", help="mark open answers yourself, no Claude"
    )
    sub.add_parser("stats", help="how you're doing, per topic")
    sub.add_parser(
        "web", help="the quiz as a page in your browser (this computer only)"
    )
    sub.add_parser("check-receipts", help="find every quote in its pinned source")
    exam = sub.add_parser(
        "check-cards-exam",
        help="score the card checker on the labelled exam (real Claude)",
    )
    exam.add_argument("--model", default="haiku", help="Claude model (haiku, sonnet…)")
    exam.add_argument(
        "--holdout", action="store_true", help="the held-out cards (never tuned on)"
    )
    exam.add_argument("--limit", type=int, default=None, help="only the first N cards")
    exam.add_argument(
        "--dry-run", action="store_true", help="list the cards; don't call Claude"
    )
    wexam = sub.add_parser(
        "writer-exam",
        help="score the card writer on fixed writing jobs (real Claude, saves nothing)",
    )
    wexam.add_argument("--model", default="sonnet", help="the writer's Claude model")
    wexam.add_argument(
        "--holdout", action="store_true", help="the held-out jobs (never tuned on)"
    )
    wexam.add_argument("--limit", type=_positive, default=None, help="first N only")
    wexam.add_argument(
        "--dry-run", action="store_true", help="list the jobs; don't call Claude"
    )
    mark_eval = sub.add_parser(
        "check-marking-eval",
        help="score Claude's marking on the answers you labelled (real Claude)",
    )
    mark_eval.add_argument("--limit", type=_positive, default=None, help="first N only")
    mark_eval.add_argument(
        "--dry-run", action="store_true", help="list the answers; don't call Claude"
    )
    mark_eval.add_argument(
        "--short",
        action="store_true",
        help="mark the generated short learner answers instead (all should be right)",
    )
    bank = sub.add_parser(
        "check-bank",
        help="run the card checker on every card in the bank (real Claude)",
    )
    bank.add_argument("--topic", default=None, help="only this topic's cards")
    bank.add_argument("--limit", type=_positive, default=None, help="first N only")
    bank.add_argument("--model", default="haiku", help="Claude model (default haiku)")
    shorts = sub.add_parser(
        "make-short-answers",
        help="add a short learner answer for every card that has none (real Claude)",
    )
    shorts.add_argument(
        "--dry-run", action="store_true", help="list the cards; don't call Claude"
    )
    shorts.add_argument(
        "--limit", type=_positive, default=None, help="first N missing cards only"
    )
    flag_cmd = sub.add_parser(
        "flags", help="list the quiz page's 'I was right' / 'Bad card' clicks"
    )
    flag_cmd.add_argument(
        "--add-to-exams",
        action="store_true",
        help="add the 'I was right' clicks to the marker's exam",
    )
    writer = sub.add_parser(
        "write-cards", help="draft cards on a topic from a pinned source (real Claude)"
    )
    writer.add_argument("--topic", required=True, help='e.g. "rapamycin"')
    writer.add_argument("--source", required=True, help="source id in data/sources")
    writer.add_argument("--n", type=int, default=8, help="cards to draft (1-20)")
    writer.add_argument("--model", default="sonnet", help="the writer's Claude model")
    writer.add_argument(
        "--pages", type=_page_range, default=None, help="only these pages, e.g. 17-20"
    )
    writer.add_argument(
        "--dry-run", action="store_true", help="draft and gate, but write nothing"
    )
    writer.add_argument(
        "--primer-pages",
        type=_page_range,
        default=None,
        help="your primer's pages on this topic, e.g. 9-11: aim at them first",
    )
    writer.add_argument(
        "--ask",
        action="append",
        choices=ASKS,
        default=None,
        help="fill a gap: write only this ask (repeatable), e.g. --ask how",
    )
    writer.add_argument(
        "--focus",
        type=_focus,
        default=None,
        help='write only about these ideas, e.g. "mitochondria; ATP"',
    )
    grow = writer.add_mutually_exclusive_group()
    grow.add_argument(
        "--add", action="store_true", help="add cards to the topic's card file"
    )
    grow.add_argument(
        "--replace", action="store_true", help="overwrite the topic's card file"
    )
    tagger = sub.add_parser(
        "tag-levels", help="tag cards easy (in your primer) or hard (real Claude)"
    )
    tagger.add_argument("--dry-run", action="store_true", help="tag, write nothing")
    tagger.add_argument(
        "--retag", action="store_true", help="also re-check cards already tagged"
    )
    tagger.add_argument("--primer", type=Path, default=None, help="the primer PDF")
    filler = sub.add_parser(
        "fill-about",
        help='write the "What this is" line for cards without one (real Claude)',
    )
    filler.add_argument("--topic", default=None, help="only this topic's cards")
    filler.add_argument("--limit", type=_positive, default=None, help="first N only")
    filler.add_argument("--model", default="sonnet", help="the writer's Claude model")
    filler.add_argument(
        "--dry-run", action="store_true", help="list the cards; don't call Claude"
    )
    cover = sub.add_parser(
        "coverage",
        help="the whole syllabus (or one topic's parts): what / how cards, gaps",
    )
    cover.add_argument(
        "topic_id", nargs="?", default=None, help='e.g. "hallmarks"; none = all'
    )
    cover.add_argument(
        "--todo", action="store_true", help="what to fill next, core first"
    )
    stale = sub.add_parser(
        "stale", help="dated cards old enough to re-check (ADR 0018)"
    )
    stale.add_argument(
        "--months",
        type=int,
        default=STALE_AFTER_MONTHS,
        help=f"how old counts as stale (default {STALE_AFTER_MONTHS})",
    )
    args = parser.parse_args(argv)
    if args.command == "stale" and args.months < 0:
        parser.error("--months must be 0 or more")
    if args.command == "write-cards" and args.ask and args.replace:
        parser.error("--ask fills a gap: use it with --add, not --replace")
    if args.command == "write-cards" and args.focus and args.replace:
        parser.error("--focus fills a gap: use it with --add, not --replace")

    if hasattr(sys.stdout, "reconfigure"):  # Windows consoles: show ✓ and quotes
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.command == "stats":
        return stats_command()
    if args.command == "web":
        return serve(WEB_PAGE, ROOT)
    if args.command == "check-receipts":
        return check_all_receipts()
    if args.command == "check-marking-eval":
        return marking_eval(args.limit, args.dry_run, args.short)
    if args.command == "check-bank":
        return check_bank_command(args.topic, args.limit, args.model)
    if args.command == "make-short-answers":
        return short_answers_command(args.dry_run, args.limit)
    if args.command == "flags":
        return flags_command(args.add_to_exams)
    if args.command == "writer-exam":
        return writer_exam(args.model, args.holdout, args.limit, args.dry_run)
    if args.command == "check-cards-exam":
        return cards_exam(args.model, args.holdout, args.limit, args.dry_run)
    if args.command == "stale":
        return stale_command(args.months)
    if args.command == "coverage":
        if args.todo and args.topic_id is not None:
            parser.error("--todo lists every sub-topic: give no topic with it")
        return coverage_command(args.topic_id, todo=args.todo)
    if args.command == "fill-about":
        return fill_about_command(args.topic, args.limit, args.model, args.dry_run)
    if args.command == "tag-levels":
        return tag_levels_command(args.dry_run, args.retag, args.primer)
    if args.command == "write-cards":
        return write_cards_command(
            args.topic,
            args.source,
            args.n,
            args.model,
            args.dry_run,
            args.replace,
            pages=args.pages,
            add=args.add,
            primer_pages=args.primer_pages,
            only_asks=[a for a in ASKS if a in args.ask] if args.ask else None,
            focus=args.focus,
        )
    options = RoundOptions(
        topic=args.topic,
        n=args.n,
        practise=args.practise,
        easy=not args.hard,
        judge=not args.no_judge,
        save=not args.no_save,
        seed=args.seed,
    )
    try:
        round_ = setup(
            options,
            RoundFiles(progress=PROGRESS_FILE, judge_cache=JUDGE_CACHE),
            now=datetime.now(UTC),
            make_judge=make_judge,
            before_asking=lambda: print("   asking Claude…", flush=True),
        )
    except SetupProblem as problem:
        for line in problem.lines:
            print(line)
        return 0 if problem.nothing_due else 1
    try:
        play(round_.cards, judge=round_.judge, on_answer=round_.saver)
    except KeyboardInterrupt:
        print("\nStopped.")
    return 0
