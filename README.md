# WikiVectors for Langflow

**Today's Wikipedia for your AI app, in one call.** AI models stop learning the day they're made, and they guess at facts few people know. [WikiVectors](https://wikivectors.com) hands your app the right paragraphs from current English Wikipedia, found by meaning, each with its link, exact revision and license line, so the model answers from sources it can cite.

## What it fixes

We tested each one. Full method and data in the linked guides.

| Problem | Without WikiVectors | With WikiVectors |
|---|---|---|
| **Out-of-date knowledge.** The model doesn't know what happened after its cutoff. | AI alone: **0 of 15** questions about 2026 right | **15 of 15**. Wikipedia edits reach us within the hour. ([test](https://wikivectors.com/guides/llm-knowledge-cutoff)) |
| **Wrong on hard facts.** Little-known facts get made up or missed. | With Wikipedia's own search: **3 to 6 of 15** right | **15 of 15** ([test](https://wikivectors.com/guides/ground-llm-in-wikipedia)) |
| **Web search costs too much.** Most questions don't need the whole web. | Web search (Exa) + model: **$7.18** per 1,000 questions | **$2.09**, 71% less, 43 of 45 right vs 45 ([test](https://wikivectors.com/guides/web-search-vs-wikipedia-for-llms)) |

**Free:** 1,000 searches a month, no card ([get a key](https://wikivectors.com/account)). Then $2 per 1,000, no subscription. [Try it in the browser](https://wikivectors.com/#try) with no key · [Docs](https://wikivectors.com/docs)

## What's in this repo

Six Langflow components that read **current English Wikipedia**, updated within the hour:

| Component | What it does |
|---|---|
| **WikiVectors Search** | Ask in plain English, get the best Wikipedia paragraphs. Each one has its page link, a link to the exact revision, and its license. Outputs text (for agents and prompts) and a table. |
| **WikiVectors Answer** | A short answer that cites the paragraphs it used. Says "No answer" instead of guessing. |
| **WikiVectors Check Claims** | Fact-check or answer 1 to 10 claims or questions in parallel (`yes_no`, `choice`, `number`, or `text`), each with cited links. Outputs text and a table. |
| **WikiVectors Page** | One page as clean text: the lead, or the whole page by section. Follows redirects. |
| **WikiVectors Facts** | Structured infobox facts for a Wikipedia page (born, died, population, area, founders, capital). Outputs text and a table. |
| **WikiVectors Tables** | Structured data tables from a Wikipedia page (rankings, climate, election counts, lists), cited to the exact revision. Outputs text and a table. |

All six work as **agent tools**: turn on *Tool Mode* and connect them to an Agent.

## Install

```bash
uv pip install lfx-wikivectors
langflow run
```

The components show up under **WikiVectors** in the components list.

## Get a key

Get a key at [wikivectors.com](https://wikivectors.com) (it starts with `wv_live_`) and paste it into
the **WikiVectors API Key** field. A search costs $0.002 (1 call); an answer costs 5 calls.

## Example

Search for `who wrote the first computer program` and you get paragraphs like:

```
[1] Ada Lovelace > First computer program
Lovelace wrote the first algorithm meant to be carried out by a machine...
Source: https://en.wikipedia.org/w/index.php?title=Ada_Lovelace&oldid=... (CC BY-SA 4.0)
```

## Links

- Docs: https://wikivectors.com/docs/frameworks#langflow
- API reference: https://wikivectors.com/docs
- Text comes from Wikipedia under CC BY-SA 4.0; keep the source links when you show it.

## Develop

```bash
uv pip install -e . pytest
pytest tests
lfx extension validate src/lfx_wikivectors
```

MIT license.
