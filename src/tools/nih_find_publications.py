"""Find publications linked to NIH-funded projects."""

from typing import Annotated

from fastmcp import Context
from fastmcp.exceptions import ToolError
from pydantic import Field

from src.core.app import mcp
from src.tools.nih_client import PUBLICATIONS_ENDPOINT, post_nih_api

# API response fields that need renaming to match our consistent convention
_FIELD_RENAMES = {
    "coreproject": "core_project_num",
    "applid": "appl_id",
}


def _normalize_result(record: dict) -> dict:
    """Rename API response fields to consistent snake_case names."""
    return {
        _FIELD_RENAMES.get(k, k): v
        for k, v in record.items()
    }


@mcp.tool(
    annotations={"readOnlyHint": True, "openWorldHint": True},
    timeout=30.0,
)
async def nih_find_publications(
    core_project_nums: Annotated[
        list[str] | None,
        Field(
            description="Core project numbers to search. "
            "Example: ['R01CA123456']. Supports wildcard * for partial matching.",
        ),
    ] = None,
    appl_ids: Annotated[
        list[int] | None,
        Field(description="Application IDs to search for linked publications."),
    ] = None,
    pmids: Annotated[
        list[int] | None,
        Field(
            description="PubMed IDs — find which NIH grants funded "
            "a known publication.",
        ),
    ] = None,
    limit: Annotated[
        int,
        Field(description="Maximum results to return.", ge=1, le=500),
    ] = 50,
    offset: Annotated[
        int,
        Field(description="Starting position for pagination.", ge=0, le=9999),
    ] = 0,
    ctx: Context = None,
) -> dict:
    """Find publications linked to NIH-funded projects.

    Returns PubMed IDs (PMIDs) associated with grants. Search by core project
    number (e.g. 'R01CA123456', supports wildcard *), application ID, or PubMed
    ID. Use PMIDs with PubMed APIs for full citation details. Note: publication
    linkage may lag behind award dates.
    """
    criteria: dict = {}

    if core_project_nums is not None:
        criteria["core_project_nums"] = core_project_nums
    if appl_ids is not None:
        criteria["appl_ids"] = appl_ids
    if pmids is not None:
        criteria["pmids"] = pmids

    if not criteria:
        raise ToolError(
            "At least one search criterion is required: "
            "core_project_nums, appl_ids, or pmids."
        )

    payload = {
        "criteria": criteria,
        "offset": offset,
        "limit": limit,
    }

    if ctx:
        await ctx.info(
            f"Searching NIH publications (offset={offset}, limit={limit})"
        )

    data = await post_nih_api(PUBLICATIONS_ENDPOINT, payload)

    total = data.get("meta", {}).get("total", 0)
    raw_results = data.get("results") or []

    return {
        "total": total,
        "results": [_normalize_result(r) for r in raw_results],
    }
