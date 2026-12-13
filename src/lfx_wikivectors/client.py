"""Small WikiVectors API client and text formatting shared by the components."""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import quote

import httpx

from lfx_wikivectors import __version__

BASE_URL = "https://wikivectors.com"
USER_AGENT = f"lfx-wikivectors/{__version__} (+https://wikivectors.com)"
TIMEOUT = 30.0
MAX_CHECKS = 10
CHECK_TYPES = ("yes_no", "choice", "number", "text")


class WikiVectorsError(Exception):
    """An error the API returned, with its code and a plain message."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def call(key: str, method: str, path: str, body: dict | None = None, timeout: float | None = None) -> dict:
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
            timeout=timeout or TIMEOUT,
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


def _split_options(options: str | list | None) -> list[str]:
    if isinstance(options, list):
        return [str(o).strip() for o in options if str(o).strip()]
    if not options:
        return []
    return [part.strip() for part in str(options).split(",") if part.strip()]


def parse_checks(claims: str, check_type: str | None = None, options: str | list | None = None) -> list[dict[str, Any]]:
    raw = (claims or "").strip()
    if not raw:
        raise WikiVectorsError("invalid_request", "Send 1 to 10 claims or questions (one per line, or a JSON list).")

    default_type = (check_type or "").strip() or None
    if default_type and default_type not in CHECK_TYPES:
        raise WikiVectorsError("invalid_request", "check_type must be yes_no, choice, number or text.")
    default_options = _split_options(options)

    items: list[Any]
    if raw.startswith("["):
        try:
            parsed = json.loads(raw)
        except ValueError:
            raise WikiVectorsError("invalid_request", "claims starting with '[' must be a valid JSON list.") from None
        if not isinstance(parsed, list):
            raise WikiVectorsError("invalid_request", "claims JSON must be a list of 1 to 10 questions or check objects.")
        items = parsed
    else:
        items = [line.strip() for line in raw.splitlines() if line.strip()]

    if not items or len(items) > MAX_CHECKS:
        raise WikiVectorsError("invalid_request", f"Send 1 to {MAX_CHECKS} claims or questions per call.")

    out: list[dict[str, Any]] = []
    for i, item in enumerate(items):
        if isinstance(item, str):
            q = item.strip()
            if not q:
                raise WikiVectorsError("invalid_request", f"Check {i + 1} is empty.")
            entry: dict[str, Any] = {"question": q}
        elif isinstance(item, dict):
            entry = dict(item)
            q = str(entry.get("question") or "").strip()
            if not q:
                raise WikiVectorsError("invalid_request", f"Check {i + 1} needs a question.")
            entry["question"] = q
        else:
            raise WikiVectorsError("invalid_request", f"Check {i + 1} must be a string or an object.")

        if not entry.get("type"):
            if entry.get("options"):
                entry["type"] = "choice"
            elif default_type:
                entry["type"] = default_type

        if entry.get("type") == "choice":
            opts = _split_options(entry.get("options")) if "options" in entry else default_options
            if len(opts) < 2 or len(opts) > 10:
                raise WikiVectorsError("invalid_request", f"Check {i + 1}: choice checks need 2 to 10 options.")
            entry["options"] = opts

        out.append(entry)
    return out


def checks(key: str, claims: str, check_type: str | None = None, options: str | list | None = None) -> dict:
    parsed = parse_checks(claims, check_type=check_type, options=options)
    timeout = max(TIMEOUT, 60.0 + 6.0 * len(parsed))
    return call(key, "POST", "/v1/answer", {"checks": parsed}, timeout=timeout)


def facts(key: str, title: str) -> dict:
    name = (title or "").strip()
    if not name:
        raise WikiVectorsError("invalid_request", "Send a Wikipedia page title, such as Ada Lovelace.")
    return call(key, "GET", "/v1/pages/" + quote(name, safe="") + "/facts")


def tables(key: str, title: str, table: int | None = None) -> dict:
    name = (title or "").strip()
    if not name:
        raise WikiVectorsError("invalid_request", "Send a Wikipedia page title, such as Tokyo.")
    path = "/v1/pages/" + quote(name, safe="") + "/tables"
    if table is not None and int(table) != 0:
        num = int(table)
        if num < 1:
            raise WikiVectorsError("invalid_request", "table must be 1 or greater (1 is the first table, 0 = all).")
        path += f"?table={num}"
    return call(key, "GET", path)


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


def format_checks(data: dict) -> str:
    items = data.get("checks") or []
    if not items:
        return "No checks returned."
    answered = data.get("answered")
    if answered is None:
        answered = sum(1 for c in items if c.get("answered"))
    out = [f"Answered {answered} of {len(items)} checks:"]
    for i, c in enumerate(items, 1):
        name = c.get("name") or f"check_{i}"
        q = c.get("question") or ""
        if c.get("answered"):
            val = c.get("value")
            if val is None:
                val = c.get("answer") or ""
            line = f"- {name}: {val}"
            if q:
                line += f" — {q}"
            out.append(line)
            detail = c.get("detail") or ""
            if detail and str(detail).strip() != str(val).strip():
                out.append(f"  {detail}")
            for s in c.get("sources") or []:
                link = s.get("permalink") or s.get("url") or ""
                out.append(f"  [{s.get('ref')}] {s.get('title')}: {link}")
        else:
            why = c.get("no_answer_reason") or "Wikipedia does not seem to cover this."
            line = f"- {name}: No answer. {why}"
            if q:
                line += f" ({q})"
            out.append(line)
    return "\n".join(out)


def check_rows(data: dict) -> list[dict]:
    """One flat row per check, for a table."""
    rows: list[dict] = []
    for i, c in enumerate(data.get("checks") or [], 1):
        srcs = c.get("sources") or []
        first = srcs[0] if srcs else {}
        rows.append(
            {
                "name": c.get("name") or f"check_{i}",
                "question": c.get("question") or "",
                "type": c.get("type") or "",
                "answered": bool(c.get("answered")),
                "value": c.get("value"),
                "answer": c.get("answer") or "",
                "detail": c.get("detail") or "",
                "no_answer_reason": c.get("no_answer_reason") or "",
                "source_title": first.get("title") or "",
                "source_permalink": first.get("permalink") or first.get("url") or "",
            }
        )
    return rows


def format_facts(data: dict) -> str:
    if not data.get("found"):
        return f'No Wikipedia page found for "{data.get("query") or ""}".'
    box = data.get("infobox") or {}
    rows = box.get("facts") or []
    if not rows:
        return f"{data.get('title')} has no infobox facts."
    out = [f"{data.get('title')} ({box.get('type') or 'infobox'})"]
    for f in rows:
        label = f.get("label") or ""
        if f.get("section"):
            label = f"{f['section']} / {label}"
        out.append(f"- {label}: {f.get('value') or ''}")
    out.append(_source(data))
    return "\n".join(out)


def fact_rows(data: dict) -> list[dict]:
    """One flat row per infobox fact, for a table."""
    if not data.get("found"):
        return []
    box = data.get("infobox") or {}
    title = data.get("title") or ""
    box_type = box.get("type") or ""
    link = data.get("permalink") or data.get("url") or ""
    rev = data.get("revision_id")
    return [
        {
            "title": title,
            "infobox_type": box_type,
            "section": f.get("section") or "",
            "label": f.get("label") or "",
            "value": f.get("value") or "",
            "permalink": link,
            "revision_id": rev,
        }
        for f in box.get("facts") or []
    ]


def _clean_cells(cells: list[Any]) -> str:
    return " | ".join(" ".join(str(c).replace("\n", " / ").split()) for c in cells)


def format_tables(data: dict, max_rows: int = 20) -> str:
    if not data.get("found"):
        return f'No Wikipedia page found for "{data.get("query") or ""}".'
    title = data.get("title") or ""
    if data.get("status") == "pending":
        return f"{title}: we are still reading its tables. Try again in about a minute."
    tbls = data.get("tables") or []
    if not tbls:
        return f"{title} has no data tables.\n{_source(data)}"
    limit = max(1, min(500, int(max_rows or 20)))
    out = []
    for i, t in enumerate(tbls, 1):
        idx = t.get("index") or i
        where = ": ".join(p for p in (t.get("section") or "", t.get("caption") or "") if p)
        rows = t.get("rows") or []
        total = max(int(t.get("rows_total") or 0), len(rows))
        head = f"Table {idx}"
        if where:
            head += f" ({where})"
        head += f", {total} rows"
        block = [head]
        cols = t.get("columns") or []
        if cols:
            block.append(_clean_cells(cols))
        shown = rows[:limit]
        for row in shown:
            block.append(_clean_cells(row))
        if len(shown) < total:
            block.append(f"(showing {len(shown)} of {total} rows)")
        for note in t.get("notes") or []:
            block.append(f"Note: {note}")
        out.append("\n".join(block))
    out.append(_source(data))
    return "\n\n".join(out)


def _unique_columns(raw_cols: list[Any], width: int) -> list[str]:
    names: list[str] = []
    seen: dict[str, int] = {}
    for i in range(max(len(raw_cols), width)):
        base = " ".join(str(raw_cols[i]).split()) if i < len(raw_cols) else ""
        if not base:
            base = f"col_{i + 1}"
        n = seen.get(base, 0) + 1
        seen[base] = n
        names.append(base if n == 1 else f"{base}_{n}")
    return names


def table_rows(data: dict) -> list[dict]:
    """Turn returned Wikipedia table(s) into flat dict rows for a Langflow DataFrame."""
    if not data.get("found") or data.get("status") == "pending":
        return []
    tbls = data.get("tables") or []
    if not tbls:
        return []
    multi = len(tbls) > 1
    out: list[dict] = []
    for i, t in enumerate(tbls, 1):
        rows = t.get("rows") or []
        if not rows:
            continue
        width = max((len(r) for r in rows), default=0)
        cols = _unique_columns(t.get("columns") or [], width)
        idx = t.get("index") or i
        section = t.get("section") or ""
        for r in rows:
            item: dict[str, Any] = {}
            if multi:
                item["table_index"] = idx
                item["section"] = section
            for col_idx, col_name in enumerate(cols):
                item[col_name] = r[col_idx] if col_idx < len(r) else ""
            out.append(item)
    return out
