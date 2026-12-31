"""Builders for client records used across tests."""


def holding(**overrides):
    record = {"asset": "Index Fund", "class": "equity", "quantity": 10, "cost": 100,
              "price": 110, "currency": "INR"}
    return {**record, **overrides}


def txn(date, amount, category="food", description="x"):
    return {"date": date, "amount": amount, "currency": "INR",
            "category": category, "description": description}


def raw_client(**overrides):
    record = {"id": "T1", "name": "Test Person", "as_of": "2026-12-31", "base_currency": "INR",
              "country": "IND", "risk_profile": "balanced",
              "holdings": [holding(asset="Savings", **{"class": "cash"}, quantity=1000, cost=1, price=1),
                           holding()],
              "transactions": []}
    return {**record, **overrides}
