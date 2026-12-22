"""Money as whole pence. Every price in this demo is an integer number of pence, never a float,
so that adding up a trip can never produce a rounding error."""

from __future__ import annotations


def format_pence(pence: int) -> str:
    """1234567 -> '£12,345.67'. The one way prices are written everywhere in the demo."""
    pounds, rest = divmod(pence, 100)
    return f"£{pounds:,}.{rest:02d}"
