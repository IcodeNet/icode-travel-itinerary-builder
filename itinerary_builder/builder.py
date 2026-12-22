"""The proposal pipeline: extract, plan, write, check. Nothing here sends anything.

    customer enquiry (pasted by a travel agent)
      -> 1. the model extracts a brief as JSON; pydantic checks it -> "unreadable" if it fails
      -> 2. plain code picks, checks and prices the trip           -> "conflict" if a rule fails
      -> 3. the model writes the proposal around the fixed plan
      -> 4. plain code checks every price and product in the text  -> "rejected" if any differ
      -> a proposal for the agent to review, edit and send themselves

Whatever the result, it goes to the agent. The model never sees the catalogue, only the
products the code has already picked and priced.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from .brief import INTERESTS, Brief, Extraction, long_date, parse_brief
from .catalogue import Catalogue
from .checks import check_proposal
from .money import format_pence
from .planner import Plan, plan_trip

EXTRACT_SYSTEM = """You read holiday enquiries for a tour operator and return ONLY a JSON object.

The JSON object has exactly these keys:
- "start_date": the first day of the trip as YYYY-MM-DD, or null if the enquiry gives no date
  or no year
- "end_date": the last day as YYYY-MM-DD (a week from 12 June 2027 ends on 2027-06-19), or null
- "traveller_ages": a list with one whole-number age per traveller; a baby under one is 0
- "budget_gbp": the whole trip budget in pounds, as a whole number, or null
- "island": the island the customer names, or null if they do not name one
- "interests": a list using only these words: {interests}. Use "family" only when they
  ask for family-friendly activities, not just because they travel as a family
- "step_free": true if anyone needs step-free access, uses a wheelchair or cannot manage
  stairs; otherwise false

Do not guess. Do not add keys. Do not write anything before or after the JSON."""

EXTRACT_HUMAN = "ENQUIRY:\n{enquiry}"

WRITE_SYSTEM = """You write holiday proposals for {operator}, a small tour operator.
A travel agent reads and edits every proposal before it goes to the customer.

The PRICED PLAN below is fixed. Rules:
- Mention every product in the plan once, by its name followed by its ID in square
  brackets, for example: Sandbar Apartments [STAY-02].
- Use only the prices in the plan, written exactly as shown, such as £1,015.00.
- State the trip total exactly as shown.
- Do not add, remove or swap any product, and do not mention any other product, island,
  price, discount or offer.
- Write in British English: a short greeting, one short paragraph per product, the total,
  and a line saying the agent will confirm availability. Sign off as "{operator}"."""

WRITE_HUMAN = """PRICED PLAN:
{plan}

CUSTOMER ENQUIRY (for tone only; the facts come from the plan):
{enquiry}"""


def plan_facts(plan: Plan, brief: Brief) -> str:
    """The plan as fixed lines of text: the only facts the model is given."""
    lines = [
        f"Trip: {long_date(brief.start_date)} to {long_date(brief.end_date)}, "
        f"{brief.nights} nights, {brief.party_size} travellers "
        f"(ages {', '.join(str(a) for a in brief.traveller_ages)}), island {plan.island}",
    ]
    for line in plan.lines:
        lines.append(f"- [{line.product_id}] {line.product.name} ({line.product.kind}): "
                     f"{line.product.description} {line.detail} = "
                     f"{format_pence(line.total_pence)}")
    lines.append(f"TOTAL: {format_pence(plan.total_pence)}")
    return "\n".join(lines)


Status = Literal["unreadable", "conflict", "rejected", "draft"]


@dataclass
class Outcome:
    """What the review screen shows. Every outcome goes to the agent; none is sent."""

    enquiry: str
    status: Status
    extraction: Extraction
    plan: Plan | None = None
    text: str = ""
    issues: list[str] = field(default_factory=list)

    @property
    def brief(self) -> Brief | None:
        return self.extraction.brief


class ProposalBuilder:
    def __init__(self, catalogue: Catalogue, extract_llm: BaseChatModel,
                 write_llm: BaseChatModel) -> None:
        self.catalogue = catalogue
        self.extract_chain = (
            ChatPromptTemplate.from_messages([("system", EXTRACT_SYSTEM),
                                              ("human", EXTRACT_HUMAN)])
            | extract_llm | StrOutputParser()
        )
        self.write_chain = (
            ChatPromptTemplate.from_messages([("system", WRITE_SYSTEM), ("human", WRITE_HUMAN)])
            | write_llm | StrOutputParser()
        )

    def extract(self, enquiry: str) -> Extraction:
        raw = self.extract_chain.invoke({"enquiry": enquiry, "interests": ", ".join(INTERESTS)})
        return parse_brief(raw)

    def plan(self, brief: Brief) -> Plan:
        return plan_trip(brief, self.catalogue)

    def check(self, text: str, plan: Plan, brief: Brief) -> list[str]:
        return check_proposal(text, plan, self.catalogue, brief.budget_pence)

    def handle(self, enquiry: str) -> Outcome:
        extraction = self.extract(enquiry)
        if extraction.brief is None:
            return Outcome(enquiry, "unreadable", extraction)
        brief = extraction.brief
        plan = self.plan(brief)
        if not plan.ok:
            return Outcome(enquiry, "conflict", extraction, plan)
        text = self.write_chain.invoke({
            "operator": self.catalogue.operator, "plan": plan_facts(plan, brief),
            "enquiry": enquiry,
        }).strip()
        issues = self.check(text, plan, brief)
        return Outcome(enquiry, "rejected" if issues else "draft", extraction, plan, text, issues)
