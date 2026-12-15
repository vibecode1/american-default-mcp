"""Tool: search_counties(query, state) -> county FIPS matches by name."""
from __future__ import annotations

import unicodedata

from mcp.server.mcpserver.exceptions import ToolError

from scripts.machine_layer.data_loaders import load_county_index
from scripts.machine_layer.validators import validate_tool_input, validate_tool_output

TOOL_NAME = "search_counties"
MAX_LIMIT = 25

# Words people add or drop when naming a county; matching ignores them.
_PLACE_WORDS = {"county", "parish", "borough", "census", "area", "city", "and", "municipality", "planning", "region"}


def _words(text: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    cleaned = "".join(ch if ch.isalnum() else " " for ch in plain.replace("saint", "st"))
    return [w for w in cleaned.split() if w not in _PLACE_WORDS]


def run(query: str, state: str | None = None, limit: int = 10) -> dict:
    """Find counties whose name matches `query`, optionally within one state.

    Exact name matches come first, then names starting with the query, then
    names containing it; each group in national rank order.
    """
    args: dict[str, object] = {"query": query, "limit": limit}
    if state:
        args["state"] = state
    validate_tool_input(TOOL_NAME, args)

    q = " ".join(_words(query))
    if not q:
        raise ToolError("invalid_input: query must name a county, e.g. 'Cook' or 'Cook County'")
    st = (state or "").strip().lower()

    hits: list[tuple[int, dict]] = []
    for row in load_county_index():
        if st and st not in (row["state_abbr"].lower(), row["state_name"].lower()):
            continue
        name = " ".join(_words(row["county_name"]))
        if name == q:
            hits.append((0, row))
        elif name.startswith(q):
            hits.append((1, row))
        elif q in name:
            hits.append((2, row))
    hits.sort(key=lambda h: h[0])  # stable: keeps national rank order within a group

    payload = {
        "query": query,
        "state": state or None,
        "total_matches": len(hits),
        "results": [row for _, row in hits[: min(limit, MAX_LIMIT)]],
        "next_step": "Pass a result's fips to get_county_scorecard for the full scorecard.",
    }
    validate_tool_output(TOOL_NAME, payload)
    return payload
