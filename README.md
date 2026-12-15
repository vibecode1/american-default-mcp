# American Default Research MCP

Read-only research tools for U.S. household financial distress: economic
indicators, state and county distress scores, and the American Distress Index, with dates,
original publishers, and citations. The public service requires no account or
API key for normal use. It does not access private homeowner records or expose
the warehouse, arbitrary SQL, or financial transactions.

## Connect to the hosted service

Endpoint: **https://mcp.americandefault.org/mcp**

Transport: Streamable HTTP. Public documentation:
https://americandefault.org/press/mcp/

- **Claude** (web, desktop, mobile): Settings, Connectors, Add custom connector,
  paste the URL above.
- **ChatGPT**: turn on Developer mode (Settings, Apps, Advanced settings), then
  create a connector with the URL above and no sign-in.
- **Claude Code**: `claude mcp add --transport http american-default https://mcp.americandefault.org/mcp`
- **Cursor**: add `{"mcpServers": {"american-default": {"url": "https://mcp.americandefault.org/mcp"}}}`
  to `~/.cursor/mcp.json`.

Directory publication is a separate platform review; this README does not claim
that any platform has approved the listing.

The server is stateless: every call is a plain JSON POST, with no session and no
event stream (GET returns 405). Limits: 60 calls a minute and 600 an hour per
app, and 100 a minute per network.
The static JSON endpoints are the suitable route for permitted bulk downloads.
HTTP clients reading the website or its JSON endpoints should send a descriptive
User-Agent identifying their application. Cloudflare Pages may reject a library's
default identity with error 1010; a descriptive application name works without
impersonating a browser. The hosted MCP transport is a separate endpoint.

## Domain discovery

The main domain advertises the connector at
`https://americandefault.org/.well-known/ai-catalog.json`. Its entry points to
`https://mcp.americandefault.org/mcp/server-card`, using the experimental
[MCP Server Card format](https://github.com/modelcontextprotocol/ext-server-card).
This format describes identity and connection details; tools remain discoverable
through the MCP protocol.

For clients using Cloudflare's earlier discovery convention, both domains serve
`/.well-known/mcp/server-card.json`. That compatibility card includes the exact
tool descriptions and input schemas returned by the running SDK. The main-domain
route proxies only this public metadata from the MCP host, without forwarding
cookies or authorization. Cards support CORS, HEAD and conditional ETag requests.
The registry metadata supplies the same name and version used at initialization.
Discovery metadata does not grant access or guarantee agent recommendations.

## Research examples

- Find indicators about mortgage delinquency, then retrieve the latest reading
  with its period and source.
- Find King County, Washington's FIPS code by name, then retrieve its county
  distress scorecard.
- List the ten most distressed states, then compare Texas and Florida.
- Retrieve the latest American Distress Index, its domains, and its historical
  reading. The index describes conditions and does not forecast outcomes.

## Tools

| Tool | Input | Result |
|---|---|---|
| `search_indicators` | `query`, optional `limit` (maximum 50) | Matching indicators and public page links |
| `get_indicator_v2` | `slug`, `response_version: "v2"` | Latest reading, sources, citations, freshness and comparison warnings |
| `get_indicator` | `slug` | Legacy v1 reading and citations |
| `get_county_scorecard` | County `fips` | Score, domains, findings, dates and citations |
| `search_counties` | `query`, optional `state`, `limit` (maximum 25) | Counties matching a name, with FIPS, score, rank and page |
| `get_state_scorecard` | `state` (code or name) | State Distress Index rank, score, fifth and four credit measures |
| `get_top_distressed` | `level` (`state` or `county`), `limit` (maximum 50) | Most distressed places, most distressed first |
| `get_adi_composite` | None | Latest published quarter, domains and historical context |
| `get_cross_correlations` | Indicator `slug` | Validated research relationships; empty results are normal |

Both indicator tools accept a slug, an indicator id, or a plain name such as
"unemployment rate"; a name that fits no single indicator fails with the closest
slugs. Prefer v2 when comparing indicators. A series break or a suppressed trend means
readings may not be comparable. Observation frequency and release cadence can
differ: freshness uses the source's declared `freshness_cadence` when present.
Monthly dates retain their original first-of-month convention, while warning
age starts at the reporting month's end. Historical indicators are not presented
as current. Full histories, where available, are at
`https://americandefault.org/api/indicators/{slug}.json`.

## Source and installation

This public repository is a source reference for the hosted connector. The
production service also uses shared formatting, index metadata and public data
files maintained separately. Cloning this repository alone does not provide a
complete local data installation. Connect to the hosted endpoint above for
normal use; no local process, API key or data download is needed.

For Cline, set the transport explicitly in `cline_mcp_settings.json`:

```json
{
  "mcpServers": {
    "american-default-research": {
      "type": "streamableHttp",
      "url": "https://mcp.americandefault.org/mcp"
    }
  }
}
```

All nine tools are read-only. Invalid slugs or county codes return errors rather
than fabricated results. The hosted HTTP health endpoint is `/up`.

## Attribution and privacy

Our analysis is free to use with attribution to American Default Research.
Source data stays under each publisher's terms; cite the source named here.
These research tools do not need conversation history, account credentials,
private documents, or personal financial details. Request bodies and bearer
credentials must not be logged. The site's privacy policy is
https://americandefault.org/privacy/.

## Directory listing

[![American Default Research on AllMCPs](https://allmcps.com/api/badge/american-default-research-2?style=shield)](https://allmcps.com/mcp/american-default-research-2?verify=fa4d8f81-778e-4788-bf5e-02d9f2663ea5)
