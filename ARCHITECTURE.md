# Architecture

NIH RePORTER MCP server built on FastMCP, providing 3 tools for searching NIH-funded research projects and publications.

## Component Overview

```
src/
├── core/           # Server infrastructure (FastMCP instance, loader, auth)
└── tools/          # NIH RePORTER API tools + shared HTTP client
```

### Core

- `src/core/app.py` -- Creates the shared `mcp` FastMCP instance
- `src/core/server.py` -- Bootstraps loading and selects transport (STDIO or HTTP)
- `src/core/loaders.py` -- Dynamic discovery of tools/resources/prompts/middleware at startup
- `src/core/auth.py` -- Optional JWT authentication (not used by NIH API tools)
- `src/core/logging.py` -- Logging configuration

### Tools

| File | Tool | Purpose |
|------|------|---------|
| `nih_search_projects.py` | `nih_search_projects` | Search projects by text, PI, org, funding, etc. |
| `nih_get_project.py` | `nih_get_project` | Get full details for a specific project |
| `nih_find_publications.py` | `nih_find_publications` | Find publications linked to grants |
| `nih_client.py` | (internal) | Shared HTTP client with rate limiting |

All tools are read-only (`readOnlyHint: true`) and make external API calls (`openWorldHint: true`). Each has a 30-second timeout.

## Data Flow

```
Agent                    MCP Server                    NIH API
  |                          |                            |
  |-- tool call ------------>|                            |
  |                          |-- rate limit (1 req/sec) ->|
  |                          |-- POST /v2/.../search ---->|
  |                          |<-- JSON response ----------|
  |                          |-- translate/clean -------->|
  |<-- structured result ----|                            |
```

### Request Translation

The tools translate agent-friendly parameters to the NIH API format:

- `pi_name: "Smith, John"` --> `pi_names: [{"first_name": "John", "last_name": "Smith"}]`
- `organization: "Johns Hopkins"` --> `org_names: ["Johns Hopkins"]`
- `text: "machine learning"` --> `advanced_text_search: {operator: "and", search_text: "machine learning"}`
- `sort_by: "amount"` --> `sort_field: "award_amount", sort_order: "desc"`
- `detail_level: "summary"` --> `include_fields: [curated PascalCase field list]`
- `states: ["CA"]` --> `org_states: ["CA"]`
- `spending_categories: [132]` --> `spending_categories: {values: [132], match_all: false}`

### Response Processing

- Dates stripped from `2024-04-24T00:00:00` to `2024-04-24`
- Summary mode extracts a curated subset of fields with readable PI names
- Publication results normalize field names (`coreproject` --> `core_project_num`)
- Large result sets (>15,000) include a warning about pagination limits

## Shared HTTP Client (`nih_client.py`)

- Rate limiter: async lock enforcing 1 request/second
- 30-second timeout on all requests
- Error translation: HTTP errors, timeouts, and API validation errors become `ToolError` with actionable messages
- Single module used by all three tools

## Tool Composition

Typical agent workflow:

1. `nih_search_projects(text="...", ...)` -- Browse results (summary mode)
2. `nih_get_project(appl_id=N)` -- Drill into a specific project (full detail)
3. `nih_find_publications(core_project_nums=["..."])` -- Find linked publications

Summary results include `core_project_num` to enable direct chaining to step 3 without the intermediate step 2.

## Runtime Flow

```mermaid
sequenceDiagram
  participant Agent
  participant FastMCP
  participant Tool
  participant NIH_Client as nih_client
  participant NIH_API as api.reporter.nih.gov

  Agent->>FastMCP: tool call (nih_search_projects)
  FastMCP->>Tool: validate params (Pydantic)
  Tool->>Tool: build API criteria
  Tool->>NIH_Client: post_nih_api(endpoint, payload)
  NIH_Client->>NIH_Client: rate limit (1/sec)
  NIH_Client->>NIH_API: POST /v2/projects/search
  NIH_API-->>NIH_Client: JSON response
  NIH_Client-->>Tool: parsed dict
  Tool->>Tool: clean dates, summarize
  Tool-->>FastMCP: structured dict
  FastMCP-->>Agent: tool result
```

## Dependencies

| Package | Purpose |
|---------|---------|
| `fastmcp` >= 2.11.3 | MCP server framework |
| `httpx` >= 0.28.0 | Async HTTP client for NIH API |
| `pyyaml` | Configuration |
| `python-dotenv` | Environment variable loading |
| `pyjwt` | Optional JWT authentication |

## OpenShift Deployment

- **Base image**: `registry.redhat.io/ubi9/python-311:latest`
- **Transport**: HTTP on port 8080 at `/mcp/`
- **Build**: Binary build via `oc start-build --from-dir`
- **Manifests**: BuildConfig, ImageStream, Deployment, Service, Route (TLS edge)
- **Permission fix**: Containerfile runs `chmod 644` on all Python files for non-root UID compatibility
