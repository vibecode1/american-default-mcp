"""Tool: get_state_scorecard(state) -> one state's State Distress Index row."""
from __future__ import annotations

from mcp.server.mcpserver.exceptions import ToolError

from scripts.machine_layer.data_loaders import load_state_index
from scripts.machine_layer.validators import validate_tool_input, validate_tool_output

TOOL_NAME = "get_state_scorecard"
SOURCE = "American Default Research, State Distress Index (SDI)"


def state_row(place: dict) -> dict:
    """The public fields of one SDI place, plus its page."""
    slug = place["state"].lower().replace(" ", "-")
    return {
        "state": place["state"],
        "abbr": place["abbr"],
        "rank": place.get("rank"),
        "rank_tied": bool(place.get("rank_tied")),
        "score": place.get("score"),
        "fifth": place.get("fifth"),
        "fifth_label": place.get("fifth_label", ""),
        "vs_poverty_rate": place.get("vs_poverty_rate"),
        "card_90_days_late_pct": place.get("card_90_days_late_pct"),
        "auto_90_days_late_pct": place.get("auto_90_days_late_pct"),
        "mortgage_90_days_late_pct": place.get("mortgage_90_days_late_pct"),
        "collections_pct": place.get("collections_pct"),
        "url": f"https://americandefault.org/states/{slug}/",
    }


def state_index() -> dict:
    index = load_state_index()
    if index is None:
        raise ToolError("unavailable: state scores can't be read right now; try again shortly or see https://americandefault.org/states/")
    return index


def run(state: str) -> dict:
    """Look a state up by two-letter code or full name."""
    validate_tool_input(TOOL_NAME, {"state": state})
    key = state.strip().lower()
    index = state_index()
    for place in index["places"]:
        if key in (place["abbr"].lower(), place["state"].lower()):
            payload = {
                **state_row(place),
                "ranked_among": "50 states (1 = most distressed); D.C. has a score and fifth but no rank",
                "score_meaning": "Share of the 50 states and D.C. this place is more distressed than (0-100).",
                "measures": "Percent of borrowers 90+ days late (card, auto, mortgage) and percent of people with a credit file in collections.",
                "last_updated": index.get("last_updated"),
                "source_attribution": SOURCE,
                "credit_line": index.get("credit_line", ""),
            }
            validate_tool_output(TOOL_NAME, payload)
            return payload
    raise ToolError(f"state_not_found: no State Distress Index entry for {state!r}; use a two-letter code like 'TX' or a full name")
