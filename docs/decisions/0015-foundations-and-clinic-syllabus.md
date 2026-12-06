# 0015: The syllabus grows past the primer: Foundations first, then the clinic

- **Status:** Accepted (2026-12-06)
- **In plain words:** two new shelves. **Foundations** teaches the basic biology every other card assumes (a receptor, a hormone, LDL, a gene), so the learner can follow the rest. **In the clinic** covers what a longevity clinician uses day to day (tests and their cut-offs, screening, prescribing exercise and food, explaining risk). Like adding the GCSE course before the degree, and the placement after it.

## Context
- ADR 0001 made the primer the syllabus; ADR 0010 tags cards easy (the primer states it) or hard.
- User, 2026-12-06: "I'm generally interested in understanding stuff longevity clinicians need to be on top of. I think the existing bank of questions is pretty solid but it's not enough for me to be at that level." Then, on a tirzepatide card ("which is the other receptor?"): "I need to learn a lot about what goes into this question before I can even attempt to answer it … I just want to make sure I have a good base of longevity and biology knowledge."
- The user's aim, later the same day: "Ultimately my aim here is to be super knowledgeable about longevity science, the biology underpinning it, the landscape, where we're at and where we're going." Asked what should follow Foundations: "go with whatever you think is best for a non-technical person thinking about venturing into building a company in this space."
- The bank (239 cards) is mostly the science of ageing (How we age 64) and light on applied, clinical knowledge (Lifestyle 17), and it assumes basic biology the learner doesn't yet have.

## Decision
1. **Two new shelves in `AREAS`:** "Foundations" (first in the topic box: start here) and "In the clinic" (after "Evidence & trials"). Nine Foundations topics and thirteen clinic topics in `data/topics.jsonl`, all `v1` with a priority.
2. **Two new chapters** in the syllabus report: 24 "In the clinic (beyond the primer)" and 25 "Foundations (beyond the primer)". Their topics use primer sections `24.n` / `25.n` only so the report can group them; they are not in the primer, and `primer_check` will tag their cards hard unless the primer happens to state the fact.
3. **New trusted sources:**
   - **Foundations:** open textbooks (OpenStax *Biology 2e*, *Anatomy and Physiology 2e*, CC BY 4.0) and government health encyclopedias (MedlinePlus, NCI/NIH pages). Tier A for basic facts: settled textbook knowledge, stable for decades.
   - **In the clinic:** US and European clinical guidelines and consensus statements (the user's choice), tier A as in ADR 0007. A guideline's cut-off or target is testable (rule 3's "true for about 2 years" still applies: risk scores and targets do change); when US and European guidelines differ, the card says whose number it is.
   ADR 0007's rules still apply: pinned, a quote a script finds, never the whole document committed.
4. **The agents' rules change in step 3, not here.** The card checker reads only LEARNING_GOALS section 2, and its rule 4 (and the writer's first rule) call basic definitions and receptors "too textbook". So step 3 adds scoped exceptions inside rule 4 (Foundations: one basic idea the other cards assume is worth knowing, in everyday words; In the clinic: a guideline's cut-off or target is worth knowing, naming whose when US and Europe differ), the matching carve-out in the writer's first rule, and passes the topic's shelf to the writer; then re-labels and runs both exams before and after (ADR 0011/0012), bumping both prompt versions. Step 1 only adds the syllabus, so no agent's prompt changes yet.
5. **Order of work, for a non-technical would-be founder:** (1) this syllabus; (2) pin Foundations sources and change the agents' rules through their exams; (3) fill **Foundations**; (4) **the landscape**: unpark the Industry topics (companies, business models, the drug pipeline and coming trials, funding, regulators, what worked and failed), which needs "as of" dates on cards and a freshness re-check (the M5 idea) so they don't go stale; (5) **the clinic, a founder's view**: what longevity clinics offer and charge for, the key tests and what their numbers mean, where the evidence is thin; case questions last. The clinic topics stay in the syllabus now; their depth is set when they're filled.

## Why / alternatives considered
- **Only the clinic topics:** the user said they lack the base to follow the existing cards; clinic cards would be harder still.
- **Explain basics inside each card:** every card would get long, and the same idea would be re-explained many times; one card per basic idea is learnt once.
- **UK (NICE) numbers:** the user chose US + Europe, which is what most longevity clinics and talks use.

## Consequences
- Easy mode is unchanged (primer facts only); the new cards will mostly be hard mode. The Foundations shelf can be picked on its own whichever mode.
- The syllabus report shows 22 new uncovered topics until step 3 fills them.
- Writing ~100+ cards costs real Claude calls (step 3), run in small batches with a warning first.
