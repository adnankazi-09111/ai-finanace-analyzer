"""Multi-currency FX reference rates & conversion utilities."""

from typing import Dict

# Indicative FX units per 1 USD
FX_RATES_PER_USD: Dict[str, float] = {
    "USD": 1.00,
    "INR": 84.50,
    "EUR": 0.92,
    "GBP": 0.79,
    "CAD": 1.39,
    "AUD": 1.54,
    "JPY": 154.00,
}

CURRENCY_SYMBOLS: Dict[str, str] = {
    "USD": "$",
    "INR": "₹",
    "EUR": "€",
    "GBP": "£",
    "CAD": "C$",
    "AUD": "A$",
    "JPY": "¥",
}


def is_supported_currency(code: str) -> bool:
    return bool(code and code.strip().upper() in FX_RATES_PER_USD)


def convert_amount(amount: float, from_currency: str, to_currency: str) -> float:
    """Converts amount from `from_currency` to `to_currency` using USD pivot."""
    src = (from_currency or "USD").strip().upper()
    dst = (to_currency or "USD").strip().upper()
    if src == dst or src not in FX_RATES_PER_USD or dst not in FX_RATES_PER_USD:
        return round(float(amount), 2)

    usd_val = float(amount) / FX_RATES_PER_USD[src]
    return round(usd_val * FX_RATES_PER_USD[dst], 2)


def get_currency_catalog() -> dict:
    return {
        "base": "USD",
        "rates": FX_RATES_PER_USD,
        "symbols": CURRENCY_SYMBOLS,
        "supported": list(FX_RATES_PER_USD.keys()),
    }
