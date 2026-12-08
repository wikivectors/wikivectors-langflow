# WikiVectors for Langflow

Three Langflow components that read **current English Wikipedia**, updated within the hour:

| Component | What it does |
|---|---|
| **WikiVectors Search** | Ask in plain English, get the best Wikipedia paragraphs. Each one has its page link, a link to the exact revision, and its license. Outputs text (for agents and prompts) and a table. |
| **WikiVectors Answer** | A short answer that cites the paragraphs it used. Says "No answer" instead of guessing. |
| **WikiVectors Page** | One page as clean text: the lead, or the whole page by section. Follows redirects. |

All three work as **agent tools**: turn on *Tool Mode* and connect them to an Agent.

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
