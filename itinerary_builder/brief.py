"""The structured brief the model extracts from a free-text enquiry, checked with pydantic.

The model is asked for JSON in this shape:

    {"start_date": "2027-06-12", "end_date": "2027-06-19", "traveller_ages": [41, 39, 7],
     "budget_gbp": 3000, "island": null, "interests": ["beach"], "step_free": false}

Anything that does not fit (a missing date, an end before the start, no adult in the party)
is rejected here, in code, and the enquiry goes to the agent with the reasons. The model's
output is never trusted just because it parsed.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

INTERESTS = (
    "beach", "boat", "diving", "family", "food", "history", "nature", "walking", "watersports",
    "wine",
)
MAX_NIGHTS = 21
ADULT_AGE = 18
CHILD_AGE_LIMIT = 12  # 2 to 11 pay the child price where there is one
INFANT_AGE_LIMIT = 2  # under-2s go free on excursions
NO_ISLAND = {"", "none", "null", "any", "anywhere", "no preference", "unknown"}


class Brief(BaseModel):
    model_config = ConfigDict(extra="ignore")

    start_date: date
    end_date: date
    traveller_ages: list[Annotated[int, Field(ge=0, le=110)]] = Field(min_length=1, max_length=10)
    budget_gbp: int = Field(gt=0, le=200_000)
    island: str | None = None
    interests: list[str] = []
    step_free: bool = False

    @field_validator("budget_gbp", mode="before")
    @classmethod
    def _plain_number(cls, value):
        """Accept "£3,000" or "3000.00" as 3000; the rest of the checks still apply."""
        if isinstance(value, str):
            value = value.replace("£", "").replace(",", "").strip()
            if re.fullmatch(r"\d+(\.0+)?", value):
                return int(float(value))
        return value

    @field_validator("island", mode="before")
    @classmethod
    def _tidy_island(cls, value):
        if value is None:
            return None
        value = str(value).strip()
        return None if value.lower() in NO_ISLAND else value.title()

    @field_validator("interests", mode="before")
    @classmethod
    def _known_interests(cls, value):
        """Keep only interests the catalogue knows, once each, in alphabetical order."""
        if value is None:
            return []
        if isinstance(value, str):
            value = [value]
        return sorted({str(v).strip().lower() for v in value} & set(INTERESTS))

    @model_validator(mode="after")
    def _sensible_trip(self) -> Brief:
        if self.end_date <= self.start_date:
            raise ValueError("the end date must be after the start date")
        if self.nights > MAX_NIGHTS:
            raise ValueError(f"the trip is {self.nights} nights; the most this demo plans is "
                             f"{MAX_NIGHTS}")
        if not any(age >= ADULT_AGE for age in self.traveller_ages):
            raise ValueError(f"at least one traveller must be an adult ({ADULT_AGE} or over)")
        return self

    @property
    def nights(self) -> int:
        return (self.end_date - self.start_date).days

    @property
    def party_size(self) -> int:
        return len(self.traveller_ages)

    @property
    def budget_pence(self) -> int:
        return self.budget_gbp * 100

    @property
    def youngest(self) -> int:
        return min(self.traveller_ages)


def long_date(day: date) -> str:
    """date(2027, 7, 5) -> '5 July 2027'."""
    return f"{day.day} {day:%B %Y}"


@dataclass
class Extraction:
    """Either a valid brief, or the plain-English reasons the model's output was refused."""

    brief: Brief | None
    errors: list[str]
    raw: str


def _json_object(text: str) -> str:
    """The model sometimes wraps its JSON in prose or a code fence; take the outer object."""
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if start != -1 and end > start else text


def _explain(error: ValidationError) -> list[str]:
    """Turn pydantic's errors into short lines an agent can read, such as 'start date: missing'."""
    reasons = []
    for item in error.errors():
        field = " ".join(str(part) for part in item["loc"]).replace("_", " ") or "brief"
        if item.get("input", "") is None or item["type"] == "missing":
            message = "missing (the enquiry may not say)"
        else:
            message = item["msg"].removeprefix("Value error, ")
        reasons.append(f"{field}: {message}")
    return reasons


def parse_brief(text: str) -> Extraction:
    try:
        data = json.loads(_json_object(text))
    except json.JSONDecodeError:
        return Extraction(None, ["the model did not return JSON"], text)
    if not isinstance(data, dict):
        return Extraction(None, ["the model did not return a JSON object"], text)
    try:
        return Extraction(Brief.model_validate(data), [], text)
    except ValidationError as error:
        return Extraction(None, _explain(error), text)
