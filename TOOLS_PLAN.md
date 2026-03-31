# Tools Plan

## Overview

An MCP server that wraps the NIH RePORTER API v2, enabling AI agents to search and analyze NIH-funded research projects and their linked publications. The API is publicly accessible (no auth required) with two POST endpoints: project search and publication search.

**Primary consumers**: AI agents performing research analysis, grant landscape exploration, funding trend analysis, and investigator/institution lookups on behalf of human users.

## Design Principles Applied

From [Anthropic's tool design guidance](https://www.anthropic.com/engineering/writing-tools-for-agents):

1. **Consolidate, don't wrap 1:1.** The NIH API has one very broad project search endpoint with ~30 criteria fields. Rather than exposing every parameter, we surface the most useful ones and pick sensible defaults. An agent that needs something niche can still reach it.

2. **Return meaningful context, not raw IDs.** Responses should include human-readable names, titles, and amounts -- not just opaque identifiers. Where the API returns both (e.g., IC codes and IC names), prefer the readable form and include the code only when the agent will need it for follow-up calls.

3. **Token efficiency.** Default to small result sets (10 items) with curated fields. Provide a `detail_level` parameter ("summary" vs "full") so agents can get compact results for browsing and expand when they find something interesting. This maps to the article's `response_format` enum pattern.

4. **Helpful error messages.** Translate API errors into actionable guidance using FastMCP's `ToolError`. Example: "Too many results (>15,000). Try adding a fiscal_years filter or narrower text search." rather than passing through raw error JSON or tracebacks.

5. **Distinct tool purposes.** Each tool maps to a clear task an agent would articulate: "search for projects", "get details on this specific project", "find publications for this grant". No overlapping tools that confuse selection.

6. **Rich tool descriptions.** The article emphasizes "describe your tool to a new hire -- make implicit context explicit." Tool docstrings should explain what NIH RePORTER is, what project numbers look like, how criteria combine (AND between fields, OR within lists), and include examples of common codes. This context goes into the function docstring, which FastMCP uses as the tool description.

7. **MCP annotations.** All three tools are read-only queries against a public API. Setting `readOnlyHint=True` lets MCP clients skip confirmation prompts. Setting `openWorldHint=True` signals that tools make external network requests.

8. **Pydantic validation at the boundary.** Use `Annotated[type, Field(...)]` with constraints (`ge`, `le`, `max_length`) to enforce parameter bounds. This catches bad input before it hits the API, producing clear validation errors automatically.

## Tools

### nih_search_projects

The primary workhorse. Searches NIH-funded projects with flexible criteria combined via AND logic.

- **MCP Annotations**: `readOnlyHint=True`, `openWorldHint=True`
- **Timeout**: 30 seconds
- **Purpose**: Search for NIH research projects matching text queries, investigator names, organizations, funding criteria, and more. Returns a paginated list of matching projects.
- **Tool Description** (docstring should convey): "Search NIH RePORTER for federally funded research projects. NIH RePORTER is the public database of all NIH-funded research grants. Multiple criteria are combined with AND logic (all must match). Within list parameters, values use OR logic (any can match). Returns matching projects with summary or full detail."

- **Parameters**:
  - `text` (string, optional): Free-text search across titles, abstracts, and terms. Searches all text fields by default.
  - `text_operator` (enum: "and" | "or", optional, default "and"): Whether all terms must appear or any term matches.
  - `text_fields` (enum: "all" | "title" | "abstract" | "terms", optional, default "all"): Which text fields to search.
  - `pi_name` (string, optional): Principal investigator name (partial match supported). Accepts "last, first" or just "last".
  - `organization` (string, optional): Organization name (partial match, e.g., "Johns Hopkins").
  - `activity_codes` (list of string, optional): Grant activity codes, e.g., ["R01", "R21"]. Common codes: R01 (research), R21 (exploratory), K01/K99 (career), P01/P30 (center), T32 (training), U01 (cooperative).
  - `agencies` (list of string, optional): NIH institute/center abbreviations, e.g., ["NCI", "NIMH"]. See tool description for full list.
  - `fiscal_years` (list of int, optional): Fiscal years to search. Omit for all years.
  - `funding_mechanism` (list of string, optional): Mechanism codes: "RP" (research), "SB" (SBIR/STTR), "RC" (centers), "TR"/"TI" (training), "OR" (other research), etc.
  - `spending_categories` (list of int, optional): RCDC category IDs. Common: 132 (Cancer), 443 (Mental Health), 525 (Neurosciences), 4372 (Machine Learning/AI), 4531 (Data Science).
  - `states` (list of string, optional): US state abbreviations, e.g., ["CA", "NY"].
  - `award_amount_min` (int, optional): Minimum award amount in dollars.
  - `award_amount_max` (int, optional): Maximum award amount in dollars.
  - `project_start_after` (string, optional): Projects starting on or after this date (YYYY-MM-DD).
  - `project_start_before` (string, optional): Projects starting on or before this date (YYYY-MM-DD).
  - `exclude_subprojects` (bool, optional, default true): Exclude subprojects from results.
  - `include_active_only` (bool, optional, default false): Only return currently active projects.
  - `detail_level` (enum: "summary" | "full", optional, default "summary"): "summary" returns title, PI, org, amount, dates, activity code. "full" adds abstract, terms, study section, funding breakdown, and all nested objects.
  - `sort_by` (enum: "relevance" | "date" | "amount", optional, default "relevance"): Sort order. "relevance" uses text match scoring, "date" sorts by project start date descending, "amount" sorts by award amount descending.
  - `limit` (int, optional, default 10, max 50): Number of results to return. Validated: `Field(ge=1, le=50)`.
  - `offset` (int, optional, default 0): Starting position for pagination. Validated: `Field(ge=0, le=14999)`.
  - `search_id` (string, optional): Reuse a previous search to page through results without resending criteria.

- **Returns**: Object with:
  - `total`: Total matching projects
  - `search_id`: ID to reuse for pagination
  - `results`: List of project objects (fields vary by `detail_level`)
  - `reporter_url`: Link to view these results in the RePORTER web app

- **Error Cases**:
  - No criteria provided → "At least one search criterion is required. Try adding a text query, PI name, or fiscal year."
  - Too many results to fully paginate (>15,000) → "Found {n} results. The API limits access to the first 15,000. Narrow your search by adding fiscal_years, activity_codes, or a text query."
  - Rate limit hit → "NIH API rate limit reached. Please wait a moment before retrying."

- **Example Usage**: An agent asked "What R01 grants is NIGMS funding for machine learning in FY2025?" would call:
  ```json
  {
    "text": "machine learning",
    "activity_codes": ["R01"],
    "agencies": ["NIGMS"],
    "fiscal_years": [2025]
  }
  ```

### nih_get_project

Retrieve full details for a specific project. This is the "drill down" tool -- once an agent finds an interesting project via search, it can get everything about it.

- **MCP Annotations**: `readOnlyHint=True`, `openWorldHint=True`
- **Timeout**: 30 seconds
- **Purpose**: Get complete details for a single NIH project by its application ID or project number.
- **Tool Description** (docstring should convey): "Get full details for a specific NIH-funded project. Use this after finding a project of interest via nih_search_projects. Accepts either an application ID (numeric, e.g. 10878415) or a full project number (e.g. '5R01CA123456-03'). Returns the complete record including abstract, all PIs, funding breakdown, and study section."

- **Parameters**:
  - `appl_id` (int, optional): Application ID (unique numeric identifier).
  - `project_num` (string, optional): Full project number (e.g., "5R01CA123456-03").
  - One of `appl_id` or `project_num` is required.

- **Returns**: Complete project record including: title, abstract, public health relevance, all PIs with names and profile IDs, organization details, funding breakdown by IC, study section, congressional district, spending categories, and all dates.

- **Error Cases**:
  - Neither parameter provided → "Provide either appl_id or project_num."
  - No matching project → "No project found for {identifier}. Check the ID -- project numbers look like '5R01CA123456-03'."
  - Ambiguous project_num matches multiple → Return all matches with a note.

- **Example Usage**: Agent drilling into a specific result:
  ```json
  {"appl_id": 10878415}
  ```

### nih_find_publications

Find PubMed publications linked to NIH-funded projects.

- **MCP Annotations**: `readOnlyHint=True`, `openWorldHint=True`
- **Timeout**: 30 seconds
- **Purpose**: Retrieve publication records associated with NIH grants. Returns PubMed IDs that can be used with PubMed APIs for full citation details.
- **Tool Description** (docstring should convey): "Find publications linked to NIH-funded projects. Returns PubMed IDs (PMIDs) associated with grants. Search by core project number (e.g. 'R01CA123456', supports wildcard *), application ID, or PubMed ID. Use PMIDs with PubMed APIs to get full citation details. Note: publication linkage may lag behind award dates."

- **Parameters**:
  - `core_project_nums` (list of string, optional): Core project numbers (e.g., ["R01CA123456"]). Supports wildcard `*`.
  - `appl_ids` (list of int, optional): Application IDs.
  - `pmids` (list of int, optional): PubMed IDs (to find which grants funded a known publication).
  - At least one parameter is required.
  - `limit` (int, optional, default 50, max 500): Number of results. Validated: `Field(ge=1, le=500)`.
  - `offset` (int, optional, default 0): Pagination offset. Validated: `Field(ge=0, le=9999)`.

- **Returns**: Object with:
  - `total`: Total linked publications
  - `results`: List of `{core_project_num, pmid, appl_id}` objects

- **Error Cases**:
  - No criteria → "Provide at least one of: core_project_nums, appl_ids, or pmids."
  - No results → "No publications found linked to {identifier}. Note: publication linkage may lag behind award dates."

- **Example Usage**: Agent finding publications for a grant:
  ```json
  {"core_project_nums": ["R01CA123456"]}
  ```

## Deferred / Not Included

These were considered and intentionally left out:

- **`nih_list_spending_categories`**: The ~300 RCDC categories could be a reference tool, but baking the most common ones into the `nih_search_projects` parameter description is more ergonomic. An agent rarely needs the full list. If needed later, this is easy to add.

- **`nih_search_by_pi` / `nih_search_by_org`**: Splitting search into specialized variants adds tool count without adding capability. The unified `nih_search_projects` handles these via `pi_name` and `organization` params. Agents are good at picking the right parameters from a single well-described tool.

- **Auto-pagination tool**: A tool that automatically fetches all pages of results would be convenient but risky -- it could trigger rate limits and dump enormous context. Better to let agents paginate explicitly with `search_id` + `offset`.

- **Aggregation/analytics tools**: "Total funding by institute" or "grant count trends" would be useful but would require client-side aggregation of many API pages. These are better built as higher-level agent workflows, not single tools.

## Implementation Order

1. **`nih_search_projects`** -- The core tool. Most agent tasks start here. Implement and test thoroughly before moving on.
2. **`nih_get_project`** -- Natural complement. Simple to implement (it's a search with a specific ID + full field set).
3. **`nih_find_publications`** -- Separate endpoint, independent implementation. Lower priority since the publication response is thin.

## Dependencies

- **httpx** (async HTTP client) -- for making POST requests to the NIH API. Already a transitive dependency of FastMCP but should be listed explicitly.
- **NIH RePORTER API v2** (`https://api.reporter.nih.gov/v2/`) -- no auth required, rate limit 1 req/sec.
- No database, no secrets, no external auth.

## Implementation Notes

### HTTP Client and Rate Limiting

- Use a shared `httpx.AsyncClient` with a 1-second rate limiter to respect NIH's rate policy.
- Set a 30-second timeout on the client as a backstop; FastMCP's `timeout=30.0` on each tool provides the user-facing timeout.

### FastMCP Patterns

- **Parameter metadata**: Use `Annotated[type, Field(description="...", ge=0, le=50)]` for all parameters. This generates clean JSON Schema for MCP clients and enforces validation before the API call.
- **Enums**: Use `Literal["summary", "full"]` for `detail_level`, `Literal["and", "or"]` for `text_operator`, etc. FastMCP converts these to JSON Schema `enum` values.
- **Error handling**: Raise `fastmcp.exceptions.ToolError` with actionable messages. Never let raw httpx exceptions or API error JSON reach the agent.
- **Annotations**: Pass `annotations={"readOnlyHint": True, "openWorldHint": True}` to `@mcp.tool()` on all three tools.
- **Structured output**: Return `dict` from all tools. FastMCP auto-creates structured content for dict returns, so agents get both human-readable text and machine-parseable data without extra work.

### API Translation

- The `detail_level` parameter maps to `include_fields` on the API side -- "summary" sends a curated field list, "full" omits `include_fields` to get everything.
- Field name translation: the API uses PascalCase for `include_fields` but snake_case everywhere else. Handle this in the implementation, not in tool parameters.
- The API returns dates as ISO 8601 with time component (`2024-04-24T00:00:00`). Strip the time component in tool responses for cleanliness.
- Translate `sort_by` convenience values to the API's `sort_field`/`sort_order`/`use_relevance` parameters internally.
- Translate `pi_name` string to the API's `pi_names` list-of-objects format internally (parse "last, first" or treat as `any_name`).
