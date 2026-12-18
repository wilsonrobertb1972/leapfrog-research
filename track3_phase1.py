#!/usr/bin/env python3
"""track3_phase1.py - Phase 1 of TRACK3_EXPLORATION_CRITERIA_v1.md
(frozen at commit d693e8f). Runs ONCE.

It refuses to run if: the frozen doc or ranking engine/test changed, the
unit test fails, this file is not committed, or TRACK3_RESULTS.md exists.

Usage: python3 -u track3_phase1.py --info   guards + data check, NO analysis
       python3 -u track3_phase1.py          E1 + E2 + carry-forward rules

Reuses the real breakout code (paper_trader_dip.py, VARIANT "BRK", validated
in dip-buying Stage 0) via the same replay method as dip_research.py, and the
tested rank_engine.py. Data after 2021-12-31 is never loaded.
Choices the frozen doc left open are listed in INTERP below, were fixed
before any data was run, and are copied into TRACK3_RESULTS.md.
"""
import sys, io, json, bisect, tempfile, contextlib, importlib, hashlib, subprocess
from datetime import date as real_date
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
INFO = "--info" in sys.argv
RESULTS = HERE / "TRACK3_RESULTS.md"
RESULTS_JSON = HERE / "track3_phase1_results.json"

FROZEN_DOC_MD5 = "7c5ab1197293736aaf20d853779e859a"
ENGINE_MD5 = "c5c2c63b27984ad4077b0d8ef7ced2df"
TEST_MD5 = "58a88db97f4c8ca96beb9aa605d35827"

LOAD_START = "2017-01-01"
END_CRYPTO, END_EQUITY = "2022-01-01", "2022-01-01"
LAST_DAY = real_date(2021, 12, 31)
SIM_START = real_date(2018, 1, 1)
EX_A, EX_B = pd.Timestamp("2018-01-01"), pd.Timestamp("2021-12-31")
HA = (pd.Timestamp("2018-01-01"), pd.Timestamp("2019-12-31"))
HB = (pd.Timestamp("2020-01-01"), pd.Timestamp("2021-12-31"))
PRIMARY = 0.005
COMM = 1.0
LIVE = ["BTC-USD", "SOL-USD", "NVDA", "GLD"]
UNIVERSE = LIVE + ["ETH-USD", "XRP-USD", "ZEC-USD", "NEAR-USD", "DOGE-USD",
                   "ADA-USD", "LINK-USD", "UNI-USD", "LTC-USD"]
MIN_REMOVED = 8
R_SHARPE, R_DD = 0.8, -0.20

INTERP = [
    "J1 Data loaded from 2017-01-01 as lookback only (so the 200-day BTC "
    "average exists early in 2018). Simulation and scoring start 2018-01-01. "
    "End date 2022-01-01 for every asset; the loader treats it as exclusive, "
    "so the last bar is 2021-12-31. Disclosure: Binance includes the bar "
    "that opens on the end date in its response, so the loader receives "
    "one 2022-01-01 crypto bar and drops it; this script never sees or "
    "uses it. The script aborts if any bar after 2021-12-31 reaches it.",
    "J2 E1 replays paper_trader_dip.py (BRK) day by day from 2018-01-01, "
    "13 assets, 13 slots, 0.5% per side + $1, $10,000 start. History before "
    "2018 is visible to the engine as lookback.",
    "J3 Entry volatility = mean absolute close-to-close change over the 20 "
    "days ending at the signal-day close, divided by that close. Signal day = "
    "the asset's last bar before the entry day. Terciles = numpy percentiles "
    "(linear) at 33.33 and 66.67 over all E1 entries; 'low' = at or below "
    "the lower cutoff, 'high' = at or above the upper cutoff.",
    "J4 BTC regime on the signal-day date: BTC close vs the mean of the last "
    "200 BTC closes including that day. 'below_or_at' means close <= average. "
    "With fewer than 200 closes the regime is 'n/a' and F3 does not remove "
    "that trade.",
    "J5 Halves (Ha 2018-2019, Hb 2020-2021) are assigned by ENTRY date. P&L "
    "is the engine's net P&L in dollars. Mean P&L is per trade.",
    "J6 Hold-length buckets (calendar days): 1-5, 6-10, 11-20, 21-40, 41+.",
    "J7 Ranking half-returns: equity change between half boundaries (Ha from "
    "the first curve point). Ranking runs from 2018-01-01 for both R1 and R2, "
    "0.5% per side + $1, $10,000 start, 13 assets in universe order. "
    "rank_engine.py interpretations I1-I10 apply (Sunday rebalances, calendar "
    "day lookback, cash-capped buys).",
    "J8 If more than 3 candidates qualify, the doc ranks filters by a "
    "filtered live-four portfolio run, which needs an engine variant that "
    "does not exist yet. In that case this script stops and reports the "
    "qualifiers; the tie-break is then run mechanically before Phase 2.",
]

OUT = []
bars = dates = closes = None
pt = None
cur = {"D": None}


def say(s=""):
    print(s)
    OUT.append(str(s))


def md5(p):
    return hashlib.md5(Path(p).read_bytes()).hexdigest()


def git(*a):
    r = subprocess.run(["git", *a], cwd=HERE, capture_output=True, text=True)
    return r.stdout.strip()


# ------------------------------------------------------------- guards
def guards():
    assert md5(HERE / "TRACK3_EXPLORATION_CRITERIA_v1.md") == FROZEN_DOC_MD5, \
        "the frozen criteria doc has changed"
    assert md5(HERE / "rank_engine.py") == ENGINE_MD5, "rank_engine.py changed"
    assert md5(HERE / "test_rank_engine.py") == TEST_MD5, \
        "test_rank_engine.py changed"
    r = subprocess.run([sys.executable, "test_rank_engine.py"], cwd=HERE,
                       capture_output=True, text=True)
    assert r.returncode == 0 and "PASS" in r.stdout, \
        "ranking-engine unit test FAILED:\n" + r.stdout + r.stderr
    print("Guards OK: doc, engine, test unchanged; " + r.stdout.strip())
    if not INFO:
        if RESULTS.exists():
            raise SystemExit("TRACK3_RESULTS.md already exists: Phase 1 has "
                             "been run once. Refusing to run again.")
        dirty = git("status", "--porcelain", "--", "track3_phase1.py")
        if dirty:
            raise SystemExit("Commit track3_phase1.py before the real run "
                             "(git status says: %s)" % dirty)


# ------------------------------------------------------------- data setup
class FakeDate(real_date):
    _d = None

    @classmethod
    def today(cls):
        return cls._d


def fake_fetch_bars(symbol, info, limit=40):
    ds = dates[symbol]
    k = bisect.bisect_right(ds, cur["D"])
    if k == 0 or ds[k - 1] != cur["D"]:
        return []
    return bars[symbol][max(0, k - limit):k]


def setup():
    global bars, dates, closes, pt
    src = (HERE / "nvda_check.py").read_text()
    marker = "IS_START,  IS_END"
    assert marker in src, "marker not found in nvda_check.py"
    ns = {"__name__": "nvda_defs"}
    exec(compile(src.split(marker)[0], "nvda_defs", "exec"), ns)
    get_bars = ns["get_bars"]

    pt = importlib.import_module("paper_trader_dip")
    assert hasattr(pt, "run") and hasattr(pt, "fetch_bars") \
        and hasattr(pt, "VARIANT")

    bars, dates, closes = {}, {}, {}
    with contextlib.redirect_stdout(io.StringIO()):
        for t in UNIVERSE:
            end = END_CRYPTO if t.endswith("-USD") else END_EQUITY
            df = get_bars(t, LOAD_START, end)
            if df is None or len(df) == 0:
                raise SystemExit("no data returned for " + t)
            idx = pd.to_datetime(df.index)
            if idx.tz is not None:
                idx = idx.tz_convert(None)
            df = df.copy()
            df.index = idx
            bars[t] = [{"date": ts.date(), "open": float(r["open"]),
                        "high": float(r["high"]), "low": float(r["low"]),
                        "close": float(r["close"]),
                        "volume": float(r.get("volume", 0))}
                       for ts, r in df.iterrows()]
            dates[t] = [b["date"] for b in bars[t]]
            closes[t] = pd.Series(df["close"].values, index=idx)
    for t in UNIVERSE:
        last = dates[t][-1]
        assert last <= LAST_DAY, "%s has a bar after %s: %s" % (t, LAST_DAY, last)
        if t.endswith("-USD"):
            assert last == LAST_DAY, \
                "%s last bar is %s, expected %s" % (t, last, LAST_DAY)
        else:
            assert (LAST_DAY - last).days <= 4, \
                "%s last bar is %s, expected near %s" % (t, last, LAST_DAY)
    pt.fetch_bars, pt.notify, pt.date = fake_fetch_bars, (lambda m: None), FakeDate


def info():
    print("\nData check (nothing after %s is loaded):" % LAST_DAY)
    print("%-10s %-12s %-12s %6s %8s" % ("asset", "first", "last", "bars", "max_gap"))
    for t in UNIVERSE:
        ds = dates[t]
        gap = max((ds[i + 1] - ds[i]).days for i in range(len(ds) - 1))
        print("%-10s %-12s %-12s %6d %8d" % (t, ds[0], ds[-1], len(ds), gap))


# ------------------------------------------------------------- replay
def simulate(variant, tickers, slots, slip, sim_start=SIM_START):
    """Same replay as dip_research.simulate, except the replay starts on a
    calendar date (history before it is lookback) instead of skipping the
    first 26 bars."""
    pt.VARIANT = variant
    pt.TICKERS = {t: {"display": t,
                      "type": "crypto" if t.endswith("-USD") else "equity"}
                  for t in tickers}
    pt.MAX_POSITIONS, pt.SLIPPAGE = slots, slip
    union = sorted(set().union(*[set(dates[t]) for t in tickers]))
    union = [D for D in union if D >= sim_start]
    tmp = Path(tempfile.mkdtemp())
    pt.STATE_FILE, pt.LOG_FILE = tmp / "state.json", tmp / "log.csv"
    vals, idx, npos = [], [], []
    for D in union:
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
    """Verbatim from dip_research.py."""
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
            "pf": (gw / gl) if gl > 0 else (float("inf") if gw > 0 else 0.0),
            "pnl": gw - gl}


def fpf(x):
    return "inf" if x == float("inf") else "%.2f" % x


def half_ret(curve, a, b):
    before = curve[curve.index < a]
    e0 = float(before.iloc[-1]) if len(before) else float(curve.iloc[0])
    e1 = float(curve[curve.index <= b].iloc[-1])
    return e1 / e0 - 1.0


# ------------------------------------------------------------- E1 helpers
def ticker_col(tr):
    for c in ("ticker", "display", "symbol"):
        if c in tr.columns:
            return c
    raise SystemExit("cannot find the ticker column; columns = %s" % list(tr.columns))


def annotate(tr):
    """Add vol (ATR20/close at signal day), btc_regime, hold_days, half."""
    tc = ticker_col(tr)
    assert "reason" in tr.columns, "no reason column: %s" % list(tr.columns)
    btc = closes["BTC-USD"]
    vols, regs = [], []
    for _, r in tr.iterrows():
        sym, D = r[tc], r["entry_ts"].date()
        k = bisect.bisect_left(dates[sym], D)
        assert k < len(dates[sym]) and dates[sym][k] == D and k > 0, \
            "entry day %s has no bar for %s" % (D, sym)
        cl = closes[sym].values[:k]            # closes up to the signal day
        vols.append(float(np.abs(np.diff(cl[-21:])).mean() / cl[-1])
                    if len(cl) >= 21 else np.nan)
        sig = pd.Timestamp(dates[sym][k - 1])
        s = btc[btc.index <= sig].values
        if len(s) >= 200:
            regs.append("below_or_at" if s[-1] <= s[-200:].mean() else "above")
        else:
            regs.append("n/a")
    tr = tr.copy()
    tr["asset"] = tr[tc]
    tr["vol"] = vols
    tr["btc_regime"] = regs
    tr["hold_days"] = (tr["exit_ts"] - tr["entry_ts"]).dt.days
    tr["half"] = np.where(tr["entry_ts"] <= HA[1], "Ha", "Hb")
    return tr


def tercile_cutoffs(tr):
    v = tr["vol"].dropna().values
    lo, hi = np.percentile(v, [100.0 / 3, 200.0 / 3])
    return float(lo), float(hi)


def table(df, key):
    g = df.groupby(key, observed=True).agg(
        n=("pnl", "size"), pnl_sum=("pnl", "sum"), pnl_mean=("pnl", "mean"),
        win_rate=("pnl", lambda s: float((s > 0).mean())))
    return g.round(3).to_string()


def eval_filter(tr, mask):
    """Carry rule: removed trades have mean P&L < 0 in BOTH halves, with at
    least MIN_REMOVED removed trades in each half."""
    row, ok = {}, True
    for name, (a, b) in (("Ha", HA), ("Hb", HB)):
        sel = tr[mask & (tr["entry_ts"] >= a) & (tr["entry_ts"] <= b)]
        n = len(sel)
        m = float(sel["pnl"].mean()) if n else float("nan")
        row[name] = {"n_removed": n, "mean_pnl": m,
                     "sum_pnl": float(sel["pnl"].sum()) if n else 0.0}
        ok = ok and n >= MIN_REMOVED and m < 0
    return ok, row


# ------------------------------------------------------------- E2 helpers
def run_ranking(L):
    sys.path.insert(0, str(HERE))
    from rank_engine import run_rotation
    brs = {t: [(b["date"], b["open"], b["close"]) for b in bars[t]]
           for t in UNIVERSE}
    res = run_rotation(brs, L=L, start=SIM_START, end=LAST_DAY, slip=PRIMARY,
                       comm=COMM, equity0=10000.0, top_n=2)
    curve = pd.Series([e for _, e in res["curve"]],
                      index=pd.to_datetime([d for d, _ in res["curve"]]))
    tr = pd.DataFrame(res["trades"])
    if len(tr):
        tr["entry_ts"] = pd.to_datetime(tr["entry_date"])
        tr["exit_ts"] = pd.to_datetime(tr["exit_date"])
    return curve, tr, res


def eval_ranking(curve, tr):
    m = metrics(curve, tr, EX_A, EX_B)
    ra, rb = half_ret(curve, *HA), half_ret(curve, *HB)
    ok = m["sharpe"] >= R_SHARPE and m["dd"] >= R_DD and ra > 0 and rb > 0
    return ok, m, ra, rb


# ------------------------------------------------------------- results file
def write_results(summary, results):
    commit = git("log", "-1", "--format=%h", "--", "track3_phase1.py")
    head = [
        "# TRACK3_RESULTS.md - Phase 1 (EXPLORE 2018-2021)",
        "",
        "Frozen criteria: TRACK3_EXPLORATION_CRITERIA_v1.md, commit d693e8f.",
        "Ranking engine and test: commit 4bdf70b (42 checks).",
        "Phase 1 script: track3_phase1.py, commit %s." % (commit or "unknown"),
        "Phase 1 ran once. Phase 2 and Phase 3 have NOT been run.",
        "",
        "## Choices fixed before the run",
    ] + ["- " + s for s in INTERP] + ["", "## Output", "", "```"] + OUT + ["```", "",
        "## Phase 1 outcome", ""] + summary + [""]
    RESULTS.write_text("\n".join(head))
    RESULTS_JSON.write_text(json.dumps(results, indent=2, default=float))


# ------------------------------------------------------------- main
def main():
    guards()
    setup()
    if INFO:
        info()
        print("\n--info done. No analysis was run.")
        return

    say("TRACK3 PHASE 1 (EXPLORE %s to %s)" % (EX_A.date(), EX_B.date()))
    say("Data: %d assets, loaded %s to %s" % (len(UNIVERSE), LOAD_START, LAST_DAY))
    results = {}

    # ---------------- E1
    say("\n" + "=" * 78 + "\n  E1 DECOMPOSITION: BRK, 13 assets, 13 slots, 0.5%/side\n" + "=" * 78)
    curve, tr, npos = simulate("BRK", UNIVERSE, 13, PRIMARY)
    assert len(tr) > 0, "E1 produced no trades"
    tr = annotate(tr)
    tr = tr[(tr["entry_ts"] >= EX_A) & (tr["entry_ts"] <= EX_B)].copy()
    m1 = metrics(curve, tr, EX_A, EX_B)
    say("E1 overall (informational): Sharpe %.2f | DD %.1f%% | PF %s | trades %d | P&L $%.0f"
        % (m1["sharpe"], m1["dd"] * 100, fpf(m1["pf"]), m1["n"], m1["pnl"]))
    lo, hi = tercile_cutoffs(tr)
    say("Volatility tercile cutoffs (ATR20/close): lower %.5f | upper %.5f" % (lo, hi))
    tr["vol_bucket"] = np.where(tr["vol"] >= hi, "high",
                         np.where(tr["vol"] <= lo, "low", "mid"))
    tr.loc[tr["vol"].isna(), "vol_bucket"] = "n/a"
    tr["hold_bucket"] = pd.cut(tr["hold_days"], [-1, 5, 10, 20, 40, 10 ** 6],
                               labels=["1-5", "6-10", "11-20", "21-40", "41+"])
    for title, key in (("By asset", "asset"), ("By hold length (days)", "hold_bucket"),
                       ("By exit reason", "reason"),
                       ("By entry volatility tercile", "vol_bucket"),
                       ("By BTC regime on signal day", "btc_regime")):
        say("\n-- %s --" % title)
        say(table(tr, key))
    results["e1"] = {"overall": m1, "cutoffs": [lo, hi], "n_trades": int(len(tr))}

    say("\n-- Filter candidates (removed trades by half) --")
    masks = {
        "F1 skip upper-vol-tercile entries": tr["vol"] >= hi,
        "F2 skip lower-vol-tercile entries": tr["vol"] <= lo,
        "F3 skip entries when BTC <= SMA200": tr["btc_regime"] == "below_or_at",
    }
    carried, fres = [], {}
    for name, mask in masks.items():
        ok, row = eval_filter(tr, mask)
        fres[name[:2]] = {"carried": bool(ok), **row}
        say("%s | Ha: n=%d mean=%.2f sum=%.2f | Hb: n=%d mean=%.2f sum=%.2f | %s"
            % (name, row["Ha"]["n_removed"], row["Ha"]["mean_pnl"], row["Ha"]["sum_pnl"],
               row["Hb"]["n_removed"], row["Hb"]["mean_pnl"], row["Hb"]["sum_pnl"],
               "CARRIED" if ok else "not carried"))
        if ok:
            carried.append(name[:2])
    results["filters"] = fres

    # ---------------- E2
    say("\n" + "=" * 78 + "\n  E2 RANKING: top 2 with r>0, weekly (Sunday), 0.5%/side\n" + "=" * 78)
    rres, rsharpe = {}, {}
    for name, L in (("R1", 20), ("R2", 60)):
        c, t, res = run_ranking(L)
        ok, m, ra, rb = eval_ranking(c, t)
        say("%s (L=%d): Sharpe %.2f | DD %.1f%% | PF %s | round trips %d | Ha %+.1f%% | Hb %+.1f%% | %s"
            % (name, L, m["sharpe"], m["dd"] * 100, fpf(m["pf"]), m["n"],
               ra * 100, rb * 100, "CARRIED" if ok else "not carried"))
        rres[name] = {"carried": bool(ok), "L": L, "ret_Ha": ra, "ret_Hb": rb, **m}
        rsharpe[name] = m["sharpe"]
        if ok:
            carried.append(name)
    results["rankings"] = rres

    # ---------------- outcome
    summary = []
    say("\n" + "=" * 78 + "\n  PHASE 1 OUTCOME\n" + "=" * 78)
    say("Qualifying candidates: %s" % (carried if carried else "none"))
    if not carried:
        out = "Nothing qualified. Track 3 closes (doc section 9)."
    elif len(carried) <= 3:
        out = "Carried to Phase 2: %s." % ", ".join(carried)
    else:
        out = ("%d candidates qualified (%s); the doc allows 3. Tie-break "
               "needs filtered live-four EXPLORE runs (J8): STOP and report."
               % (len(carried), ", ".join(carried)))
    say(out)
    summary.append(out)
    results["carried"] = carried
    write_results(summary, results)
    say("\nWrote %s and %s" % (RESULTS.name, RESULTS_JSON.name))


if __name__ == "__main__":
    main()
