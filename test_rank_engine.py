#!/usr/bin/env python3
"""test_rank_engine.py - hand-checked synthetic test for rank_engine.py.

Every expected number below was worked out by hand (arithmetic is shown in
the comments) and typed in as a literal. None is read back from the engine.
Prices use open == close each day, so a fill at a day's open and the mark at
that day's close are the same number. S is a Sunday (S.toordinal() % 7 == 0).
"""
from datetime import date, timedelta
from rank_engine import run_rotation

S = date(2026, 12, 20)
assert S.toordinal() % 7 == 0 and S.weekday() == 6


def D(k):
    return S + timedelta(days=k)


def daily(keys, last, weekdays_only=False):
    """keys {offset: price}; one bar per day from the first key to `last`;
    each day takes the price of the latest key at or before it."""
    ks = sorted(keys)
    rows = []
    for off in range(ks[0], last + 1):
        d = D(off)
        if weekdays_only and d.weekday() >= 5:
            continue
        p = float(keys[max(k for k in ks if k <= off)])
        rows.append((d, p, p))
    return rows


N_CHECKS = 0


def eq(got, want, label, tol=1e-6):
    global N_CHECKS
    N_CHECKS += 1
    assert abs(got - want) <= tol, f"{label}: got {got!r}, want {want!r}"


def is_(got, want, label):
    global N_CHECKS
    N_CHECKS += 1
    assert got == want, f"{label}: got {got!r}, want {want!r}"


def curve_at(res, k):
    return dict(res["curve"])[D(k)]


# ---------------------------------------------------------------- TEST 1
# No costs. L=2, start $1000, top 2, four Sunday signals, four assets.
bars = {
    "A": daily({-2: 100, 0: 110, 1: 125, 5: 140, 7: 150, 8: 160,
                14: 150, 15: 170, 21: 160}, 22),
    "B": daily({-2: 100, 0: 105, 1: 50, 5: 60, 7: 54, 8: 58,
                14: 60, 15: 40, 21: 38, 22: 36}, 22),
    "C": daily({-2: 100, 0: 95, 1: 80, 5: 80, 7: 96, 8: 100,
                14: 90, 15: 95, 21: 90}, 22),
    # N has no bars until S+13: not eligible at S+14 (needs a bar by S+12)
    # even though its raw jump 10 -> 1000 would rank first if included.
    "N": daily({13: 10, 14: 1000, 21: 900}, 22),
}
res = run_rotation(bars, L=2, start=D(-2), end=D(22), slip=0.0, comm=0.0,
                   equity0=1000.0, top_n=2)

# Signal S (r = close_S / close_S-2 - 1): A 110/100=+10%, B 105/100=+5%,
# C 95/100=-5%. Target [A,B]. N has no bars.  Buys at S+1 open:
# A: equity 1000, 50% = 500, 500/125 = 4 shares, cash 500.
# B: equity 500 + 4*125 = 1000, 500/50 = 10 shares, cash 0.
# Equity at S+1 close = 4*125 + 10*50 = 1000.
# Signal S+7 (ref S+5): C 96/80=+20%, A 150/140=+7.14%, B 54/60=-10%.
# Target [C,A]. Sell B at S+8 open 58: 10*58 = 580, cash 580, B pnl +80.
# A stays (4 shares not traded). Buy C: equity 580 + 4*160 = 1220, 50% = 610
# would be 6.1 shares at 100, but only 580 cash -> 5.8 shares (cash cap).
# Equity at S+8 close = 4*160 + 5.8*100 = 1220.
# Signal S+14 (ref S+12): A 150/160=-6.25%, C 90/100=-10%, B 60/58=+3.45%,
# N skipped (first bar S+13 > S+12). Target [B]. At S+15 open: sell A 4*170
# = 680 (pnl 680-500 = +180), sell C 5.8*95 = 551 (pnl 551-580 = -29).
# Cash 1231. Buy B: 50% of 1231 = 615.5, /40 = 15.3875 sh, cash 615.5.
# Equity at S+14 close = 4*150 + 5.8*90 = 600 + 522 = 1122.
# Equity at S+15 close = 615.5 + 15.3875*40 = 1231.
# Signal S+21 (ref S+19): B 38/40=-5%, A 160/170<0, C 90/95<0, N 900/1000<0.
# Target []. Sell B at S+22 open 36: 15.3875*36 = 553.95, cash 1169.45,
# B pnl 553.95-615.5 = -61.55. Equity 1169.45 = 1000 + 80+180-29-61.55.
is_([r["target"] for r in res["rebalances"]],
    [["A", "B"], ["C", "A"], ["B"], []], "T1 targets")
is_(len(res["curve"]), 25, "T1 curve points")
is_(all(r["date"].weekday() == 6 for r in res["rebalances"]), True,
    "T1 signals only on Sundays")
is_([(t["t"], t["entry_date"], t["exit_date"]) for t in res["trades"]],
    [("B", D(1), D(8)), ("A", D(1), D(15)),
     ("C", D(8), D(15)), ("B", D(15), D(22))], "T1 trade dates")
for t, sh, pnl in zip(res["trades"], [10, 4, 5.8, 15.3875],
                      [80.0, 180.0, -29.0, -61.55]):
    eq(t["shares"], sh, "T1 shares " + t["t"])
    eq(t["pnl"], pnl, "T1 pnl " + t["t"])
eq(curve_at(res, 1), 1000.0, "T1 equity S+1")
eq(curve_at(res, 8), 1220.0, "T1 equity S+8")
eq(curve_at(res, 14), 1122.0, "T1 equity S+14")
eq(curve_at(res, 15), 1231.0, "T1 equity S+15")
eq(curve_at(res, 22), 1169.45, "T1 final equity")
eq(res["cash"], 1169.45, "T1 final cash")
is_(res["positions"], {}, "T1 flat at end")

# ---------------------------------------------------------------- TEST 2
# Costs: slip 1% per side, $1 per trade. L=2, start $1000.
# Signal S: A 110/100=+10%, B 105/100=+5%. Both buy at S+1 (A open 100,
# B open 50).
# A: fill 100*1.01 = 101. Equity 1000, 50% = 500, shares 500/101 = 4.950495,
#    outlay 500 + 1 = 501, cash 499.
# B: fill 50*1.01 = 50.5. Equity = 499 + 4.950495*100 = 994.0495,
#    50% = 497.02475, shares 497.02475/50.5 = 9.842074,
#    outlay 497.02475 + 1 = 498.02475, cash 0.975248.
# Signal S+7: A 120/130<0, B 40/60<0 -> target []. Sell at S+8 opens
# A 120, B 40.
# A: fill 120*0.99 = 118.8, proceeds 4.950495*118.8 - 1 = 587.118812,
#    pnl 587.118812 - 501 = +86.118812.
# B: fill 40*0.99 = 39.6, proceeds 9.842074*39.6 - 1 = 388.746142,
#    pnl 388.746142 - 498.02475 = -109.278610.
# Final cash 0.975248 + 587.118812 + 388.746142 = 976.840202
#   (= 1000 + 86.118812 - 109.278610).
bars = {
    "A": daily({-2: 100, 0: 110, 1: 100, 5: 130, 7: 120}, 8),
    "B": daily({-2: 100, 0: 105, 1: 50, 5: 60, 7: 40}, 8),
}
res = run_rotation(bars, L=2, start=D(-2), end=D(8), slip=0.01, comm=1.0,
                   equity0=1000.0, top_n=2)
is_([r["target"] for r in res["rebalances"]], [["A", "B"], []], "T2 targets")
is_([t["t"] for t in res["trades"]], ["A", "B"], "T2 trade order")
eq(res["trades"][0]["shares"], 4.950495, "T2 shares A", tol=1e-6)
eq(res["trades"][1]["shares"], 9.842074, "T2 shares B", tol=1e-6)
eq(res["trades"][0]["pnl"], 86.118812, "T2 pnl A", tol=1e-5)
eq(res["trades"][1]["pnl"], -109.278610, "T2 pnl B", tol=1e-5)
eq(res["cash"], 976.840202, "T2 final cash", tol=1e-5)
# Same numbers as plain formulas, typed independently of the engine:
sa = 500 / 101
sb = (0.5 * (499 + sa * 100)) / 50.5
eq(res["trades"][0]["shares"], sa, "T2 shares A (formula)", tol=1e-9)
eq(res["trades"][1]["shares"], sb, "T2 shares B (formula)", tol=1e-9)
final = 499 - 0.5 * (499 + sa * 100) - 1 + (sa * 118.8 - 1) + (sb * 39.6 - 1)
eq(res["cash"], final, "T2 final cash (formula)", tol=1e-9)

# ---------------------------------------------------------------- TEST 3
# Weekday-only asset E and a daily asset A, L=7, no costs, start $1000.
# Signal S (a Sunday). E has no Sunday bar: its latest close on or before S
# is Friday S-2 = 110, its reference (S-7, a Sunday) falls back to Friday
# S-9 = 100, r = +10%. A: first bar is exactly S-7 (allowed: first bar on or
# before the reference date), 102/100 = +2%. Target [E, A].
# Fills Monday S+1 at open: E 20, A 100.
# E: 500/20 = 25 shares, cash 500. A: equity 500 + 25*20 = 1000,
# 500/100 = 5 shares, cash 0.
# Saturday S+6 (E has no bar, uses Friday S+5 close 22):
# equity = 25*22 + 5*100 = 1050.
bars = {
    "E": daily({-9: 100, -6: 105, -2: 110, 1: 20, 2: 22}, 5,
               weekdays_only=True),
    "A": daily({-7: 100, 0: 102, 1: 100}, 6),
}
res = run_rotation(bars, L=7, start=D(-6), end=D(6), slip=0.0, comm=0.0,
                   equity0=1000.0, top_n=2)
is_([r["target"] for r in res["rebalances"]], [["E", "A"]], "T3 target")
is_(res["positions"]["E"]["entry_date"], D(1), "T3 E fill on Monday")
eq(res["positions"]["E"]["shares"], 25.0, "T3 E shares")
eq(res["positions"]["A"]["shares"], 5.0, "T3 A shares")
eq(curve_at(res, 0), 1000.0, "T3 equity on signal Sunday (all cash)")
eq(curve_at(res, 6), 1050.0, "T3 equity Saturday (E at Friday close)")

# ---------------------------------------------------------------- TEST 4
# Ties and the one-qualifier rule. L=2, no costs, start $1000.
# 4a: A, B, C all +10% (100 -> 110). Tie broken by universe order:
#     target [A, B]; C is not bought. Each 500/110 = 4.545455 shares.
# 4b: A +10%, B and C -5%. One qualifier: target [A], 50% in A (500/110 =
#     4.545455 shares), 500 stays cash. Equity S+2 close = 500 + 500 = 1000.
flat = {-2: 100, 0: 110}
bars = {k: daily(flat, 2) for k in "ABC"}
res = run_rotation(bars, L=2, start=D(-2), end=D(2), slip=0.0, comm=0.0,
                   equity0=1000.0)
is_(res["rebalances"][0]["target"], ["A", "B"], "T4a tie-break")
is_(sorted(res["positions"]), ["A", "B"], "T4a positions")
eq(res["positions"]["A"]["shares"], 4.545455, "T4a shares A", tol=1e-6)
down = {-2: 100, 0: 95}
bars = {"A": daily(flat, 2), "B": daily(down, 2), "C": daily(down, 2)}
res = run_rotation(bars, L=2, start=D(-2), end=D(2), slip=0.0, comm=0.0,
                   equity0=1000.0)
is_(res["rebalances"][0]["target"], ["A"], "T4b target")
eq(res["positions"]["A"]["shares"], 4.545455, "T4b shares A", tol=1e-6)
eq(res["cash"], 500.0, "T4b cash", tol=1e-6)
eq(curve_at(res, 2), 1000.0, "T4b equity")

print(f"PASS: all {N_CHECKS} checks match the hand arithmetic")
