# AGENTS.md

A small, teaching-quality demo: a holiday proposal builder for a fictional tour operator
(Python, LangChain, Ollama, FastAPI). Read README.md for what it does.

## Commands

```bash
pip install -e ".[dev]"                # install
ruff check .                           # lint
pytest -q                              # offline tests (fake model, no Ollama)
python -m eval --fake                  # offline evaluation, as CI runs it
python -m eval                         # real evaluation (needs Ollama with llama3.2)
python -m itinerary_builder.web        # review screen on http://127.0.0.1:8000 (--fake: no Ollama)
```

## Rules

- Nothing is ever sent automatically. A travel agent reviews, edits and approves or rejects
  every proposal.
- The model only reads the enquiry and writes text. Picking products, every check (dates,
  seasons, minimum ages, capacity, step-free access, budget) and all pricing live in plain,
  tested code in `itinerary_builder/planner.py`. Never move any of it into a prompt.
- Money is whole pence (integers), never floats. Format it only with `money.format_pence`.
- A conflict is explained to the agent; the code never invents an alternative.
- The post-check in `itinerary_builder/checks.py` runs on every proposal the model writes
  and on every edit the agent approves. Never weaken it to make a model pass.
- Fictional, synthetic data only. No real operator, person, business or customer data,
  anywhere.
- The review screen must not store enquiry text, names or ages.
- Tests and CI run offline with the fakes in `itinerary_builder/fakes.py`; never call a real
  model in a test.
- A change to the catalogue, the planner, the post-check or a prompt needs `pytest -q` and
  `python -m eval --fake` green, and the README updated if it changes what a reader sees.
  Price and product checks stay at 100%. If a catalogue change alters expected picks,
  update `eval/cases.jsonl` by hand and say why in the commit.
- British English, present tense, plain words; explain any technical term.
- Keep it small and readable. Licence: free to use, not to copy or resell (see LICENSE).
