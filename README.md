# Undervisited Radar: Rank the Next Roblox Breakout

[![Undervisited Radar](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/competitions/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![Rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/yansz54/undervisited-radar-roblox/rank.svg)](https://make.fun/competitions/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard)
[![Reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/yansz54/undervisited-radar-roblox/reward.svg)](https://make.fun/competitions/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

An offline Python 3.13 (stdlib only) forecaster that reads one Roblox snapshot
from `/input/<id>.in` and writes its ranked shortlist of the under-25,000-visit
games most likely to pass 100,000 visits in the next 30 days to
`/output/<id>.out`.

## How it wins

- **Spike-proof growth.** Level = median of the last 7 nonzero days; slope =
  a blend of a Theil–Sen median pairwise log-slope and the log ratio of the
  last-7 to first-7 medians. A flat game with one 10,000-visit day looks
  explosive to a mean or an OLS slope; to a median it never moved — and in
  the practice data those one-day spikers never broke out.
- **Spike trap.** A single day jumping >4× the previous day, or a max day
  >3× the median level, shrinks the slope to 10%: those games fade in days.
- **Damped forecast.** Growth decays (×0.6, capped 0.22/day), boosted by
  staying power (favorites share above 4%, sessions above 12 min, cap ×1.5);
  the next 30 days are projected and ranked by log(projected / visits still
  needed to reach 100,000). Games with only 1–2 nonzero days are penalised.
- **Week-kind detection + short lists.** Platform drift — the average of the
  median Theil–Sen slope and the median log median-ratio over all games —
  separates the week kinds cleanly (no-breakout ≈ −0.021, quiet −0.010…−0.002,
  normal 0.000…0.006, viral +0.027…+0.032). List length follows the expected
  breakout count (quiet 2, normal 5, viral 10); when the drift says nothing
  will break out, the answer is the empty list.

## Practice results (official checker, bar 0.4)

13/13 pass. Total NDCG 9.09/12 on the practice snapshots (ex1 scores 1.0000):

| case | kind | score | case | kind | score |
|------|------|-------|------|------|-------|
| ex1  | brief example | 1.0000 | p07 | viral | 0.7386 |
| p01  | quiet | 0.6131 | p08 | viral | 0.8572 |
| p02  | quiet | 0.6131 | p09 | viral | 0.6699 |
| p03  | quiet | 0.7654 | p10 | no-breakout | 1.0000 |
| p04  | normal | 0.8304 | p11 | no-breakout | 1.0000 |
| p05  | normal | 0.5531 | p12 | no-breakout | 1.0000 |
| p06  | normal | 0.4483 | | | |

12/12 practice snapshots pass at 0.4; 10/12 pass at 0.6. Runtime ≈0.08 s
per case (limit 2 s), deterministic — two runs write byte-identical output.

See [METHOD.md](METHOD.md) for the full approach, signals, tuning history,
and exact reproduction commands.
