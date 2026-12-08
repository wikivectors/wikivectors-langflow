"""Small WikiVectors API client and text formatting shared by the components."""

from __future__ import annotations

from typing import Any

import httpx

from lfx_wikivectors import __version__

BASE_URL = "https://wikivectors.com"
USER_AGENT = f"lfx-wikivectors/{__version__} (+https://wikivectors.com)"
TIMEOUT = 30.0


class WikiVectorsError(Exception):
    """An error the API returned, with its code and a plain message."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def call(key: str, method: str, path: str, body: dict | None = None) -> dict:
    """One API call. Raises WikiVectorsError with the API's own message on failure.

    The key goes only in the Authorization header, never in an error message.
    """
    if not key:
        raise WikiVectorsError("missing_api_key", "Add your WikiVectors API key (get one at https://wikivectors.com).")
    try:
        r = httpx.request(
            method,
            BASE_URL + path,
            json=body,
            headers={"Authorization": "Bearer " + key, "User-Agent": USER_AGENT},
            timeout=TIMEOUT,
        )
    except httpx.HTTPError as e:
        msg = f"Could not reach WikiVectors: {type(e).__name__}"
        raise WikiVectorsError("network", msg) from None
    try:
        data = r.json()
    except ValueError:
        data = None
    if r.status_code >= 400 or not isinstance(data, dict):
        err = data.get("error") if isinstance(data, dict) else None
        if isinstance(err, dict):
            raise WikiVectorsError(err.get("code") or "error", err.get("message") or f"HTTP {r.status_code}")
        raise WikiVectorsError(f"http_{r.status_code}", f"WikiVectors answered HTTP {r.status_code}.")
    return data


def search(key: str, query: str, limit: int | None = None, max_age_days: int | None = None) -> dict:
    body: dict[str, Any] = {"query": query}
    if limit:
        body["limit"] = max(1, min(20, int(limit)))
    if max_age_days:
        body["max_age_days"] = int(max_age_days)
    return call(key, "POST", "/v1/search", body)


def answer(key: str, query: str) -> dict:
    return call(key, "POST", "/v1/answer", {"query": query})


def page(key: str, title: str, *, full: bool = False) -> dict:
    body: dict[str, Any] = {"titles": [title]}
    if full:
        body["full"] = True
    return call(key, "POST", "/v1/pages", body)


def _source(h: dict) -> str:
    link = h.get("permalink") or h.get("url") or ""
    return f"Source: {link} ({h.get('license') or 'CC BY-SA 4.0'})"


def format_search(data: dict) -> str:
    hits = data.get("results") or []
    if not hits:
        return "No Wikipedia paragraphs matched."
    out = []
    for i, h in enumerate(hits, 1):
        head = h.get("title") or ""
        if h.get("section"):
            head += " > " + h["section"]
        out.append(f"[{i}] {head}\n{h.get('text') or ''}\n{_source(h)}")
    return "\n\n".join(out)


def search_rows(data: dict) -> list[dict]:
    """One flat row per hit, for a table."""
    return [
        {
            "title": h.get("title") or "",
            "section": h.get("section") or "",
            "text": h.get("text") or "",
            "url": h.get("url") or "",
            "permalink": h.get("permalink") or "",
            "revision_id": h.get("revision_id"),
            "revised_at": h.get("revised_at") or "",
            "score": h.get("score"),
        }
        for h in data.get("results") or []
    ]


def format_answer(data: dict) -> str:
    if not data.get("answered"):
        why = data.get("no_answer_reason") or "Wikipedia does not seem to cover this."
        return f"No answer. {why}"
    out = [data.get("detail") or data.get("answer") or ""]
    srcs = data.get("sources") or []
    if srcs:
        out.append("Sources:")
        out.extend(f"[{s.get('ref')}] {s.get('title')}: {s.get('permalink') or s.get('url')}" for s in srcs)
    return "\n".join(out)


def format_page(data: dict) -> str:
    pages = data.get("pages") or []
    if not pages or not pages[0].get("found"):
        q = pages[0].get("query") if pages else ""
        return f'No Wikipedia page found for "{q}".'
    p = pages[0]
    out = [p.get("title") or ""]
    if p.get("description"):
        out.append(p["description"])
    out.append("")
    passages = p.get("passages")
    if passages:
        section = ""
        for x in passages:
            if (x.get("section") or "") != section:
                section = x.get("section") or ""
                out.append(f"## {section}")
            out.append(x.get("text") or "")
            out.append("")
    else:
        out.append(p.get("text") or "")
        out.append("")
    out.append(_source(p))
    return "\n".join(out)
