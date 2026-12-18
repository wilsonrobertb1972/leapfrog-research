# Dip-buying research results (2026-12-18)

Criteria: DIPBUY_CRITERIA_v1.md (frozen, commit 6de534f). Engine: paper_trader_dip.py (commit 3caff31). Stage 0 PASS (Sharpe 1.42, 72 trades, DD -4.5%). OOS 2022-01-01 to 2025-05-31, primary cost 0.5%/side, 13 assets, 2 slots.

## Stage 1
V1 trend-filtered RSI(2): OOS Sharpe -1.65, DD -14.8%, PF 0.53, 222 trades (65.1/yr), P&L -$1,257. IS Sharpe -0.79. 2022: -4.4%, DD -4.6%. G1 FAIL, G2 FAIL, G3 FAIL, G4 PASS, G5 PASS, G8 FAIL. FAIL.
V2 capitulation: OOS Sharpe 0.52, DD -1.8%, PF 1.50, 70 trades (20.5/yr), P&L +$338. IS Sharpe -0.13. 2022: -0.2%, DD -1.8%. G1 FAIL, G2 PASS, G3 PASS, G4 FAIL, G5 PASS, G8 FAIL. FAIL.
V3 Bollinger lower band: OOS Sharpe -0.78, DD -9.8%, PF 0.61, 90 trades (26.4/yr), P&L -$661. IS Sharpe -1.09. 2022: -6.7%, DD -7.3%. G1 FAIL, G2 PASS, G3 FAIL, G4 FAIL, G5 FAIL, G8 FAIL. FAIL.
G6 and G7 not run for any variant (earlier gates failed).

## Informational (decides nothing)
4 slots: V1 Sharpe -1.41, DD -16.9%, 288 trades (84.4/yr); V2 Sharpe 0.55, DD -3.0%, 100 trades (29.3/yr); V3 Sharpe -0.78, DD -14.5%, 137 trades (40.2/yr).
Correlation of daily returns with breakout baseline: V1 0.11, V2 0.01, V3 0.04.

## Verdict
No variant passed Stage 1. Holdout (2025-06-01 to 2026-11-30) NOT run; its data was never loaded and remains unseen. Track closed under criteria v1. Failed variants are never re-tested. Any follow-up requires a new pre-registered document disclosing it was designed after seeing these results.
