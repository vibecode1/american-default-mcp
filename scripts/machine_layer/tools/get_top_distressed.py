"""Tool: get_top_distressed(level, limit) -> the most distressed states or counties."""
from __future__ import annotations

from scripts.machine_layer.data_loaders import load_cdi_dataset_metadata, load_county_index
from scripts.machine_layer.tools.get_state_scorecard import SOURCE as SDI_SOURCE, state_index, state_row
from scripts.machine_layer.validators import validate_tool_input, validate_tool_output

TOOL_NAME = "get_top_distressed"


def run(level: str = "state", limit: int = 10) -> dict:
    """Rank 1 is the most distressed. States leave D.C. out (it has no rank)."""
    validate_tool_input(TOOL_NAME, {"level": level, "limit": limit})
    if level == "state":
        index = state_index()
        ranked = [state_row(p) for p in index["places"] if p.get("rank")]
        payload = {
            "level": "state",
            "index": "State Distress Index (SDI)",
            "results": ranked[:limit],
            "last_updated": index.get("last_updated"),
            "source_attribution": SDI_SOURCE,
            "url": "https://americandefault.org/states/",
        }
    else:
        payload = {
            "level": "county",
            "index": "County Distress Index (CDI)",
            "results": load_county_index()[:limit],
            "last_updated": load_cdi_dataset_metadata().get("last_updated"),
            "source_attribution": "American Default Research, County Distress Index (CDI)",
            "url": "https://americandefault.org/county-rankings/",
        }
    validate_tool_output(TOOL_NAME, payload)
    return payload
