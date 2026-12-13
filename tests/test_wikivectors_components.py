"""WikiVectors components: requests, text, table and errors, with no live key."""

import json

import httpx
import pytest
from lfx_wikivectors import __version__, client
from lfx_wikivectors.components.wikivectors import (
    WikiVectorsAnswerComponent,
    WikiVectorsCheckClaimsComponent,
    WikiVectorsFactsComponent,
    WikiVectorsPageComponent,
    WikiVectorsSearchComponent,
    WikiVectorsTablesComponent,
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
        key = (request.method, str(request.url.raw_path.decode("ascii")))
        if key not in routes:
            key = (request.method, request.url.path)
        status, body = routes[key]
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
        (WikiVectorsCheckClaimsComponent, "claims"),
        (WikiVectorsPageComponent, "title"),
        (WikiVectorsFactsComponent, "title"),
        (WikiVectorsTablesComponent, "title"),
    ]:
        inp = next(i for i in cls.inputs if i.name == field)
        assert inp.tool_mode, cls.__name__
    for cls in (
        WikiVectorsSearchComponent,
        WikiVectorsCheckClaimsComponent,
        WikiVectorsFactsComponent,
        WikiVectorsTablesComponent,
    ):
        table = next(o for o in cls.outputs if o.name == "dataframe")
        assert table.tool_mode is False, cls.__name__


def test_agent_tool_names():
    import asyncio

    async def names():
        out = []
        for cls in (
            WikiVectorsSearchComponent,
            WikiVectorsAnswerComponent,
            WikiVectorsCheckClaimsComponent,
            WikiVectorsPageComponent,
            WikiVectorsFactsComponent,
            WikiVectorsTablesComponent,
        ):
            c = cls()
            c.set(api_key=KEY)
            out.append([t.name for t in await c.to_toolkit()])
        return out

    assert asyncio.run(names()) == [
        ["search_wikipedia"],
        ["answer_from_wikipedia"],
        ["check_wikipedia_claims"],
        ["get_wikipedia_page"],
        ["get_wikipedia_facts"],
        ["get_wikipedia_tables"],
    ]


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


def test_extension_version_matches_package():
    from pathlib import Path

    ext = json.loads(
        (Path(__file__).resolve().parents[1] / "src" / "lfx_wikivectors" / "extension.json").read_text(encoding="utf-8")
    )
    assert ext["version"] == __version__


def test_check_claims_lines_and_table_share_one_call(api, monkeypatch):
    timeouts = []
    routes, seen = api
    orig = client.httpx.request

    def spy_request(method, url, **kw):
        timeouts.append(kw.get("timeout"))
        return orig(method, url, **kw)

    monkeypatch.setattr(client.httpx, "request", spy_request)
    routes[("POST", "/v1/answer")] = (
        200,
        {
            "answered": 1,
            "checks": [
                {
                    "name": "check_1",
                    "question": "Was Ada Lovelace born in 1815?",
                    "type": "yes_no",
                    "answered": True,
                    "value": True,
                    "answer": "Yes",
                    "detail": "Ada Lovelace was born on 10 December 1815 [1].",
                    "sources": [{"ref": 1, "title": "Ada Lovelace", "permalink": HIT["permalink"]}],
                },
                {
                    "name": "check_2",
                    "question": "What did I eat today?",
                    "type": "yes_no",
                    "answered": False,
                    "no_answer_reason": "Not covered by Wikipedia.",
                },
            ],
        },
    )
    c = WikiVectorsCheckClaimsComponent()
    c.set(api_key=KEY, claims="Was Ada Lovelace born in 1815?\nWhat did I eat today?", check_type="yes_no")
    text = c.check_wikipedia_claims().text
    df = c.check_claims_dataframe()
    assert len(seen) == 1
    assert timeouts == [72.0]
    assert json.loads(seen[0].content) == {
        "checks": [
            {"question": "Was Ada Lovelace born in 1815?", "type": "yes_no"},
            {"question": "What did I eat today?", "type": "yes_no"},
        ]
    }
    assert "Answered 1 of 2 checks:" in text
    assert "- check_1: True — Was Ada Lovelace born in 1815?" in text
    assert f"[1] Ada Lovelace: {HIT['permalink']}" in text
    assert "- check_2: No answer. Not covered by Wikipedia." in text
    assert list(df["name"]) == ["check_1", "check_2"]
    assert list(df["answered"]) == [True, False]
    assert list(df["source_permalink"]) == [HIT["permalink"], ""]


def test_check_claims_json_and_choice_options(api):
    routes, seen = api
    routes[("POST", "/v1/answer")] = (
        200,
        {
            "answered": 2,
            "checks": [
                {
                    "name": "born",
                    "question": "What year was Ada Lovelace born?",
                    "type": "number",
                    "answered": True,
                    "value": 1815,
                    "answer": "1815",
                    "detail": "1815 [1].",
                    "sources": [{"ref": 1, "title": "Ada Lovelace", "permalink": HIT["permalink"]}],
                },
                {
                    "name": "height",
                    "question": "Is Mount Everest over or under 30,000 ft?",
                    "type": "choice",
                    "answered": True,
                    "value": "under",
                    "answer": "under",
                    "detail": "29,031.7 ft [1].",
                    "sources": [{"ref": 1, "title": "Mount Everest", "permalink": "https://en.wikipedia.org/w/index.php?title=Mount_Everest&oldid=2"}],
                },
            ],
        },
    )
    payload = json.dumps(
        [
            {"name": "born", "question": "What year was Ada Lovelace born?", "type": "number"},
            {"name": "height", "question": "Is Mount Everest over or under 30,000 ft?", "options": ["over", "under"]},
        ]
    )
    c = WikiVectorsCheckClaimsComponent()
    c.set(api_key=KEY, claims=payload, check_type="text")
    text = c.check_wikipedia_claims().text
    assert json.loads(seen[0].content) == {
        "checks": [
            {"name": "born", "question": "What year was Ada Lovelace born?", "type": "number"},
            {
                "name": "height",
                "question": "Is Mount Everest over or under 30,000 ft?",
                "type": "choice",
                "options": ["over", "under"],
            },
        ]
    }
    assert "- born: 1815" in text
    assert "- height: under" in text


def test_check_claims_choice_uses_comma_options_and_validates(api):
    routes, seen = api
    routes[("POST", "/v1/answer")] = (200, {"answered": 1, "checks": [{"name": "c1", "answered": True, "value": "A"}]})
    c = WikiVectorsCheckClaimsComponent()
    c.set(api_key=KEY, claims="Pick A or B", check_type="choice", options="A, B")
    c.check_wikipedia_claims()
    assert json.loads(seen[0].content) == {"checks": [{"question": "Pick A or B", "type": "choice", "options": ["A", "B"]}]}

    # Validation errors make no HTTP call
    c2 = WikiVectorsCheckClaimsComponent()
    c2.set(api_key=KEY, claims="", check_type="yes_no")
    assert "invalid_request" in c2.check_wikipedia_claims().text
    c2.set(claims="\n".join(f"Q{i}" for i in range(11)), check_type="yes_no")
    assert "invalid_request" in c2.check_wikipedia_claims().text
    c2.set(claims="Pick one", check_type="choice", options="only-one")
    assert "invalid_request" in c2.check_wikipedia_claims().text
    c2.set(claims="[not json", check_type="yes_no")
    assert "invalid_request" in c2.check_wikipedia_claims().text
    assert len(seen) == 1


def test_check_claims_new_input_makes_new_call(api):
    routes, seen = api
    routes[("POST", "/v1/answer")] = (200, {"answered": 1, "checks": [{"name": "c1", "answered": True, "value": True}]})
    c = WikiVectorsCheckClaimsComponent()
    c.set(api_key=KEY, claims="First claim?", check_type="yes_no")
    c.check_wikipedia_claims()
    c.set(claims="Second claim?")
    c.check_wikipedia_claims()
    assert [json.loads(r.content)["checks"][0]["question"] for r in seen] == ["First claim?", "Second claim?"]


def test_facts_formats_text_and_table_and_quotes_title(api):
    routes, seen = api
    routes[("GET", "/v1/pages/AC%2FDC/facts")] = (
        200,
        {
            "found": True,
            "title": "AC/DC",
            "permalink": "https://en.wikipedia.org/w/index.php?title=AC/DC&oldid=9",
            "revision_id": 9,
            "license": "CC BY-SA 4.0",
            "infobox": {
                "type": "musical artist",
                "facts": [
                    {"section": "", "label": "Origin", "value": "Sydney, Australia"},
                    {"section": "Members", "label": "Lead guitar", "value": "Angus Young"},
                ],
            },
        },
    )
    c = WikiVectorsFactsComponent()
    c.set(api_key=KEY, title="AC/DC")
    text = c.get_wikipedia_facts().text
    df = c.facts_dataframe()
    assert len(seen) == 1
    assert "AC/DC (musical artist)" in text
    assert "- Origin: Sydney, Australia" in text
    assert "- Members / Lead guitar: Angus Young" in text
    assert "oldid=9 (CC BY-SA 4.0)" in text
    assert list(df["label"]) == ["Origin", "Lead guitar"]
    assert list(df["value"]) == ["Sydney, Australia", "Angus Young"]
    assert list(df["revision_id"]) == [9, 9]


def test_facts_not_found_and_empty_infobox(api):
    routes, _ = api
    routes[("GET", "/v1/pages/Missing/facts")] = (200, {"found": False, "query": "Missing"})
    routes[("GET", "/v1/pages/NoBox/facts")] = (200, {"found": True, "title": "NoBox", "infobox": {"facts": []}})
    c = WikiVectorsFactsComponent()
    c.set(api_key=KEY, title="Missing")
    assert c.get_wikipedia_facts().text == 'No Wikipedia page found for "Missing".'
    c.set(title="NoBox")
    assert c.get_wikipedia_facts().text == "NoBox has no infobox facts."


def test_tables_formats_text_and_dataframe_and_table_number(api):
    routes, seen = api
    routes[("GET", "/v1/pages/Tokyo/tables?table=2")] = (
        200,
        {
            "found": True,
            "title": "Tokyo",
            "permalink": "https://en.wikipedia.org/w/index.php?title=Tokyo&oldid=5",
            "revision_id": 5,
            "license": "CC BY-SA 4.0",
            "tables": [
                {
                    "index": 2,
                    "section": "Climate",
                    "caption": "Climate data for Tokyo",
                    "columns": ["Month", "Jan", "Jul"],
                    "rows": [
                        ["Mean high °C", "9.8", "29.2"],
                        ["Mean low °C", "1.2", "22.1"],
                        ["Rainfall mm", "59.7", "163.6"],
                    ],
                    "rows_total": 3,
                    "notes": ["Source: JMA"],
                }
            ],
        },
    )
    c = WikiVectorsTablesComponent()
    c.set(api_key=KEY, title="Tokyo", table=2, max_rows=2)
    text = c.get_wikipedia_tables().text
    df = c.tables_dataframe()
    assert len(seen) == 1
    assert "Table 2 (Climate: Climate data for Tokyo), 3 rows" in text
    assert "Month | Jan | Jul" in text
    assert "(showing 2 of 3 rows)" in text
    assert "Note: Source: JMA" in text
    assert "oldid=5 (CC BY-SA 4.0)" in text
    assert list(df.columns) == ["Month", "Jan", "Jul"]
    assert len(df) == 3
    assert list(df["Jan"]) == ["9.8", "1.2", "59.7"]


def test_tables_edge_cases_and_validation(api):
    routes, seen = api
    routes[("GET", "/v1/pages/Tokyo/tables")] = (200, {"found": True, "title": "Tokyo", "status": "pending"})
    routes[("GET", "/v1/pages/Empty/tables")] = (
        200,
        {"found": True, "title": "Empty", "permalink": "https://en.wikipedia.org/w/index.php?title=Empty&oldid=1", "tables": []},
    )
    routes[("GET", "/v1/pages/Nope/tables")] = (200, {"found": False, "query": "Nope"})
    c = WikiVectorsTablesComponent()
    c.set(api_key=KEY, title="Tokyo", table=0)
    assert "still reading its tables" in c.get_wikipedia_tables().text
    c.set(title="Empty", table=0)
    assert "Empty has no data tables." in c.get_wikipedia_tables().text
    c.set(title="Nope", table=0)
    assert c.get_wikipedia_tables().text == 'No Wikipedia page found for "Nope".'
    before = len(seen)
    c.set(title="Tokyo", table=-1)
    assert "invalid_request" in c.get_wikipedia_tables().text
    assert len(seen) == before
