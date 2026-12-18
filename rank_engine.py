#!/usr/bin/env python3
"""rank_engine.py - Track 3, E2 ranking (rotation) engine.

Implements TRACK3_EXPLORATION_CRITERIA_v1.md section 5, E2.
Pure function: no file access, no network, no data loading. The caller
supplies bars, so the data partition is enforced by what the caller loads.

INTERPRETATIONS (the frozen document left these open; they were fixed in
this file BEFORE any real data was run, and are logged in TRACK3_RESULTS.md):
 I1  Rebalance days are dates with date.toordinal() % 7 == 0. That is
     always a SUNDAY. Equities (NVDA, GLD) have no Sunday bar, so their
     signal uses their latest close on or before that Sunday (Friday).
 I2  "t-L" means L CALENDAR days before the signal date. The reference
     close is the latest close on or before that date.
 I3  "Enough history": the asset's first bar is on or before (signal date
     minus L days). Otherwise the asset is skipped that week.
 I4  Fill day: for each asset, the first bar dated AFTER the signal date,
     filled at that bar's open. Sells are processed before buys on a day.
 I5  Fill price = open*(1-slip) for sells, open*(1+slip) for buys, plus
     comm dollars per trade.
 I6  Buy size = (1/top_n) * equity at that moment, where equity = cash +
     every open position marked at that day's open (last close if no bar).
     Shares = size / buy fill price. A buy is capped at the cash that is
     available (so a buy can be trimmed when a retained, drifted position
     already holds most of the equity, or by costs). Never leverage.
 I7  Ranking ties: higher r first, then universe (dict) order.
 I8  A held asset still in the target set is not traded (no re-sizing).
 I9  Equity curve: one point per calendar day, start..end. Equity = cash +
     positions at the latest close on or before that day.
 I10 Open positions at `end` stay open: they count in the curve but not in
     the closed-trade list.
"""
from bisect import bisect_right
from datetime import timedelta


def _index(bars):
    ix = {}
    for t, rows in bars.items():
        ix[t] = {
            "d": [r[0] for r in rows],
            "o": [r[1] for r in rows],
            "c": [r[2] for r in rows],
        }
    return ix


def _last_close(ix, t, d):
    i = bisect_right(ix[t]["d"], d) - 1
    return ix[t]["c"][i] if i >= 0 else None


def _mark_open(ix, t, d):
    """Open of the bar dated d if there is one, else latest earlier close."""
    i = bisect_right(ix[t]["d"], d) - 1
    if i < 0:
        return None
    return ix[t]["o"][i] if ix[t]["d"][i] == d else ix[t]["c"][i]


def _first_bar_after(ix, t, d):
    i = bisect_right(ix[t]["d"], d)
    return ix[t]["d"][i] if i < len(ix[t]["d"]) else None


def run_rotation(bars, L, start, end, slip, comm=1.0, equity0=10000.0,
                 top_n=2):
    """bars: {ticker: [(date, open, close), ...]} ascending by date.
    Dict order of `bars` is the tie-break priority (I7).
    Returns dict(curve, trades, rebalances, positions, cash)."""
    ix = _index(bars)
    order = {t: k for k, t in enumerate(bars)}
    w = 1.0 / top_n
    cash = equity0
    pos = {}        # ticker -> dict(shares, cost, entry_date, entry_px)
    pending = []    # list of dict(date, side, t, rank)
    curve, trades, rebal = [], [], []

    d = start
    while d <= end:
        # 1. fills due today: sells first, then buys in rank order (I4)
        due = [o for o in pending if o["date"] == d]
        pending = [o for o in pending if o["date"] != d]
        due.sort(key=lambda o: (o["side"] != "sell", o["rank"]))
        for o in due:
            t = o["t"]
            op = _mark_open(ix, t, d)
            if o["side"] == "sell":
                if t not in pos:
                    continue
                p = pos.pop(t)
                px = op * (1.0 - slip)
                proceeds = p["shares"] * px - comm
                cash += proceeds
                trades.append({
                    "t": t, "entry_date": p["entry_date"], "exit_date": d,
                    "shares": p["shares"], "entry_px": p["entry_px"],
                    "exit_px": px, "pnl": proceeds - p["cost"],
                })
            else:
                if t in pos:
                    continue
                eq = cash
                for u, q in pos.items():
                    eq += q["shares"] * _mark_open(ix, u, d)
                px = op * (1.0 + slip)
                shares = (w * eq) / px
                afford = (cash - comm) / px
                shares = min(shares, afford)
                if shares <= 0:
                    continue
                cost = shares * px + comm
                cash -= cost
                pos[t] = {"shares": shares, "cost": cost,
                          "entry_date": d, "entry_px": px}

        # 2. mark-to-market at today's close (I9)
        eq = cash
        for t, q in pos.items():
            eq += q["shares"] * _last_close(ix, t, d)
        curve.append((d, eq))

        # 3. signal at today's close if today is a rebalance day (I1)
        if d.toordinal() % 7 == 0 and d < end:
            ref = d - timedelta(days=L)
            ranked = []
            for t in bars:
                if not ix[t]["d"] or ix[t]["d"][0] > ref:      # I3
                    continue
                c0 = _last_close(ix, t, d)
                c1 = _last_close(ix, t, ref)                  # I2
                if c0 is None or c1 is None:
                    continue
                ranked.append((t, c0 / c1 - 1.0))
            ranked.sort(key=lambda x: (-x[1], order[x[0]]))   # I7
            target = [t for t, r in ranked if r > 0][:top_n]
            rebal.append({"date": d, "ranked": ranked, "target": target})

            pending = []
            for t in list(pos):
                if t not in target:
                    fd = _first_bar_after(ix, t, d)           # I4
                    if fd is not None:
                        pending.append({"date": fd, "side": "sell",
                                        "t": t, "rank": -1})
            for k, t in enumerate(target):
                if t not in pos:                              # I8
                    fd = _first_bar_after(ix, t, d)
                    if fd is not None:
                        pending.append({"date": fd, "side": "buy",
                                        "t": t, "rank": k})
        d += timedelta(days=1)

    return {"curve": curve, "trades": trades, "rebalances": rebal,
            "positions": pos, "cash": cash}
