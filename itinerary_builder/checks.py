"""The post-check: after the model writes the proposal, plain code checks it against the plan.

The model is told the prices and products and told not to change them. This file does not
take its word for it. A proposal passes only if:

- every money amount in the text is one the priced plan contains (a unit price charged, a
  line total, the trip total) or the customer's own budget;
- no amount is in a currency other than pounds;
- the trip total appears;
- every product in the plan is tagged with its ID in square brackets, such as [STAY-02];
- every ID in square brackets belongs to the plan;
- no catalogue product or island outside the plan is named.

Anything else is an issue, and the proposal goes to the agent marked as rejected. What this
check cannot catch is a product the model invents in plain words, with no price and no ID,
such as "a free cookery lesson". That is one reason a person reads every proposal.
"""

from __future__ import annotations

import re

from .catalogue import Catalogue
from .money import format_pence
from .planner import Plan

POUNDS_SIGN = re.compile(r"£\s?(\d[\d,]*)(?:\.(\d{1,2}))?")
POUNDS_WORD = re.compile(r"\b(\d[\d,]*)(?:\.(\d{1,2}))?\s?(?:GBP|pounds?|quid)\b", re.IGNORECASE)
OTHER_CURRENCY = re.compile(r"[€$]|\b(?:EUR|euros?|USD|dollars?)\b", re.IGNORECASE)
PRODUCT_TAG = re.compile(r"\[([A-Z]+-\d{2})\]")


def _to_pence(pounds: str, pence: str | None) -> int:
    return int(pounds.replace(",", "")) * 100 + int((pence or "0").ljust(2, "0"))


def amounts_in(text: str) -> list[int]:
    """Every pounds amount in the text, in pence: '£1,015.00', '£95', '70 GBP', '12 pounds'."""
    found = [_to_pence(m.group(1), m.group(2)) for m in POUNDS_SIGN.finditer(text)]
    found += [_to_pence(m.group(1), m.group(2)) for m in POUNDS_WORD.finditer(text)]
    return found


def allowed_amounts(plan: Plan, budget_pence: int) -> set[int]:
    allowed = {plan.total_pence, budget_pence}
    for line in plan.lines:
        allowed.add(line.total_pence)
        allowed.update(line.unit_prices)
    return allowed


def check_proposal(text: str, plan: Plan, catalogue: Catalogue, budget_pence: int) -> list[str]:
    """Plain-English issues with the proposal text; an empty list means it matches the plan."""
    issues: list[str] = []
    allowed = allowed_amounts(plan, budget_pence)
    amounts = amounts_in(text)
    for amount in amounts:
        if amount not in allowed:
            issues.append(f"The price {format_pence(amount)} is not in the priced plan.")
    if plan.total_pence not in amounts:
        issues.append(f"The trip total, {format_pence(plan.total_pence)}, is not stated.")
    if OTHER_CURRENCY.search(text):
        issues.append("The text uses a currency other than pounds sterling.")

    in_plan = set(plan.product_ids)
    catalogue_ids = {p.id for p in catalogue.products}
    for tag in dict.fromkeys(PRODUCT_TAG.findall(text)):
        if tag in in_plan:
            continue
        if tag in catalogue_ids:
            issues.append(f"It names {catalogue.by_id(tag).name} ({tag}), which is not in the "
                          "priced plan.")
        else:
            issues.append(f"It cites {tag}, which is not a product in the catalogue.")
    for line in plan.lines:
        if f"[{line.product_id}]" not in text:
            issues.append(f"It leaves out {line.product.name} ({line.product_id}), or does not "
                          "tag it with its ID.")

    # Remove the plan's own product names first, so a shorter name inside one cannot match.
    rest = text.lower()
    for line in plan.lines:
        rest = rest.replace(line.product.name.lower(), " ")
    for product in catalogue.products:
        if product.id not in in_plan and re.search(rf"\b{re.escape(product.name.lower())}\b",
                                                   rest):
            issue = f"It names {product.name} ({product.id}), which is not in the priced plan."
            if issue not in issues:
                issues.append(issue)
    for island in catalogue.islands:
        if island != plan.island and re.search(rf"\b{island.lower()}\b", rest):
            issues.append(f"It mentions {island}, but the plan is for {plan.island}.")
    return issues
