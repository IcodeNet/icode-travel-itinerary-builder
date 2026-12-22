"""Shared fixtures. Every test runs offline: the rule-based fake model or a scripted one."""

from __future__ import annotations

import json
from typing import Any

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from itinerary_builder import Brief, ProposalBuilder, build_builder, load_catalogue


class ScriptedModel(BaseChatModel):
    """Gives the scripted replies in order, and fails the test if asked for one more."""

    replies: list[str]
    calls: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def _generate(self, messages: list[BaseMessage], stop: Any = None, **kwargs: Any):
        if self.calls >= len(self.replies):
            raise AssertionError("The model was called more times than the test expected")
        text = self.replies[self.calls]
        self.calls += 1
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])


@pytest.fixture(scope="session")
def catalogue():
    return load_catalogue()


@pytest.fixture(scope="session")
def builder():
    return build_builder(fake=True)


@pytest.fixture
def scripted(catalogue):
    """A builder whose model gives exactly the replies you script, in order."""

    def _make(*replies: str) -> tuple[ProposalBuilder, ScriptedModel]:
        model = ScriptedModel(replies=list(replies))
        return ProposalBuilder(catalogue, model, model), model

    return _make


def brief(**changes) -> Brief:
    """A valid brief: two adults and a child of 7, 12 to 19 June 2027, £3,000, beach and boat."""
    data = {
        "start_date": "2027-06-12", "end_date": "2027-06-19", "traveller_ages": [41, 39, 7],
        "budget_gbp": 3000, "island": None, "interests": ["beach", "boat"], "step_free": False,
    }
    data.update(changes)
    return Brief.model_validate(data)


def brief_json(**changes) -> str:
    return json.dumps(brief(**changes).model_dump(mode="json"))
