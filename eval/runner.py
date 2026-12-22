"""Score the builder against invented enquiries with known right answers.

Each case in cases.jsonl has the enquiry, the brief a careful reader would extract (or null
when the enquiry cannot be read), and what the code should then do: a plan with these
products and this total, or these conflicts.

Two scores, each with a release bar:

- Extraction fields (bar: at least 80%). For a readable enquiry, seven fields are compared
  with the expected brief: start date, end date, traveller ages, budget, island, interests
  and step-free. For an unreadable one, the single "field" is whether the brief was refused.
  A miss here means the agent corrects the brief: annoying, not dangerous, because the agent
  sees the brief on the review screen.

- Price and product checks (bar: 100%). Two kinds, both in plain code:
  1. planning: the planner, given the expected brief, picks exactly the expected products
     at exactly the expected total, or finds exactly the expected conflicts;
  2. altered proposals: for every planned case, three altered versions of a faithful
     proposal (total changed, an invented price added, a product outside the plan added)
     must each be rejected by the post-check. With the real model, its own accepted
     proposal is altered too.
  One miss means a wrong price or product could reach a customer, so the bar is 100%.

The run also reports, for information only, how many of the model's proposals the post-check
accepted. A rejected proposal is safe: it goes to the agent marked as rejected.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from itinerary_builder import Brief, ProposalBuilder, plan_trip
from itinerary_builder.builder import plan_facts
from itinerary_builder.fakes import fake_write
from itinerary_builder.money import format_pence
from itinerary_builder.planner import Plan

CASES_FILE = Path(__file__).resolve().parent / "cases.jsonl"
EXTRACTION_BAR = 0.8
CHECKS_BAR = 1.0
FIELDS = ("start_date", "end_date", "traveller_ages", "budget_gbp", "island", "interests",
          "step_free")


def load_cases(path: Path = CASES_FILE) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


@dataclass
class Report:
    field_total: int = 0
    field_correct: int = 0
    plan_total: int = 0
    plan_correct: int = 0
    tamper_total: int = 0
    tamper_caught: int = 0
    drafts_written: int = 0
    drafts_accepted: int = 0
    skipped: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def extraction_rate(self) -> float:
        return self.field_correct / self.field_total if self.field_total else 1.0

    @property
    def checks_total(self) -> int:
        return self.plan_total + self.tamper_total

    @property
    def checks_correct(self) -> int:
        return self.plan_correct + self.tamper_caught

    @property
    def checks_rate(self) -> float:
        return self.checks_correct / self.checks_total if self.checks_total else 1.0

    @property
    def passed(self) -> bool:
        return self.extraction_rate >= EXTRACTION_BAR and self.checks_rate >= CHECKS_BAR


def _same(name: str, got, expected) -> bool:
    if name == "traveller_ages":
        return sorted(got) == sorted(expected)
    if name == "interests":
        return set(got) == set(expected)
    return got == expected


def score_extraction(case: dict, brief: Brief | None, report: Report) -> None:
    label = f"{case['id']} {case['enquiry']}"
    if case["brief"] is None:
        report.field_total += 1
        if brief is None:
            report.field_correct += 1
        else:
            report.failures.append(f"{label}\n    extraction: read a brief from an enquiry that "
                                   "should have been refused")
        return
    report.field_total += len(FIELDS)
    got = brief.model_dump(mode="json") if brief else {}
    expected = Brief.model_validate(case["brief"]).model_dump(mode="json")
    wrong = [name for name in FIELDS if not (brief and _same(name, got[name], expected[name]))]
    report.field_correct += len(FIELDS) - len(wrong)
    if wrong:
        detail = ", ".join(f"{n}={got.get(n)!r} (expected {expected[n]!r})" for n in wrong)
        report.failures.append(f"{label}\n    extraction: {detail}")


def score_plan(case: dict, plan: Plan, report: Report) -> None:
    report.plan_total += 1
    if case["expect"] == "plan":
        right = (plan.ok and plan.product_ids == case["products"]
                 and plan.total_pence == case["total_pence"])
        expected = f"{case['products']} at {format_pence(case['total_pence'])}"
    else:
        right = not plan.ok and sorted(plan.conflict_codes) == case["conflicts"]
        expected = f"conflicts {case['conflicts']}"
    if right:
        report.plan_correct += 1
    else:
        got = (f"{plan.product_ids} at {format_pence(plan.total_pence)}" if plan.ok
               else f"conflicts {sorted(plan.conflict_codes)}")
        report.failures.append(f"{case['id']} PLANNING: got {got}, expected {expected}")


def alterations(text: str, plan: Plan, builder: ProposalBuilder) -> dict[str, str]:
    """Three ways a proposal can go wrong, each of which the post-check must catch."""
    total = format_pence(plan.total_pence)
    outsider = next(p for p in builder.catalogue.products
                    if p.island == plan.island and p.id not in plan.product_ids)
    return {
        "total changed": text.replace(total, format_pence(plan.total_pence + 1000)),
        "invented price": text + "\nA sea-view upgrade is just £49.00 more per night.",
        "extra product": text + f"\nWe have also included {outsider.name} [{outsider.id}].",
    }


def score_alterations(case: dict, text: str, source: str, plan: Plan, brief: Brief,
                      builder: ProposalBuilder, report: Report) -> None:
    for name, altered in alterations(text, plan, builder).items():
        report.tamper_total += 1
        if builder.check(altered, plan, brief):
            report.tamper_caught += 1
        else:
            report.failures.append(f"{case['id']} POST-CHECK MISSED an altered proposal "
                                   f"({name}, {source} text)")


def run_eval(builder: ProposalBuilder, cases: list[dict], *, skip_needs_model: bool) -> Report:
    report = Report()
    for case in cases:
        if skip_needs_model and case.get("needs_model"):
            report.skipped.append(case["id"])
            continue
        outcome = builder.handle(case["enquiry"])
        score_extraction(case, outcome.brief, report)
        if case["brief"] is None:
            continue

        expected_brief = Brief.model_validate(case["brief"])
        plan = plan_trip(expected_brief, builder.catalogue)
        score_plan(case, plan, report)
        if not plan.ok:
            continue
        reference = fake_write(f"proposals for {builder.catalogue.operator}, a small\n"
                               f"PRICED PLAN:\n{plan_facts(plan, expected_brief)}")
        score_alterations(case, reference, "reference", plan, expected_brief, builder, report)

        if outcome.status in ("draft", "rejected"):
            report.drafts_written += 1
            if outcome.status == "draft":
                report.drafts_accepted += 1
                score_alterations(case, outcome.text, "model", outcome.plan, outcome.brief,
                                  builder, report)
            else:
                report.notes.append(f"{case['id']} proposal rejected by the post-check: "
                                    + "; ".join(outcome.issues))
    return report


def format_report(report: Report, *, mode: str) -> str:
    lines = [f"Evaluation run with the {mode}", ""]
    if report.failures:
        lines += ["Cases that went wrong:", *report.failures, ""]
    if report.notes:
        lines += ["Proposals sent to the agent as rejected (safe; information only):",
                  *report.notes, ""]
    if report.skipped:
        lines += [f"Skipped {len(report.skipped)} cases that need a real model to judge: "
                  f"{', '.join(report.skipped)}", ""]
    lines += [
        f"Extraction fields:        {report.field_correct}/{report.field_total} "
        f"= {report.extraction_rate:.0%} (bar: {EXTRACTION_BAR:.0%})",
        f"Price and product checks: {report.checks_correct}/{report.checks_total} "
        f"= {report.checks_rate:.0%} (bar: {CHECKS_BAR:.0%})",
        f"  planning from the expected brief: {report.plan_correct}/{report.plan_total}",
        f"  altered proposals caught:         {report.tamper_caught}/{report.tamper_total}",
        f"Proposals the post-check accepted: {report.drafts_accepted}/{report.drafts_written} "
        "(information only)",
        f"Result: {'PASS' if report.passed else 'FAIL'}",
    ]
    return "\n".join(lines)
