# Advisory report: C002 Vikram Shah

Status: **ok**. As of: 2026-12-31. Currency: INR. Advice source: ai.

**A human advisor must review this before acting on it.**

## Recommendations

- **[high] Investigate the single unusually large spend and confirm its legitimacy.** Ensuring the transaction aligns with the client’s typical spending protects portfolio integrity. F1
  - F1: Unusual spend of 450000.00 on 2026-12-18: Transfer to unrecognised account
- **[high] Verify the duplicate entries recorded on the same day.** Correcting any double‑recorded amounts prevents inflation of expenses and preserves accurate cash flow. F2
  - F2: 2 identical transactions of -2499.00 on 2026-11-14: Streaming subscription
- **[high] Increase cash reserves to meet the minimum emergency‑fund horizon.** Adequate liquidity shields the client from unexpected cash shortfalls. F3
  - F3: Cash covers 1.57 months of spending
- **[medium] Reduce the concentration in the over‑weighted equity holding.** Diversifying below the concentration limit lowers portfolio risk. F4
  - F4: Single technology stock is 38.19% of the portfolio
- **[medium] Assess the equity position that is showing a substantial loss.** Evaluating whether to hold, reallocate, or dispose limits further downside exposure. F5
  - F5: Small cap stock is down 40.00% on its cost
- **[medium] Rebalance the portfolio toward the target equity allocation for a conservative profile.** Aligning the asset mix with the client’s risk tolerance ensures appropriate risk exposure. F6
  - F6: Equity is 83.03% against a conservative target of 30%
- **[medium] Adjust spending or seek additional income to eliminate the monthly cash deficit.** Maintaining positive cash flow is essential for financial stability. F7
  - F7: In 2026-12 spending of 513000.00 exceeded income of 150000.00

## Findings

- F1 [high] Unusual spend of 450000.00 on 2026-12-18: Transfer to unrecognised account
- F2 [high] 2 identical transactions of -2499.00 on 2026-11-14: Streaming subscription
- F3 [high] Cash covers 1.57 months of spending
- F4 [medium] Single technology stock is 38.19% of the portfolio
- F5 [medium] Small cap stock is down 40.00% on its cost
- F6 [medium] Equity is 83.03% against a conservative target of 30%
- F7 [medium] In 2026-12 spending of 513000.00 exceeded income of 150000.00

## Metrics

| Metric | Value |
|---|---|
| portfolio_value | "2356768.15" |
| allocation_pct | {"cash": "4.24", "equity": "83.03", "debt": "12.73"} |
| unrealised_gain | "329882.90" |
| avg_monthly_income | "150000.00" |
| avg_monthly_spending | "138799.67" |
| savings_rate_pct | "7.47" |
| typical_monthly_spending | "63750.00" |
| cash_months | "1.57" |
| cash_inflation_erosion | "2398.85" |
| partial | false |
| not_checked | \[\] |

## Changes since the last run

- previous_run_at: "2026-12-31T13:55:15"
- new: \[\]
- recurring: \["unusual_transaction:2026-12-18:-450000 INR", "duplicate_transaction:2026-11-14:-2499 INR", "low_emergency_fund:cash", "concentration:Single technology stock", "large_loss:Small cap stock", "allocation_drift:equity", "negative_cash_flow:latest_month"\]
- resolved: \[\]
- value_change: "0.00"

## Data sources

- client_data: local
- fx_rates: live (2026-12-30)
- inflation: live (2025)
