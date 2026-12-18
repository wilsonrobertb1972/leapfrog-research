# Research Track 2: Oversold-reversion ("dip-buying") criteria v1

Status: DRAFT. Becomes FROZEN only when committed. Date: 2026-12-18.
Never edited after commit. Results go in DIPBUY_RESULTS.md. New ideas need a new document.

## 1. Question
Does a daily-bar oversold-reversion strategy, run through the same cost model and slot rules as the live breakout paper trader, produce enough edge and enough trades to be worth paper-trading as a second, separate strategy?

## 2. Disclosure
- Designed 2026-12-18 after seeing: the breakout Stage B results, the Dec 2026 crypto sell-off, and NVDA's bounce from $125 to $149 (Nov 24 to Nov 30). The idea was prompted by that bounce.
- No dip-rule backtest result has been seen before this freeze.
- The 13-asset daily data (to 2025-05-31) was already fetched for breakout work. Breakout results are known; dip-rule results are not.
- Survivorship bias: the universe is today's liquid assets. Dip-buying is exposed to this more than breakout, because assets that crashed and never recovered are not in the sample. Gates cannot remove this. A pass is weaker evidence than it looks, and the forward paper gate is the real test.

## 3. Out of scope
News or LLM sentiment signals. They cannot be backtested without lookahead contamination and need a separate forward-only logger.

## 4. Universe (list order = signal priority, as in v2)
BTC-USD, SOL-USD, NVDA, GLD, ETH-USD, XRP-USD, ZEC-USD, NEAR-USD, DOGE-USD, ADA-USD, LINK-USD, UNI-USD, LTC-USD.

## 5. Common mechanics (identical to live paper_trader.py)
- Signal on a completed daily bar, fill at next open, slippage per side as in cost model below, $1 commission.
- Sizing: risk 0.25% of cash equity per trade; stop distance = 2.0 x ATR, where ATR = 20-day mean absolute close-to-close change (as implemented live). Hard stop = entry minus stop distance, same stop rule as live.
- Time stop: exit at next open after 10 bars held.
- Slots: 2 (primary). 4 is informational only.
- One position per asset. Re-entry allowed after exit.
- A signal needs its full lookback; no signals before that.
- Equities trade only on trading days, as live.

## 6. Variants (exactly three; no others, no parameter changes)
- V1 Trend-filtered RSI(2): enter when RSI(2) < 10 AND close > SMA(200). Exit when close > SMA(5), or time stop.
- V2 Capitulation, no trend filter: enter when close <= 0.75 x highest close of the prior 25 days AND RSI(14) < 30. Exit when close > SMA(10), or time stop.
- V3 Bollinger lower band: enter when close < SMA(20) - 2.5 x std(20) (sample std). Exit when close > SMA(20), or time stop.
RSI uses Wilder smoothing.

## 7. Cost model
Primary 0.5% per side plus $1. Stress 0.9% per side plus $1.

## 8. Periods
IS 2018-01-01 to 2021-12-31 (sanity only, nothing tuned to it). OOS 2022-01-01 to 2025-05-31. Holdout H 2025-06-01 to 2026-11-30, run once, only for variants that pass all Stage 1 gates.

## 9. Stage 0: engine validation (before any variant is run)
Run the breakout rules through the new engine on the live four, 2 slots, primary cost, OOS. It must reproduce the frozen baseline within tolerance: Sharpe 1.42 (+/- 0.05), trades 72 (+/- 2), max DD -4.5% (+/- 0.5 pts). If not, fix the engine and re-validate; no variant is run until this passes.

## 10. Stage 1 gates (per variant; ALL must pass; 13 assets, 2 slots, OOS, primary cost unless stated)
- G1 Sharpe >= 1.0 (annualized sqrt(365), mark-to-market daily).
- G2 Max drawdown no worse than -10%.
- G3 Profit factor >= 1.5.
- G4 OOS trades per year >= 40.
- G5 Calendar 2022: return >= -5% and max drawdown no worse than -12%.
- G6 Stress cost: Sharpe >= 0.6.
- G7 Concentration: removing the single asset with the largest OOS P&L, Sharpe >= 0.7.
- G8 IS Sharpe > 0.

## 11. Stage 2: holdout H (once, passers only)
Sharpe > 0.5, max drawdown no worse than -12%, profit factor > 1.2, at least 15 trades. No re-run.

## 12. Informational only (decide nothing)
4-slot results; correlation of daily returns with the breakout baseline; per-asset P&L; average hold; exposure %; cost drag.

## 13. Decision rules
- Variant passing Stage 1 and Stage 2 is eligible for a SEPARATE shadow paper trader with its own state and log. It never touches the live breakout traders and never counts toward their gate.
- If more than one passes, take the highest OOS Sharpe. The three-variant selection effect is acknowledged; the forward gate (30 closed trades) is the real test.
- Failing variants are logged in DIPBUY_RESULTS.md and never re-tested. Results are accepted as they land.
- Real money is out of scope until a separate forward gate is cleared.
