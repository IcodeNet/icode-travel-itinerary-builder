"""Each conflict is explained to the agent; the code never invents an alternative."""

from itinerary_builder.planner import plan_trip
from tests.conftest import brief, brief_json


def _codes(catalogue, **changes):
    plan = plan_trip(brief(**changes), catalogue)
    assert not plan.ok
    assert plan.lines == []  # no partial plan, no substitute
    return plan


def test_child_under_the_minimum_age(catalogue):
    plan = _codes(catalogue, island="Melidra", interests=["wine"], traveller_ages=[40, 40, 10])
    assert plan.conflict_codes == {"min_age"}
    assert "minimum age of 18; the youngest traveller is 10" in plan.conflicts[0].message


def test_excursion_closed_on_the_dates(catalogue):
    plan = _codes(catalogue, island="Melidra", interests=["walking"], traveller_ages=[40, 40],
                  start_date="2027-07-05", end_date="2027-07-12")
    assert plan.conflict_codes == {"closed_season"}
    assert "runs only from 1 April to 30 June" in plan.conflicts[0].message


def test_every_stay_closed_out_of_season(catalogue):
    plan = _codes(catalogue, island="Pelora", interests=[], start_date="2027-03-01",
                  end_date="2027-03-08")
    assert plan.conflict_codes == {"closed_season"}
    assert {c.product_id for c in plan.conflicts} >= {"STAY-07", "STAY-08", "STAY-09"}


def test_a_trip_over_new_year_is_out_of_season(catalogue):
    plan = _codes(catalogue, island="Kyranos", interests=[], start_date="2027-12-28",
                  end_date="2028-01-04")
    assert "closed_season" in plan.conflict_codes


def test_budget_too_low_says_by_how_much(catalogue):
    plan = _codes(catalogue, budget_gbp=1100)
    assert plan.conflict_codes == {"budget_too_low"}
    assert plan.conflicts[0].message == (
        "The cheapest trip that meets the brief on Kyranos costs £1,242.00; the budget is "
        "£1,100.00, £142.00 short."
    )


def test_party_too_big_for_the_excursion(catalogue):
    plan = _codes(catalogue, island="Pelora", interests=["diving"], traveller_ages=[30] * 8,
                  budget_gbp=20000)
    assert plan.conflict_codes == {"capacity"}
    assert "takes up to 6 people; the party is 8" in plan.conflicts[0].message


def test_party_too_big_for_any_stay(catalogue):
    plan = _codes(catalogue, island="Pelora", interests=[], traveller_ages=[30] * 10,
                  start_date="2027-06-01", end_date="2027-06-08", step_free=True,
                  budget_gbp=20000)
    assert "capacity" in plan.conflict_codes


def test_step_free_need_that_an_excursion_cannot_meet(catalogue):
    plan = _codes(catalogue, island="Pelora", interests=["diving"], traveller_ages=[40, 40],
                  step_free=True)
    assert plan.conflict_codes == {"step_free"}


def test_island_not_in_the_catalogue(catalogue):
    plan = _codes(catalogue, island="Korvalo")
    assert plan.conflict_codes == {"unknown_island"}
    assert "Kyranos, Melidra, Pelora" in plan.conflicts[0].message


def test_interest_the_island_does_not_offer(catalogue):
    plan = _codes(catalogue, island="Pelora", interests=["wine"])
    assert plan.conflict_codes == {"not_offered"}


def test_a_conflict_never_reaches_the_writing_model(scripted):
    builder, model = scripted(brief_json(island="Melidra", interests=["wine"],
                                         traveller_ages=[40, 40, 10]))
    outcome = builder.handle("any enquiry")
    assert outcome.status == "conflict"
    assert outcome.text == ""
    assert model.calls == 1  # extraction only; the scripted model would fail a second call
