# Holiday itinerary proposal builder

A proposal builder for a small tour operator. A travel agent pastes in a customer's enquiry,
written however the customer wrote it: dates, who is travelling and their ages, the budget,
what they enjoy, and any access needs. The builder turns it into a priced holiday proposal
for the agent to review. The agent edits it, approves it and sends it themselves. Nothing is
ever sent automatically.

This is a teaching-quality demo built by the iCode.net team. The tour operator, Little
Meltemi Holidays, is fictional, and so are its three Greek islands (Kyranos, Melidra and
Pelora) and its whole catalogue. Every name, price and date in this repository is made up.

## What it does

The work is split between the model and plain code, and each does only what it is good at.

1. **The model reads the enquiry** and writes a structured brief: start and end dates,
   each traveller's age, the budget, the island if one is named, interests from a fixed
   list, and whether anyone needs step-free access. Code then checks the brief with
   pydantic (a Python library that checks data against a set of rules). A missing date, an
   end date before the start, a party with no adult or a trip of more than three weeks is
   refused, and the agent sees why.
2. **Plain code builds the trip.** No model is involved. It picks products from the
   operator's own catalogue ([data/catalogue.json](data/catalogue.json)), checks every rule,
   and prices the trip to the penny.
3. **The model writes the proposal** around those fixed facts. It is given only the
   products the code picked, with their prices, and is told not to change them.
4. **Plain code checks the text.** Every price in the proposal must match the priced plan,
   and every product must be one the plan contains. If anything differs, the proposal is
   marked as rejected and the agent sees exactly what is wrong.
5. **The agent reviews it** on a small review screen, edits it if needed, and approves or
   rejects it.

### The rules the code checks

For each interest in the brief, the code looks for an excursion on the chosen island, and
for a stay and a transfer, that:

- is **open** on every day of the trip (each product has a season, such as 1 May to
  30 September);
- admits the **youngest traveller** (each excursion has a minimum age; wine tasting is 18);
- has **room for the whole party** (rooms in a stay, places on an excursion);
- is **step-free**, if anyone needs step-free access;
- brings the whole trip **within the budget**.

### Conflicts: explained, never worked around

If the code cannot meet the brief, it writes no proposal. It explains each conflict to the
agent in plain English, for example:

> **Below the minimum age.** Vineyard wine tasting (EXC-08) has a minimum age of 18; the
> youngest traveller is 15.

> **Budget too low.** The cheapest trip that meets the brief on Kyranos costs £4,196.00;
> the budget is £1,500.00, £2,696.00 short.

The code does not swap in another island, drop an interest, or suggest something cheaper.
What to offer instead is a conversation between the agent and the customer. The seven kinds
of conflict are: the island is not in the catalogue, nothing is offered for an interest,
below the minimum age, closed on these dates, not enough room, not step-free, and budget too
low.

### How the price is worked out

All prices are held as whole pence (integers), never as decimals, so adding them up can
never produce a rounding error.

| Product | Priced | Example |
| --- | --- | --- |
| Stay | per room per night; rooms round up for the party | 3 people, rooms for 2: 2 rooms |
| Transfer | per vehicle per journey; two journeys (arrival and departure) | 5 people, cars for 4: 2 cars × 2 journeys |
| Excursion | per person; ages 2 to 11 pay the child price where there is one; under-2s go free | 2 × £25.00 + 1 child × £12.00 |

For each interest, the code picks the cheapest excursion that passes every check. It then
tries the stays that pass every check, those matching the most interests first and then
the cheapest, and keeps the first that brings the trip within budget. If the customer names
no island, the code chooses the island whose excursions match the most of their interests.

## What it does not do

- It never sends anything. The agent copies an approved proposal into their own email
  system.
- It does not book, hold or check live availability. The catalogue is a fixed file, and
  the proposal says the agent will confirm availability.
- It does not take payments or connect to a booking, payment or customer system.
- It does not invent alternatives. A conflict goes to the agent with its reason.
- It does not let the model set a price or choose a product. The model only reads and
  writes text.
- It cannot catch a product the model invents in plain words with no price and no ID, such
  as "a free welcome dinner". That is one reason a person reads every proposal before it
  goes anywhere.

## The approval rule

A travel agent reviews every proposal. The builder has no way to send anything: the review
screen shows the brief, the priced plan and the proposal, and records the agent's decision.
When the agent approves, the screen prices the trip again from the catalogue and runs the
post-check on the text as edited, so an edit that changes a price or adds a product is
caught too. A proposal that fails the post-check cannot be approved until it matches the
plan.

## The data rule

- No real customer data goes into this repository: not in the catalogue, the tests or the
  evaluation set. Every enquiry in it is invented.
- Customer details stay in the operator's own systems. The review screen stores nothing
  about customers: it keeps a short decision log in memory only (the time, the decision,
  the product IDs and the total), with no enquiry text, names or ages, and it is gone when
  the screen stops.
- With Ollama, the model runs on your own computer, so enquiries you try do not leave it.

## Run it at £0 with Ollama

You need Python 3.11 or newer and [Ollama](https://ollama.com), which runs AI models on your
own computer free of charge.

```bash
# 1. Get the free local model
ollama pull llama3.2

# 2. Install the demo
python -m venv .venv
source .venv/bin/activate          # on Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# 3. Open the review screen at http://127.0.0.1:8000
python -m itinerary_builder.web

# 4. Score it against the evaluation set
python -m eval
```

To try the screen without Ollama, run `python -m itinerary_builder.web --fake`. It uses the
offline fake model described under "Tests", which reads enquiries with simple patterns and
writes proposals from a plain template, so it only understands enquiries phrased like the
examples in [eval/cases.jsonl](eval/cases.jsonl).

Settings, all optional, as environment variables:

| Setting | What it does | Default |
| --- | --- | --- |
| `TRAVEL_CHAT_MODEL` | the Ollama model that reads enquiries and writes proposals | `llama3.2` |
| `OLLAMA_BASE_URL` | where Ollama runs | `http://localhost:11434` |

The reading step asks Ollama for JSON mode, which makes the model return a JSON object (a
standard text format for structured data) rather than prose.

Some terms, in plain English:

- **LangChain** is the Python library that joins the steps: the prompt, the model and the
  text it returns.
- **FastAPI** is the Python library behind the small review screen.
- **The post-check** is the code that compares the model's proposal with the priced plan
  after the model has written it.

## Tests

The tests run offline, with no model and no internet, so they run in CI (the automatic checks
GitHub runs on every change). They use a stand-in model from
[itinerary_builder/fakes.py](itinerary_builder/fakes.py), which reads enquiries with simple
patterns and writes proposals from a template, or a scripted model that gives the replies a
test sets.

```bash
pytest -q        # 76 tests
ruff check .     # style and common mistakes
```

They cover: pricing, with sums worked out by hand; each kind of conflict, and that a
conflict never reaches the writing model; the post-check catching an invented price, a
changed price or total, a price in words, another currency, a product outside the plan
(with or without its ID), an invented ID, a product left out and another island; the
extraction checks on the model's JSON; the catalogue's own checks; and the review screen,
including an edit that changes a price being refused and a decision log with no customer
text.

## The evaluation set, and how to read the score

[eval/cases.jsonl](eval/cases.jsonl) holds 40 invented enquiries. Each one has the brief a
careful reader would extract and what the code should then do:

- **a plan** (19 cases): the expected products and the expected total;
- **a conflict** (18 cases): the expected kinds of conflict, with every kind covered at least
  twice;
- **unreadable** (3 cases): no year, no dates or no ages, so the brief must be refused.

`python -m eval` runs every case against the real local model and ends with a summary like
this (the numbers here are only an illustration):

```
Extraction fields:        250/262 = 95% (bar: 80%)
Price and product checks: 142/142 = 100% (bar: 100%)
  planning from the expected brief: 37/37
  altered proposals caught:         105/105
Proposals the post-check accepted: 16/19 (information only)
Result: PASS
```

- **Extraction fields** must score **at least 80%**. For each readable enquiry, seven fields
  are compared with the expected brief: start date, end date, ages, budget, island,
  interests and step-free. For an unreadable one, the single field is whether the brief was
  refused. A miss means the agent corrects the brief on the review screen: annoying, not
  dangerous.
- **Price and product checks** must score **100%**. They are of two kinds, both in plain
  code. First, given the expected brief, the planner must pick exactly the expected products
  at exactly the expected total, or find exactly the expected conflicts. Second, for every
  planned case, three altered versions of a faithful proposal (the total changed, an
  invented price added, a product outside the plan added) must each be rejected by the
  post-check; with the real model, its own accepted proposals are altered and tested too.
  One miss means a wrong price or product could reach a customer.
- **Proposals the post-check accepted** is for information only. A rejected proposal is
  safe: it goes to the agent marked as rejected, with the reasons. If many are rejected,
  the run lists why, which usually points to the writing prompt.

`python -m eval --fake` runs the same set with the fake model, as CI does. It checks the
plumbing, not the quality of a real model, and it skips four cases (marked `needs_model`)
that only a real model can read: an interest the customer rules out ("we are not boat
people"), ages given in words ("our twins are nine"), a date given as "the following
Saturday", and a budget written in words.

## Project layout

```
data/catalogue.json      the fictional operator's catalogue: 30 stays, transfers and excursions
itinerary_builder/       the builder: brief, planner, post-check, pipeline, review screen
eval/                    the evaluation set and its runner
tests/                   offline tests
```

## Licence

Free to use, not to copy or resell. You may read, run, change and fork this demo, free of
charge, to learn from it. You may not copy, republish or resell it, or use it to build or sell
another product, without written permission from iCode.net Limited. The full terms are in
[LICENSE](LICENSE).

## Contact

Built by the iCode.net team as a demo. To ask about permission, or about building something
like this for your business, write to byron@icode.net.
