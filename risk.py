"""Risk math only. This module never submits or executes an order."""
from __future__ import annotations


def position_size(capital: float, risk_percent: float, entry_price: float,
                  stop_price: float, max_risk_percent: float = 1.0) -> dict:
    values = (capital, risk_percent, entry_price, stop_price, max_risk_percent)
    if any(v <= 0 for v in values):
        raise ValueError("All inputs must be greater than zero")
    if risk_percent > max_risk_percent or max_risk_percent > 1.0:
        raise ValueError(f"Risk must not exceed configured ceiling ({max_risk_percent:.2f}%)")
    distance = abs(entry_price - stop_price)
    if distance <= 0:
        raise ValueError("Entry and stop prices must be different")
    risk_amount = capital * risk_percent / 100
    units = risk_amount / distance
    notional = units * entry_price
    return {
        "risk_amount": risk_amount,
        "risk_percent": risk_percent,
        "price_distance": distance,
        "units": units,
        "notional": notional,
        "capital": capital,
    }
