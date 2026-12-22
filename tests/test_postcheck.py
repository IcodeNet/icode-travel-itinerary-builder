"""The post-check catches any price or product in the text that is not in the priced plan."""

import pytest

from itinerary_builder.builder import plan_facts
from itinerary_builder.checks import amounts_in, check_proposal
from itinerary_builder.fakes import fake_write
from itinerary_builder.planner import plan_trip
from tests.conftest import brief, brief_json


@pytest.fixture
def plan(catalogue):
    return plan_trip(brief(), catalogue)


@pytest.fixture
def good_text(plan):
    return fake_write(f"proposals for Little Meltemi Holidays, a small\nPRICED PLAN:\n"
                      f"{plan_facts(plan, brief())}")


def _issues(text, plan, catalogue):
    return check_proposal(text, plan, catalogue, budget_pence=300000)


def test_a_faithful_proposal_passes(good_text, plan, catalogue):
    assert _issues(good_text, plan, catalogue) == []


def test_amounts_are_read_in_several_forms():
    assert amounts_in("£1,015.00, £95, 70 GBP, 12 pounds and £3.5") == [101500, 9500, 350,
                                                                          7000, 1200]


def test_an_invented_price_is_rejected(good_text, plan, catalogue):
    text = good_text + "\nA sea-view upgrade is just £49.00 more."
    assert _issues(text, plan, catalogue) == ["The price £49.00 is not in the priced plan."]


def test_a_changed_price_is_rejected(good_text, plan, catalogue):
    text = good_text.replace("£1,015.00", "£915.00")
    assert "The price £915.00 is not in the priced plan." in _issues(text, plan, catalogue)


def test_a_changed_total_is_rejected(good_text, plan, catalogue):
    text = good_text.replace("£1,242.00", "£1,200.00")
    issues = _issues(text, plan, catalogue)
    assert "The price £1,200.00 is not in the priced plan." in issues
    assert "The trip total, £1,242.00, is not stated." in issues


def test_a_price_written_in_words_is_still_checked(good_text, plan, catalogue):
    issues = _issues(good_text + "\nThe ferry is about 40 pounds each.", plan, catalogue)
    assert issues == ["The price £40.00 is not in the priced plan."]


def test_another_currency_is_rejected(good_text, plan, catalogue):
    issues = _issues(good_text + "\nThat is roughly €1,450.", plan, catalogue)
    assert "The text uses a currency other than pounds sterling." in issues


def test_the_customers_budget_may_be_quoted(good_text, plan, catalogue):
    assert _issues(good_text + "\nWell within your £3,000 budget.", plan, catalogue) == []


def test_a_catalogue_product_outside_the_plan_is_rejected(good_text, plan, catalogue):
    text = good_text + "\nWe have also added Sunset sailing [EXC-05] for you."
    assert _issues(text, plan, catalogue) == [
        "It names Sunset sailing (EXC-05), which is not in the priced plan."
    ]


def test_a_catalogue_product_named_without_its_id_is_rejected(good_text, plan, catalogue):
    issues = _issues(good_text + "\nYou might also enjoy the village cooking class.", plan,
                     catalogue)
    assert issues == ["It names Village cooking class (EXC-03), which is not in the priced plan."]


def test_an_invented_product_id_is_rejected(good_text, plan, catalogue):
    issues = _issues(good_text + "\nPlus a jeep safari [EXC-99].", plan, catalogue)
    assert issues == ["It cites EXC-99, which is not a product in the catalogue."]


def test_a_product_left_out_is_rejected(good_text, plan, catalogue):
    text = "\n".join(line for line in good_text.splitlines() if "[EXC-02]" not in line)
    issues = _issues(text, plan, catalogue)
    assert any("leaves out Glass-bottom boat trip (EXC-02)" in issue for issue in issues)


def test_another_island_is_rejected(good_text, plan, catalogue):
    issues = _issues(good_text + "\nA day trip to Pelora is easy from the port.", plan,
                     catalogue)
    assert issues == ["It mentions Pelora, but the plan is for Kyranos."]


def test_a_rejected_proposal_goes_to_the_agent_with_its_issues(scripted, good_text):
    builder, _ = scripted(brief_json(), good_text.replace("£95.00", "£59.00"))
    outcome = builder.handle("any enquiry")
    assert outcome.status == "rejected"
    assert "The price £59.00 is not in the priced plan." in outcome.issues
