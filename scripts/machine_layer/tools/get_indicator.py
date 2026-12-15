"""Tool: get_indicator(slug) → compact indicator snapshot + citation."""
from __future__ import annotations

import logging

from mcp.server.mcpserver.exceptions import ToolError

from scripts.machine_layer.citation import build_indicator_citation
from scripts.machine_layer.data_loaders import (
    load_indicator_bundle,
    load_indicator_registry,
    load_site_json,
)
from scripts.machine_layer.freshness import compute_freshness
from scripts.machine_layer.schemas import (
    Citation,
    IndicatorAggregates,
    IndicatorProse,
    IndicatorResponse,
    IndicatorResponseV2,
)
from scripts.machine_layer.tools.search_indicators import rank_matches
from scripts.machine_layer.validators import validate_tool_input, validate_tool_output

logger = logging.getLogger(__name__)

TOOL_NAME = "get_indicator"

# The bundle's aggregates.extremes carries a `since-<year>` slot for EVERY year
# of an indicator's history (plus `-ex-covid` variants) so the site's
# Superlative / CrossBundleRef primitives can bind any anchor at build time.
# After the 2026-06-18 FRED-history extension, long series (savings rate to
# 1959, unemployment to 1948) carry 130+ extreme slots — which blew the MCP
# get_indicator response past its 16 KB compact-snapshot budget. The compact
# MCP form does not need every yearly anchor; it ships a fixed, bounded set of
# citation-useful epochs. The full extremes stay in the bundle for the site.
_COMPACT_EXTREME_EPOCHS = (
    "all-time",
    "all-time-ex-covid",
    "ex-covid",
    "since-2000",
    "since-2008",
    "since-2010",
    "since-2020",
)


def _compact_extremes(extremes: dict) -> dict:
    """Keep only the bounded, citation-useful epochs for the compact MCP form.

    Bounded by construction: at most len(_COMPACT_EXTREME_EPOCHS) entries
    regardless of how long the indicator's history is, so the response size
    no longer scales with history (the cause of the 16 KB-budget breach)."""
    if not isinstance(extremes, dict):
        return {}
    return {k: extremes[k] for k in _COMPACT_EXTREME_EPOCHS if k in extremes}


def _period_label(date: str, frequency: str) -> str:
    """Name a reading's period the way the indicator bundles do."""
    if frequency in ("annual", "biennial"):
        return date[:4]
    if frequency == "quarterly":
        return f"{date[:4]}-Q{(int(date[5:7]) + 2) // 3}"
    if frequency in ("monthly", "as_published"):
        return date[:7]
    return date


def _with_site_reading(slug: str, meta: dict, bundle: dict) -> tuple[dict, dict]:
    """Return (meta, bundle) corrected to what the site publishes right now.

    The uploaded copy stands, unchanged, when the site agrees with it or can't
    be read. When the site differs its reading wins, and the copy's headline and
    averages drop out until the next upload: they were written for the old
    number, and the site doesn't publish them per indicator.
    """
    site = load_site_json(f"/api/indicators/{slug}.json")
    if site is None:
        return meta, bundle

    site_meta = site.get("meta") or {}
    current = site.get("current")
    if site_meta.get("data_status") == "historical":
        return {**meta, "data_status": "historical"}, bundle
    if not isinstance(current, dict):
        return meta, bundle

    value, date = current.get("value"), current.get("date")
    if not isinstance(value, (int, float)) or not isinstance(date, str):
        logger.warning("site reading for %s is malformed; using the copy", slug)
        return meta, bundle
    if (
        value == bundle.get("latest_value")
        and date == bundle.get("latest_date")
        and site_meta.get("source_url") == meta["source_url"]
    ):
        return meta, bundle

    frequency = site_meta.get("frequency") or meta["frequency"]
    return (
        {
            **meta,
            "source": site_meta.get("source") or meta["source"],
            "source_url": site_meta.get("source_url") or meta["source_url"],
            "frequency": frequency,
            "data_status": site_meta.get("data_status"),
            "trend_suppressed": site_meta.get("trend_suppressed"),
        },
        {
            **bundle,
            "latest_value": value,
            "latest_period": _period_label(date, frequency),
            "latest_date": date,
            "data": site.get("data") or bundle.get("data"),
            "prose": None,
            "aggregates": None,
            "series_breaks": site_meta.get("series_breaks") or [],
        },
    )


# A plain-English name counts as exact when it matches a slug, brand or name
# word for word (search scores those 1.0, 0.95 and 0.85).
_EXACT_NAME_SCORE = 0.85


def resolve_slug(raw: str) -> str:
    """Accept a slug, an indicator id, or the indicator's plain name.

    Agents often pass "unemployment rate" or "savings_rate"; both resolve when
    they name exactly one indicator. Anything else is returned unchanged for
    the normal checks, or fails as slug_not_found with the closest slugs.
    """
    if not isinstance(raw, str):
        return raw
    registry = load_indicator_registry()
    text = raw.strip()
    if text in registry["by_slug"]:
        return text
    if text in registry["id_to_slug"]:
        return registry["id_to_slug"][text]
    if not text or len(text) > 256:
        return raw
    matches = rank_matches(text)
    exact = [m for m in matches if m[0] >= _EXACT_NAME_SCORE]
    if len(exact) == 1 or (exact and exact[0][0] > exact[1][0]):
        return exact[0][2]
    if text == text.lower() and all(c.isalnum() or c == "-" for c in text):
        return raw  # slug-shaped: let the normal not-found error speak
    hint = ", ".join(m[2] for m in matches[:3]) or "none; try search_indicators"
    raise ToolError(f"slug_not_found: no indicator named {raw!r}. Closest slugs: {hint}")


def _build_response(slug: str, response_version: str, tool_name: str) -> dict:
    """Build one validated indicator response for a supported contract.

    Returns a JSON-serializable dict. The raw 300+ point data series is
    intentionally omitted — consumers needing the full series hit
    `https://americandefault.org/api/indicators/{slug}.json`.

    Raises ToolError("slug_not_found: ...") for unknown slugs,
    ToolError("invalid_input: ...") for schema-invalid input,
    ToolError("output_schema_violation: ...") if the handler ships a
    response that fails the output contract.
    """
    registry = load_indicator_registry()
    meta = registry["by_slug"].get(slug)
    if not meta:
        raise ToolError(f"slug_not_found: unknown indicator slug '{slug}'")

    bundle = load_indicator_bundle(slug)
    if bundle is None:
        raise ToolError(f"slug_not_found: bundle file missing for '{slug}'")

    try:
        site_meta, site_bundle = _with_site_reading(slug, meta, bundle)
        return _assemble(slug, site_meta, site_bundle, response_version, tool_name)
    except (AttributeError, KeyError, TypeError, ValueError, ToolError) as exc:
        logger.warning("site reading for %s did not fit; using the copy: %s", slug, exc)
    return _assemble(slug, meta, bundle, response_version, tool_name)


def _assemble(
    slug: str, meta: dict, bundle: dict, response_version: str, tool_name: str
) -> dict:
    """Turn one (meta, bundle) reading into the validated public response."""
    latest_value = bundle.get("latest_value")
    latest_period = bundle.get("latest_period")
    latest_date = bundle.get("latest_date")
    data_array = bundle.get("data") or []
    historical = meta.get("data_status") == "historical"

    # An indicator is "awaiting_population" when the bundle has no data
    # points AND no non-zero latest value. Don't raise — return metadata
    # so agents can discover the slug exists but data isn't populated yet.
    awaiting = (not data_array) and (latest_value in (0, None))

    prose_obj = None if historical else bundle.get("prose")
    prose = IndicatorProse(**prose_obj) if isinstance(prose_obj, dict) else None

    aggregates_obj = bundle.get("aggregates")
    aggregates: IndicatorAggregates | None = None
    if isinstance(aggregates_obj, dict) and not awaiting and not historical:
        aggregates = IndicatorAggregates(
            period_averages=aggregates_obj.get("period_averages") or {},
            extremes=_compact_extremes(aggregates_obj.get("extremes") or {}),
            sustained_runs=aggregates_obj.get("sustained_runs") or [],
        )

    display = meta.get("branded_name") or meta["name"]

    citation_dict = build_indicator_citation(
        name=meta["name"],
        branded_name=meta.get("branded_name"),
        source=meta["source"],
        source_url=meta["source_url"],
        slug=slug,
        latest_value=None if awaiting else latest_value,
        latest_period=None if awaiting else latest_period,
        unit=meta["unit"],
        historical=historical,
    )

    # Freshness — `as_of_date` is the latest data point; `freshness_warning`
    # fires when it exceeds the per-frequency threshold. Stubs return
    # (None, False) — the `awaiting_population` status carries that signal
    # already, so doubling up via `freshness_warning=True` is noise.
    if awaiting:
        as_of_date, freshness_warning = None, False
    elif historical:
        as_of_date = latest_date or latest_period
        freshness_warning = True
    else:
        as_of_date, freshness_warning = compute_freshness(
            latest_date or latest_period,
            meta.get("freshness_cadence") or meta.get("frequency"),
            observation_frequency=meta.get("frequency"),
        )

    common_fields = {
        "status": "awaiting_population" if awaiting else "ok",
        "slug": slug,
        "branded_name": display,
        "name": meta["name"],
        "unit": meta["unit"],
        "frequency": meta["frequency"],
        "direction": meta["direction"],
        "category": meta.get("category"),
        "latest_value": None if awaiting or historical else latest_value,
        "latest_period": None if awaiting or historical else latest_period,
        "source": meta["source"],
        "source_url": meta["source_url"],
        "url": f"https://americandefault.org/indicators/{slug}/",
        "aggregates": aggregates,
        "prose": prose,
        "citation": Citation(**citation_dict),
        "as_of_date": as_of_date,
        "freshness_warning": freshness_warning,
    }
    if response_version == "v1":
        response = IndicatorResponse(**common_fields)
    elif response_version == "v2":
        response = IndicatorResponseV2(
            **common_fields,
            trend_suppressed=meta.get("trend_suppressed"),
            series_breaks=[
                boundary
                for boundary in (bundle.get("series_breaks") or [])
                if isinstance(boundary, dict)
            ],
        )
    else:  # Defensive: public callers are rejected before this helper.
        raise ToolError(f"unsupported_version: {response_version!r}")

    payload = response.model_dump(mode="json")
    validate_tool_output(tool_name, payload)
    return payload


def run(slug: str) -> dict:
    """Fetch the original v1 response shape under its byte-stable schema.

    The raw 300+ point data series is intentionally omitted. Additive response
    fields never land here; callers that need comparison-safety metadata use
    ``get_indicator_v2`` explicitly.
    """
    slug = resolve_slug(slug)
    validate_tool_input(TOOL_NAME, {"slug": slug})
    return _build_response(slug, response_version="v1", tool_name=TOOL_NAME)
