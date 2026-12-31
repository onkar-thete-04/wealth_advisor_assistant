# Advisory report: C002 Vikram Shah

Status: **ok**. As of: 2026-12-31. Currency: INR. Advice source: ai.

**A human advisor must review this before acting on it.**

## Recommendations

- **[high] Investigate the transaction of 450000.00 on 2026-12-18 that deviates sharply from the typical amount of 12650.00.** The amount is unusually high and may indicate error or fraud. F1
- **[high] Review the duplicate entries of -2499.00 on 2026-11-14 and correct any mistakes.** Duplicate negative transactions can distort the portfolio balance. F2
- **[high] Increase cash holdings to achieve at least 3 months of cash coverage.** Current cash coverage of 0.72 months is well below the minimum required for an emergency fund. F3
- **[medium] Rebalance equity holdings to reduce concentration below the 25% threshold per asset class.** Two equity positions at 38.19% and 39.75% exceed the concentration limit, raising portfolio risk. F4, F5
- **[medium] Assess the equity positions that have incurred a 40.00% loss and consider mitigation actions.** The loss exceeds the 20% loss threshold, indicating significant downside exposure. F6
- **[medium] Adjust the portfolio to bring equity allocation closer to the 30% target for a conservative risk profile.** Equity currently accounts for 83.03% of the portfolio, causing a substantial allocation drift. F7
- **[medium] Examine the spending increase to 513000.00 in 2026-12 versus income of 150000.00 and implement cash‑flow controls.** The monthly deficit indicates a negative cash flow that threatens liquidity. F8

## Findings

- F1 [high] Unusual spend of 450000.00 on 2026-12-18: Transfer to unrecognised account
- F2 [high] 2 identical transactions of -2499.00 on 2026-11-14: Streaming subscription
- F3 [high] Cash covers 0.72 months of spending
- F4 [medium] Single technology stock is 38.19% of the portfolio
- F5 [medium] US index ETF is 39.75% of the portfolio
- F6 [medium] Small cap stock is down 40.00% on its cost
- F7 [medium] Equity is 83.03% against a conservative target of 30%
- F8 [medium] In 2026-12 spending of 513000.00 exceeded income of 150000.00

## Metrics

| Metric | Value |
|---|---|
| portfolio_value | "2356768.15" |
| allocation_pct | {"cash": "4.24", "equity": "83.03", "debt": "12.73"} |
| unrealised_gain | "329882.90" |
| avg_monthly_income | "150000.00" |
| avg_monthly_spending | "138799.67" |
| savings_rate_pct | "7.47" |
| cash_months | "0.72" |
| cash_inflation_erosion | "2398.85" |
| partial | false |
| not_checked | [] |

## Changes since the last run

- previous_run_at: null
- new: ["unusual_transaction:2026-12-18:450000.00", "duplicate_transaction:2026-11-14:-2499.00", "low_emergency_fund:cash", "concentration:Single technology stock", "concentration:US index ETF", "large_loss:Small cap stock", "allocation_drift:equity", "negative_cash_flow:2026-12"]
- recurring: []
- resolved: []
- value_change: null

## Data sources

- client_data: local
- fx_rates: live
- inflation: live
