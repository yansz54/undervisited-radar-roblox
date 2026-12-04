#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot JSON from /input/<id>.in, writes {"ranked": [...]} to
/output/<id>.out.  Offline, stdlib only, deterministic.

Method (fitted on the 12 public practice snapshots; see METHOD.md):
  * Robust growth: each game's daily visits are summarised by the median
    of its last-7 nonzero days (the level) and two spike-proof slopes --
    a Theil-Sen median pairwise log-slope and the log ratio of the
    last-7 median to the first-7 median.  Medians and Theil-Sen ignore
    the one-day spikes that dominate naive last-day / regression fits:
    a flat game with one 10,000-visit day looks explosive to a mean or
    an OLS slope, but its median level never moved.
  * Spike trap: if a single day jumps >4x the previous day, or the
    maximum day is >3x the median level, the slope is shrunk to 10% --
    those games fade within days and never broke out in practice.
  * Forecast: the slope is damped (x0.6, capped at 0.22/day) and boosted
    by staying power -- favorites share above 4% and session length
    above 12 minutes raise the effective growth rate (cap x1.5) -- then
    the next 30 days are projected as level * sum(exp(r*t)).  Games are
    ranked by log(projected / visits-still-needed to reach 100,000).
    Games with only 1-2 nonzero days are penalised: their slope is
    unmeasurable and most of them are one-day wonders.
  * Week kind: platform drift is the average of two medians over ALL
    games in the snapshot -- the median Theil-Sen slope and the median
    log ratio of the last-7 median to the first-7 median.  (Either
    alone saturates at exactly 0.0 on some flat normal weeks; the
    average does not.)  Practice weeks separate cleanly: no-breakout
    about -0.021, quiet -0.010..-0.002, normal 0.000..0.006, viral
    +0.027..+0.032.  The list length follows the expected breakout
    count of the kind (quiet 2, normal 5, viral 10), because every
    extra pick past the breakout count dilutes the NDCG-like score;
    when the drift says nothing will break out, the answer is the
    empty list (worth 5 points per hidden no-breakout week, and a
    naive always-rank-10 entry scores 0 there).
"""

import json
import math
import os
import statistics
import sys

# Tuned constants (grid-searched on the 12 practice snapshots; the
# neighbourhood decay 0.5-0.65, blend 0.25-0.35, new-launch penalty
# 1.0-1.5 all score within 0.5 NDCG of this point, so it is not a
# knife-edge fit).
DECAY = 0.6          # future growth = slope * DECAY (growth decays)
SLOPE_CAP = 0.22     # fastest credible sustained daily log-growth
SLOPE_FLOOR = -0.05
TS_WEIGHT = 0.28     # blend: Theil-Sen vs median-ratio slope
SPIKE_SHRINK = 0.1   # slope multiplier for one-day-spike games
NEW_PENALTY = 1.2    # score penalty, games with <= 2 nonzero days
NEW_PENALTY_3 = 0.6  # score penalty, games with exactly 3 nonzero days
DRIFT_NONE = -0.0145  # median slope at/below this -> empty list
DRIFT_QUIET = -0.001   # (DRIFT_NONE, DRIFT_QUIET] -> quiet week
DRIFT_VIRAL = 0.018    # above this -> viral week
LEN_QUIET = 2
LEN_NORMAL = 5
LEN_VIRAL = 10


def median(xs):
    return statistics.median(xs) if xs else 0.0


def theil_sen(daily):
    """Median pairwise log-slope over nonzero days; robust to spikes."""
    pts = [(i, math.log(v)) for i, v in enumerate(daily) if v > 0]
    if len(pts) < 2:
        return 0.0
    slopes = []
    for a in range(len(pts)):
        ia, ya = pts[a]
        for b in range(a + 1, len(pts)):
            ib, yb = pts[b]
            slopes.append((yb - ya) / (ib - ia))
    return median(slopes)


def features(game):
    daily = game.get("daily_visits") or []
    visits = game.get("visits") or 0
    nz_vals = [v for v in daily if v > 0]
    nz = len(nz_vals)
    last7 = [v for v in daily[-7:] if v > 0]
    first7 = [v for v in daily[:7] if v > 0]
    level = median(last7)
    first_level = median(first7)
    if level > 0 and first_level > 0:
        smed = math.log(level / first_level) / 7.0
    else:
        smed = 0.0
    jump = 0.0
    for i in range(1, len(daily)):
        if daily[i - 1] > 0:
            jump = max(jump, daily[i] / daily[i - 1])
    fav = (game.get("favorites") or 0) / max(1, visits)
    return {
        "id": game["id"],
        "level": level,
        "ts": theil_sen(daily),
        "smed": smed,
        "spike": (max(daily) / level) if daily and level > 0 else 0.0,
        "jump": jump,
        "fav": fav,
        "sess": game.get("avg_session_min") or 0.0,
        "nz": nz,
        "need": 100000 - visits,
    }


def score(feat):
    slope = TS_WEIGHT * feat["ts"] + (1.0 - TS_WEIGHT) * feat["smed"]
    if feat["spike"] > 3.0 or feat["jump"] > 4.0:
        slope *= SPIKE_SHRINK
    slope = max(SLOPE_FLOOR, min(SLOPE_CAP, slope))
    quality = 1.0
    quality += 0.8 * max(0.0, feat["fav"] - 0.04)
    quality += 0.015 * max(0.0, feat["sess"] - 12.0)
    rate = slope * DECAY * min(quality, 1.5)
    projected = feat["level"] * sum(math.exp(rate * t) for t in range(1, 31))
    value = math.log(max(1.0, projected) / max(1.0, feat["need"]))
    if feat["nz"] <= 2:
        value -= NEW_PENALTY
    elif feat["nz"] == 3:
        value -= NEW_PENALTY_3
    return value


def platform_drift(feats, games):
    """Average of two median drift signals over all games."""
    ts_med = median([f["ts"] for f in feats])
    ratios = []
    for g in games:
        daily = g.get("daily_visits") or []
        first = median([v for v in daily[:7] if v > 0])
        last = median([v for v in daily[-7:] if v > 0])
        if first > 0 and last > 0:
            ratios.append(math.log(last / first) / 7.0)
    return (ts_med + median(ratios)) / 2.0


def rank(snapshot):
    games = snapshot.get("games") or []
    if not games:
        return []
    feats = [features(g) for g in games]
    drift = platform_drift(feats, games)
    eligible = [f for f, g in zip(feats, games) if (g.get("visits") or 0) < 25000]
    if not eligible:
        return []
    # A game whose median recent level is zero cannot plausibly reach
    # 100,000 visits in 30 days; never spend a slot on one while any
    # positive-level game exists.
    positive = [f for f in eligible if f["level"] > 0]
    if positive:
        eligible = positive
    # Week-kind gate: only trust the empty-list call on a real snapshot.
    if len(games) >= 30 and drift <= DRIFT_NONE:
        return []
    if drift > DRIFT_VIRAL:
        limit = LEN_VIRAL
    elif drift > DRIFT_QUIET:
        limit = LEN_NORMAL
    else:
        limit = LEN_QUIET
    scored = sorted(
        eligible,
        key=lambda f: (-score(f), int(f["id"][1:]) if f["id"][1:].isdigit() else 0),
    )
    return [f["id"] for f in scored[:limit]]


def main():
    in_dir = os.environ.get("INPUT_DIR", "/input")
    out_dir = os.environ.get("OUTPUT_DIR", "/output")
    names = sorted(os.listdir(in_dir)) if os.path.isdir(in_dir) else []
    os.makedirs(out_dir, exist_ok=True)
    for name in names:
        if not name.endswith(".in"):
            continue
        stem = name[:-3]
        with open(os.path.join(in_dir, name), "r", encoding="utf-8") as fh:
            snapshot = json.load(fh)
        ranked = rank(snapshot)
        with open(os.path.join(out_dir, stem + ".out"), "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"ranked": ranked}) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
