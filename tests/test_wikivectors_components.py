"""WikiVectors components: requests, text, table and errors, with no live key."""

import json

import httpx
import pytest
from lfx_wikivectors import client
from lfx_wikivectors.components.wikivectors import (
    WikiVectorsAnswerComponent,
    WikiVectorsPageComponent,
    WikiVectorsSearchComponent,
)

KEY = "wv_live_test"  # pragma: allowlist secret

HIT = {
    "title": "Ada Lovelace",
    "section": "First computer program",
    "text": "Lovelace wrote the first algorithm meant for a machine.",
    "url": "https://en.wikipedia.org/wiki/Ada_Lovelace",
    "permalink": "https://en.wikipedia.org/w/index.php?title=Ada_Lovelace&oldid=1",
    "revision_id": 1,
    "revised_at": "2026-12-01T00:00:00Z",
    "score": 0.9,
    "license": "CC BY-SA 4.0",
}


@pytest.fixture
def api(monkeypatch):
    """Answer each call from a table of (method, path) -> (status, body); record requests."""
    seen = []
    routes = {}

    def respond(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        status, body = routes[(request.method, request.url.path)]
        return httpx.Response(status, json=body)

    def fake_request(method, url, **kw):
        with httpx.Client(transport=httpx.MockTransport(respond)) as c:
            return c.request(method, url, **kw)

    monkeypatch.setattr(client.httpx, "request", fake_request)
    return routes, seen


def test_search_sends_key_query_and_options(api):
    routes, seen = api
    routes[("POST", "/v1/search")] = (200, {"results": [HIT]})
    c = WikiVectorsSearchComponent()
    c.set(api_key=KEY, query="who wrote the first program", limit=50, max_age_days=7)
    text = c.search_wikipedia().text
    assert seen[0].headers["Authorization"] == f"Bearer {KEY}"
    assert seen[0].headers["User-Agent"].startswith("lfx-wikivectors/")
    assert json.loads(seen[0].content) == {"query": "who wrote the first program", "limit": 20, "max_age_days": 7}
    assert "[1] Ada Lovelace > First computer program" in text
    assert "oldid=1 (CC BY-SA 4.0)" in text


def test_search_table_reuses_the_same_call(api):
    routes, seen = api
    routes[("POST", "/v1/search")] = (200, {"results": [HIT]})
    c = WikiVectorsSearchComponent()
    c.set(api_key=KEY, query="q", limit=5, max_age_days=0)
    c.search_wikipedia()
    df = c.search_dataframe()
    assert len(seen) == 1
    assert list(df["title"]) == ["Ada Lovelace"]
    assert list(df["permalink"]) == [HIT["permalink"]]
    assert json.loads(seen[0].content) == {"query": "q", "limit": 5}


def test_search_no_hits(api):
    routes, _ = api
    routes[("POST", "/v1/search")] = (200, {"results": []})
    c = WikiVectorsSearchComponent()
    c.set(api_key=KEY, query="zzzz")
    assert c.search_wikipedia().text == "No Wikipedia paragraphs matched."


def test_api_error_message_is_shown_and_key_is_not(api):
    routes, _ = api
    routes[("POST", "/v1/search")] = (401, {"error": {"code": "invalid_key", "message": "That key is not valid."}})
    c = WikiVectorsSearchComponent()
    c.set(api_key=KEY, query="q")
    text = c.search_wikipedia().text
    assert text == "WikiVectors error (invalid_key): That key is not valid."
    assert KEY not in text


def test_missing_key_makes_no_request(api):
    _, seen = api
    c = WikiVectorsAnswerComponent()
    c.set(api_key="", query="q")
    assert "missing_api_key" in c.answer_from_wikipedia().text
    assert seen == []


def test_non_json_error(api, monkeypatch):
    def fake_request(method, url, **kw):
        return httpx.Response(502, text="<html>bad gateway</html>")

    monkeypatch.setattr(client.httpx, "request", fake_request)
    c = WikiVectorsPageComponent()
    c.set(api_key=KEY, title="Ada Lovelace")
    assert c.get_wikipedia_page().text == "WikiVectors error (http_502): WikiVectors answered HTTP 502."


def test_network_error(monkeypatch):
    def boom(method, url, **kw):
        raise httpx.ConnectError("no route", request=httpx.Request(method, url))

    monkeypatch.setattr(client.httpx, "request", boom)
    c = WikiVectorsAnswerComponent()
    c.set(api_key=KEY, query="q")
    assert c.answer_from_wikipedia().text == "WikiVectors error (network): Could not reach WikiVectors: ConnectError"


def test_answer_with_sources(api):
    routes, seen = api
    routes[("POST", "/v1/answer")] = (
        200,
        {
            "answered": True,
            "answer": "Ada Lovelace.",
            "detail": "Ada Lovelace is often called the first programmer [1].",
            "sources": [{"ref": 1, "title": "Ada Lovelace", "permalink": HIT["permalink"]}],
        },
    )
    c = WikiVectorsAnswerComponent()
    c.set(api_key=KEY, query="Who was the first programmer?")
    text = c.answer_from_wikipedia().text
    assert json.loads(seen[0].content) == {"query": "Who was the first programmer?"}
    assert text.startswith("Ada Lovelace is often called the first programmer [1].")
    assert f"[1] Ada Lovelace: {HIT['permalink']}" in text


def test_answer_says_no_answer(api):
    routes, _ = api
    routes[("POST", "/v1/answer")] = (200, {"answered": False, "no_answer_reason": "Not in Wikipedia."})
    c = WikiVectorsAnswerComponent()
    c.set(api_key=KEY, query="What did I eat today?")
    assert c.answer_from_wikipedia().text == "No answer. Not in Wikipedia."


def test_page_full_by_section(api):
    routes, seen = api
    routes[("POST", "/v1/pages")] = (
        200,
        {
            "pages": [
                {
                    "found": True,
                    "title": "Ada Lovelace",
                    "description": "English mathematician (1815-1852)",
                    "passages": [
                        {"section": "", "text": "Lead."},
                        {"section": "Early life", "text": "Born in London."},
                    ],
                    "permalink": HIT["permalink"],
                }
            ]
        },
    )
    c = WikiVectorsPageComponent()
    c.set(api_key=KEY, title="ada lovelace", full=True)
    text = c.get_wikipedia_page().text
    assert json.loads(seen[0].content) == {"titles": ["ada lovelace"], "full": True}
    assert text.splitlines()[:2] == ["Ada Lovelace", "English mathematician (1815-1852)"]
    assert "## Early life\nBorn in London." in text
    assert text.endswith("oldid=1 (CC BY-SA 4.0)")


def test_page_not_found(api):
    routes, seen = api
    routes[("POST", "/v1/pages")] = (200, {"pages": [{"found": False, "query": "Nope page"}]})
    c = WikiVectorsPageComponent()
    c.set(api_key=KEY, title="Nope page", full=False)
    assert c.get_wikipedia_page().text == 'No Wikipedia page found for "Nope page".'
    assert json.loads(seen[0].content) == {"titles": ["Nope page"]}


def test_query_inputs_work_as_agent_tools():
    for cls, field in [
        (WikiVectorsSearchComponent, "query"),
        (WikiVectorsAnswerComponent, "query"),
        (WikiVectorsPageComponent, "title"),
    ]:
        inp = next(i for i in cls.inputs if i.name == field)
        assert inp.tool_mode, cls.__name__
    table = next(o for o in WikiVectorsSearchComponent.outputs if o.name == "dataframe")
    assert table.tool_mode is False


def test_agent_tool_names():
    import asyncio

    async def names():
        out = []
        for cls in (WikiVectorsSearchComponent, WikiVectorsAnswerComponent, WikiVectorsPageComponent):
            c = cls()
            c.set(api_key=KEY)
            out.append([t.name for t in await c.to_toolkit()])
        return out

    assert asyncio.run(names()) == [["search_wikipedia"], ["answer_from_wikipedia"], ["get_wikipedia_page"]]


def test_new_query_on_same_block_makes_a_new_call(api):
    # An agent calls the same tool many times with different queries.
    routes, seen = api
    routes[("POST", "/v1/search")] = (200, {"results": [HIT]})
    c = WikiVectorsSearchComponent()
    c.set(api_key=KEY, query="first")
    c.search_wikipedia()
    c.set(query="second")
    c.search_wikipedia()
    assert [json.loads(r.content)["query"] for r in seen] == ["first", "second"]
