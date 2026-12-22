"""Extraction validation: the model's JSON is checked in code before anything is planned."""

import json

from itinerary_builder.brief import parse_brief
from tests.conftest import brief_json


def _with(**changes) -> str:
    data = json.loads(brief_json())
    data.update(changes)
    return json.dumps(data)


def test_valid_json_becomes_a_brief():
    result = parse_brief(brief_json())
    assert result.errors == []
    assert result.brief.nights == 7
    assert result.brief.party_size == 3
    assert result.brief.budget_pence == 300000


def test_json_wrapped_in_prose_or_a_code_fence_is_still_read():
    result = parse_brief(f"Here is the brief:\n```json\n{brief_json()}\n```")
    assert result.brief is not None


def test_text_that_is_not_json_is_refused():
    result = parse_brief("Sorry, I cannot help with that.")
    assert result.brief is None
    assert result.errors == ["the model did not return JSON"]


def test_a_json_list_is_refused():
    assert parse_brief("[1, 2]").brief is None


def test_missing_dates_are_refused_with_a_plain_reason():
    result = parse_brief(_with(start_date=None))
    assert result.brief is None
    assert "start date: missing (the enquiry may not say)" in result.errors


def test_end_before_start_is_refused():
    result = parse_brief(_with(end_date="2027-06-10"))
    assert result.errors == ["brief: the end date must be after the start date"]


def test_trip_longer_than_three_weeks_is_refused():
    result = parse_brief(_with(end_date="2027-07-12"))
    assert "30 nights" in result.errors[0]


def test_a_party_with_no_adult_is_refused():
    result = parse_brief(_with(traveller_ages=[16, 12]))
    assert "at least one traveller must be an adult" in result.errors[0]


def test_impossible_age_and_empty_party_are_refused():
    assert parse_brief(_with(traveller_ages=[40, 140])).brief is None
    assert parse_brief(_with(traveller_ages=[])).brief is None


def test_budget_must_be_a_positive_number_of_pounds():
    assert parse_brief(_with(budget_gbp=None)).brief is None
    assert parse_brief(_with(budget_gbp=0)).brief is None
    assert parse_brief(_with(budget_gbp="about three grand")).brief is None
    assert parse_brief(_with(budget_gbp="£3,000")).brief.budget_gbp == 3000


def test_unknown_interests_are_dropped_and_the_rest_sorted():
    result = parse_brief(_with(interests=["Wine", "golf", "beach", "wine"]))
    assert result.brief.interests == ["beach", "wine"]


def test_island_is_tidied_and_no_preference_means_none():
    assert parse_brief(_with(island=" pelora ")).brief.island == "Pelora"
    assert parse_brief(_with(island="any")).brief.island is None


def test_extra_keys_from_the_model_are_ignored():
    assert parse_brief(_with(hotel_stars=5)).brief is not None
