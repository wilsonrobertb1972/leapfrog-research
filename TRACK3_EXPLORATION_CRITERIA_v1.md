# Research Track 3: Budgeted exploration criteria v1

Status: DRAFT. Becomes FROZEN only when committed. Date: 2026-12-18.
Never edited after commit. Results go in TRACK3_RESULTS.md. Anything not listed here needs a new document.

## 1. Question
Can a small, fixed menu of well-known effects, explored only on early data, produce a rule that survives untouched later data, either as a filter that improves the live breakout strategy or as a second strategy?

## 2. Disclosure and limits
- Designed 2026-12-18 after seeing: the breakout results, the universe-expansion failure, and the dip-buying failure. Aggregate OOS (2022 to 2025-05) results for those strategies are known; no Track 3 result has been seen.
- The 2018-2021 window was also the in-sample period of earlier breakout research. It is the exploration window by design here, not a fresh one.
- Survivorship bias: the universe is today's liquid assets. Gates cannot remove it. A pass is weaker evidence than it looks and the forward paper gate remains the real test.
- Multiple testing: five candidate rules are examined. Phase 2 gates are set stricter to compensate.

## 3. Data partition (enforced in code: later data is never loaded early)
- EXPLORE: 2018-01-01 to 2021-12-31. Halves: Ha = 2018-2019, Hb = 2020-2021. Phase 1 scripts load data only up to 2021-12-31.
- TEST: 2022-01-01 to 2025-05-31. Used only in Phase 2, only for carried-forward candidates, once each.
- HOLDOUT: 2025-06-01 to 2026-11-30. Used only in Phase 3, only for Phase 2 survivors, once each. Its data is not loaded before then.

## 4. Universe and mechanics
Universe (list order = signal priority): BTC-USD, SOL-USD, NVDA, GLD, ETH-USD, XRP-USD, ZEC-USD, NEAR-USD, DOGE-USD, ADA-USD, LINK-USD, UNI-USD, LTC-USD.
Costs: primary 0.5% per side plus $1 per trade; stress 0.9% per side plus $1.
Breakout rules use paper_trader_dip.py with VARIANT "BRK" (validated in the dip-buying Stage 0, commit 3caff31). Sharpe is annualized sqrt(365) on a mark-to-market daily curve.

## 5. Phase 1: exploration menu (fixed; run once; no additions)
E1 Decomposition. Run BRK on the 13-asset universe with 13 slots (no slot rationing), primary cost, EXPLORE data. Report tables only: P&L and trade counts by asset, hold length, exit reason, entry volatility tercile (ATR20/close), and BTC regime (BTC close above/below its SMA200 on the signal day). Descriptive tables decide nothing except the three filter candidates below. Vol tercile cutoffs are computed once from EXPLORE entry trades and then frozen as constants.
  F1: skip entries when ATR20/close is at or above the upper tercile cutoff.
  F2: skip entries when ATR20/close is at or below the lower tercile cutoff.
  F3: skip entries when BTC close <= BTC SMA200 on the signal day (all assets).
E2 Ranking (rotation). Rebalance on dates with date.toordinal() % 7 == 0. At that day's close, for each asset with enough history compute r = close_t / close_(t-L) - 1. Hold the top 2 assets with r > 0, each sized at 50% of current equity (one qualifier: 50% in it, rest cash; none: all cash). Fill at the next day's open with costs on traded notional. Held assets that remain selected are not traded. No stops, no leverage.
  R1: L = 20 days. R2: L = 60 days.
The ranking engine must pass a hand-checked synthetic unit test before Phase 1 is run.

## 6. Carry-forward rules (mechanical)
- Filter F1/F2/F3 is carried forward only if the trades it would remove have mean P&L below zero in BOTH Ha and Hb, with at least 8 removed trades in each half.
- R1/R2 is carried forward only if EXPLORE Sharpe >= 0.8, EXPLORE max drawdown no worse than -20%, and net return > 0 in both Ha and Hb.
- At most 3 candidates go forward, ranked by EXPLORE Sharpe (filters: portfolio Sharpe of live four, 2 slots, with the filter on EXPLORE). Ties: smaller drawdown.
- Every table and candidate from Phase 1 is logged in TRACK3_RESULTS.md whether or not it moves forward.

## 7. Phase 2 gates (TEST; each carried candidate once; ALL must pass)
Filtered breakout (live four, 2 slots, primary cost; frozen baseline: Sharpe 1.42, DD -4.5%, 72 trades, 21.1/yr; stress Sharpe 0.97):
- H1 Sharpe >= 1.57. H2 max drawdown no worse than -5.0%. H3 trades/yr >= 18.
- H4 stress cost Sharpe >= 1.00. H5 removing the single largest-P&L asset, Sharpe >= 1.0.
Ranking (13 assets, primary cost unless stated):
- R-G1 Sharpe >= 1.0. R-G2 max drawdown no worse than -10%. R-G3 profit factor >= 1.5 (round-trip positions).
- R-G4 round trips per year >= 26. R-G5 calendar 2022: return >= -5% and drawdown no worse than -12%.
- R-G6 stress Sharpe >= 0.6. R-G7 removing the largest-P&L asset, Sharpe >= 0.7.
Informational only: correlation with the breakout baseline, per-asset P&L, 4-slot results.

## 8. Phase 3: holdout (once per Phase 2 survivor)
Filtered breakout: Sharpe >= the unfiltered baseline's Sharpe on the same holdout, drawdown no worse than the baseline's, at least 6 trades. Ranking: Sharpe > 0.5, drawdown no worse than -12%, profit factor > 1.2, at least 15 round trips.

## 9. Decision rules
- A survivor of Phases 2 and 3 becomes a SEPARATE shadow paper trader. The live breakout traders stay frozen until their own 30-closed-trade gate is cleared. Real money is out of scope.
- Failed candidates are logged and never re-tested. Results are accepted as they land.
- If nothing survives, the track closes. A later idea needs a new document that discloses it came after these results.
