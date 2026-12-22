"""Pick, check and price a trip in plain code. No model is involved anywhere in this file.

Given a valid brief, the planner:

1. chooses the island: the one the customer named, or else the island whose excursions match
   the most of their interests (ties go to the first island alphabetically);
2. for each interest, picks the cheapest excursion on that island that is open on the trip
   dates, has room for the whole party, admits the youngest traveller, and is step-free if
   the party needs it;
3. picks the cheapest transfer that passes the same checks, for the arrival and the departure;
4. tries the eligible stays in order (most matching interests first, then cheapest) and keeps
   the first one that brings the whole trip within the budget.

If any step cannot be met, the planner returns conflicts: plain-English explanations for the
agent. It never swaps in a different island, drops an interest or bends a rule to make the
trip fit. Deciding what to offer instead is the agent's job, with the customer.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .brief import CHILD_AGE_LIMIT, INFANT_AGE_LIMIT, Brief, long_date
from .catalogue import Catalogue, Product
from .money import format_pence

TRANSFER_JOURNEYS = 2  # port to stay on arrival, stay to port on departure

CONFLICT_TITLES = {
    "unknown_island": "Island not in the catalogue",
    "not_offered": "Nothing in the catalogue for this interest",
    "min_age": "Below the minimum age",
    "closed_season": "Closed on these dates",
    "capacity": "Not enough room for the party",
    "step_free": "Not step-free",
    "budget_too_low": "Budget too low",
}


@dataclass
class Conflict:
    code: str
    message: str
    product_id: str = ""

    @property
    def title(self) -> str:
        return CONFLICT_TITLES[self.code]


@dataclass
class PlanLine:
    product: Product
    detail: str
    total_pence: int
    unit_prices: list[int]  # every per-unit price charged on this line, for the text check

    @property
    def product_id(self) -> str:
        return self.product.id


@dataclass
class Plan:
    """The result of planning: priced lines, or conflicts for the agent. Never both."""

    island: str = ""
    lines: list[PlanLine] = field(default_factory=list)
    conflicts: list[Conflict] = field(default_factory=list)
    checks: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.conflicts

    @property
    def total_pence(self) -> int:
        return sum(line.total_pence for line in self.lines)

    @property
    def product_ids(self) -> list[str]:
        return [line.product_id for line in self.lines]

    @property
    def conflict_codes(self) -> set[str]:
        return {c.code for c in self.conflicts}


def _problem(product: Product, brief: Brief) -> Conflict | None:
    """The first rule this product breaks for this brief, or None if it fits."""
    if not product.season.covers(brief.start_date, brief.end_date):
        return Conflict("closed_season", f"{product.name} ({product.id}) runs only from "
                        f"{product.season.describe()}, and the trip is "
                        f"{long_date(brief.start_date)} to {long_date(brief.end_date)}.",
                        product.id)
    if brief.youngest < product.min_age:
        return Conflict("min_age", f"{product.name} ({product.id}) has a minimum age of "
                        f"{product.min_age}; the youngest traveller is {brief.youngest}.",
                        product.id)
    if brief.step_free and not product.step_free:
        return Conflict("step_free", f"{product.name} ({product.id}) is not step-free, and the "
                        "party needs step-free access.", product.id)
    if product.kind == "stay":
        rooms = math.ceil(brief.party_size / product.capacity)
        if rooms > product.rooms_available:
            return Conflict("capacity", f"{product.name} ({product.id}) would need {rooms} "
                            f"rooms for {brief.party_size} people; it has "
                            f"{product.rooms_available}.", product.id)
    elif product.kind == "excursion" and brief.party_size > product.capacity:
        return Conflict("capacity", f"{product.name} ({product.id}) takes up to "
                        f"{product.capacity} people; the party is {brief.party_size}.",
                        product.id)
    return None


def _choose_island(brief: Brief, catalogue: Catalogue) -> str:
    """Most interests matched, then most matching excursions to choose from, then by name."""
    wanted = set(brief.interests)

    def score(island: str) -> tuple[int, int, str]:
        excursions = catalogue.on_island(island, "excursion")
        offered = {i for p in excursions for i in p.interests}
        choice = sum(bool(wanted & set(p.interests)) for p in excursions)
        return (-len(wanted & offered), -choice, island)

    return min(catalogue.islands, key=score)


def _count(number: int, word: str, plural: str = "") -> str:
    return f"{number} {word}" if number == 1 else f"{number} {plural or word + 's'}"


def price_excursion(product: Product, ages: list[int]) -> PlanLine:
    """Per person: under-2s free, 2 to 11 pay the child price if there is one, others full."""
    infants = [a for a in ages if a < INFANT_AGE_LIMIT]
    if product.child_price_pence is None:
        children: list[int] = []
        adults = [a for a in ages if a >= INFANT_AGE_LIMIT]
    else:
        children = [a for a in ages if INFANT_AGE_LIMIT <= a < CHILD_AGE_LIMIT]
        adults = [a for a in ages if a >= CHILD_AGE_LIMIT]
    parts, units = [], []
    total = len(adults) * product.price_pence
    if adults:
        people = _count(len(adults), "person", "people")
        parts.append(f"{people} × {format_pence(product.price_pence)}")
        units.append(product.price_pence)
    if children:
        parts.append(f"{_count(len(children), 'child', 'children')} × "
                     f"{format_pence(product.child_price_pence)}")
        total += len(children) * product.child_price_pence
        units.append(product.child_price_pence)
    if infants:
        parts.append(f"{_count(len(infants), 'infant')} under 2 free")
    return PlanLine(product, " + ".join(parts), total, units)


def price_transfer(product: Product, party_size: int) -> PlanLine:
    vehicles = math.ceil(party_size / product.capacity)
    total = vehicles * TRANSFER_JOURNEYS * product.price_pence
    return PlanLine(product, f"{_count(vehicles, 'vehicle')} × {TRANSFER_JOURNEYS} journeys × "
                    f"{format_pence(product.price_pence)}", total, [product.price_pence])


def price_stay(product: Product, party_size: int, nights: int) -> PlanLine:
    rooms = math.ceil(party_size / product.capacity)
    total = rooms * nights * product.price_pence
    return PlanLine(product, f"{_count(rooms, 'room')} × {_count(nights, 'night')} × "
                    f"{format_pence(product.price_pence)}", total, [product.price_pence])


def _cheapest(candidates: list[PlanLine]) -> PlanLine:
    return min(candidates, key=lambda line: (line.total_pence, line.product_id))


def plan_trip(brief: Brief, catalogue: Catalogue) -> Plan:
    if brief.island and brief.island not in catalogue.islands:
        return Plan(conflicts=[Conflict(
            "unknown_island", f"{brief.island} is not in the catalogue. The catalogue covers "
            f"{', '.join(catalogue.islands)}.")])
    island = brief.island or _choose_island(brief, catalogue)
    plan = Plan(island=island)
    plan.checks.append(f"Island: {island}" + (" (named by the customer)" if brief.island
                                              else " (best match for the interests)"))
    ages = brief.traveller_ages

    excursions: list[PlanLine] = []
    for interest in brief.interests:
        offered = [p for p in catalogue.on_island(island, "excursion") if interest in p.interests]
        if not offered:
            plan.conflicts.append(Conflict("not_offered", f"No excursion on {island} is listed "
                                           f"for '{interest}'."))
            continue
        problems = {p.id: _problem(p, brief) for p in offered}
        fitting = [price_excursion(p, ages) for p in offered if problems[p.id] is None]
        if not fitting:
            plan.conflicts.extend(problems.values())
            continue
        if any(line.product_id in {e.product_id for e in excursions} for line in fitting):
            plan.checks.append(f"Interest '{interest}': covered by an excursion already picked")
            continue
        pick = _cheapest(fitting)
        excursions.append(pick)
        plan.checks.append(f"Interest '{interest}': {pick.product.name} ({pick.product_id})")

    transfers = catalogue.on_island(island, "transfer")
    problems = {p.id: _problem(p, brief) for p in transfers}
    fitting_transfers = [price_transfer(p, brief.party_size) for p in transfers
                         if problems[p.id] is None]
    if not fitting_transfers:
        plan.conflicts.extend(problems.values())

    stays = catalogue.on_island(island, "stay")
    problems = {p.id: _problem(p, brief) for p in stays}
    fitting_stays = [price_stay(p, brief.party_size, brief.nights) for p in stays
                     if problems[p.id] is None]
    if not fitting_stays:
        plan.conflicts.extend(problems.values())

    if plan.conflicts:
        plan.conflicts = list({c.message: c for c in plan.conflicts}.values())  # once each
        return plan

    transfer = _cheapest(fitting_transfers)
    wanted = set(brief.interests)
    fitting_stays.sort(key=lambda line: (-len(wanted & set(line.product.interests)),
                                         line.total_pence, line.product_id))
    fixed = transfer.total_pence + sum(e.total_pence for e in excursions)
    for stay in fitting_stays:
        if stay.total_pence + fixed <= brief.budget_pence:
            plan.lines = [stay, transfer, *excursions]
            plan.checks.append(f"Budget: {format_pence(plan.total_pence)} of "
                               f"{format_pence(brief.budget_pence)}")
            return plan

    cheapest = min(s.total_pence for s in fitting_stays) + fixed
    plan.conflicts.append(Conflict(
        "budget_too_low", f"The cheapest trip that meets the brief on {island} costs "
        f"{format_pence(cheapest)}; the budget is {format_pence(brief.budget_pence)}, "
        f"{format_pence(cheapest - brief.budget_pence)} short."))
    return plan
