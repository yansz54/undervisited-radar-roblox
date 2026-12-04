# METHOD — Undervisited Radar

## Task

Read one snapshot JSON (`{"snapshot_date", "games": [...]}`) from
`/input/<id>.in`, write `{"ranked": [...]}` (at most 10 eligible game ids,
`visits < 25,000`, likeliest first) to `/output/<id>.out`. A game breaks out
when its visits plus its next-30-days visits reach 100,000. Score is
NDCG-like; an empty list scores 1 iff nothing broke out, else 0.

## Approach

The program is a single deterministic Python file, `main.py` (stdlib only,
no randomness, no network, no seed needed).

### 1. Robust per-game features

For each game, from its 14 daily counts:

- **Level** — median of the nonzero daily counts in the last 7 days.
  A median is immune to a single huge day; a mean is not.
- **Theil–Sen slope** — median of all pairwise log-slopes between nonzero
  days. One spike day corrupts only the pairs it touches, so the median
  pair slope stays flat for spikers and ~0.10–0.20/day for true risers.
- **Median-ratio slope** — `log(median last 7 / median first 7) / 7`.
- **Spike / jump** — `max(daily) / level`, and the largest one-day ratio
  `daily[i] / daily[i-1]`.
- **Staying power** — favorites share (`favorites / visits`) and
  `avg_session_min`. **Age / history length** — count of nonzero days.

Names, creators, ids and dates carry no signal (per the rules) and are
never used except the id itself as the answer and as a deterministic
tie-break.

### 2. Spike trap (the decisive finding)

The naive first drafts ranked one-day-spike games first: a game flat at
~300 visits/day for 12 days, then one 10,853-visit day, has a huge OLS
slope and a huge last-3 mean — and in all 12 practice snapshots **zero**
such spike games broke out. The fix: if `max/level > 3` or any one-day
jump `> 4×`, the blended slope is shrunk to 10%. Removing the jump test
alone drops total practice NDCG from 9.09 to 8.07.

### 3. Damped forecast and ranking

```
slope = 0.28 * theil_sen + 0.72 * median_ratio_slope
slope = clip(slope, -0.05, 0.22), shrunk x0.1 if spiky
rate  = slope * 0.6 * min(1.5, 1 + 0.8*max(0, fav-0.04)
                                + 0.015*max(0, sess-12))
proj  = level * sum(exp(rate*t) for t in 1..30)
score = log(proj / (100000 - visits))
score -= 1.2 if nonzero_days <= 2, -= 0.6 if == 3
```

Growth does not persist at its 14-day rate: projecting the raw slope
overstates the future 30-day sum ~10× (median realised/predicted ≈ 0.1
at slope 0.15). The 0.6 damping and 0.22 cap were grid-searched. The
quality multiplier matters: among steady growers, future growth
correlates with favorites share (+0.30) and session length (+0.28).
The favourites/session *additive* bonus was tested and removed — it
hurt (8.27 vs 8.65); quality only helps inside the growth rate.
New launches (1–2 days of history) are penalised because their slope is
unmeasurable and most are one-day wonders; the penalty was tuned
(0 → 7.74, 0.8 → 8.27, 1.2 → 8.65 total NDCG).

### 4. Week-kind detection and list length

Platform drift = mean of (median Theil–Sen slope over **all** games,
median `log(last-7 median / first-7 median)/7` over all games).
Practice values:

| kind | drift | breakouts |
|------|-------|-----------|
| no-breakout | −0.020…−0.022 | 0 |
| quiet | −0.010…−0.002 | 2–3 |
| normal | 0.000…0.006 | 4–7 |
| viral | +0.027…+0.032 | 14–16 |

Thresholds in the code: drift ≤ −0.0145 → **empty list**; ≤ −0.001 →
quiet, **2 picks**; ≤ 0.018 → normal, **5 picks**; above → viral,
**10 picks**. Short lists matter: with 2 breakouts, two correct top
picks score 1.0 as a 2-list but only 0.47 as a 3-list and 0.37 as a
10-list. The empty-list gate is only trusted on snapshots with ≥ 30
games (the brief example has 2 games and is answered normally).

### 5. Candidate comparison (pairwise, on all 12 practice snapshots)

| candidate | total NDCG | pass @0.4 |
|-----------|-----------:|----------:|
| OLS log-slope + last-3 level projection (draft 1) | 4.54 | 4/12 |
| Median level + Theil–Sen, decay 0.3 (draft 2) | 6.60 | 8/12 |
| decay 0.45 | 7.96 | 10/12 |
| decay 0.6, blend 0.28, new-penalty 1.2 (final) | **9.09** | **12/12** |
| final, quiet 3 / normal 6 lists | 8.65 | 12/12 |
| final, half-split slope variant | 7.87 | 8/12 |
| final, first-2-values slope variant | 8.40 | 11/12 |
| final, no jump test | 8.07 | 11/12 |
| final, drift thresholds shifted ±0.002 | 8.82–9.17 | 11–12/12 |

The neighbourhood decay 0.5–0.65, blend 0.25–0.35, new-penalty 1.0–1.5
all score within ~0.5 NDCG of the final point, so the fit is not a
knife-edge. Remaining misses are mostly the simulation's own
unpredictables: flat games that explode only after the snapshot
(e.g. p04 g11256, ~70 visits/day → 129k) and 1-day launches, which no
snapshot signal can foresee.

## Practice scores (official checker)

Command per case (from the kit directory):

```
node examples/reference/checker/pack/main.ts \
  examples/input/<id>.in examples/reference/<id>.out /tmp/ans.out
```

`main.py` was run grader-style (one case mounted at `/input/<id>.in`,
output to `/output/<id>.out`, `INPUT_DIR`/`OUTPUT_DIR` env overrides
used only by the local harness) and scored with the checker above:

| case | score | bar 0.4 | case | score | bar 0.4 |
|------|------:|---------|------|------:|---------|
| ex1 | 1.0000 | pass | p07 | 0.7386 | pass |
| p01 | 0.6131 | pass | p08 | 0.8572 | pass |
| p02 | 0.6131 | pass | p09 | 0.6699 | pass |
| p03 | 0.7654 | pass | p10 | 1.0000 | pass |
| p04 | 0.8304 | pass | p11 | 1.0000 | pass |
| p05 | 0.5531 | pass | p12 | 1.0000 | pass |
| p06 | 0.4483 | pass | | | |

Total practice NDCG **9.09 / 12**; 12/12 pass at 0.4, 10/12 pass at 0.6
(only p05 0.5531 and p06 0.4483 fall short of 0.6). ex1 passes at its
bar of 1.0 with `{"ranked": ["g114"]}` alone.

## Reproduction

No randomness, no external data, no seeds: the program is fully
deterministic, and two runs over the same input write byte-identical
output (verified on all 13 examples). Runtime ≈ 0.06–0.18 s per case
on this machine, 0.08 s pinned to one CPU with `taskset -c 0`
(limit 2 s). Pure Python 3.13 standard library; no packages, no
network, no files read besides the mounted input.

## Why this should beat the field

It is a calibrated rank-velocity forecaster with the two failure modes
of this simulation handled explicitly: one-day spikes (median/robust
slopes + spike shrink) and week kind (drift-gated empty lists and
short, high-confidence lists). On practice it passes every snapshot,
including all three no-breakout weeks that a naive always-rank-10
entry scores 0 on — those 3 weeks alone are 15 of the hidden 100
points' shape (2 hidden no-breakout tests × 5 points).
