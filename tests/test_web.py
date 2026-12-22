"""The review screen: the agent sees brief, plan and checked text; nothing is ever sent."""

import json

import pytest
from fastapi.testclient import TestClient

from itinerary_builder.web import create_app
from tests.conftest import brief, brief_json
from tests.test_pipeline import ENQUIRY


@pytest.fixture
def client(builder):
    return TestClient(create_app(builder))


def _review(client, text, decision="approve", original=None):
    return client.post("/review", data={"decision": decision, "text": text,
                                        "original": original if original is not None else text,
                                        "brief": brief_json()}).text


def _good_text(client):
    page = client.post("/enquiry", data={"enquiry": ENQUIRY}).text
    start = page.index("<textarea name='text' rows='16'>") + len("<textarea name='text' rows='16'>")
    from html import unescape

    return unescape(page[start:page.index("</textarea>", start)])


def test_home_page_has_the_enquiry_form_and_no_send_notice(client):
    page = client.get("/").text
    assert "Customer enquiry" in page
    assert "never sends anything" in page


def test_a_clear_enquiry_shows_brief_plan_and_a_checked_proposal(client):
    page = client.post("/enquiry", data={"enquiry": ENQUIRY}).text
    assert "The brief the model read" in page
    assert "STAY-02" in page and "£1,242.00" in page
    assert "The post-check passed" in page
    assert "Approve" in page and "Reject" in page


def test_a_conflict_shows_the_reason_and_no_proposal(client):
    page = client.post("/enquiry", data={
        "enquiry": "Two adults (40 and 42) and our son aged 10, 14 to 21 June 2027, on Melidra. "
                   "Budget £4,000. We would love a wine tasting."}).text
    assert "Below the minimum age" in page
    assert "no proposal has been written" in page
    assert "<textarea name='text'" not in page


def test_an_unreadable_enquiry_says_what_is_missing(client):
    page = client.post("/enquiry", data={"enquiry": "Somewhere sunny for the four of us?"}).text
    assert "could not be read" in page
    assert "start date: missing" in page


def test_approving_records_metadata_only_and_sends_nothing(client):
    page = _review(client, _good_text(client))
    assert "Approved" in page and "It has not been sent" in page
    decision = client.app.state.decisions[-1]
    assert decision["decision"] == "Approved"
    assert decision["products"] == ["STAY-02", "XFER-01", "EXC-01", "EXC-02"]
    assert decision["total_pence"] == 124200
    assert set(decision) == {"time", "decision", "products", "total_pence"}


def test_an_edit_that_keeps_the_facts_is_approved_with_edits(client):
    text = _good_text(client)
    page = _review(client, text.replace("Dear traveller", "Dear Sam"), original=text)
    assert "Approved with edits" in page


def test_an_edit_that_changes_a_price_is_refused(client):
    text = _good_text(client).replace("£1,015.00", "£900.00")
    page = _review(client, text)
    assert "Rejected by the post-check" in page
    assert "£900.00 is not in the priced plan" in page
    assert client.app.state.decisions == []


def test_the_plan_is_priced_again_on_the_server_from_the_brief(client):
    # The form carries only the brief. Drop "boat" from it, and the server's own plan no
    # longer has the boat trip, so a text that still offers it is refused.
    text = _good_text(client)
    beach_only = json.dumps(brief(interests=["beach"]).model_dump(mode="json"))
    page = client.post("/review", data={"decision": "approve", "text": text,
                                        "original": text, "brief": beach_only}).text
    assert "Rejected by the post-check" in page
    assert "Glass-bottom boat trip (EXC-02), which is not in the priced plan" in page


def test_reject_is_recorded(client):
    _review(client, "anything", decision="reject")
    assert client.app.state.decisions[-1]["decision"] == "Rejected"


def test_enquiry_text_is_escaped(client):
    page = client.post("/enquiry", data={"enquiry": "<script>alert(1)</script>"}).text
    assert "<script>alert(1)</script>" not in page
