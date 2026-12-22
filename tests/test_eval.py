"""The evaluation set is well formed, and the offline run meets both release bars."""

from eval.runner import alterations, load_cases, run_eval
from itinerary_builder import Brief, plan_trip
from itinerary_builder.money import format_pence
from itinerary_builder.planner import CONFLICT_TITLES


def test_eval_set_has_about_forty_cases_with_unique_ids():
    cases = load_cases()
    assert 38 <= len(cases) <= 42
    assert len({c["id"] for c in cases}) == len(cases)
    assert {c["expect"] for c in cases} == {"plan", "conflict", "unreadable"}


def test_every_expected_brief_is_valid_and_every_product_exists(catalogue):
    ids = {p.id for p in catalogue.products}
    for case in load_cases():
        if case["brief"] is not None:
            Brief.model_validate(case["brief"])
        assert set(case.get("products", [])) <= ids, case["id"]


def test_every_conflict_kind_is_covered_at_least_twice():
    seen = [code for case in load_cases() for code in case.get("conflicts", [])]
    for code in CONFLICT_TITLES:
        assert seen.count(code) >= 2, code


def test_unreadable_cases_have_no_brief():
    for case in load_cases():
        assert (case["expect"] == "unreadable") == (case["brief"] is None), case["id"]


def test_alterations_change_the_text(catalogue, builder):
    case = next(c for c in load_cases() if c["expect"] == "plan")
    plan = plan_trip(Brief.model_validate(case["brief"]), catalogue)
    text = f"The total is {format_pence(plan.total_pence)}."
    for altered in alterations(text, plan, builder).values():
        assert altered != text


def test_offline_eval_meets_the_release_bars(builder):
    report = run_eval(builder, load_cases(), skip_needs_model=True)
    assert report.checks_rate == 1.0, report.failures
    assert report.extraction_rate >= 0.8, report.failures
    assert report.plan_total >= 30
    assert report.passed
