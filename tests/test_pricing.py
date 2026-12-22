"""Pricing in plain code, checked against sums worked out by hand."""

from itinerary_builder.planner import plan_trip, price_excursion, price_stay, price_transfer
from tests.conftest import brief


def test_family_week_on_kyranos_is_priced_line_by_line(catalogue):
    plan = plan_trip(brief(), catalogue)
    assert plan.ok, plan.conflicts
    assert plan.island == "Kyranos"
    totals = {line.product_id: line.total_pence for line in plan.lines}
    assert totals == {
        "STAY-02": 101500,  # 1 apartment × 7 nights × £145
        "XFER-01": 7000,    # 1 car × 2 journeys × £35
        "EXC-01": 6200,     # 2 × £25 + 1 child × £12
        "EXC-02": 9500,     # 2 × £38 + 1 child × £19
    }
    assert plan.total_pence == 124200


def test_rooms_round_up_for_the_party(catalogue):
    line = price_stay(catalogue.by_id("STAY-01"), party_size=5, nights=7)
    assert line.total_pence == 3 * 7 * 9500
    assert line.detail == "3 rooms × 7 nights × £95.00"


def test_vehicles_round_up_and_cover_both_journeys(catalogue):
    line = price_transfer(catalogue.by_id("XFER-01"), party_size=5)
    assert line.total_pence == 2 * 2 * 3500


def test_under_twos_go_free_and_children_pay_the_child_price(catalogue):
    line = price_excursion(catalogue.by_id("EXC-01"), [30, 30, 7, 1])
    assert line.total_pence == 2 * 2500 + 1200
    assert line.detail == "2 people × £25.00 + 1 child × £12.00 + 1 infant under 2 free"


def test_children_pay_full_price_where_there_is_no_child_price(catalogue):
    line = price_excursion(catalogue.by_id("EXC-12"), [40, 5])
    assert line.total_pence == 2 * 8500


def test_a_twelve_year_old_pays_the_adult_price(catalogue):
    line = price_excursion(catalogue.by_id("EXC-01"), [40, 12])
    assert line.total_pence == 2 * 2500


def test_a_cheaper_stay_is_chosen_when_the_preferred_one_is_over_budget(catalogue):
    # Sandbar Apartments matches "beach" but costs £1,135 in all; Harbour Rooms costs £785.
    couple = brief(traveller_ages=[35, 33], interests=["beach"], budget_gbp=800)
    plan = plan_trip(couple, catalogue)
    assert plan.ok
    assert plan.product_ids == ["STAY-01", "XFER-01", "EXC-01"]
    assert plan.total_pence == 66500 + 7000 + 5000


def test_a_budget_exactly_equal_to_the_total_fits(catalogue):
    plan = plan_trip(brief(traveller_ages=[35, 33], interests=["beach"], budget_gbp=785),
                     catalogue)
    assert plan.ok and plan.total_pence == 78500


def test_the_preferred_stay_wins_when_the_budget_allows(catalogue):
    plan = plan_trip(brief(traveller_ages=[35, 33], interests=["beach"], budget_gbp=1200),
                     catalogue)
    assert plan.product_ids[0] == "STAY-02"


def test_one_excursion_can_cover_two_interests(catalogue):
    plan = plan_trip(brief(traveller_ages=[70, 72], interests=["food", "history"],
                           start_date="2027-05-03", end_date="2027-05-10", step_free=True),
                     catalogue)
    assert plan.island == "Melidra"
    assert plan.product_ids == ["STAY-05", "XFER-03", "EXC-10"]


def test_the_named_island_is_used(catalogue):
    plan = plan_trip(brief(island="Pelora"), catalogue)
    assert plan.island == "Pelora"
    assert all(line.product.island == "Pelora" for line in plan.lines)


def test_every_price_is_an_integer(catalogue):
    plan = plan_trip(brief(), catalogue)
    assert all(isinstance(line.total_pence, int) for line in plan.lines)
