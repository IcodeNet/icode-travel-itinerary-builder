"""A stand-in for the real model, so tests and CI run offline, at no cost, with no Ollama.

RuleBasedFakeChatModel answers the two prompts the pipeline sends:

- the extraction prompt: it reads the enquiry with simple patterns (dates such as
  "12 to 19 June 2027", ages such as "aged 7" or "(41 and 39)", a "£" budget, keywords for
  interests and step-free needs) and returns the brief as JSON;
- the writing prompt: it copies each line of the priced plan into a plain template.

It is deliberately simple. It shows the plumbing works and that the code checks catch what
they should; it says nothing about how well a real model reads enquiries or writes.
"""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september",
     "october", "november", "december"], start=1)}
MONTH = r"(january|february|march|april|may|june|july|august|september|october|november|december)"
DAY = r"(\d{1,2})(?:st|nd|rd|th)?"
NUMBER_WORDS = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
                "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
                "thirteen": 13, "fourteen": 14, "fifteen": 15, "twenty": 20, "twenty-one": 21}
ISLANDS = ("Kyranos", "Melidra", "Pelora")

KEYWORDS = {
    "beach": ["beach", "sand", "sunbed", "swim"],
    "boat": ["boat", "sailing", "sail ", "cruise"],
    "diving": ["dive", "diving", "scuba"],
    "family": ["family-friendly", "family friendly"],
    "food": ["food", "cooking", "cookery", "cuisine", "foodie"],
    "history": ["history", "historic", "ancient", "museum", "ruins"],
    "nature": ["nature", "stargazing", "stars", "wildlife"],
    "walking": ["walk", "hike", "hiking", "trek"],
    "watersports": ["kayak", "paddle", "watersports"],
    "wine": ["wine", "vineyard"],
}
STEP_FREE = ["wheelchair", "step-free", "step free", "no steps", "stairs", "mobility scooter",
             "walking frame"]


def _date(day: str, month: str, year: str) -> date | None:
    try:
        return date(int(year), MONTHS[month], int(day))
    except ValueError:
        return None


def _dates(text: str) -> tuple[date | None, date | None]:
    t = text.lower()
    m = re.search(rf"{DAY}\s+{MONTH}\s*(?:-|–|to|until)\s*{DAY}\s+{MONTH},?\s+(\d{{4}})", t)
    if m:
        return _date(m[1], m[2], m[5]), _date(m[3], m[4], m[5])
    m = re.search(rf"{DAY}\s*(?:-|–|to|until)\s*{DAY}\s+{MONTH},?\s+(\d{{4}})", t)
    if m:
        return _date(m[1], m[3], m[4]), _date(m[2], m[3], m[4])
    full = re.findall(rf"{DAY}\s+{MONTH},?\s+(\d{{4}})", t)
    if len(full) >= 2:
        return _date(*full[0]), _date(*full[1])
    if len(full) == 1:
        start = _date(*full[0])
        words = "|".join(NUMBER_WORDS)
        m = re.search(rf"\b(\d+|{words})\s+(nights?|weeks?)\b|\b(fortnight)\b", t)
        if start and m and m[3]:
            return start, start + timedelta(days=14)
        if start and m:
            count = int(m[1]) if m[1].isdigit() else NUMBER_WORDS[m[1]]
            nights = count * 7 if m[2].startswith("week") else count
            return start, start + timedelta(days=nights)
        return start, None
    return None, None


AGE_PATTERNS = [
    re.compile(r"\b(\d{1,2})\s*months?\s*old\b"),               # "10 months old" -> 0
    re.compile(r"\(([\d\s,&a-z-]*\d[\d\s,&a-z-]*)\)"),  # "(41 and 39)", "(37 and a 6-year-old)"
    re.compile(r"\bwe are (\d{1,3}(?:\s*(?:,|and|&)\s*\d{1,3})+)"),  # "we are 61 and 63"
    re.compile(r"\bages?d?\s+(\d{1,3}(?:\s*(?:,|and|&)\s*\d{1,3})*)"),   # "aged 7", "ages 9 and 12"
    re.compile(r"\b(\d{1,3})[- ]year[- ]olds?\b"),              # "a 9-year-old"
]


def _ages(text: str) -> list[int]:
    t = text.lower()
    found: list[tuple[int, list[int]]] = []
    taken: list[range] = []
    for index, pattern in enumerate(AGE_PATTERNS):
        for m in pattern.finditer(t):
            span = range(m.start(), m.end())
            if any(span.start in r or r.start in span for r in taken):
                continue
            taken.append(span)
            numbers = [0] if index == 0 else [int(n) for n in re.findall(r"\d+", m[1])]
            if m.group(0).endswith("year-olds") and "twin" in t[max(0, m.start() - 15):m.start()]:
                numbers = numbers * 2
            found.append((m.start(), numbers))
    return [age for _, numbers in sorted(found) for age in numbers]


def _budget(text: str) -> int | None:
    m = re.search(r"£\s?(\d[\d,]*)(k)?\b", text, re.IGNORECASE)
    if not m:
        return None
    value = int(m[1].replace(",", ""))
    return value * 1000 if m[2] else value


def _island(text: str) -> str | None:
    for island in ISLANDS:
        if island.lower() in text.lower():
            return island
    m = re.search(r"\bisland of ([A-Z][a-z]+)", text)
    return m[1] if m else None


def fake_extract(enquiry: str) -> dict:
    start, end = _dates(enquiry)
    lowered = enquiry.lower()
    step_free = any(word in lowered for word in STEP_FREE)
    for phrase in ("walking frame", "walking stick", "short walk", "walk from"):
        lowered = lowered.replace(phrase, " ")
    interests = [name for name, words in KEYWORDS.items() if any(w in lowered for w in words)]
    return {
        "start_date": start.isoformat() if start else None,
        "end_date": end.isoformat() if end else None,
        "traveller_ages": _ages(enquiry),
        "budget_gbp": _budget(enquiry),
        "island": _island(enquiry),
        "interests": interests,
        "step_free": step_free,
    }


PLAN_LINE = re.compile(
    r"^- \[([A-Z]+-\d{2})\] (.+?) \((stay|transfer|excursion)\): .*= (£[\d,.]+)$", re.MULTILINE
)


def fake_write(prompt: str) -> str:
    operator = re.search(r"proposals for (.+?), a small", prompt)
    total = re.search(r"^TOTAL: (£[\d,.]+)$", prompt, re.MULTILINE)
    trip = re.search(r"^Trip: (.+?), \d+ nights", prompt, re.MULTILINE)
    dates = trip[1] if trip else "your trip"
    lines = ["Dear traveller,", "",
             f"Thank you for your enquiry. Here is our proposal for {dates}.", ""]
    for product_id, name, kind, price in PLAN_LINE.findall(prompt):
        lines.append(f"- {name} [{product_id}], {kind}: {price}")
    lines += ["", f"The total for the trip is {total[1] if total else ''}.",
              "Your travel agent will confirm availability before you book.", "",
              "Kind regards,", operator[1] if operator else ""]
    return "\n".join(lines)


class RuleBasedFakeChatModel(BaseChatModel):
    """Answers the extraction prompt with fake_extract and the writing prompt with fake_write."""

    @property
    def _llm_type(self) -> str:
        return "rule-based-fake"

    def _generate(
        self, messages: list[BaseMessage], stop: list[str] | None = None, **kwargs: Any
    ) -> ChatResult:
        prompt = "\n".join(str(m.content) for m in messages)
        if "ENQUIRY:\n" in prompt and "PRICED PLAN:" not in prompt:
            text = json.dumps(fake_extract(prompt.split("ENQUIRY:\n", 1)[1]))
        else:
            text = fake_write(prompt)
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])
