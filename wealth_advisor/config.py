"""Every anomaly threshold. Illustrative values, not regulatory guidance."""
from decimal import Decimal

OUTLIER_Z = Decimal("3.5")
OUTLIER_MEDIAN_MULTIPLE = 3  # used when most spends are identical
OUTLIER_MIN_MULTIPLE = 2  # very regular spending must also be at least double the typical amount
MIN_COMPARABLE = 5
RECURRING_TOLERANCE = Decimal("0.10")
RECURRING_MONTHS = 3
CONCENTRATION_PCT = 25
DRIFT_POINTS = 10
EQUITY_TARGET_PCT = {"conservative": 30, "balanced": 60, "aggressive": 80}
MIN_CASH_MONTHS = 3
LOSS_PCT = 20
