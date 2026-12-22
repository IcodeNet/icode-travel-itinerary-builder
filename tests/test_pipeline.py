"""The whole pipeline with the offline fake model: every outcome goes to the agent."""

ENQUIRY = ("Hello, we are two adults (41 and 39) and our daughter, aged 7, looking at 12 to "
           "19 June 2027. Budget £3,000. We love the beach and boat trips.")


def test_a_clear_enquiry_becomes_a_checked_draft(builder):
    outcome = builder.handle(ENQUIRY)
    assert outcome.status == "draft", outcome.issues
    assert outcome.brief.traveller_ages == [41, 39, 7]
    assert outcome.plan.total_pence == 124200
    assert "£1,242.00" in outcome.text
    assert outcome.issues == []


def test_an_enquiry_without_dates_is_unreadable_and_nothing_is_planned(builder):
    outcome = builder.handle("A week in August for a family of four, about £4,000.")
    assert outcome.status == "unreadable"
    assert outcome.plan is None
    assert any(error.startswith("start date") for error in outcome.extraction.errors)


def test_the_writing_model_only_sees_the_picked_products(scripted):
    from tests.conftest import brief_json

    seen = []
    builder, model = scripted(brief_json(), "Text with no prices.")
    original = model._generate

    def spy(messages, stop=None, **kwargs):
        seen.append("\n".join(str(m.content) for m in messages))
        return original(messages, stop, **kwargs)

    object.__setattr__(model, "_generate", spy)
    outcome = builder.handle("any enquiry")
    writing_prompt = seen[1]
    assert "[STAY-02]" in writing_prompt and "[EXC-05]" not in writing_prompt
    assert outcome.status == "rejected"  # no total, no products tagged


def test_the_fake_reads_a_stay_given_as_a_start_date_and_nights(builder):
    outcome = builder.handle("Two of us (55 and 57) from 3 May 2027 for ten nights, £2,500, "
                             "history please.")
    assert outcome.brief.nights == 10
    assert outcome.status == "draft"
