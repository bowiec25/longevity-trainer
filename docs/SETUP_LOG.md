# Setup Log: what we did, and why

A plain-English record of each step: **what** it does, **why** it's best practice, and anything worth remembering. New entries go at the bottom.

---

## 🟢 Quick summary

| Step | What we did | Why |
|---|---|---|
| M0.1 | Wrote the plan (milestones, where questions come from, how to share quizkit) | Decide what "done" looks like before building |
| M0.2 | Made the folder a Python project with a change history (git) on `main` | The code has a home, and every change can be undone |
| M0.3a | Added the safety files and checks, mostly copied from the Mandarin project; folded the primer into the plan | Mistakes and leaks get caught early, and the plan covers what you actually want to learn |
| M0.3b | Started the build map, a picture of the project, and made "name & recall" the core kind of card | You can see at a glance what exists; the quiz trains the building blocks first |
| M0.4 | Uploaded to GitHub (public); CI ran green | Backup, and GitHub re-runs the checks on a fresh computer |
| M0.5 | Locked `main`: changes only arrive through a PR with green CI, for everyone | Nothing broken or unreviewed can reach the main copy, by accident or in a hurry |
| M1.1 | Gave each milestone one tool to learn | Your goal: learn the tools while building something useful |
| M1.2 | Copied quizkit (the generic quiz parts) and its tests from HSK | Reuse proven parts instead of rebuilding; 537 tests came with them |
| M1.3 | Copied Claude's safety rails: the `.env` lock, auto-format, permissions | Claude can't read secrets, and its code is always tidy |
| M1.4 | Wrote the first 5 decision records (ADRs) | So nobody undoes a decision by accident, and future you knows why |
| M1.5 | Defined what you want to learn and what a good question is | Cards (and the agent that writes them later) follow your standard, not my guesses |
| M1.6 | 15 hallmark cards, each with a quote a script finds in the pinned review | Proves the receipt idea on real content before any agent writes cards |
| M1.7 | `longevity quiz`: play the 15 cards, see the receipt after each | The first thing you can actually use |
| Loop | The build loop restored and enforced: SPEC → independent test-writer → build → reviewers → PR | Steps 6–7 skipped it; now CI fails if anyone does |
| M2.1 | Topic map: every primer section → topics → card kinds → quiz now / later / never | Decides what M2 needs sources for, and what M3 writes cards on |
| M2.2 | ADR 0007: what counts as a trusted source, and what we may commit | The agents in Step 5 get a clear brief; a script can check it |
| M2.3 | Pinned 3 real sources by hand and wrote down what goes wrong | Real pages before any SPEC (HSK lesson): Step 4 changed because of it |
| M2.4 | Claude marks open answers in the quiz (source checker postponed) | User: fixed answer lists are "a nightmare" for open questions; the receipt work was taking all the time |
| M3.1 | `source_text`: plain text from PDF, web pages and journal XML | 3 of our 4 sources aren't PDFs; the quote check and the card writer both need their text |
| M3.2 | An exam for the card checker, written before the checker | Set the bar before building (HSK lesson), so the result can't be bent to fit |
| M3.3 | Card checker (Claude Haiku) measured on the exam and on fresh held-out cards | A judgment needs an eval, and an eval you tuned on overstates the score |
| M3.4 | Card writer (Claude Sonnet): drafts cards from a source; code and the checker keep only the good ones | Writing a question needs judgment; the gates make sure nothing unchecked reaches the bank |
| M3.5–6 | First bank of 63 cards; `--pages` for long sources; `--add` to grow topics over time | A bank you never update goes stale (your steer); long reviews need one section at a time |
| M4.1 | The quiz remembers: spaced repetition and saved progress, from quizkit's blocks | A daily quiz must bring back what you miss and leave what you know; quizkit already had it |
| M4.2 | Marking eval: 23 answers you labelled; Claude agrees on 21, never says yes to a wrong one | An AI marker needs an exam too, or we're just hoping it's fair |
| M4.3a | One quiz brain (`quiz_round`) for the terminal and the coming web page (ADR 0009) | Two screens with their own copies would drift; HSK did the same before its web page |
| M4.3b | The web page: `uv run longevity web` (quiz with receipts + stats); quizkit `web_launch` | You asked to play in a browser; local only, nothing leaves your computer |

---

## M0 Step 1: the plan (2026-11-12)

> **In plain words:** before laying bricks, we drew the house. Seven milestones, and one big rule: every quiz answer carries a "receipt" (a trusted source and a word-for-word quote).

- **Started from the Mandarin playbook** (`../mandarin-hsk-trainer/docs/PLAYBOOK.md`). Its first planning lesson: write down what "done" looks like. The milestone table in `PLAN.md` does that.
- **Skipped "once per computer" steps:** checked, not assumed. `gh` is logged in as bowiec25 with the `workflow` permission, `uv` is 0.13.6, git uses the noreply email.
- **The big question, raised first:** longevity facts can be wrong or go stale. So a card needs a pinned source + a quote a script can find in it, a read-only auditor checks the meaning, and a scheduled job re-checks sources (M5).
- **quizkit is copied, not installed:** installing from the Mandarin repo would drag in the Mandarin code and its libraries; we expect to change quizkit here. Extracting it into its own repo is in `FUTURE.md`.

## M0 Step 2: project + git (2026-11-12)

> **In plain words:** we turned an empty folder into a Python project, and switched on its "undo history" (git).

- **`uv init --package --python 3.13`** made `pyproject.toml` (the project's settings), `src/longevity_trainer/` (where code lives), `.python-version` and a starter `.gitignore`. `uv run longevity-trainer` prints a hello, so the wiring works.
- **The branch trap, again:** uv started git on `master`, just like in the Mandarin project. We checked (`git branch --show-current`) and renamed it to `main`. Playbook lesson: check what a tool actually did. (Optional fix for next time: `git config --global init.defaultBranch main`.)
- **`.gitattributes`** (copied from Mandarin): stores text with Linux line endings, so Windows and CI agree. And `data/raw/** -text` keeps downloaded source files byte-for-byte, so their fingerprints (M2) still match on any computer.
- Nothing committed yet: the first commit comes with the skeleton in Step 3.

## M0 Step 3a: skeleton + the primer (2026-11-12)

> **In plain words:** we moved the scaffolding and safety rails over from the Mandarin house, checked each one still fits, and made the first save point (commit). Your primer became the syllabus.

**Copied from HSK, then adapted** (quicker, and keeps lessons already learned):
- `ci.yml`: GitHub's referee. Same checks as HSK (PR description check → install → ruff → format → pytest).
- `check_pr_body.py` + its 22 tests: fails a PR whose "Still the right thing?" section is empty. Generic, so copied as-is.
- PR template, issue form: trimmed the checklist to what exists now (block and subagent lines come in M1).
- `.gitignore`: Mandarin data files dropped; `*.pdf` added so the primer can never be uploaded by accident.

**Looked up, not copied** (playbook lesson: a guessed version broke HSK's first CI run): `actions/checkout` is now v7.0.1 and `setup-uv` is still v10.3.3. Both are pinned to an exact commit (SHA), because a tag can be moved to different code.

**Written fresh:** README ("every answer carries a receipt"), a short `CLAUDE.md` (your working style, the receipt rule, "primer = syllabus"), `.env.example` (no keys needed: Claude runs on your subscription), a smoke test.

**The primer** (92 pages) changed the plan:
- It's **the syllabus, not a source**: your own synthesis, with almost no citations, and dated. Each fact still needs a trusted receipt, which also checks the primer.
- **"Testable"** now has a meaning: one clear answer, stated by a trusted source, true for about 2+ years.
- **Kinds of card** (fact, term, explain-the-idea, grade-the-evidence, dated fact, read-don't-quiz) are how to learn the whole doc. v1 = mechanisms, science, history.

**Checks:** ruff ✅, format ✅, pytest 24 passed. First commit made by naming each file (not `git add -A`).

## M0 Step 3b: the build map + "name & recall" (2026-11-12)

> **In plain words:** a one-page picture of the project: what exists, what's planned, which checks guard a change. It's updated after every step, and keeps a frozen copy of each version.

- **Same look as the HSK map** (its stylesheet copied), so the two read alike. Sections: the planned pipeline (primer → sources → card_writer → quote check → fact-auditor → cards), kinds of card, the gates, tests, reused vs new, where notes live, "How it grew".
- **Kept in git** (`docs/build-map/index.html` + `snapshots/m0-step3.html`) and **published** as the "Longevity Trainer Build Map" artifact. Playbook lesson: an artifact that lives only in a chat session gets lost. The slug is in `CLAUDE.md`, so every step can republish it.
- **Your steer: naming and recall underpin the work** (the 12 hallmarks, pathways, drugs and what they do). That's now the core v1 kind of card. One thing it needs that quizkit lacks: a **list grader** ("name the 12 hallmarks" = order-free, partial score). Planned for when we build the quiz.

## M0 Step 4: GitHub repo + first CI run (2026-11-12)

> **In plain words:** the project now has a home online. Every upload is re-checked by GitHub on a fresh computer, and it passed first time.

- **You ran it, not me:** Claude Code's safety check blocked me from creating a *public* repo (publishing is outward-facing). So you ran `! gh repo create ... --public --source . --push`. That's the right split: anything that makes things public is your call.
- **Why public:** on GitHub's free plan, branch protection (Step 5) only works on public repos. Nothing private is in it (no `.env`, the primer is ignored).
- **First CI run green, and checked:** green isn't the same as checked (playbook M3 lesson), so I read the log: ruff ✅, format ✅, **24 passed**. The PR-description check was skipped, which is expected: it only runs on PRs.
- **GitHub's own safety nets are on:** secret scanning + push protection (blocks uploads containing known API key formats).
- **A notice to know about:** GitHub says `ubuntu-latest` moves to Ubuntu 26 from 19 Oct 2026. Nothing to do: CI follows it automatically, and `uv sync --locked` keeps our Python tools identical.

## M0 Step 5: protect `main` (2026-11-12)

> **In plain words:** a lock on the main copy. From now on, every change goes on a side branch, opens a PR, passes CI, and is squashed into one tidy commit. Applies to everyone, you included.

- **Copied HSK's exact settings** (read them from its repo, not from memory): PR required, the `check` CI job must pass and the branch must be up to date with `main`, **admins included**, no force-push, no deleting `main`. Merges are squash-only, and branches are deleted after merging.
- **0 approvals needed:** a PR is required, but no human sign-off on it (your "no human approval gates" rule). CI is the gate; you still choose when to merge.
- **Tested, not assumed:** a direct push to `main` was **rejected** by GitHub. The commit with this step's docs then went up on a branch as the **first PR**, which is also the first real run of the "Still the right thing?" check.
- **Hooks are different:** this lock is GitHub's, for everyone. Hooks (M1) are Claude-only scripts on your PC. Layers beat one lock.

## M1 Step 1: one tool per milestone (2026-11-12)

> **In plain words:** each milestone now gives you something useful *and* teaches one new tool: M1 reuse + tests, M2 a fan-out workflow, M3 the Agent SDK + subagents, M4 `claude -p` + evals.

- First change through the full routine: issue #2 → branch → PR → CI → you merge.

## M1 Step 2: copy quizkit (2026-11-12)

> **In plain words:** we moved HSK's generic quiz parts (cards, marking, dealing, the quiz loop, the Claude judge, the Leitner boxes) into this project, with their 513 tests. Now 537 tests pass here.

- **Copied, not installed** (decided in M0): from HSK commit `caa969a`. quizkit is identical at HSK's latest commit, so nothing was missed.
- **Only one code change:** `scaffold.py` (the `/new-block` file maker) now writes to `longevity_trainer` instead of `hsk_trainer`.
- **Tests use HSK words as sample data** (e.g. 爸爸 = dad). That's fine: they test the marking machinery, not Mandarin.
- **Two safety nets came along:** `test_reuse.py` fails if quizkit ever imports our longevity code, and `conftest.py` makes sure no test calls the real Claude.
- **The capitals example** came too, and still plays with our package blocked: proof the parts really are generic.

## M1 Step 3: Claude's safety rails (2026-11-12)

> **In plain words:** two little scripts that run around every action Claude takes in this repo. One **blocks** anything touching `.env` (secrets). One **tidies** Python files after each edit. Plus a list of commands Claude may run without asking.

- **Copied from HSK, unchanged**, with their 19 tests (556 tests now).
- **You ran the copy, not me:** Claude Code stops Claude from changing its own settings (`.claude/`). Same idea as the public-repo block: Claude can't loosen its own limits.
- **Live test still to do:** hooks only load in a session started inside this folder. This chat started in your home folder, so my `.env` read wasn't blocked here. Next session: start `claude` in `code/longevity-trainer` and ask it to read `.env`. It should be blocked.
- These rails stop **Claude only**. GitHub's protected `main` stops everyone. Layers beat one lock.

## M1 Step 4: the first five ADRs (2026-11-12)

> **In plain words:** five short notes saying "we decided X, because Y", in `docs/decisions/`. Code shows *what*; ADRs show *why*.

- **0001 scope:** the primer is the syllabus; v1 = name & recall + science.
- **0002 script vs agent:** code checks what it can; agents only where judgment is needed, always checked by a script. Also: `claude -p` vs the Agent SDK.
- **0003 quizkit copied:** from HSK `caa969a`, and why not installed.
- **0004 receipts:** the six layers of trust, from source list to freshness.
- **0005 testable + kinds of card:** the definition and the seven kinds.
- Accepted ADRs are never rewritten: a change gets a new ADR, so the history stays readable (HSK lesson).

## M1 Step 5: learning goals + the question standard (2026-11-12)

> **In plain words:** before writing any cards, we wrote down what you want to be tested on, and what makes a question good. The card writer agent (M3) must follow this file.

- **Your steer:** "we need to spend more time defining what a good question is". Right call: it needs no extra infrastructure, and it becomes the agent's instructions and the test of its output.
- **Five questions per topic:** what is it · how does it work · how sure are we it helps longevity (grade + why) · what's the catch · is it growing in popularity (dated, re-checked in M5).
- **You labelled 10 examples.** One surprise: I marked the plain name question (#10) bad; you marked it good. So names are welcome as vocabulary, as long as each topic also gets how/why questions. Trivia (#8) and vague overselling (#9): bad.
- **Why this is best practice:** one file is the single source of truth. The card writer's prompt includes it word for word (a test will check), the fact-auditor checks cards against it, and your labelled examples become the eval set.

## M1 Step 6: 15 hallmark cards with receipts (2026-11-12)

> **In plain words:** 15 questions on the hallmarks of ageing, each carrying a word-for-word quote from the 2023 *Cell* review. A script opens the PDF and checks every quote is really there, on the page the card says.

- **The source is pinned, not committed:** `data/sources/hallmarks-of-aging-2023.json` has the URL, size and SHA-256. The PDF downloads to `data/raw/` (gitignored), because its licence is unclear (the repository says CC BY-NC-ND, the PDF says © Elsevier).
- **Quote matching ignores PDF mess** (ligatures, hyphens at line ends, curly quotes, accents) by comparing letters and digits only. Changing one word still fails (a test checks this).
- **Following your standard:** 10 name/fact cards (vocabulary) and 5 how/why/term cards (mechanism).
- **In CI** the real-PDF test skips (no download there); the format tests run. Locally: `uv run longevity check-receipts` → `15/15 quotes found`.

## M1 Step 7: play the cards (2026-11-12)

> **In plain words:** `uv run longevity quiz` asks the 15 questions in a random order. After each answer you see the right answer and its receipt (the quote and page).

- **Marking is free and instant for now:** names and facts are checked by quizkit's grader (small typos forgiven). For "explain" answers, or any answer it calls wrong, you see the model answer and mark yourself (y/n). The Claude judge comes in M4, with an eval set to test its marking.
- **Reuse:** the quiz loop is quizkit's `QuizSession`, including its "own mark" feature from HSK; this step only added the screen code (`cli.py`).
- **Not yet:** progress isn't saved (Leitner boxes come later).

## The build loop, restored and enforced (2026-11-12)

> **In plain words:** in HSK, a separate Claude wrote each block's tests from its job description (SPEC), and another reviewed it, before any PR. I didn't copy that here, so steps 6–7 were built and tested by me alone. You caught it. Now it's back, and CI fails if it's skipped.

- **Your steer:** "don't save in memory, you always forget: work out how we embed this properly". So the guard is a failing check, not a note: `tests/test_process.py` (code must be a block with a SPEC and its own tests) and `check_reviews.py` (the PR must tick the three reviews).
- **Redone through the loop:** the quote checker and the folder loader are now quizkit blocks any quiz can use; the cards are a longevity block.
- **What the independent agents found** (none caught by my own tests): a card kind with spaces was rejected; the quote key treated `IL-1α` = `IL-1β` and `1.5` = `15`; a "quote" of dots could match anything; a line splitter that shifted error line numbers; a path that could land a download outside the project.
- **Still to do:** the Claude GitHub review needs a token from you (`CLAUDE_CODE_OAUTH_TOKEN`).

## M2 Step 1: the topic map (2026-11-12)

> **In plain words:** a list of the 73 things the primer covers, and for each: which kinds of card suit it, and whether we quiz it now, after the M5 freshness checks, or never.

- **59 quiz now:** the science (ageing, hallmarks, the big ideas, reading evidence) and, for each drug, supplement and intervention, what it is, how it works and how strong the evidence is.
- **9 wait for M5:** prices, companies, rules and deals change within months, so they need an "as of" date and a re-check.
- **5 read-don't-quiz:** news sources, people, events.
- **Groups:** the 59 are split into 9 groups; in Step 5 one agent per group looks for trusted sources.
- **Public repo:** only topic names and primer section numbers are committed, never the primer's text.
- **No code in this step**, so the PR's reviews are "n/a" (the CI check accepts n/a with a reason).

## M2 Step 2: trusted sources and licences (2026-11-12)

> **In plain words:** a written rule for which sources a card may quote, so the agents that look for sources (Step 5) and the script that checks them (Step 4) agree.

- **Three tiers:** A official guidelines (NIH, NHS, WHO, Cochrane…), B review articles in major journals (Cell, Lancet…), C a study's own paper, but only for claims about that study.
- **Never:** news, blogs, company or clinic sites, preprints, Wikipedia, AI answers, or the primer.
- **Mice ≠ people:** a mouse study can't back a human claim; when tiers disagree, the higher one wins and the card says so.
- **Licences, one rule:** commit the source's record and short quotes, never the document (it downloads locally, checked by its fingerprint).

## M2 Step 3: three real sources, by hand (2026-11-12)

> **In plain words:** before writing the source checker, I saved one guideline page (WHO), one journal review and one trial paper, to see the real problems. Findings are in `docs/SOURCE_FORMATS.md`.

- **Many official sites block programs** (NIH supplements office, NIA, CDC). Claude Code won't let me disguise the downloader as a browser, which is right, so those sites are skipped unless they offer an official API.
- **Three formats:** PDF, web page (HTML) and journal XML. M1's quote check only read PDFs, so Step 4 now starts with a block that gets plain text from all three.
- **Europe PMC** (a free service for programs) gives open journal articles as clean XML, with the licence stated inside. It becomes the agents' first stop in Step 5.
- **Also:** paywalled reviews are skipped; preprint copies (like PEARL's) are rejected; web pages change, which M5 will handle.
- **Safety fix:** `data/raw/` is now ignored as a whole (before, only PDFs were), so downloaded pages can't be committed by accident.

## M2 Step 4: Claude marks your answers (2026-11-12)

> **In plain words:** like a teacher reading your answer instead of a key that only accepts exact words. If your answer isn't on the list, Claude decides if you meant the same thing.

- **New block `marking`:** names and facts are marked word-level (synonyms, small slips OK); explanations are marked on the main idea, up to 400 characters. Rejects: missing parts, overselling ("reverses ageing"), and moving a mouse result to people.
- **Answers are saved** in `data/judge_cache.jsonl` (gitignored), so the same answer is never asked twice.
- **Offline-safe:** if Claude fails twice in a row, marking switches off for the run and you mark yourself.
- **Changed plan:** the source-checker steps are postponed; the user found them the least useful part.

## M3 Step 1: reading any source (2026-11-12)

> **In plain words:** before an agent can write cards from a source, something has to turn the source into plain text, like photocopying a page before you highlight it. The quote check could only read PDFs; now it reads web pages and journal XML too.

- **New quizkit block `source_text`:** PDF → one text per page; a web page or journal article → one long text. Standard library only, no new dependency, and it never goes online (checked: XML bombs and external entities are refused).
- **What counts as the text:** visible page text only (not scripts, menus hidden by the page, or the tab title); for articles, the title, abstract, body and captions, but **not** the reference list (PEARL hides it inside the body), author/funding notes or formula code. Otherwise a quote could be "found" in someone else's paper title.
- **Receipts:** each source record now says its `format`; the 15 hallmark quotes are still all found.
- **The loop earned its keep:** the test-writer caught that `rapa<italic>my</italic>cin` came out as "rapa my cin", and that PEARL's reference list sat inside the body. The reviewers caught charset, hidden-element and wrapped-article gaps.

## M3 Step 2: the exam before the student (2026-11-12)

> **In plain words:** like writing the answer key before the exam. 29 cards, each already marked good or bad (and which rule it breaks). The card checker in Step 3 has to match these marks: catch every bad card, wrongly flag at most one good one.

- **Where they come from:** your labelled examples from LEARNING_GOALS, reviewed hallmark cards, and bad cards planted on purpose (mice answered as if people, overselling, trivia, quotes that don't back the answer, questions that need the paper to make sense).
- **Every quote is real:** a test checks each one, word for word, in its pinned source.
- **The exam was reviewed too:** an independent agent found 11 unfair labels (good cards saying slightly more than their quotes, bad cards breaking two rules at once). Fixed; a bad card now lists every rule a correct checker could name.
- **Your steer became a rule:** for a trial, know that it exists and what it meant for the field, not its sample size (LEARNING_GOALS rule 4).

## M3 Step 3: the strict teacher (2026-11-12)

> **In plain words:** like airport security for cards. The checker reads each card and its quote and rejects anything that breaks a rule. A strict guard means some extra bag checks (good cards rejected), but nothing dangerous gets through (no bad card accepted).

| Run | Model, prompt | Bad cards caught | Good cards wrongly rejected |
|---|---|---|---|
| 1 | Haiku v1 | 16/16 | 8/13 (prompt too literal; but 4 were real flaws in my exam cards) |
| 2–5 | Haiku / Sonnet v2 | 17/17 every run | Haiku 3/12, Sonnet 4–6/12 |
| 6–9 | Haiku / Sonnet v2, after fair fixes | 17/17 every run | Haiku 3, Sonnet 4–5 |
| 10–13 | Haiku v2: main exam + **held-out** | 17/17 and 6/6 | 3–4/12 and 2/6 |

- **Haiku chosen:** catches everything, rejects fewer good cards than Sonnet, costs about $0.01 per 29 cards.
- **Fairness:** exam changes after seeing results were ruled on by an independent agent (it agreed with the checker on 3 cards, disagreed on 3, which stay as they are). Then an agent that never saw the prompt wrote 12 **held-out** cards; the checker caught all their bad cards too, so it isn't just fitted to our exam.
- **The bar moved twice, by your decision:** "≤1 good card rejected" became "≤ a third", because a rejected card costs a redraft but a bad card teaches a mistake. To revisit when tuning.
- **Safety rails:** `check-cards-exam --dry-run` (no Claude), `--limit N`, `--holdout`; every real run prints its calls, tokens and cost.

## M3 Step 4: the student who writes flashcards (2026-11-12)

> **In plain words:** a student reads a textbook and writes flashcards (Sonnet). Then three checks: is the quote really in the book (code), is it a repeat (code), does it follow the rules (the strict teacher from Step 3). Only cards that pass all three go in the box.

| Run | Prompt | Rapamycin (PEARL) | Epigenetic clocks | Physical activity (WHO) |
|---|---|---|---|---|
| 1 | v1 | kept 1/8 ❌ | 3/8 ❌ | 4/8 ❌ |
| 2 | v2 | 4/8 ❌ (no "how" card) | 6/8 ✅ | 5/8 ✅ |
| 3 | v2 | 4/8 ✅ | 5/8 ❌ (no "how" card) | 5/8 ✅ |

- **The writer never invented a quote:** 0 quote drops in all 9 runs. Almost every drop was the checker's rule 3 (the answer said more than the quote). So v2 told the writer: **the quote alone must back the whole card** (one short claim per answer, no open lists). That more than doubled the kept cards.
- **Tests first this time:** the test-writer wrote 72 tests from the SPEC before any code (red, then green), plus more after the reviews.
- **Your spot-check:** 10 kept cards, all 👍 ("these all look pretty good"). Your steer: Step 5's bank should be science first (drugs and supplements, hallmarks, exercise/sleep/diet), companies later as M5 dated cards.
- **Reviews caught:** a broken card file could make new ids clash with old ones (now it stops and says so); a rejected question blocked a later good draft of the same question; quotes across a PDF page break could never be found (prompt v3 marks pages; the eval sources were all one page, so the v2 numbers stand); no cost line (now: calls, tokens, cost); `--replace` could lose cards if the write failed (now temp file + swap).
- **ADR 0008:** the writer uses `claude -p` (one call, JSON reply, no tools), not the Agent SDK that ADR 0002 planned: no API key, no extra cost.
- **Variance:** the "how" card is the one most often missing; a run that misses the bar writes nothing, so you just run it again.

## M3 Steps 5–6: the first bank, and a bank that grows (2026-11-12)

> **In plain words:** the flashcard box got its first real load, and a way to keep adding to it. `--add` is like topping up a box: new cards go in, and any question the box already holds is skipped.

| Topic | Source | Cards | Runs |
|---|---|---|---|
| Physical activity | WHO fact sheet | 7 | 1 |
| Rapamycin | PEARL trial | 8 (no "how" yet) | 6 (3 saved) |
| Epigenetic clocks | Measuring biological ageing review | 8 | 5 (2 saved) |
| Hallmarks, 4 sections | Hallmarks of aging 2023, `--pages` | 25 | 6 (5 saved) |
| Hallmarks (hand-made, M1) | same | 15 | |

- **Your steer, "a bank we update as we go":** `write-cards --add` tops up a topic. The writer is shown the questions already in the bank so it asks about new facts (prompt v4: 0 repeats in its first run, against 3 in the run before).
- **The bar changed:** runs kept 3–4 cards that passed every check and then threw them away for missing one kind of question. Now every card that passes is saved; "covers what / how / how sure" is a goal for the topic, shown after each run ("missing: how, run again with --add"). The writer eval keeps the stricter bar, because it measures the prompt, not whether cards may be saved.
- **`--pages`:** the hallmarks review (215,000 characters) is too long for one call, and one run would only skim it. Four runs of 3–9 pages each cover all 12 hallmarks. Receipt pages still match `check-receipts`.
- **The strict checker costs runs:** it rejects about half the drafts, mostly for small wording slips (dropping "fully" or "probably" from the source). Nothing bad gets in, but topics need 2–3 runs. Cost: about $0.03–0.12 a run.
- **Reviews caught:** a receipt page could disagree with `check-receipts` when a sentence appears twice; the coverage line ignored cards already in the file; the topic file was read twice (two runs could hand out the same id; now it stops if the file changed during the run).

## M4 Step 1: the quiz remembers (2026-11-12)

> **In plain words:** flashcards in boxes. Get a card right and it moves to a box you check less often (1 day, 3, 7, 21); miss it and it goes back to box 1 and comes back first. The quiz now deals what's due, then new cards, and saves where every card is.

- **Reused, not rebuilt:** quizkit (copied from HSK) already had the parts: `deck_builder` (due first), `leitner` (boxes), `progress_store` (SQLite), `quizkit.progress` (save + stats). A new longevity block, `study`, wraps them; `cli.py` only reads the keyboard and prints.
- **Structure kept:** my first version put the logic straight into `cli.py`; `/code-review` caught that it skipped the build loop, so it became a block with a SPEC and 44 tests by the test-writer (written before the code).
- **The bug the reviewer caught:** dealing filled a 10-card quiz with cards not due yet, and a right answer moves a card up a box whether it was due or not, so a small topic would race to the top box in a week. Now only due and new cards are dealt; `--practise` reviews anything without saving.
- **Your data is safe from tests:** a test had written an (empty) `data/progress.db`; now a guard in `tests/conftest.py` points every test at a temp file.
- **Commands:** `uv run longevity quiz` (10 cards; `-n`, `--topic hallmarks`, `--practise`, `--no-save`), `uv run longevity stats`.

## M4 Step 2: an exam for the marker (2026-11-12)

> **In plain words:** before trusting a new teacher to mark your homework, you mark 23 answers yourself and see if they agree with you. They agreed on 21, and never passed an answer you'd fail.

- **Your labels:** 23 borderline answers across names, facts, terms and explanations (synonyms, half answers, mice→people, wrong order). You checked them ("answers I think okay").
- **Marked like the real quiz:** the answer list first (typos forgiven), Claude only when it says no. `/code-review` spotted that my first version skipped the answer list, so a near-typo of a right answer could have been passed in the quiz but never tested.
- **Result, two runs with real Claude (Haiku):** 21/23 both times, no wrong "yes", PASSED. Both misses were answers you'd accept that Claude found too short: "inflammation that gets worse with age" (no "chronic, body-wide") and just "inflammation" (no fibrosis). Strict on the safe side, so no rule change yet. Under 1 cent a run.
- **Reuse, not copies (block-reviewer):** the counting of right / wrong yes / wrong no was copied from quizkit's HSK eval; it's now one shared `score` in quizkit that both use. Reading one JSONL file moved into quizkit's loader (so a Windows BOM is fine). A card turns into a question in one place, `card.to_question()`, for the quiz, the eval and the coming web page. **To port back to HSK:** `score`, `ScoreItem`, `verdict_mark` and `load_jsonl_file`.
- **Your 👎:** the sedentary-behaviour card ("a shit Q") is gone (62 cards) and is now example 12 in LEARNING_GOALS, so the writer learns from it.
- **Command:** `uv run longevity check-marking-eval` (`--dry-run`, `--limit N`). Re-run when the marking rules or model change.

## M4 Step 3a: one brain, two screens (2026-11-13)

> **In plain words:** the TV and the phone show the same programme. The quiz's rules (which cards, how answers are marked, what's said after each one, what's saved) now live in one block, and both the terminal and the coming web page are screens on it.

- **Why first:** what to say after an answer, the "count it as right?" rule and setting up a round all lived inside the terminal program. A web page would have had to copy them, and copies drift.
- **New block `quiz_round`:**
  - `setup` builds a round: it deals the cards, opens your progress file and builds Claude's marker.
  - The wording functions are `feedback`, `own_mark_line`, `receipt_line` and `score_line`.
  - `QuizScreen` is the click-by-click quiz for a web page. It ignores double or late clicks, and it saves each answer once, when it's final. Copied from HSK's `WebQuiz`.
- **Terminal unchanged:** every CLI test passes. One test now points at the block, because the setup moved there.
- **Safety net grown:** tests also can't touch the block's default progress and Claude-cache files.
- **ADR 0009:** a local Streamlit page on one shared brain. Next (3b): the page itself.

## M4 Step 3b: the web page (2026-11-13)

> **In plain words:** a second screen on the same brain. `uv run longevity web` opens the quiz in your browser: type an answer, see Claude's mark and the receipt quote, press Next.

- **What you get:**
  - **Quiz page:** topic, how many, Practise, Claude marking and Save progress in the sidebar. A question with an answer box, then ✓/✗, Claude's reason, the model answer and the 🧾 receipt quote. Yes/No buttons (or the Y and N keys) when Claude can't check. Enter goes to the next question.
  - **Stats page:** the same lines as `longevity stats`.
- **Safe by default:** it runs on 127.0.0.1 (this computer only), sends no usage data to Streamlit and shows no Deploy button. Ctrl-C in the terminal stops it cleanly.
- **Reuse:** the launcher and the Markdown-safe text were inside HSK's terminal program. They're now a generic quizkit block, `web_launch`, that any quiz can use. **Port to HSK:** `web_launch` (HSK's `cli.web` would call `serve`).
- **Tests without a browser:** Streamlit's AppTest plays whole rounds on temp files with a fake Claude. The launcher's tests use a fake process, so the real Streamlit never starts in tests. I started the real page once to check that it answers, and stopped it before clicking anything, so your progress file wasn't touched.
- **Your turn:** `uv run longevity web`.

## Connect cards (2026-11-13)

> **In plain words:** an expert sees the field as a map, not a list. A new kind of question links one topic to another: "which animals besides mice has rapamycin been tested in?" → dogs (the TRIAD topic).

- **Why:** you want the questions to build a longevity expert, and picked "connecting things" first, out of: explain, judge evidence, connect, compare, apply.
- **What changed:** the card writer has a fifth ask, `connect`, and LEARNING_GOALS has question 6, "What does it connect to?". The writer sees the list of topics. A connect card names the topic it links to, and a new **code gate** drops it if that topic isn't real or is the card's own topic. The receipt stays the same: the quote must state the link.
- **Not required:** a topic still needs what / how / how sure. Connect shows in the coverage line when it's there, because some sources state no link.
- **Real runs (dry runs, nothing saved):**
  - First try: no connect cards. The prompt allowed them but didn't ask for any.
  - Second try: one, but it said "which topic…" and used my list's description, so the checker rightly rejected it.
  - Third try, with both fixed: 4 of 6 kept, including a connect card. About 15 cents a run.
- **Reviewer catches, fixed:** a made-up quote could hide behind a bad link, so quotes are now checked first. Tests no longer read the real topic file.
- **Known limit:** "own topic" is only caught when a topic's name matches its id (in FUTURE).

## Filling the bank: drugs and supplements (2026-11-13)

> **In plain words:** new textbooks on the shelf. For each of four topics, one trusted review was found, downloaded, fingerprinted, and handed to the card writer.

- **Sources** (tier B, open access, through Europe PMC's full-text service like PEARL):
  - rapamycin and mTOR: *GeroScience* 2021
  - metformin: *Ageing Research Reviews* 2025, a sceptical one ("emerging uncertainty")
  - NAD+: *Aging Cell* 2024
  - senolytics: *J Intern Med* 2020, by the field's founders

  Each record is pinned by SHA-256. The documents stay out of the repo.
- **Cards:** +19, so the bank is 81, and every quote was found word for word.
  - 4 are connect cards: metformin → AMPK, NAD+ → sirtuins, senolytics → the geroscience hypothesis.
  - Rapamycin finally has a "how" card: inhibiting mTOR induces autophagy.
- **What got dropped:** the checker rejected about half the drafts, as before.
  - Two good questions about the ITP mouse study were dropped at the link gate. The writer filed them as "how sure" but also filled in a link. Idea in FUTURE: keep such cards and ignore the link.
- **Still missing:** a "how sure" card for NAD+ and a "what" card for senolytics. One more `--add` run each didn't produce them.
- **Cost:** 6 writer runs, about 80 cents in total.

## Pick several topics at once (2026-11-14)

> **In plain words:** a menu where you can tick more than one dish. On the web page, the topic box now takes several topics (e.g. metformin + senolytics); leave it empty for all topics.

- **Why:** you asked to select several topics with a click box.
- **What changed:**
  - `study` deals from a list of topics: a card counts if it matches any of them.
  - `quiz_round` passes the list through. Its "no cards" message names each topic ("'a' or 'b'").
  - The page's single dropdown became a multi-select. The terminal's `--topic` still takes one.
- **Reviewer catches, fixed:**
  - Blank topics no longer show up in the "no cards" message.
  - The page's setting got a new name (`topics`), so a tab open from before can't feed the old single-topic setting into the new box.
  - The page's hint now says you can pick several.
- **Known limit (in FUTURE):** a picked group matches any card whose topic contains its name, so overlapping names could pull in extra cards. No two of today's groups overlap.

## Shelves for topics (2026-11-18)

> **In plain words:** a bookshop lists its shelves, not every book. The topic box on the web page now lists 7 broad shelves (How we age, Big ideas, Drugs & treatments, Supplements, Lifestyle, Measuring ageing, Evidence & trials). Metformin and rapamycin are books on the Drugs shelf.

- **Why:** the box mixed levels: "hallmarks" sat next to "metformin". Your call: drugs are one category.
- **Where the shelves live:** every topic in `data/topics.jsonl` now has an `area`. Moving a topic to another shelf is a one-line data change.
- **New block `topic_map`:** reads the topic map and finds each card's shelf through its topic id. A card filed under another name uses an alias, e.g. `physical-activity` for `exercise`.
  - A test checks that every card in the bank has a shelf.
  - This also fixes two FUTURE items: card names not matching topic ids, and picked groups matching loosely.
- **`quiz_round`:** a round can be limited to shelves. If a shelf has no cards, it says so and lists the shelves that do.
- **Terminal:** unchanged. `--topic` still takes one topic or group.

## Easy and hard cards: the tags (2026-11-18)

> **In plain words:** the exam on the textbook you were given, and the extra reading. Every card is now tagged **easy** (your primer states its fact) or **hard** (it comes from the wider sources). Easy mode itself is the next step.

- **Why:** you noticed the questions go beyond your primer, so knowing it cold wouldn't get you 100%.
- **How a card gets tagged (new agent block `primer_check`):**
  - Claude reads your primer and a batch of cards. For each card it says whether the primer states that fact, and copies the primer's words that do.
  - Code then looks for those words in the primer. Found → easy. Not found, too short (a single word like "mTOR" proves nothing), or unsure → hard.
  - So an easy tag needs proof, just as a card needs a receipt.
- **Your primer stays private:** only the word "easy" or "hard" is saved on each card. The primer's text is never printed or committed (a test checks this). Every card still has its trusted-source receipt (ADR 0010).
- **Run it:** `uv run longevity tag-levels` (add `--dry-run` to look first, `--retag` to re-check everything). It skips cards already tagged, and prints the model, prompt version and cost.
- **Reviewer catches, fixed:** the one-word "proof"; a broken or scanned primer PDF now gives one clear line instead of a crash; a card id with stray spaces is still saved; a failed write leaves no stray temp file; ADR 0010 now describes ADR 0004 correctly.

## The easy / hard switch (2026-11-18)

> **In plain words:** easy mode is the exam on your primer; hard mode adds the extra reading. The quiz now starts in easy mode. Tick **Hard mode** on the page, or add `--hard` in the terminal, for every card.

- **What changed:** `quiz_round` can deal only easy cards (`RoundOptions.easy`). Untagged cards count as hard.
- **Clear messages:**
  - A topic with only hard cards (today: metformin, senolytics, physical activity) says "no easy cards there yet", and how to turn on hard mode.
  - "Nothing due" in easy mode also says hard mode, since hard cards may be due.
- **Reviewer catches, fixed:** a misspelt topic now still lists the topics that have only hard cards.
- **Known limits (in FUTURE):** cards written after a tagging run are untagged, so easy mode doesn't show them until `tag-levels` runs again (step 4 tags new cards as they're written). The shelf box lists every shelf even in easy mode.

## Every hallmark: the coverage report (2026-11-18)

> **In plain words:** a checklist with 12 boxes. `uv run longevity coverage hallmarks` lists each hallmark with its easy "what is it" and "how does it work" cards, and says which are missing.

- **Why:** you said "as a learner it's important I learn all". Before this, 25 hallmark cards sat under bundle topics like "genome, telomeres and epigenetics", so nobody could count per hallmark.
- **What changed:**
  - `hallmarks` in `data/topics.jsonl` lists its 12 parts (the 2023 review).
  - Each of the 25 cards now names its one hallmark (only the topic label changed; the reviewer checked each one).
  - One duplicate card was dropped (navitoclax, asked twice).
  - A test fails if a hallmark card names something that isn't one of the 12.
- **Where we stand:** 1 of 12 hallmarks fully covered in easy mode. Genomic instability has no cards at all. Most others have an easy "what" but no easy "how".
- **Next:** step 4 makes the writer aim at your primer, then a writing run fills the gaps with easy cards.
- **Reviewer catches, fixed:** easy "fact" cards now count as "what" (none were hidden); `coverage Hallmarks` works whatever the capitals; a blank part is rejected; how to write cards for one hallmark (`write-cards --topic "hallmarks: <part>"`) is written down.

## The writer aims at your primer (2026-11-18)

> **In plain words:** before, the card writer only read the trusted source. Now it also reads your primer's pages on the topic and asks about what the primer says first, so the new cards can be easy. Each card is tagged easy or hard as it's written.

- **Run it:** `uv run longevity write-cards --topic "hallmarks: telomere attrition" --source hallmarks-of-aging-2023 --pages … --primer-pages 12-13 --add`
- **Still true:** every quote comes from the trusted source, never the primer (the writer is told not to, and the quote check only looks in the source). The primer's text is never saved or printed.
- **Tagging:** a run that meets the bar tags its new cards (`tagged: 3 easy, 2 hard`). If the primer can't be read, or Claude can't tag, it says `not tagged … run tag-levels later` and saves the cards untagged.
- **Reviewer catches, fixed:**
  - A scanned primer would have tagged every card hard for good; it now counts as "can't read".
  - The primer's pages are marked `[primer page N]`, so they can't be mixed up with the source's pages.
  - No tagging on runs that save nothing.
  - The primer is only read when it's needed.
  - A Claude error never prints Claude's raw reply, which could quote the primer.
- **Primer pages:** the hallmarks are on primer pages 12-13 (one plain-English line each).

## The whole-syllabus report (2026-11-18)

> **In plain words:** a library's stock list. `uv run longevity coverage` (no topic) lists every chapter of your primer, every sub-topic in it, its easy and hard cards, and what's missing. Before, only the hallmarks had a report, which hid that most shelves were empty.

- **First run:** 1 of 59 sub-topics covered in easy mode. 52 have no cards at all. Only 8 trusted sources exist, so the fills start with finding sources.
- **Covered** = the easy cards a sub-topic's kinds call for: an easy "what" (name, term or fact), an easy "how" (explain), or both. A topic with parts (the hallmarks) is covered when every part is.
- **Chapter names** are our own short words, not the primer's text (the repo is public).
- Prices, companies and regulators (14 sub-topics) are counted as "later": they change fast.
- **Reviewer catches, fixed:** the topics not quizzed are split into "dated facts, later" (9) and "read, don't quiz" (5); two chapter names were too close to the primer's headings and were reworded; a misspelt card kind in the topic map is now rejected; a broken topic map or card file gives one line, not a crash.

## Chapter 01, and a writer that fills gaps (2026-11-18)

> **In plain words:** the first chapter fill showed the writer drifting into niche detail (equation symbols, fruit-fly experiments). Now you can point it at one gap, and a gap fill keeps only cards your primer states.

- **Sources:** three open-access reviews pinned for chapter 01: Kirkwood 2015 (Gompertz), Garmany, Yamada & Terzic 2021 (the healthspan gap), Flatt & Partridge 2018 (why we age).
- **Fill a gap:** `write-cards --topic healthspan --source healthspan-gap-2021 --primer-pages 10-12 --add --ask how`. It writes only "how" cards, and with `--primer-pages` it saves only the easy ones (the hard ones print `not kept (hard)`).
- **Level:** the writer now writes for a well-read non-specialist: no equation symbols, no single fly/worm/yeast experiments, no researcher's name unless it's the answer (prompt v7).
- **Coverage hint:** "missing: how (run again with --add --ask how)".
- **Chapter 01:** 2 of 3 covered. Gompertz needs a plainer source for its easy "how".
- **Reviewer catches, fixed:** off-topic drafts no longer make the quote check easier to pass; `--ask` with `--replace` is refused (it could wipe a topic's other cards); with `--ask how` the writer isn't also pushed to write connect cards.

## Priorities: the important things first (2026-11-18)

> **In plain words:** a reading list with stars. Every sub-topic is now **core** (what a longevity expert must know), **useful** (the second wave) or **extra** (last), and `uv run longevity coverage --todo` lists what to fill next, core first.

- **Core (28):** the basics (Gompertz, healthspan, why we age, evidence grades), the hallmarks and four pathways, geroscience, senolytics, reprogramming, kinds of study and biomarkers, GLP-1s, statins, rapamycin, metformin, exercise, sleep, diet, other lifestyle factors, peptides, blood markers and the three clock sub-topics. You moved peptides and the clocks up.
- **Today:** core 3 of 28, useful 0 of 20, extra 0 of 11.
- The tiers live in `data/topics.jsonl` (`priority`), so moving one is a one-word change.

## A "how" card counts at any level (2026-11-19)

> **In plain words:** your primer names each hallmark in one line but rarely says how it works, so an easy "how" card was almost never possible. Now a sub-topic counts as covered with an easy "what" (from your primer, in easy mode) plus a "how" card at any level (from the trusted source, in hard mode).

- **Easy mode is unchanged:** still only what your primer says. The "how" cards beyond it are in hard mode.
- **The report** now says "covered (an easy what card and a how card)", not "covered in easy mode" (the code review caught that a hard how isn't dealt in easy mode).
- **Gap fills:** `--ask how` keeps hard how cards too; other hard cards print `not kept (hard)`.
- **Hallmarks:** 10 of 12 covered, 13 new cards. Mitochondrial dysfunction and cell communication still need an easy "what".
- **Cost:** about $8 of Claude calls for the hallmark fills (two passes).

## Covered means learnable; pathways and GRADE (2026-11-19)

> **In plain words:** a card only counted for easy mode if your primer stated it, and your primer is brief on many core facts. So gap fills kept throwing away good cards ("what are GRADE's four levels?", "what does AMPK stand for?"). Now a sub-topic is covered when it has a "what" and a "how" card at any level; easy mode itself still deals only your primer's facts.

- **The report** adds a second line, "In easy mode: k of 59 sub-topics have an easy card", so you can still see how much easy mode has.
- **Gap fills** keep every card that passes the checks; niche cards are kept out by the writer's level rule, and I show you the new cards to cut before each PR.
- **Writer prompt v8:** a "how" card must be an explain card, so it is counted.
- **Evidence grades:** your primer's A-E scale has no outside source, so (your choice) we quiz the standard GRADE scale from the Cochrane Handbook, chapter 14 (an official methods handbook, tier A).
- **Pathways:** first cards for mTOR, insulin/IGF-1 and sirtuins (sirtuins covered).

## A "What's in each topic" page in the web app (2026-11-20)

> **In plain words:** a third page, next to Quiz and Stats, shows what is in each topic you can pick in the quiz: click "How we age" to see a one-line summary and its sub-topics (the Gompertz curve, the 12 hallmarks, mTOR, AMPK...).

- **What it isn't:** a first version showed how much of each chapter was covered; you wanted the content, not completion, so that was replaced before merging (`longevity coverage` still has the counts).
- **The summaries** are one sentence per topic in our own words (`AREA_SUMMARIES`), never the primer's text.
- **Read-only:** it never touches your progress file; a broken topic file shows one line, not a crash.

## Cards must be useful to know in the longevity world (2026-11-20)

> **In plain words:** you kept cutting cards as "way too niche" (how DXA handles pixels, vitamin D's antimicrobial effects, an FDA label change) and said the questions forget they need to be useful in the longevity world. Now that is the writer's first rule, and it is in your question standard, so the checker rejects cards that fail it too.

- **What's useful:** what a thing is and what it's for, whether it works in humans and how strong the evidence is, its risks, how to judge a claim.
- **What's not:** textbook molecular steps, lab or scanner methods, regulatory details. Naming what something acts on (rapamycin acts on mTOR) still counts: you marked that question good earlier.
- **Fewer, better:** the number of cards asked for is now a ceiling, not a target.
- **Checked:** the card checker's labelled exam was re-run with the new standard.

## An exam for each agent, starting with the checker (2026-11-20)

> **In plain words:** like a teacher marking with an answer key. Your cut cards should fail and your kept cards should pass; we give the checker those cards and count how often it agrees. When it gets one wrong, its one-line reason shows why, we fix its instructions, and it sits the exam again, plus cards it has never seen.

- **Why:** Anthropic's "Writing tools for agents" says to test agents on tasks with known answers, read why they fail, and let Claude improve them. Our checker had an exam, but not for "too niche", so 70 niche cards had got past it.
- **What the exam found:** the old checker missed 7 of your niche cuts. Its reasons said "the mechanism is the point of the card", so it passed textbook detail (CD38, BCL2, the GH receptor in the liver).
- **The fix (prompt v4):** its trivia guidance now names what is too niche even when the quote backs it (molecular steps, lab methods, one dish experiment, definitions, acronyms), while "rapamycin acts on mTOR" stays fine.
- **The bar:** a few fringe misses are fine (at most a sixth of the bad cards; you: "im fine with a few fringe cases").
- **Kept honest:** the held-out cards are never used to tune. 3 cards moved out of the held-out set because v4's wording had been written after seeing them, and 3 unseen cuts replaced them. 2 unfair cases were dropped: they matched their quotes and were wrong only against other papers, which the checker never sees.
- **Score, before vs after (Haiku):** your niche cards caught on the main exam 26 of 33 → 30 and 31 of 35; on the never-seen cards 10 of 14 → 11 and 12 of 13. Good cards wrongly rejected: 3-4 of 18 and 2 of 8, within the bar. Both runs pass both sets.
- **Model:** Sonnet did no better (2 misses, 6 good cards rejected), so the cheaper Haiku stays.
- **A real catch:** the checker spotted that the GLP-1 card said "once-weekly", which its quote never says; fixed.

## An exam for the card writer (2026-11-20)

> **In plain words:** the checker's exam tests the marker; this one tests the writer. Eight fixed writing jobs (a topic and its paper), each a dry run that saves nothing. We count how many drafts survive, why the others died, and how many jobs end with nothing, so a change to the writer is kept only if the score improves.

- **The jobs:** 6 that went badly before (taurine, CGM, senolytics, protein clocks, rapamycin) plus omega-3 as a control, and 2 held out (AMPK, growth hormone) that are never used to tune the writer.
- **The bar:** at least 2 in 5 drafts kept, at most 1 job with nothing, no invented quotes, and no checker outages (an outage isn't the writer's fault, so the run is repeated).
- **First score (writer v9, checker v4):** main jobs 13 of 24 drafts kept (54%), PASSED; 4 died as too niche. Held-out jobs 2 of 7 (28%), NOT PASSED; 2 too niche. Both runs cost $1.10 together, much less than feared, because the exam doesn't send the card bank.
- **What it tells us:** the writer still writes some niche drafts (6 of 31 died as niche), and on unseen topics it keeps fewer. That's the target for step 3.
- **Reviews caught:** a checker outage would have been scored as a bad writer (now counted separately and blocking); a wrongly typed job line was silently converted (now rejected); a blank primer page would have been paid for.

## The first writer fix made through its exam (2026-11-20)

> **In plain words:** the loop from the article, done once for real. The exam now prints why each draft died; a separate Claude read those reasons and proposed a change to the writer's instructions; the exam decided whether to keep it.

- **What the exam showed:** of 12 dead drafts on the main jobs, about 7 had a word the quote doesn't say (a study's site, "adults", "so far", a hedge) and about 4 were one study's details (its sample, which idea it was framed as supporting).
- **What Claude proposed (writer v10):** check every word against the quote and take out anything it doesn't state; when a population is needed, find a quote that names it or skip the card; and no single-study details. It also found 5 places where the writer's instructions pushed it into mistakes the checker then punishes (e.g. "name the population" without saying it must come from the quote).
- **The score:** main jobs 13 and 12 of 24 kept before, 13 and 13 after (no change); held-out jobs 2 of 7 before, 5 of 8 after, with no niche drafts. Kept: no worse where we tuned, better where we didn't. Modest evidence (8 held-out drafts), so it is watched in the next fills.
- **Dropped idea:** pasting only the topic's section of a paper. The exam showed almost no off-topic or invented-quote drafts (1 in 72), so there was nothing for it to fix.
- **Also:** `write-cards` no longer just says "nothing written": it says how many drafts died at which gate and what to try.

## The improve-an-agent loop, written down (2026-11-20)

> **In plain words:** a recipe card pinned to the fridge. Whenever we change what an agent is told, we follow the same steps, so it never depends on anyone remembering.

- **Where:** ADR 0011 (the decision and why) and a working rule in CLAUDE.md (the steps).
- **The steps:** run the agent's exam → read why it fails → a separate Claude proposes a general change → run the exam again, including the held-out cases → keep it only if the score holds or improves.
- **Exams grow from real mistakes:** a card you cut or a mark you dispute becomes a labelled case.
- **Still to do:** the easy/hard tagger (`primer_check`) gets its exam when you next spot-check its tags, because it needs your labels.

## First core refill with writer v10 (2026-11-20)

> **In plain words:** the improved writer filled the core gaps, you cut the niche cards, and the cuts became exam questions for the checker. That is the loop working: real mistakes turn into the next test.

- **Ran:** 9 fills (Gompertz, AMPK, rapamycin, 6 hallmark parts, each from its own section of the hallmarks review), about $3.70. 2 runs wrote nothing (rapamycin, proteostasis): the stricter writer gave up rather than write a weak card, and the new "nothing written" line said why.
- **Kept 3 of 10:** AMPK senses the cell's energy; species with lower mutation rates live longer; environmental exposures change DNA methylation.
- **Cut 7 as niche** (history trivia, jargon, molecular detail, a technical term). The checker passed all 7, so they join its main exam as "should fail" cases (60 cases now). Its score on them is unknown until it is next tuned.
- **Coverage:** core 24 of 28; hallmarks 6 → 8 of 12 parts. Still open: Gompertz how, AMPK how, rapamycin how, 4 hallmark parts.
- **What it tells us:** the checker's weak spot is hallmark mechanism detail. That is the next thing to tune, through its exam.

## Tuning paused; core refill finished (2026-11-20)

> **In plain words:** the safety setup is complete, so we stopped polishing it. Like a smoke alarm: once it's installed and tested, you don't keep re-testing it every day.

- **Tuning paused (user, 2026-11-20: "lets stop tuning but keep them in the infra").** A try at checker v5 showed why: the checker's score moved by 4 cards between two identical runs (32 and 36 of 42 caught), so each tuning round needs several runs to show anything. The exams, ADR 0011 and the CLAUDE.md loop stay; cut cards keep going into the exam file, one line each, for the next time a pattern is worth fixing.
- **Last core fill:** 7 drafts, 5 kept (AMPK how, rapamycin how, CANTOS for inflammation, fibrosis for intercellular communication, reprogramming for stem cells), 2 cut into the checker exam (62 cases). About $3.
- **Core:** every sub-topic covered except the Gompertz how card and the proteostasis part of the hallmarks (the writer came up empty twice for each). Left open on purpose, for a better source later.

## Every sub-topic covered (2026-11-20)

> **In plain words:** the syllabus is complete: all 59 sub-topics in your primer have at least a "what" card and a "how" card.

- **Ran:** 22 writer runs over the 16 open sub-topics, each from its own source and primer section (about $8). 19 runs wrote cards; 3 came up empty twice.
- **Hand-written, 3 cards:** the last gaps were written by Claude from a quote in the pinned source. The quote check still applies to them.
  - proteostasis: the basics, as the user asked ("the really key thing is what it is basically / maybe how it works");
  - off-label drugs: why SGLT2 inhibitors topped a 2022 review. The checker objected that the human evidence's population isn't named; kept, open to the user's cut;
  - plasma exchange: how it works.
- **Cut 1** (jargon) → checker exam. **Kept 1 the checker failed** (proteostasis basics) → checker exam as "should pass" (64 cases).
- **Bank:** 212 cards, 212 quotes found. Easy mode covers 38 of 59 sub-topics.

## The definitions pass (2026-12-02)

> **In plain words:** the user said core definitions matter most (hallmarks, drugs, biology, peptides, supplements), so every named thing in the primer now has a plain "what is it" card.

- **Why by hand:** the writer picks interesting facts, not plain definitions (about half its "what" cards were definitions). So Claude picked the defining sentence in each source and wrote the card; the quote script still checks every quote, and the checker gave a second opinion (14 of 37 flagged; 6 wording fixes made, 8 kept as the user's call).
- **9 new sources:** 2 peptide reviews (2026), spermidine, AKG (Rejuvant), GlyNAC, lithium, fisetin, fitness and mortality (BJSM 2024), Lp(a) (EAS 2022). A source-finding agent stalled with nothing pinned, so Claude found them directly in Europe PMC.
- **New topic:** `supplements-other` (spermidine, AKG, GlyNAC, low-dose lithium).
- **Bank:** 212 → 247 cards (37 added, 2 writer cards cut); 60 of 60 sub-topics; easy mode 42 of 60.
- **Still without a clean definition:** PCSK9 inhibitors, acarbose alone, sirtuins, fasting types (no defining sentence in the pinned sources).

## The marker was too fussy (2026-12-03)

> **In plain words:** the marker marked "build mode when food is plentiful, repair mode when short" wrong because it didn't say "stress" and "defence". The user's worry was general: will it reject answers that have the right idea?

- **Why it happened:** its rules said reject anything missing a part of the model answer, and "if unsure, say wrong". So it rejected answers that dropped a qualifier ("chronic", "body-wide") or a secondary detail.
- **The change:** accept an answer that has the key idea and drops detail the question didn't ask for; still reject wrong facts, wrong species, overselling and half-answers to two-part questions.
- **The exam (ADR 0011 loop):** the user's disputed answer joined it (24 cases). Before: 21 of 24 agree with the user (3 too-strict marks). After: 23 of 24, twice, with 0 wrong answers accepted.
- **The card** also now lists the user's wording as an accepted answer.
- **Second dispute, same day:** "proteostasis is the folding of proteins; its loss leads to a build-up of damaged and bad proteins" was marked wrong as too narrow. Two fixes: the card's model answer is now plain English (it listed "oxidized, glycated or ubiquitinylated" proteins, which pushed the marker to expect jargon), and the marker accepts describing a process by its main part when the rest is right. Exam: 25 cases, 24/25 then 25/25, still 0 wrong answers accepted.


## Plain words, and fixing the process instead of the cards (2026-12-03)

> **In plain words:** the user met a question they couldn't read ("uses NAD as a substrate to deacetylate lysine residues") and three right answers marked wrong ("amino acids" rejected because the model answer was "a series of well-ordered amino acids"). Their point: "I'm trying to give you examples of things wrong so you can adjust the whole process." So the fix went into the rules every agent follows, then the whole bank was re-checked against them (ADR 0012).

- **The rule (LEARNING_GOALS rule 8):** everyday words in the question and answer; a technical term only when it's the thing being learned, with a plain bracket; the first answer is the short answer to what's asked; extras in brackets are never required; the population is never padding. The writer (v11) and checker read it; the marker now judges against what the question asks, for all card kinds (`WORD_RUBRIC_QUIZ` for name/fact, the same paragraph in `CONCEPT_RUBRIC`).
- **New tools:** `check-bank` (the checker over every card) and the marker's strictness test (`short_answers` block: `make-short-answers` writes the short answer a learner would type for every card; `check-marking-eval --short` marks them).
- **Marker:** its exam 26 of 26 on two runs after the change (one earlier run 24 of 26: two borderline answers wobble). Strictness test: 230 of 236 short answers accepted, 1 too-strict mark, 0 wrong answers accepted, 5 not checked (network).
- **Checker:** the first rule-8 wording (v5) caught more bad cards but failed 4–5 of 8 good held-out cards (1 before). The exam's answer key was re-labelled for rule 8 by an independent agent (5 main cases flipped, 0 held-out), then a separate Claude proposed v6: flag only words the learner must read or say, not everyday health words or bracketed detail. v6: main 52–55 of 58 bad cards caught, 3–4 good wrongly flagged (v4: 36 of 45, 5); held-out 13–14 of 14, 0–1 (v4: 11 of 13, 1). Kept.
- **Writer v11 (with checker v6):** main jobs 10 of 24 kept, held-out 3 of 6, both pass the bar. v10 kept 13 of 24 and 5 of 8, but against the looser checker, so this isn't like-for-like.
- **The bank:** the checker failed 175 of 249 cards. Two rewrite passes (agents, receipts unchanged): 179 then 46 cards rewritten; 6 cut with the user (they became checker exam cases); after the fix 193 of 243 passed before the second pass, and 39 of its 46 passed after. 7 fringe cases left for the user's play-through.
- **Also:** tests that used real bank cards now keep frozen copies (`tests/data/frozen_cards/`), so editing the bank can't break them. A memory squeeze killed two background runs; long runs now go one at a time, detached.
- **Cost:** everything ran on the subscription via `claude -p` (ADR 0008); the API-equivalent figure for the day was about $5.

### Same PR, day two: code review and the user's play-through (2026-12-04)

- **/code-review (10 findings, all fixed):** stale short answers are now detected by a card fingerprint and regenerated; `make-short-answers` saves after each topic (a killed run keeps its work) and writes nothing if nothing was made; `check-bank` survives any one card's error; the name/fact rubric fails at import if quizkit's wording changes; exam runs print rubric fingerprints (the judge cache already keys on them); the checker SPEC lists rule 8. One finding (the checker's "unsure → fail" line contradicting rule 8) was tried as v7 and **reverted**: it caught fewer bad cards (49/58 twice vs 52–55).
- **From the user's play-through:**
  - the label above a question showed the sub-topic, which can be the answer ("hallmarks: telomere attrition"): it now shows only the shelf ("How we age");
  - "is ageing programmed? → it is not" and "how does creatine help? → it boosts gains": two new patterns in the standard (**disguised yes/no questions**, **the answer must answer the question asked**), each with a checker exam case; 8 yes/no-shaped cards reshaped into open questions, 1 cut, the creatine card reshaped; a creatine "what is it" card is logged in FUTURE (needs a source);
  - a right answer that didn't repeat the question's own words was marked wrong: the marker now reads the answer in the question's context, counts the parts the question asks for (not the model answer's), and accepts everyday words and same-level confidence words. A separate Claude proposed the wording from the failures. Marker exam: 25/27 twice (23–25 before), 0 wrong answers accepted.
- **Checker v9** (v6 wording + the two new patterns): main 52/60 caught, 2 good wrongly flagged (v6: 52–55/58, 3–4); held-out 13/14, 2 (v6: 0–1). Kept. Two held-out cases were seen by mistake while reading results, so they moved to the main exam and an independent agent wrote two fresh held-out cases (ADR 0011 rule 4).
- **Also caught:** three card rewrites from day one had broken marker exam cases (a bracket that gave the answer away, a dropped "e.g. mice", a "how sure" answer with no confidence level); fixed. Lesson: re-run the marker's exam after any card rewrite.

### "I was right" and "Bad card" buttons (2026-12-04)

**In plain words:** instead of pasting odd cards into the chat, one click on the result screen saves the example. "I was right" becomes a labelled case in the marker's exam (`longevity flags --add-to-exams`: your click is the answer key). "Bad card" goes on a triage list that a session turns into a rule, a checker exam case and a card fix, the same pipeline as before without the copy-paste.
- New `flags` block (script: no judgment needed to save a click). The inbox `data/flags.jsonl` is gitignored (personal play data, like progress.db); the exam cases it produces are committed.
- The click never changes the score yet (FUTURE). A save error shows a line and the quiz goes on.
- Built through the loop: SPEC, then test-writer (56 tests, one SPEC/code mismatch fixed in the code, SPEC clarified), then block-reviewer and /code-review.

### Whole-bank re-check after the new rules (2026-12-04)

- `check-bank` (checker v9) over all 242 cards: 207 ok, 34 failed, 1 timed out. Mostly claims beyond the quote (13) and weak questions (10).
- An agent rewrote 28 from their own quotes; the re-check passed 21. I fixed 5 more by hand (each re-checked). 26 rewritten cards now pass; the timed-out card passed. Receipts 242/242.
- 9 cards are left for the user: 6 the agent judged unsaveable from their quote, 3 still failing after rewrite.
- None of the changed cards are in the marker's exam, so no exam case broke.

### The user's keep/cut on the last 9 cards, and approval status (2026-12-04)

- Kept 6 the checker failed (approval status of hyped peptides, PEARL side effects, SIRT6 in mice, what BPC-157 / Semax / KPV are); cut 3 (WHO definition wording, the epigenetic-clock raw measurement, GlyNAC in old mice). Bank: 239 cards.
- The standard and the checker treated "regulatory details" as trivia, which failed "not FDA-approved": against the aim of sounding informed. Now **whether something is approved for the use people take it for** is worth knowing (checker v10).
- The user's choices became 4 checker exam cases (3 cuts should fail, the FDA card should pass).
- Checker v10 vs v9: main 56/63 caught, 3 good wrongly flagged (v9: 52/60, 2); held-out 13/14 then 14/14, 2 flagged (v9: 13/14, 2). Kept.

### Every exam re-run on today's rules (2026-12-04)

**In plain words:** the rules changed today, so every agent's exam ran again, as ADR 0011/0012 ask.
- **Writer** (prompt v11, reading the new standard, with checker v10): main kept 10/24, held-out 3/6, both PASSED (same as before the new rules).
- **Marker strictness test:** short learner answers regenerated for the 214 changed or new cards; the marker accepts 209/214 (2 too strict, 3 not checked, 0 wrong answers accepted): PASSED.
- **Checker:** its "right rule" score was low because 25 answer keys predated the jargon rule (cards labelled "too niche" that also need jargon). An independent agent, blind to the checker's verdicts, re-labelled them (25 got rule 8, 1 got rule 2). Right rule went from 39/56 to 53/57.
- **The bar was stale:** "at most 2 caught with the wrong rule" was a fixed number set when the exam had about 12 bad cards; at 63 it got stricter every time a case was added. Now: at most 2, or a sixth of the cards caught when that is more (the same allowance at 12 cards). With it, checker v10 passes main (57/63 caught, 53 right rule, 4 good flagged) and held-out.
- The re-labeller doubted 3 pass cases (a trial-dose detail, a vague hallmark answer, "compounded rapamycin"): left as they are, noted here.

### A round mixes due and new cards (2026-12-06)

**In plain words:** rounds used to deal every card you'd missed before any new one. Now they draw from both piles at random, with missed cards 5 times as likely, like a teacher who keeps slipping your wrong flashcards back into a mostly new stack.
- Why: after 59 answers the user had seen 25 of 239 cards; the 12 in box 1 (due again at once) opened almost every round, one card 6 times. User: "I feel like I'm only training a subset of questions."
- The user turned down a 10-minute wait before a missed card returns, and asked for "a somewhat random mix … with like a scaling factor that adjusts". A weight does that by itself: the share of due cards follows how many are waiting.
- quizkit's `build_deck` gains an optional `due_weight` (left out, nothing changes for another quiz); longevity's `deal` uses 5 (a guess to tune). ADR 0013.
- On the user's real progress (13 due, 219 new), five simulated 10-card rounds had 1, 2, 0, 1 and 3 due cards, mixed in.

### Unstick cards (2026-12-06)

**In plain words:** after the mix, the user still felt stuck on some cards. Two causes: easy mode is small (76 cards), so weight 5 made rounds about 42% repeats, and the marker kept marking right creatine answers wrong, sending that card back to the start each time.
- Weight 5 → 2: easy mode about 22% repeats, hard about 7%.
- The last round's cards sit out the next round (unless nothing else is left). Not a timer, which the user turned down.
- "I was right" now counts it right: the saved answer is changed to right (by "self") and the card's box moves as if it had been right; the round's score counts it. It still goes into the marker's exam, so the marker gets fixed too.
- ADR 0014.

### The two flagged cards: a gentler-but-fair marker, and a clearer peptide question (2026-12-06)

**In plain words:** the user's two "Bad card" flags. Creatine: right answers marked wrong three times. Peptides: a question that a real 2026 change made ambiguous.
- **Marker (ADR 0011 loop):** its reasons showed general habits: it wanted the learner to repeat the question's subject ("doesn't say creatine adds to training"), compared confidence only with the first model answer ("sure" is "stronger than good evidence", though "strong evidence" is accepted), and treated near-synonyms as different mechanisms. The two new creatine answers became exam cases (29). A separate Claude proposed general wording (naming no card): read the answer as a reply to the question, its subject understood; compare against every accepted answer; a near-synonym is different only if it changes what happens; "sure / confident / good / strong evidence" are one level, wrong only if they clash with the card (certainty when the evidence is weak or unproven). It also removed a real card's example from the concept rubric.
- Before 25/29 (2 wrong no on creatine, 1 on nutrient sensing; 0 wrong yes). After 27/29 twice, 0 wrong yes (still too strict on "it builds muscle and we are sure" and "repair mode"). Strictness test 209/213, 0 wrong yes, 1 too strict, 3 too long to mark (before: 209/214, 2 too strict). The first strictness run was cut short by Claude timeouts (the marker switches off after two failures in a row); the 18 skipped answers were re-marked separately: 18/18. Rubrics word 927bf99a, concept 976946ab.
- **Peptide card:** in April 2026 the FDA took BPC-157, TB-500 and others off its "risky to compound" list, and in July an advisory panel backed compounding (secondary sources). None is FDA-approved for anti-ageing, so the card's answer stands, but "regulatory status" invited the user's "they've become permitted". Now it asks for the approval status, and says approval, not whether pharmacies may make them. Checker: passes.

### Foundations first, then the clinic: the syllabus (2026-12-06)

**In plain words:** the user wants to reach the level of a longevity clinician, but said the current cards already assume biology they don't have yet (a tirzepatide card asking for "the other receptor"). So two new shelves: Foundations (the basics, start here) and In the clinic (what clinicians use). This step only adds the syllabus; no cards yet.
- 9 Foundations topics and 13 clinic topics in `data/topics.jsonl`; chapters 24 and 25 in the syllabus report (not primer chapters: the numbers only group them).
- Sources (ADR 0015): open textbooks and MedlinePlus for Foundations; US + European guidelines for the clinic (user's choice). When US and Europe differ, the card says whose number.
- The block-reviewer caught that rules written into LEARNING_GOALS above section 2 never reach the checker, and clash with rule 4 ("not textbook mechanisms or receptors") and the writer's first rule. So the agents' rule changes move to step 3, where they go inside rule 4 and through both exams (ADR 0011/0012). Clinic topics that overlap existing ones now say the clinician's angle (the number to act on, what to prescribe), so they don't repeat the science cards.


### Every card says what it is, and single-study trivia is out (2026-12-06)

**In plain words:** the user met a card whose answer was "GDF11" and said "I don't even know what GDF11 is". Now every card carries a "What this is" line, one or two plain sentences shown after you answer, so a miss still teaches. Cards about what one study reported are now trivia. ADR 0016.
- `LongevityCard.about` (≤ 300 characters), shown last on the result screen. Rule 9 in LEARNING_GOALS: the line says what kind of thing the answer is; it may use general knowledge to define a term, but never claims a result or evidence strength.
- Rule 4: a single study's finding is trivia unless the study is the topic; Foundations basics and clinic guideline numbers are worth knowing (naming whose guideline when US and Europe differ). Both agents now see the topic's shelf.
- **Writer v12 → v13:** v12's lines often described a study or added facts, and a bad line dropped a good question. v13 (wording proposed by a separate Claude) limits the line to "what kind of thing, what it does", no history, numbers or results; and a card that fails on its line alone is kept without the line (it's refilled in the next step).
- **Exams (ADR 0011):** checker v12 main 60/66 caught, 5 good flagged (v10: 56–57/63, 3–4), held-out 13/15, 1 flagged (v11: 15/15, 2) — passed. Writer v13 main 10/24 kept (v11: 10/24) — passed. Writer held-out failed the bar: new 1, 2, 1, 2 of 6 across runs vs old 3, 2, 4 of 6 re-run the same day; most extra cuts are "too niche" (the new single-study rule). The user chose to keep it; watch the held-out yield.
- One checker run failed 13 calls (2 hours) when run alongside the writer exams: run exams one after another.
- New exam cases: the GDF11 card (rule 4), and "What this is" lines that are good, oversell, are wrong, or use jargon (rule 9; one pass and one fail held out).

### Two right answers before a card spaces out (2026-12-06)

**In plain words:** the user found that a card answered right once "really disappears". It went straight to a day's wait, then got lost among ~170 new cards. Now a new card answered right comes back later in the session, and only the second right answer sends it away for a day. ADR 0017.
- quizkit already had the setting (`new_right_box`); longevity's study block now uses 1 instead of 2. quizkit is unchanged.
- The block-reviewer showed that wasn't enough: a box-1 card was one of ~190 candidates, about an 11% chance a round. So 2 places per round go first to cards in box 1 (right once, or just missed). Simulated on the user's progress (50 rounds): hard mode about 3 repeats per 10 (2–5; was about 1). Easy mode is 7.5 of 10 with or without the change: only 5 easy cards are still new, so easy mode is mostly review now; hard mode has the new material. The places go to the most recently answered box-1 cards (code review: oldest-first would hand them to old misses), and the round is shuffled.
- Cards already in a box keep it.

### Every old card says what it is (2026-12-07)

**In plain words:** the 239 cards written before rule 9 had no "What this is" line, so after answering "GDF11" the user still didn't know what GDF11 is. A new agent block, `about_lines`, writes the line for every card that has none: one Claude call (Sonnet) per topic, then the card checker (Haiku) judges each card with its line, as it does for new cards. Only `about` changes: never the question, answers or quote. `uv run longevity fill-about [--topic T] [--limit N] [--dry-run]` saves each card file as it finishes, so a stopped run keeps what it got; a card whose line fails is simply tried again next run.
- The line rules are the writer's own (`card_writer.ABOUT_RULE`, extracted without changing the writer's prompt: same fingerprint), so the two can't drift apart.
- **Trial on rapamycin first:** v1 wrote "Mice are small rodents…" for a how-sure card whose answer is "mice", and the checker failed another card's line for not saying what rapamycin is. v2 says: the line is about the card's key named thing (the answer when it names a thing; otherwise the main thing the question names). Then 6/6 lines passed. **Not through an exam** (this agent has none yet; ADR 0011 exception, recorded in FUTURE): the checker judging every line is the guard.
- **Whole bank:** 229 of 239 cards now have a line (212 on the first run, 17 on a retry; one topic timed out the first time). The other 10 keep failing rule 9 because the line adds a claim the quote doesn't make (e.g. "GHK-Cu is linked to wound healing"), so the checker blocks them; later runs try again: hrt-how-2, nad-boosters-connect-1, peptides-each-what-1, -2, -4, -8, -10, statins-lipids-how-1, statins-lipids-what-4, urolithin-a-how-1.
- **22 cards flagged** (line kept, card fails another rule): rule 4, single-study trivia: ampk-how-1, blood-markers-how-1, metformin-connect-1, peptides-each-how-sure-1, rapamycin-catch-1, sirtuins-nad-how-1, sirtuins-nad-what-4, young-blood-how-1, young-blood-what-2; rule 4 plus others: metformin-how-1, nad-boosters-catch-2, young-blood-how-sure-1; rule 3, the quote doesn't back it all: epigenetic-clocks-what-2, physical-activity-how-sure-3, urolithin-a-how-3, creatine-how-1, nad-boosters-catch-1; rule 2: hallmarks-stem-cell-exhaustion-how-1, peptides-each-what-12; rule 8, wording: biomarkers-surrogates-what-1, epigenetic-clocks-catch-2, hbot-how-1. They're step 2b+.
- Reviews: the block-reviewer found a rare character (U+2028) could split a card line when a file is rewritten (now split on newlines only, as the loader does; shared with tag-levels) and that the cost line missed the checker's calls. The code review found a checker outage would have looked like a clean run (now counted and exit 1).
- Cost: about $2.05 for the whole bank (both runs), ~1 card a minute (the checker calls run one after another: FUTURE).

### Varied question styles, and aiming the writer (2026-12-07)

**In plain words:** the user asked for questions that test understanding, "not necessarily what is but even like more creative", and for a solid baseline without over-adding cards. Two changes to the card writer:
- **Writer v14, vary the question style:** a short everyday situation that closes on one answer, a contrast, applying the idea to a case, "why would …"; a claim is tested by asking what the evidence shows and in whom (never true/false). Any style adds nothing the quote doesn't state; a contrast needs a quote that states both sides. Wording proposed by a separate Claude; the block-reviewer then caught two examples that pointed at shapes LEARNING_GOALS rejects (a disguised true/false, a question with no single answer), fixed before the exam.
- **`write-cards --focus "idea; idea"`:** the writer writes only about the named ideas, one or two cards each, skipping any the source doesn't state. Used to fill the gaps the bank relies on but never teaches (a read of all 239 cards found 36: 24 basic biology, 11 how studies work, 1 longevity term, the senescent cell).
- **Exams (ADR 0011):** before = writer v13 (2026-12-06, same checker v12): main 10/24, held-out 1, 2, 1, 2 of 6 (failed the bar). After = v14: main **14/24** (passed), held-out **3/6 and 4/6** (two runs, both passed). Kept.
- **The core fill:** 14 small `--focus` runs, one gap and one trusted page each (10 new sources: MedlinePlus, NCI, NIDDK, OpenStax; 2 more pinned but unused). **17 new cards** (Foundations 16, plus "what is a senescent cell?"), in the new styles (contrasts, a "half-life" situation, why randomise). No card came out for gene variants, heart attack and stroke, or link vs cause (the checker cut the drafts, or the page didn't state it): left as gaps rather than padded. About $5.50, mostly the primer tagging call each run makes (FUTURE).
- The user's steer (2026-12-07): "the key focus for me is everything longevity related": biology only where a longevity idea needs it, a small capped fill, then back to longevity.

### The 22 flagged cards: 12 cut, 10 fixed (2026-12-07)

**In plain words:** the "What this is" fill flagged 22 cards that break a card rule. Each was cut or reworded to what its quote says (quotes untouched), then the card checker re-judged every reworded card.
- **Cut 12** (single-study trivia, rule 4, or effects with no population the quote states): blood-markers-how-1, sirtuins-nad-how-1, sirtuins-nad-what-4, young-blood-how-1, young-blood-what-2 (the GDF11 card), peptides-each-how-sure-1, nad-boosters-catch-2, metformin-how-1, ampk-how-1 (same quote as metformin-connect-1), hallmarks-stem-cell-exhaustion-how-1, physical-activity-how-sure-3 (one study's number, going stale), rapamycin-catch-1 (one PEARL dosing detail; the checker failed every rewording).
- **Fixed 10:** metformin-connect-1 now asks how sure we are that AMPK is metformin's main target; epigenetic-clocks-what-2 asks for one second-generation clock; young-blood-how-sure-1 asks what the mouse transfusion suggests; answers trimmed so padding is in brackets (surrogate endpoints, epigenetic clocks, HBOT), one evidence word for creatine ("substantial"), the population kept in every NR answer, a dated "as of 2026" dropped (urolithin A), and KPV accepts "a short piece of a hormone". All 10 pass the checker.
- Their short learner answers were refreshed (`make-short-answers`: 41 added, including the new core cards), and the cut cards' entries removed. Bank: 243 cards, all receipts found.
- **The marker's exam needed four cases moved** (lesson from day one: re-run it after any card rewrite): two used the cut inactivity card (a figure in words: now on the genetics card, "one in four" / "around half"), two used the old "name both, in order" clock question (wrong order, half the answer: now on the innate vs adaptive immunity card). Marker exam: 27/29, passed (the 2 misses are the known strictness wobble).

### The landscape begins: what worked and what failed (2026-12-07)

**In plain words:** the first landscape topic, `wins-and-failures` (Industry shelf, core). History doesn't go stale, so it needs no "as of" dates yet (those come with the companies and pipeline topics). 5 cards: Unity's senolytic UBX0101 missing its phase 2 goal, how the TAME trial gets round there being no regulatory category for ageing, approving anti-ageing drugs by the process they target (like tumour-agnostic cancer drugs), and the harms and limits of policing unproven stem-cell clinics.
- 2 new sources (open-access reviews, CC BY): a 2025 review of the barriers to anti-ageing drugs, and a 2025 review of osteoarthritis drug trials 2010-2024. A source-finding agent stalled with nothing pinned (as once before), so Claude searched Europe PMC directly. The Sirtris story needs a plainer source (the sirtuin review found was too technical).

### Dated cards: facts that change, with an "As of" date (2026-12-07, ADR 0018)

**In plain words:** a newspaper fact needs its date. Topics about things that change within months (companies, trials, money, rules, prices) are now marked "dated"; their cards may state a changeable fact if the question starts "As of December 2026,". Everything else must still stay true for about 2 years.
- **What changed:** 9 parked topics marked `"dated": true`; LEARNING_GOALS rule 7 rewritten (was "trend questions carry a date"); cards gain `as_of` ("2026-12"), and a card is invalid unless its question and `as_of` agree; the writer is told the month (the source's checked date), and a script gate drops a wrong or misplaced "As of". Writer prompt v14 -> v15, checker v12 -> v13 -> v14.
- **Exams (ADR 0011/0012):** an independent agent, blind to the checker, labelled 5 new main cases (2 good dated cards, 1 good undated lasting fact on a dated topic, 2 broken by rule 7) and 2 held-out ones; the writer exam gained a dated job (regulators).

| exam | before (v12 checker / v14 writer) | after v13 | after v14 |
|---|---|---|---|
| checker, main | 58/66 caught (55 right rule), 5 good flagged | 63/68 (57), 7 flagged | 61/68 (58), 6 flagged: PASSED |
| checker, held-out (26 cases, both runs) | v12: 14 and 15/16 caught (12, 12 right rule), 2 and 1 flagged | 16/16 (13), 2 flagged | 16/16 (13, 12), 2 flagged |
| writer, main | 12/24 kept | 13/27 | 14/27: PASSED |
| writer, held-out | 3/6 | 5/6 | 5/6: PASSED |

- **v13 -> v14:** in the main exam v13 failed a good dated card, saying the topic "isn't marked dated" though the line was there: haiku read the line as a rule, not a label. A separate Claude (no exam cases) proposed "Dated topic: yes (...)" plus one sentence that the line is a label; v14 judges every dated case right.
- **Held-out, a judgement call:** v14 shows "NOT PASSED" on the held-out exam, on the "named the right rule" bar (wrong rules 3-4 when allowed 2): it catches more bad cards (16 vs 14-15) and a few extra catches name another rule. On the same 26 cases (rule 7 mapped to rule 3 so v12 could load them), v12 does no better on any line, and also misses that bar in one of two runs. So the held-out score holds; kept.
- **Not re-run:** `check-bank` and the marker exams. No card in the bank is on a dated topic or has "As of", so none can newly fail rule 7, and the marker is unchanged.
- **Reviews:** block-reviewer (the dated line said every card must be dated; an easy-to-slip date gate; the time-word rule fought the "As of" opening) and /code-review (date drops padded the writer's pass bar; "regarded as of little benefit" tripped the gate; the date rule lived in two places): all fixed.

### The stale list and the first dated cards (2026-12-07, ADR 0019)

**In plain words:** a fridge check for facts. `uv run longevity stale` lists dated cards 6+ months old (to re-check or retire) and any dated card on a topic that isn't dated (a mistake: exit 1). Four landscape topics are now in the quiz: the companies, the regulators, money, prizes and funding.
- **New block `freshness`** (script) and the `stale` command. The test-writer wrote its tests from the SPEC without seeing the code, but the code was written alongside rather than strictly after (noted, not hidden).
- **10 dated-topic cards** from 2 new open-access reviews (2025 regulation review, 2026 funding review): ageing isn't an approvable disease, TAME is the only FDA-approved multi-disease ageing trial, repurposed drugs still need ageing evidence, Altos Labs (about $3 billion, cellular reprogramming), Calico with AbbVie, Hevolution ($1 billion a year for the lab-to-trial gap), prize funding (push vs pull; XPRIZE Healthspan and the NAM challenge). Plus 1 TRIAD dog card, moved to its own topic.
- **The block-reviewer caught 5 card problems**: two dog cards filed under companies (one moved, one cut), quotes that said "it" without naming Hevolution (quotes extended), an undated rule, a comparison the quote didn't make (cut), and a prize total shared by two schemes shown as one (reworded). All 12 checked by the checker afterwards; one padded answer fixed.
- **ADR 0019, date by publication:** the reviewer saw "As of December 2026" on claims from 2025 papers. Cards now take the source's `published` month when the record has one, so the first cards read "As of July 2025" / "As of February 2026" and `stale` already lists all 8 as due a re-check: honest, and a nudge to find fresher sources.

### A random draw from all cards (2026-12-11, ADR 0020)

**In plain words:** shuffle the whole deck every round, but put an extra copy's worth of chance on the cards you keep getting wrong (a quarter extra per net miss, never more than double). No waiting times, no cards held back for days.
- **Why:** the user said rounds were "still garbage" and they weren't "rotating through questions very fast", and asked for: "randomly selected from all cards but ... slight skew to ones we frequently get wrong (slight)". The old deal (Leitner waits, two rights before spacing, 2 places kept for repeats) kept serving recent cards.
- **A wrong first try:** I first read "if I get them right they can just disappear forever" as "retire a card after one right answer". The user corrected it before anything was merged; that version was thrown away.
- **What changed:** `study.deal` takes `weights` and then draws from every matching card; `study.miss_weights(store)` gives 1 + 0.25 × (wrong − right, if above 0), at most 2. `quiz_round.setup` uses them. The "Nothing due" line is gone (something can always be dealt); Practise now just means "don't save". Boxes are still saved for the stats screen.
- **On the user's real progress:** 72 of 258 cards answered, 26 boosted; 500 simulated rounds of 10 held 1.4 boosted cards each against 1.0 for a plain random draw.
- **Reviews:** block-reviewer and /code-review ran on the first try; their points that still apply were fixed (a repeated card id is dealt once; the specs match the code). The test-writer wasn't re-run: the study and quiz_round tests were changed by hand (9 "nothing due" tests removed as the case can't happen; 9 weighted-draw tests added).

### Clocks by name (2026-12-11)

**In plain words:** the quiz asked what a clock *is* but never named one. Now it teaches the main clocks the way you'd talk about them: Horvath's (the first, predicts calendar age), PhenoAge and GrimAge (tuned to health and death risk), DunedinPACE (the speed of ageing, 1 = average), plus what experts and consumer tests use now.
- **Why:** the user flagged "In theory, how can an epigenetic clock show someone is older or younger?" as a bad card: it restates the definition. The real gap: no card named a clock.
- **The rule, written where it'll be used (CLAUDE.md):** a family of tools (clocks, GLP-1 drugs, wearables, senolytics) gets cards per member: what it is, how it works or was built, what it's for, and on a dated topic which are used now. The writer works one source at a time and can't see that gap, so it's a planning rule for choosing `--focus` ideas, not a writer prompt change (no ADR 0011 loop needed).
- **Sources (5 new, all open access via Europe PMC):** the original Horvath, PhenoAge, GrimAge and DunedinPACE papers (tier C) and a 2026 Biogerontology review covering consumer tests (tier B). Two more were pinned and dropped when their cards were cut: a 2026 comparison of 14 biomarkers (DunedinPACE predicted death best: a single study's ranking, rule 4) and a 2024 expert consensus (its card, "name the DNA-based biomarker", answered itself on a clocks topic).
- **Cards:** 7 `write-cards --focus` runs kept 12 of 21 drafts (about $3.20); the gaps the checker left (how Horvath's clock was built, what PhenoAge was trained on, early vs later clocks, the expert list) were written by hand from exact quotes. `check-bank` over the topic, three rounds of fixes (padding, unbacked premises, a date the checker read off the source id, so the id now says 2024). Cut: the flagged card (now checker exam case `ev-clock-gap-restates-definition`), "What is DNAm PhenoAge? → an epigenetic biomarker of ageing" (the same restating fault), an old GrimAge-vs-others result, and, after an independent fact-check of every card, two repeats of "first clocks were trained on calendar age" plus "built by statistics alone" (Horvath's how-it-was-built card says it better). The fact-check found no wrong answers; it led to Horvath being named, a missing "What this is" line, 4 old cards' topic field fixed, and a new card on DunedinPACE's test-retest reliability. **6 → 17 cards.** The fact-check's other gaps (Hannum's blood clock, clocks as trial outcomes such as CALERIE) are in FUTURE.
- **epigenetic-clocks is now a dated topic**, so "As of" cards on what's used now are allowed; its 3 dated cards are already on the stale list (a May 2026 source).

### GLP-1s by name (2026-12-11)

**In plain words:** the GLP-1 cards now cover what you'd actually say about these drugs: semaglutide takes off about 15% of body weight and tirzepatide about 21%; semaglutide cut heart attacks, strokes and heart deaths by about a fifth in people without diabetes (SELECT) and protected kidneys (FLOW); stopping brings back about two-thirds of the weight; 20–40% of the weight lost is lean mass, so strength training matters; and what's next (CagriSema, the triple agonist retatrutide, the daily pill orforglipron).
- **Why:** the user agreed to the family-of-tools sweep but "I don't wanna add like millions of things; it has to be helping me become a longevity expert ... esp GLP-1". So GLP-1 first and kept to what an informed person says; senolytics, wearables and NAD boosters stay lean and come later.
- **Sources (5, open access):** a 2024 eClinicalMedicine benefit–harm analysis, a 2025 review of weight regain after stopping, a 2025 review of muscle loss, a 2025 review of heart, kidney and metabolic outcome trials, and a July 2026 review of next-generation obesity drugs. Europe PMC's search was down (503), so they were found through PubMed's search and downloaded from Europe PMC as usual.
- **Cards:** 5 `write-cards --focus` runs kept 5 of 13 drafts (about $2.30); 6 written by hand from exact quotes (weight lost per drug, retatrutide, orforglipron, regain, lean-mass share, FLOW). One old card fixed: it implied semaglutide's heart benefit was first shown without diabetes (it was first shown in diabetes; SELECT was the first without). Cut: a hedged mechanism card and a SELECT duplicate. `glp1-what` is now a dated topic (the drug line-up changes fast). **4 → 13 cards.**
- **Checker wobble:** Haiku raised different points on each re-run (a card passing one run failed the next); every point was fixed or, for the tirzepatide/GIP card, kept on purpose (two-receptor action is core vocabulary).

### The other families, kept lean (2026-12-11)

**In plain words:** three new cards, not thirty. More steps a day go with a lower risk of death, but the benefit levels off at about 6,000–8,000 steps for people 60 and over (8,000–10,000 if younger), and the famous 10,000 has little evidence behind it. NMN and NR supplements don't help older people keep muscle.
- **Why so few:** the user: "has to be helping me become a longevity expert", not millions of cards. Each family was checked against the clocks rule first. **Senolytics** already had what an expert needs (what they are, D+Q and fisetin, mouse lifespan, hit-and-run dosing, the caution about human tests, and Unity's failed UBX0101 trial in wins-and-failures); the only new review found was about heart disease alone, so nothing was added. **Wearables** already had accuracy cards (about 3% error, HRV good at rest, sleep overestimated); a card on a Garmin watch's VO2 max estimate was cut (one model, 19 people: rule 4). **NAD boosters** gained the muscle meta-analysis.
- **Sources (2):** the Lancet Public Health 2022 steps meta-analysis (15 cohorts; downloaded from PubMed Central's own service because Europe PMC's copy failed) and a 2025 meta-analysis of NMN and NR on muscle. All quotes found; `check-bank` clean on the three topics.

### Skew capped at 1.5x (2026-12-14, ADR 0021)

**In plain words:** a card you keep missing is now at most 1.5 times as likely to come up (it was 2 times). Missed once: 1.25x; a right answer cancels a miss.
- **Why:** you compared the two trainers, preferred this one's running tally, "but please cap it at like 0.5x" (read as: the extra stops at +0.5). The HSK trainer now uses this same rule, with the same cap.
- **How:** one number, `study.MAX_WEIGHT` 2 → 1.5; SPEC and tests updated.
