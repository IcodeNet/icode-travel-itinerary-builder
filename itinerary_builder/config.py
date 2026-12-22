"""Build the pipeline from environment settings: the real local model, or the offline fake.

Settings (all optional):
- TRAVEL_CHAT_MODEL  Ollama chat model, default "llama3.2"
- OLLAMA_BASE_URL    where Ollama runs, default http://localhost:11434
"""

from __future__ import annotations

import os

from .builder import ProposalBuilder
from .catalogue import DEFAULT_CATALOGUE, load_catalogue
from .fakes import RuleBasedFakeChatModel

DEFAULT_MODEL = "llama3.2"


def chat_model_name() -> str:
    return os.getenv("TRAVEL_CHAT_MODEL", DEFAULT_MODEL)


def build_builder(*, fake: bool = False, catalogue_path=DEFAULT_CATALOGUE) -> ProposalBuilder:
    catalogue = load_catalogue(catalogue_path)
    if fake:
        llm = RuleBasedFakeChatModel()
        return ProposalBuilder(catalogue, llm, llm)

    from langchain_ollama import ChatOllama

    base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    model = chat_model_name()
    # JSON mode makes Ollama return a JSON object for the extraction step.
    extract_llm = ChatOllama(model=model, temperature=0, format="json", base_url=base_url)
    write_llm = ChatOllama(model=model, temperature=0.2, base_url=base_url)
    return ProposalBuilder(catalogue, extract_llm, write_llm)
