"""Search NIH RePORTER for federally funded research projects."""

from typing import Annotated, Literal

from fastmcp import Context
from fastmcp.exceptions import ToolError
from pydantic import Field

from src.core.app import mcp
from src.tools.nih_client import (
    PROJECTS_ENDPOINT,
    SUMMARY_FIELDS,
    clean_date,
    post_nih_api,
)

# Map user-friendly text_fields values to API search_field strings
_SEARCH_FIELD_MAP: dict[str, str] = {
    "all": "",
    "title": "projecttitle",
    "abstract": "abstracttext",
    "terms": "terms",
}


def _parse_pi_name(name: str) -> dict[str, str]:
    """Parse a PI name string into an API-compatible dict.

    "Smith, John" -> {"first_name": "John", "last_name": "Smith"}
    "Smith"       -> {"any_name": "Smith"}
    """
    if "," in name:
        parts = [p.strip() for p in name.split(",", 1)]
        return {"first_name": parts[1], "last_name": parts[0]}
    return {"any_name": name}


def _build_criteria(
    *,
    text: str | None,
    text_operator: str | None,
    text_fields: str | None,
    pi_name: str | None,
    organization: str | None,
    activity_codes: list[str] | None,
    agencies: list[str] | None,
    fiscal_years: list[int] | None,
    funding_mechanism: list[str] | None,
    spending_categories: list[int] | None,
    states: list[str] | None,
    award_amount_min: int | None,
    award_amount_max: int | None,
    project_start_after: str | None,
    project_start_before: str | None,
    exclude_subprojects: bool,
    include_active_only: bool,
    sort_by: str,
) -> dict:
    """Translate tool parameters into NIH API criteria dict."""
    criteria: dict = {}

    if text:
        criteria["advanced_text_search"] = {
            "operator": text_operator or "and",
            "search_field": _SEARCH_FIELD_MAP.get(text_fields or "all", ""),
            "search_text": text,
        }

    if pi_name:
        criteria["pi_names"] = [_parse_pi_name(pi_name)]

    if organization:
        criteria["org_names"] = [organization]

    if activity_codes:
        criteria["activity_codes"] = activity_codes

    if agencies:
        criteria["agencies"] = agencies

    if fiscal_years:
        criteria["fiscal_years"] = fiscal_years

    if funding_mechanism:
        criteria["funding_mechanism"] = funding_mechanism

    if spending_categories:
        criteria["spending_categories"] = {
            "values": spending_categories,
            "match_all": False,
        }

    if states:
        criteria["org_states"] = states

    if award_amount_min is not None or award_amount_max is not None:
        amount_range: dict[str, int] = {}
        if award_amount_min is not None:
            amount_range["min_amount"] = award_amount_min
        if award_amount_max is not None:
            amount_range["max_amount"] = award_amount_max
        criteria["award_amount_range"] = amount_range

    if project_start_after or project_start_before:
        date_range: dict[str, str] = {}
        if project_start_after:
            date_range["from_date"] = project_start_after
        if project_start_before:
            date_range["to_date"] = project_start_before
        criteria["project_start_date"] = date_range

    if exclude_subprojects:
        criteria["exclude_subprojects"] = True

    if include_active_only:
        criteria["include_active_projects"] = True

    if sort_by == "relevance":
        criteria["use_relevance"] = True

    return criteria


def _format_pi_names(investigators: list[dict] | None) -> list[str]:
    """Extract readable name strings from principal_investigators list."""
    if not investigators:
        return []
    names = []
    for pi in investigators:
        full = pi.get("full_name")
        if full:
            names.append(full)
            continue
        first = pi.get("first_name", "")
        last = pi.get("last_name", "")
        names.append(f"{first} {last}".strip())
    return names


def _summarize_result(project: dict) -> dict:
    """Extract summary fields from a full project result."""
    org = project.get("organization") or {}
    return {
        "appl_id": project.get("appl_id"),
        "project_num": project.get("project_num"),
        "core_project_num": project.get("core_project_num"),
        "project_title": project.get("project_title"),
        "award_amount": project.get("award_amount"),
        "activity_code": project.get("activity_code"),
        "fiscal_year": project.get("fiscal_year"),
        "pi_names": _format_pi_names(
            project.get("principal_investigators")
        ),
        "organization": org.get("org_name"),
        "project_start_date": clean_date(project.get("project_start_date")),
        "project_end_date": clean_date(project.get("project_end_date")),
    }


def _clean_dates_in_result(project: dict) -> dict:
    """Clean ISO datetime strings in a full project result."""
    date_fields = [
        "project_start_date",
        "project_end_date",
        "award_notice_date",
        "budget_start",
        "budget_end",
    ]
    cleaned = dict(project)
    for field in date_fields:
        if field in cleaned:
            cleaned[field] = clean_date(cleaned[field])
    return cleaned


@mcp.tool(
    annotations={"readOnlyHint": True, "openWorldHint": True},
    timeout=30.0,
)
async def nih_search_projects(
    text: Annotated[
        str | None,
        Field(
            description=(
                "Free-text search across project titles, abstracts, and terms. "
                "Supports multi-word queries; word matching is controlled by "
                "text_operator."
            ),
        ),
    ] = None,
    text_operator: Annotated[
        Literal["and", "or"] | None,
        Field(
            description=(
                'How multi-word text queries are combined. "and" requires all '
                'words to appear (default), "or" matches any word.'
            ),
        ),
    ] = "and",
    text_fields: Annotated[
        Literal["all", "title", "abstract", "terms"] | None,
        Field(
            description=(
                "Which text fields to search. 'all' searches titles, abstracts, "
                "and terms. 'title', 'abstract', or 'terms' restricts to that "
                "single field."
            ),
        ),
    ] = "all",
    pi_name: Annotated[
        str | None,
        Field(
            description=(
                'Principal Investigator name. Use "Last, First" for exact '
                "matching or a single name for broad matching. Partial names "
                "are supported (implicitly wildcarded)."
            ),
        ),
    ] = None,
    organization: Annotated[
        str | None,
        Field(
            description=(
                "Research organization name (implicitly wildcarded). Example: "
                '"Johns" matches "Johns Hopkins University".'
            ),
        ),
    ] = None,
    activity_codes: Annotated[
        list[str] | None,
        Field(
            description=(
                "NIH activity codes to filter by. Common codes: R01 (Research "
                "Project), R21 (Exploratory), R03 (Small Grant), P01 (Program "
                "Project), U01 (Cooperative Agreement), K01/K08/K23 (Career "
                "Development), T32 (Training Grant), F31/F32 (Fellowship)."
            ),
        ),
    ] = None,
    agencies: Annotated[
        list[str] | None,
        Field(
            description=(
                "NIH institute/center abbreviations. Examples: NCI, NIMH, "
                "NIGMS, NIAID, NHLBI, NIA, NINDS, NIDA, NICHD, NIDDK, NEI, "
                "NIBIB, NIEHS, NHGRI, NCATS, FIC, NLM, NCCIH."
            ),
        ),
    ] = None,
    fiscal_years: Annotated[
        list[int] | None,
        Field(
            description=(
                "Fiscal years to include. NIH fiscal year runs Oct 1 - Sep 30. "
                "Example: [2024, 2025]."
            ),
        ),
    ] = None,
    funding_mechanism: Annotated[
        list[str] | None,
        Field(
            description=(
                "Funding mechanism codes: RP (Research Projects), SB (SBIR/STTR), "
                "RC (Research Centers), OR (Other Research), TR (Training "
                "Individual), TI (Training Institutional), CO (Construction)."
            ),
        ),
    ] = None,
    spending_categories: Annotated[
        list[int] | None,
        Field(
            description=(
                "RCDC spending category IDs (OR logic). Common IDs: "
                "132 (Cancer), 140 (Cardiovascular), 224 (Diabetes), "
                "284 (HIV/AIDS), 338 (Infectious Diseases), 443 (Mental Health), "
                "525 (Neurosciences), 4372 (Machine Learning/AI), "
                "4531 (Data Science)."
            ),
        ),
    ] = None,
    states: Annotated[
        list[str] | None,
        Field(
            description=(
                "US state abbreviations for organization location. "
                'Example: ["CA", "MA", "NY"].'
            ),
        ),
    ] = None,
    award_amount_min: Annotated[
        int | None,
        Field(description="Minimum award amount in dollars."),
    ] = None,
    award_amount_max: Annotated[
        int | None,
        Field(description="Maximum award amount in dollars."),
    ] = None,
    project_start_after: Annotated[
        str | None,
        Field(
            description=(
                "Filter to projects starting on or after this date. "
                "Format: YYYY-MM-DD."
            ),
        ),
    ] = None,
    project_start_before: Annotated[
        str | None,
        Field(
            description=(
                "Filter to projects starting on or before this date. "
                "Format: YYYY-MM-DD."
            ),
        ),
    ] = None,
    exclude_subprojects: Annotated[
        bool,
        Field(
            description=(
                "Exclude subprojects from results. Usually True to avoid "
                "duplicate counting of large program projects."
            ),
        ),
    ] = True,
    include_active_only: Annotated[
        bool,
        Field(
            description="When True, only return currently active projects.",
        ),
    ] = False,
    detail_level: Annotated[
        Literal["summary", "full"],
        Field(
            description=(
                "'summary' returns key fields (title, PI, org, amount, dates). "
                "'full' returns all available fields including abstracts."
            ),
        ),
    ] = "summary",
    sort_by: Annotated[
        Literal["relevance", "date", "amount"],
        Field(
            description=(
                "Sort order for results. 'relevance' ranks by text match "
                "quality (best with text searches), 'date' by project start "
                "date descending, 'amount' by award amount descending."
            ),
        ),
    ] = "relevance",
    limit: Annotated[
        int,
        Field(
            description="Maximum number of results to return (1-50).",
            ge=1,
            le=50,
        ),
    ] = 10,
    offset: Annotated[
        int,
        Field(
            description=(
                "Starting index for pagination. Use with search_id to page "
                "through results."
            ),
            ge=0,
            le=14999,
        ),
    ] = 0,
    search_id: Annotated[
        str | None,
        Field(
            description=(
                "Reuse a previous search_id to page through an existing result "
                "set without re-specifying criteria. Returned in every search "
                "response."
            ),
        ),
    ] = None,
    ctx: Context = None,
) -> dict:
    """Search the NIH RePORTER database for federally funded research projects.

    NIH RePORTER (Research Portfolio Online Reporting Tools) provides access to
    data on all research projects funded by the National Institutes of Health.
    This includes grants, contracts, and intramural projects across all 27
    NIH institutes and centers.

    Text search supports multi-word queries. With text_operator="and" (default),
    all words must appear in the searched fields. With "or", any word matching
    is sufficient. Wrap phrases in quotes for exact phrase matching within the
    text parameter.

    Multiple criteria are combined with AND logic (e.g., text + agency narrows
    results to projects matching both). Within list parameters like agencies or
    activity_codes, values use OR logic.

    Common activity codes:
      R01  - Research Project Grant (most common)
      R21  - Exploratory/Developmental Research
      R03  - Small Research Grant
      P01  - Program Project Grant
      U01  - Research Project Cooperative Agreement
      K01  - Mentored Research Scientist Career Development
      K08  - Mentored Clinical Scientist Career Development
      K23  - Mentored Patient-Oriented Research Career Development
      T32  - Institutional Training Grant
      F31  - Predoctoral Fellowship
      F32  - Postdoctoral Fellowship

    Common agency abbreviations:
      NCI (Cancer), NIMH (Mental Health), NIGMS (General Medical Sciences),
      NIAID (Allergy/Infectious Diseases), NHLBI (Heart/Lung/Blood),
      NIA (Aging), NINDS (Neurological Disorders), NIDA (Drug Abuse),
      NICHD (Child Health), NIDDK (Diabetes/Digestive/Kidney)
    """
    # Validate that we have something to search for
    has_criteria = any([
        text, pi_name, organization, activity_codes, agencies,
        fiscal_years, funding_mechanism, spending_categories, states,
        award_amount_min is not None, award_amount_max is not None,
        project_start_after, project_start_before, include_active_only,
    ])

    if not has_criteria and not search_id:
        raise ToolError(
            "At least one search criterion is required. Provide text, pi_name, "
            "organization, fiscal_years, agencies, activity_codes, or another "
            "filter. Alternatively, pass a search_id to page through previous "
            "results."
        )

    # Build the API request payload
    payload: dict = {
        "offset": offset,
        "limit": limit,
    }

    if search_id:
        payload["search_id"] = search_id
    else:
        criteria = _build_criteria(
            text=text,
            text_operator=text_operator,
            text_fields=text_fields,
            pi_name=pi_name,
            organization=organization,
            activity_codes=activity_codes,
            agencies=agencies,
            fiscal_years=fiscal_years,
            funding_mechanism=funding_mechanism,
            spending_categories=spending_categories,
            states=states,
            award_amount_min=award_amount_min,
            award_amount_max=award_amount_max,
            project_start_after=project_start_after,
            project_start_before=project_start_before,
            exclude_subprojects=exclude_subprojects,
            include_active_only=include_active_only,
            sort_by=sort_by,
        )
        payload["criteria"] = criteria

    # Set include_fields for summary mode
    if detail_level == "summary":
        payload["include_fields"] = SUMMARY_FIELDS

    # Set sort field/order (relevance is handled via use_relevance in criteria)
    if sort_by == "date":
        payload["sort_field"] = "project_start_date"
        payload["sort_order"] = "desc"
    elif sort_by == "amount":
        payload["sort_field"] = "award_amount"
        payload["sort_order"] = "desc"

    if ctx:
        await ctx.info(
            f"Searching NIH RePORTER (offset={offset}, limit={limit})"
        )

    data = await post_nih_api(PROJECTS_ENDPOINT, payload)

    # Extract metadata
    meta = data.get("meta", {})
    total = meta.get("total", 0)
    properties = meta.get("properties", {})
    reporter_url = properties.get("URL")
    returned_search_id = meta.get("search_id")

    # Process results
    raw_results = data.get("results") or []
    if detail_level == "summary":
        results = [_summarize_result(r) for r in raw_results]
    else:
        results = [_clean_dates_in_result(r) for r in raw_results]

    response: dict = {
        "total": total,
        "search_id": returned_search_id,
        "reporter_url": reporter_url,
        "results": results,
    }

    if total > 15000:
        response["warning"] = (
            f"Found {total:,} results but the API limits access to the first "
            "15,000. Narrow your search by adding fiscal_years, activity_codes, "
            "agencies, or a more specific text query to ensure you can reach "
            "all results."
        )

    return response
