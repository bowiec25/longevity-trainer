# 0021: The skew to missed cards is capped at 1.5×

- **Status:** Accepted (2026-12-14). Changes one number in ADR 0020 (`MAX_WEIGHT` 2 → 1.5); the rest of 0020 stands.
- **In plain words:** a card you keep missing is at most 1.5 times as likely to come up as any other card (it was 2 times). Missed once and never right: 1.25×; twice or more net: 1.5×. Right answers still cancel misses one for one.

## Context
The user, comparing this trainer with the HSK one: "I prefer the longevity trainer one but please cap it at like 0.5x". Read as: the extra boost stops at +0.5.

## Decision
`study.MAX_WEIGHT = 1.5`. The HSK trainer moves to the same rule (its own ADR 0020).

## Consequences
The skew is gentler: a card you keep missing comes up at most 1.5 times as often as an untouched one, instead of 2 times.
