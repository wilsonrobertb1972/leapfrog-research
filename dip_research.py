"""dip_research.py - Stage 0 + Stage 1 of DIPBUY_CRITERIA_v1.md (frozen, commit 6de534f).
Real-code replay of paper_trader_dip.py, temp files only. Data after 2025-05-31 is never loaded.
Usage: python3 -u dip_research.py --stage0       (engine validation only)
       python3 -u dip_research.py [--info]       (Stage 0, then Stage 1 for V1 V2 V3)"""
import sys, io, json, bisect, tempfile, contextlib, importlib
from datetime import date as real_date
from pathlib import Path
import numpy as np
import pandas as pd

STAGE0_ONLY = "--stage0" in sys.argv
INFO = "--info" in sys.argv
START, END = "2018-01-01", "2025-06-01"
IS_A, IS_B = pd.Timestamp("2018-01-01"), pd.Timestamp("2021-12-31")
OOS_A, OOS_B = pd.Timestamp("2022-01-01"), pd.Timestamp("2025-05-31")
Y22_A, Y22_B = pd.Timestamp("2022-01-01"), pd.Timestamp("2022-12-31")
WARMUP = 26
LIVE = ["BTC-USD", "SOL-USD", "NVDA", "GLD"]
UNIVERSE = LIVE + ["ETH-USD", "XRP-USD", "ZEC-USD", "NEAR-USD", "DOGE-USD", "ADA-USD", "LINK-USD", "UNI-USD", "LTC-USD"]
PRIMARY, STRESS = 0.005, 0.009
G_SHARPE, G_DD, G_PF, G_RATE = 1.0, -0.10, 1.5, 40.0
G_Y22_RET, G_Y22_DD = -0.05, -0.12
G_STRESS, G_CONC = 0.6, 0.7
S0_SHARPE, S0_TRADES, S0_DD = 1.42, 72, -0.045

src = Path("nvda_check.py").read_text()
marker = "IS_START,  IS_END"
assert marker in src, "marker not found in nvda_check.py"
ns = {"__name__": "nvda_defs"}
exec(compile(src.split(marker)[0], "nvda_defs", "exec"), ns)
get_bars = ns["get_bars"]

pt = importlib.import_module("paper_trader_dip")
assert hasattr(pt, "run") and hasattr(pt, "fetch_bars") and hasattr(pt, "VARIANT")

need = LIVE if STAGE0_ONLY else UNIVERSE
bars, dates, closes = {}, {}, {}
with contextlib.redirect_stdout(io.StringIO()):
    for t in need:
        df = get_bars(t, START, END)
        idx = pd.to_datetime(df.index)
        if idx.tz is not None:
            idx = idx.tz_convert(None)
        df = df.copy()
        df.index = idx
        bars[t] = [{"date": ts.date(), "open": float(r["open"]), "high": float(r["high"]), "low": float(r["low"]),
                    "close": float(r["close"]), "volume": float(r.get("volume", 0))} for ts, r in df.iterrows()]
        dates[t] = [b["date"] for b in bars[t]]
        closes[t] = pd.Series(df["close"].values, index=idx)

cur = {"D": None}
def fake_fetch_bars(symbol, info, limit=40):
    ds = dates[symbol]
    k = bisect.bisect_right(ds, cur["D"])
    if k == 0 or ds[k - 1] != cur["D"]:
        return []
    return bars[symbol][max(0, k - limit):k]

class FakeDate(real_date):
    _d = None
    @classmethod
    def today(cls):
        return cls._d

pt.fetch_bars, pt.notify, pt.date = fake_fetch_bars, (lambda m: None), FakeDate

def simulate(variant, tickers, slots, slip):
    pt.VARIANT = variant
    pt.TICKERS = {t: {"display": t, "type": "crypto" if t.endswith("-USD") else "equity"} for t in tickers}
    pt.MAX_POSITIONS, pt.SLIPPAGE = slots, slip
    union = sorted(set().union(*[set(dates[t]) for t in tickers]))
    tmp = Path(tempfile.mkdtemp())
    pt.STATE_FILE, pt.LOG_FILE = tmp / "state.json", tmp / "log.csv"
    vals, idx, npos = [], [], []
    for D in union[WARMUP:]:
        cur["D"], FakeDate._d = D, D
        with contextlib.redirect_stdout(io.StringIO()):
            pt.run()
        st = json.loads(pt.STATE_FILE.read_text())
        mv = 0.0
        for sym, p in st["positions"].items():
            kk = bisect.bisect_right(dates[sym], D)
            mv += (bars[sym][kk - 1]["close"] if kk else p["entry_price"]) * p["shares"]
        vals.append(st["equity"] + mv)
        idx.append(pd.Timestamp(D))
        npos.append(len(st["positions"]))
    tr = pd.DataFrame(st["trade_history"])
    if len(tr):
        tr["exit_ts"] = pd.to_datetime(tr["exit_date"])
        tr["entry_ts"] = pd.to_datetime(tr["entry_date"])
    return pd.Series(vals, index=idx), tr, pd.Series(npos, index=idx)

def metrics(curve, tr, a, b):
    c = curve[(curve.index >= a) & (curve.index <= b)]
    r = c.pct_change().dropna()
    sharpe = float(r.mean() / r.std() * np.sqrt(365)) if r.std() > 0 else 0.0
    dd = float((c / c.cummax() - 1).min())
    yrs = max((c.index[-1] - c.index[0]).days / 365.25, 1e-9)
    t = tr[(tr["exit_ts"] >= a) & (tr["exit_ts"] <= b)] if len(tr) else tr
    n = len(t)
    gw = float(t.loc[t["pnl"] > 0, "pnl"].sum()) if n else 0.0
    gl = float(-t.loc[t["pnl"] <= 0, "pnl"].sum()) if n else 0.0
    return {"sharpe": sharpe, "dd": dd, "n": n, "rate": n / yrs,
            "pf": (gw / gl) if gl > 0 else (float("inf") if gw > 0 else 0.0), "pnl": gw - gl}

def fpf(x):
    return "inf" if x == float("inf") else "%.2f" % x

print("Engine: paper_trader_dip.py | primary %.1f%%/side, stress %.1f%%/side | OOS %s to %s"
      % (PRIMARY * 100, STRESS * 100, OOS_A.date(), OOS_B.date()))

print("\n" + "=" * 80 + "\n  STAGE 0: engine validation (breakout rules, live four, 2 slots, primary cost)\n" + "=" * 80)
c0, t0, _ = simulate("BRK", LIVE, 2, PRIMARY)
m0 = metrics(c0, t0, OOS_A, OOS_B)
ok0 = (abs(m0["sharpe"] - S0_SHARPE) <= 0.05 and abs(m0["n"] - S0_TRADES) <= 2 and abs(m0["dd"] - S0_DD) <= 0.005)
print("  Got:    Sharpe %.2f | DD %.1f%% | PF %s | trades %d" % (m0["sharpe"], m0["dd"] * 100, fpf(m0["pf"]), m0["n"]))
print("  Frozen: Sharpe 1.42 +/-0.05 | DD -4.5%% +/-0.5pt | trades 72 +/-2")
print("  STAGE 0: %s" % ("PASS" if ok0 else "FAIL - fix the engine; no variant is run"))
if not ok0:
    sys.exit(1)
if STAGE0_ONLY:
    sys.exit(0)

results = {}
for V in ["V1", "V2", "V3"]:
    print("\n" + "=" * 80 + "\n  STAGE 1: %s (13 assets, 2 slots, primary cost)\n" % V + "=" * 80)
    curve, tr, npos = simulate(V, UNIVERSE, 2, PRIMARY)
    o = metrics(curve, tr, OOS_A, OOS_B)
    i = metrics(curve, tr, IS_A, IS_B)
    base22 = float(curve[curve.index < Y22_A].iloc[-1])
    c22 = curve[(curve.index >= Y22_A) & (curve.index <= Y22_B)]
    s22 = pd.concat([pd.Series([base22]), c22.reset_index(drop=True)])
    y_ret = float(s22.iloc[-1] / base22 - 1)
    y_dd = float((s22 / s22.cummax() - 1).min())
    gates = {
        "G1 OOS Sharpe >= %.1f" % G_SHARPE: o["sharpe"] >= G_SHARPE,
        "G2 OOS max DD >= -10%": o["dd"] >= G_DD,
        "G3 OOS PF >= 1.5": o["pf"] >= G_PF,
        "G4 OOS trades/yr >= 40": o["rate"] >= G_RATE,
        "G5 2022 ret >= -5% and DD >= -12%": (y_ret >= G_Y22_RET and y_dd >= G_Y22_DD),
        "G8 IS Sharpe > 0": i["sharpe"] > 0,
    }
    print("  OOS: Sharpe %.2f | DD %.1f%% | PF %s | trades %d (%.1f/yr) | P&L $%+.0f"
          % (o["sharpe"], o["dd"] * 100, fpf(o["pf"]), o["n"], o["rate"], o["pnl"]))
    print("  IS Sharpe %.2f | 2022: return %.1f%%, DD %.1f%%" % (i["sharpe"], y_ret * 100, y_dd * 100))
    for k, v in gates.items():
        print("    %-36s %s" % (k, "PASS" if v else "FAIL"))
    passed = all(gates.values())
    g6 = g7 = None
    if passed:
        cs, ts, _ = simulate(V, UNIVERSE, 2, STRESS)
        s = metrics(cs, ts, OOS_A, OOS_B)
        g6 = s["sharpe"] >= G_STRESS
        print("    G6 stress %.1f%% Sharpe %.2f (>= %.1f)  %s" % (STRESS * 100, s["sharpe"], G_STRESS, "PASS" if g6 else "FAIL"))
        t_oos = tr[(tr["exit_ts"] >= OOS_A) & (tr["exit_ts"] <= OOS_B)]
        top = t_oos.groupby("ticker")["pnl"].sum().idxmax()
        cl, tl, _ = simulate(V, [u for u in UNIVERSE if u != top], 2, PRIMARY)
        l = metrics(cl, tl, OOS_A, OOS_B)
        g7 = l["sharpe"] >= G_CONC
        print("    G7 without top asset %s: Sharpe %.2f (>= %.1f)  %s" % (top, l["sharpe"], G_CONC, "PASS" if g7 else "FAIL"))
        passed = bool(g6 and g7)
    else:
        print("    G6, G7 not run (an earlier gate already failed)")
    print("  %s STAGE 1: %s" % (V, "PASS" if passed else "FAIL"))
    results[V] = {"oos": o, "is_sharpe": i["sharpe"], "y22_ret": y_ret, "y22_dd": y_dd, "passed": passed}
    if INFO:
        t_oos = tr[(tr["exit_ts"] >= OOS_A) & (tr["exit_ts"] <= OOS_B)] if len(tr) else tr
        print("  INFORMATIONAL:")
        if len(t_oos):
            print("    avg hold %.1f days" % (t_oos["exit_ts"] - t_oos["entry_ts"]).dt.days.mean())
            print("    OOS P&L by asset: " + ", ".join("%s %+.0f" % (k, v) for k, v in t_oos.groupby("ticker")["pnl"].sum().sort_values(ascending=False).items()))
        npo = npos[(npos.index >= OOS_A) & (npos.index <= OOS_B)]
        print("    exposure %.0f%% of days, avg positions %.2f" % ((npo > 0).mean() * 100, npo.mean()))
        r1 = curve[(curve.index >= OOS_A) & (curve.index <= OOS_B)].pct_change()
        r0 = c0[(c0.index >= OOS_A) & (c0.index <= OOS_B)].pct_change()
        print("    correlation of daily returns with breakout baseline: %.2f" % r1.corr(r0))
        c4, t4, _ = simulate(V, UNIVERSE, 4, PRIMARY)
        q = metrics(c4, t4, OOS_A, OOS_B)
        print("    4 slots: Sharpe %.2f | DD %.1f%% | trades %d (%.1f/yr)" % (q["sharpe"], q["dd"] * 100, q["n"], q["rate"]))

passers = [v for v, r in results.items() if r["passed"]]
print("\n  STAGE 1 PASSERS: %s" % (passers if passers else "NONE"))
print("  NEXT: %s\n" % ("holdout run (once) for passers" if passers else "log in DIPBUY_RESULTS.md; track closes"))
json.dump(results, open("dip_stage1_results.json", "w"), indent=2, default=str)
