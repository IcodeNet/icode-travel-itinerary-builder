"""The tour operator's own catalogue: stays, transfers and excursions, loaded from JSON.

Each product is checked with pydantic as it loads, so a typo in the JSON (a price written as
"95.00" instead of 9500 pence, a season that ends before it starts) stops the demo at once
rather than producing a wrong quote later.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

DEFAULT_CATALOGUE = Path(__file__).resolve().parent.parent / "data" / "catalogue.json"


class Season(BaseModel):
    """The dates a product runs each year, as month-day strings such as "05-01"."""

    start: str = Field(pattern=r"^\d{2}-\d{2}$")
    end: str = Field(pattern=r"^\d{2}-\d{2}$")

    @model_validator(mode="after")
    def _start_before_end(self) -> Season:
        if self.start > self.end:
            raise ValueError("a season must start before it ends, within one year")
        return self

    def covers(self, first: date, last: date) -> bool:
        """True if every day from first to last falls inside the season."""
        if first.year != last.year:
            return False  # no product runs over New Year
        return self.start <= first.strftime("%m-%d") and last.strftime("%m-%d") <= self.end

    def describe(self) -> str:
        return f"{_day_month(self.start)} to {_day_month(self.end)}"


def _day_month(month_day: str) -> str:
    day = date(2000, int(month_day[:2]), int(month_day[3:]))
    return f"{day.day} {day:%B}"


class Product(BaseModel):
    id: str = Field(pattern=r"^(STAY|XFER|EXC)-\d{2}$")
    kind: Literal["stay", "transfer", "excursion"]
    name: str
    island: str
    price_pence: int = Field(gt=0, strict=True)
    child_price_pence: int | None = Field(default=None, gt=0, strict=True)
    price_basis: str
    capacity: int = Field(gt=0)
    rooms_available: int = Field(default=0, ge=0)
    min_age: int = Field(default=0, ge=0)
    step_free: bool
    interests: list[str] = []
    season: Season
    description: str


class Catalogue(BaseModel):
    operator: str
    note: str
    currency: Literal["GBP"]
    money_unit: Literal["pence"]
    child_ages: str
    products: list[Product]

    @model_validator(mode="after")
    def _unique_ids(self) -> Catalogue:
        ids = [p.id for p in self.products]
        if len(ids) != len(set(ids)):
            raise ValueError("product IDs must be unique")
        return self

    @property
    def islands(self) -> list[str]:
        return sorted({p.island for p in self.products})

    def by_id(self, product_id: str) -> Product:
        return next(p for p in self.products if p.id == product_id)

    def on_island(self, island: str, kind: str) -> list[Product]:
        return [p for p in self.products if p.island == island and p.kind == kind]


def load_catalogue(path: Path = DEFAULT_CATALOGUE) -> Catalogue:
    return Catalogue.model_validate(json.loads(Path(path).read_text(encoding="utf-8")))
