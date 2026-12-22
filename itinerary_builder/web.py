"""A small review screen for travel agents. Run: python -m itinerary_builder.web (--fake: no Ollama)

The agent pastes an enquiry and sees, in order: the brief the model read, the checks and
the priced plan worked out in code, and the proposal text with the result of the post-check.
The agent edits and approves the text, or rejects it. Approving does not send anything: the
agent copies the approved text into their own email system.

When the agent approves, the screen prices the trip again from the catalogue and runs the
post-check on the edited text, so an edit that changes a price or adds a product is caught
too. The screen keeps a short decision log in memory only (time, decision, product IDs and
total), with no enquiry text, names or ages.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from html import escape

from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse

from .brief import Brief, long_date
from .builder import Outcome, ProposalBuilder
from .money import format_pence
from .planner import Plan

STYLE = """
body { font-family: system-ui, sans-serif; max-width: 56rem; margin: 2rem auto; padding: 0 1rem;
       color: #1d2733; line-height: 1.5; }
textarea { width: 100%; font: inherit; padding: .5rem; }
button { font: inherit; padding: .4rem 1rem; margin-right: .5rem; cursor: pointer; }
.box { border: 1px solid #c8d1dc; border-radius: 6px; padding: 1rem; margin: 1rem 0; }
.warn { border-color: #b4532a; background: #fff6f1; }
.ok { border-color: #2f7a4b; background: #f2faf5; }
.note { font-size: .9rem; color: #4a5866; }
table { border-collapse: collapse; font-size: .9rem; width: 100%; }
td, th { border: 1px solid #c8d1dc; padding: .25rem .5rem; text-align: left; }
td.money { text-align: right; white-space: nowrap; }
"""

NO_SEND = (
    "This screen never sends anything. An agent reviews every proposal, edits it if needed, "
    "and copies an approved proposal into their own email system."
)


def _page(body: str) -> HTMLResponse:
    return HTMLResponse(
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<title>Little Meltemi Holidays - proposal builder</title>"
        f"<style>{STYLE}</style></head><body>"
        "<h1>Little Meltemi Holidays - proposal builder</h1>"
        f"<p class='note'>Demo with a fictional tour operator. {NO_SEND}</p>{body}</body></html>"
    )


def _brief_box(brief: Brief) -> str:
    rows = [
        ("Dates", f"{long_date(brief.start_date)} to {long_date(brief.end_date)} "
                  f"({brief.nights} nights)"),
        ("Travellers", f"{brief.party_size} (ages {', '.join(map(str, brief.traveller_ages))})"),
        ("Budget", format_pence(brief.budget_pence)),
        ("Island", brief.island or "no preference"),
        ("Interests", ", ".join(brief.interests) or "none given"),
        ("Step-free access needed", "yes" if brief.step_free else "no"),
    ]
    cells = "".join(f"<tr><th>{escape(k)}</th><td>{escape(v)}</td></tr>" for k, v in rows)
    return ("<div class='box'><h2>1. The brief the model read</h2>"
            "<p class='note'>Check it against the enquiry. If it is wrong, the plan is wrong."
            f"</p><table>{cells}</table></div>")


def _plan_box(plan: Plan) -> str:
    checks = "".join(f"<li>{escape(c)}</li>" for c in plan.checks)
    rows = "".join(
        f"<tr><td>{escape(line.product_id)}</td><td>{escape(line.product.name)}</td>"
        f"<td>{escape(line.product.kind)}</td><td>{escape(line.detail)}</td>"
        f"<td class='money'>{format_pence(line.total_pence)}</td></tr>"
        for line in plan.lines
    )
    return (
        "<div class='box'><h2>2. The priced plan, worked out in code</h2>"
        f"<ul>{checks}</ul><table><tr><th>ID</th><th>Product</th><th>Type</th>"
        f"<th>How it is priced</th><th>Price</th></tr>{rows}<tr><th colspan='4'>Total</th>"
        f"<th class='money'>{format_pence(plan.total_pence)}</th></tr></table></div>"
    )


def _conflict_box(plan: Plan) -> str:
    items = "".join(f"<li><strong>{escape(c.title)}.</strong> {escape(c.message)}</li>"
                    for c in plan.conflicts)
    return (
        "<div class='box warn'><h2>2. Conflicts: no proposal has been written</h2>"
        f"<ul>{items}</ul><p>The code does not choose an alternative. Please talk to the "
        "customer about what to change, then paste the updated enquiry.</p></div>"
    )


def _review_form(brief: Brief, text: str, issues: list[str], original: str) -> str:
    if issues:
        found = "".join(f"<li>{escape(i)}</li>" for i in issues)
        banner = (
            "<div class='box warn'><strong>Rejected by the post-check.</strong> The text does "
            "not match the priced plan:<ul>" + found + "</ul>Correct it below so that every "
            "price and product matches the plan, or write the proposal yourself.</div>"
        )
    else:
        banner = ("<div class='box ok'>The post-check passed: every price and product in the "
                  "text matches the priced plan. Read it before you approve it.</div>")
    brief_json = json.dumps(brief.model_dump(mode="json"))
    return (
        "<form method='post' action='/review' class='box'>"
        "<h2>3. The proposal - review it before you use it</h2>" + banner +
        f"<textarea name='text' rows='16'>{escape(text)}</textarea>"
        f"<input type='hidden' name='original' value='{escape(original)}'>"
        f"<input type='hidden' name='brief' value='{escape(brief_json)}'>"
        "<p><button name='decision' value='approve'>Approve (with any edits above)</button>"
        "<button name='decision' value='reject'>Reject</button></p></form>"
    )


def create_app(builder: ProposalBuilder) -> FastAPI:
    app = FastAPI(title="Holiday itinerary proposal builder")
    app.state.decisions = []  # metadata only: time, decision, product IDs, total. No enquiry.

    def record(decision: str, plan: Plan | None) -> None:
        app.state.decisions.append({
            "time": datetime.now().strftime("%H:%M:%S"),
            "decision": decision,
            "products": plan.product_ids if plan else [],
            "total_pence": plan.total_pence if plan else 0,
        })

    @app.get("/", response_class=HTMLResponse)
    def home() -> HTMLResponse:
        rows = "".join(
            f"<tr><td>{escape(d['time'])}</td><td>{escape(d['decision'])}</td>"
            f"<td>{escape(', '.join(d['products']) or '-')}</td>"
            f"<td class='money'>{format_pence(d['total_pence'])}</td></tr>"
            for d in reversed(app.state.decisions[-10:])
        )
        log = (
            "<h2>Recent decisions (this session only)</h2><table><tr><th>Time</th>"
            f"<th>Decision</th><th>Products</th><th>Total</th></tr>{rows}</table>"
            if rows else ""
        )
        return _page(
            "<form method='post' action='/enquiry'><label for='enquiry'><strong>Customer "
            "enquiry</strong> (dates, travellers and ages, budget, interests, access needs)"
            "</label><textarea id='enquiry' name='enquiry' rows='7' required></textarea>"
            "<p><button type='submit'>Build a proposal</button></p></form>" + log
        )

    @app.post("/enquiry", response_class=HTMLResponse)
    def enquiry(enquiry: str = Form(...)) -> HTMLResponse:
        outcome: Outcome = builder.handle(enquiry)
        head = f"<div class='box'><strong>Enquiry</strong><br>{escape(enquiry)}</div>"
        if outcome.status == "unreadable":
            errors = "".join(f"<li>{escape(e)}</li>" for e in outcome.extraction.errors)
            return _page(
                head + "<div class='box warn'><h2>The enquiry could not be read</h2>"
                f"<ul>{errors}</ul><p>Nothing has been planned. Ask the customer for the "
                "missing details, or plan this trip yourself.</p></div>"
                "<p><a href='/'>Next enquiry</a></p>"
            )
        body = head + _brief_box(outcome.brief)
        if outcome.status == "conflict":
            return _page(body + _conflict_box(outcome.plan) + "<p><a href='/'>Next enquiry</a></p>")
        return _page(body + _plan_box(outcome.plan) +
                     _review_form(outcome.brief, outcome.text, outcome.issues, outcome.text))

    @app.post("/review", response_class=HTMLResponse)
    def review(decision: str = Form(...), text: str = Form(""), original: str = Form(""),
               brief: str = Form(...)) -> HTMLResponse:
        trip = Brief.model_validate_json(brief)
        plan = builder.plan(trip)  # priced again from the catalogue, never from the form
        if decision != "approve":
            record("Rejected", plan)
            return _page("<div class='box'><h2>Rejected</h2><p>Please write to the customer "
                         "yourself.</p></div><a href='/'>Next enquiry</a>")
        issues = builder.check(text, plan, trip) if plan.ok else ["The trip no longer prices."]
        if issues:
            return _page(_plan_box(plan) + _review_form(trip, text, issues, original))
        label = "Approved" if text.strip() == original.strip() else "Approved with edits"
        record(label, plan)
        return _page(
            f"<div class='box ok'><h2>{label}</h2><p>Copy this proposal into your usual email "
            "system. It has not been sent.</p>"
            f"<pre style='white-space: pre-wrap'>{escape(text)}</pre></div>"
            "<a href='/'>Next enquiry</a>"
        )

    return app


def main() -> None:
    import uvicorn

    from .config import build_builder

    parser = argparse.ArgumentParser(description="Run the agent review screen.")
    parser.add_argument("--fake", action="store_true", help="use the offline fake model")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    app = create_app(build_builder(fake=args.fake))
    print(f"Open http://127.0.0.1:{args.port} in your browser. Press Ctrl+C to stop.")
    uvicorn.run(app, host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
