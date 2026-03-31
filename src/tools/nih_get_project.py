"""Get full details for a specific NIH-funded project."""

from typing import Annotated

from fastmcp import Context
from fastmcp.exceptions import ToolError
from pydantic import Field

from src.core.app import mcp
from src.tools.nih_client import PROJECTS_ENDPOINT, clean_date, post_nih_api

# Top-level date fields in the project response that should be cleaned.
_DATE_FIELDS = [
    "project_start_date",
    "project_end_date",
    "award_notice_date",
    "budget_start",
    "budget_end",
    "date_added",
]


def _clean_project_dates(project: dict) -> dict:
    """Clean ISO datetime strings in top-level date fields."""
    for field in _DATE_FIELDS:
        if field in project:
            project[field] = clean_date(project[field])
    return project


@mcp.tool(
    annotations={"readOnlyHint": True, "openWorldHint": True},
    timeout=30.0,
)
async def nih_get_project(
    appl_id: Annotated[
        int | None,
        Field(
            description=(
                "Application ID — unique numeric identifier for an NIH grant "
                "application. Example: 10878415"
            ),
        ),
    ] = None,
    project_num: Annotated[
        str | None,
        Field(
            description=(
                "Full NIH project number. Example: '5R01CA123456-03'. "
                "Format: type + activity + IC + serial + year."
            ),
        ),
    ] = None,
    ctx: Context = None,
) -> dict:
    """Get full details for a specific NIH-funded project.

    Use this after finding a project of interest via nih_search_projects.
    Accepts either an application ID (numeric, e.g. 10878415) or a full
    project number (e.g. '5R01CA123456-03'). Returns the complete record
    including abstract, all PIs, funding breakdown, and study section.
    """
    if appl_id is None and project_num is None:
        raise ToolError(
            "Provide either appl_id (numeric application ID) or "
            "project_num (full project number like '5R01CA123456-03')."
        )

    if appl_id is not None:
        criteria = {"appl_ids": [appl_id]}
    else:
        criteria = {"project_nums": [project_num]}

    payload: dict = {"criteria": criteria, "limit": 10}

    if ctx:
        identifier = appl_id if appl_id is not None else project_num
        await ctx.info(f"Looking up NIH project: {identifier}")

    data = await post_nih_api(PROJECTS_ENDPOINT, payload)

    results = data.get("results") or []
    total = data.get("meta", {}).get("total", len(results))

    if not results:
        identifier = appl_id if appl_id is not None else project_num
        raise ToolError(
            f"No project found for {'appl_id' if appl_id is not None else 'project_num'} "
            f"'{identifier}'. Verify the identifier is correct, or try "
            "nih_search_projects to find valid project numbers."
        )

    # Clean dates in all returned projects
    for project in results:
        _clean_project_dates(project)

    if len(results) == 1:
        return results[0]

    return {
        "note": (
            f"Multiple projects matched ({total} total). "
            "This can happen with project_num wildcards."
        ),
        "total": total,
        "results": results,
    }
