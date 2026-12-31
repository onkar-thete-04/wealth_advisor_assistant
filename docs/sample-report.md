# Advisory report: C002 Vikram Shah

Status: **ok**. As of: 2026-12-31. Currency: INR. Advice source: ai.

**A human advisor must review this before acting on it.**

## Recommendations

- **[high] Investigate the 450000.00 transaction dated 2026-12-18 for legitimacy** The transaction amount is far larger than the typical spending of 12650.00, triggering a high‑severity unusual transaction flag F1
- **[high] Review the duplicate -2499.00 entries on 2026-11-14 for possible error or fraud** Identical transactions on the same day were detected, meeting the high‑severity duplicate transaction rule F2
- **[high] Increase cash reserves to meet the minimum three‑month emergency fund requirement** Cash currently covers only 0.72 months of spending, which is below the required minimum F3
- **[medium] Diversify equity holdings to bring each below the 25% concentration limit** Equity holdings of 38.19% and 39.75% exceed the concentration threshold of 25% F4, F5
- **[medium] Consider rebalancing or disposing of the equity position that has incurred a 40.00% loss** The loss exceeds the acceptable loss threshold of 20% F6
- **[medium] Rebalance the portfolio to reduce equity allocation toward the conservative target of 30%** Equity currently represents 83.03% of the portfolio, far above the target for a conservative risk profile F7
- **[medium] Adjust spending or increase income to resolve the negative cash flow observed in December 2026** Spending of 513000.00 exceeds income of 150000.00, indicating a medium‑severity cash flow issue F8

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
| not_checked | \[\] |

## Changes since the last run

- previous_run_at: "2026-12-31T13:11:35"
- new: \[\]
- recurring: \["unusual_transaction:2026-12-18:-450000 INR", "duplicate_transaction:2026-11-14:-2499 INR", "low_emergency_fund:cash", "concentration:Single technology stock", "concentration:US index ETF", "large_loss:Small cap stock", "allocation_drift:equity", "negative_cash_flow:latest_month"\]
- resolved: \[\]
- value_change: "0.00"

## Data sources

- client_data: local
- fx_rates: live
- inflation: live
