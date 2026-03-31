"""Tests for nih_get_project tool."""

import pytest
from unittest.mock import AsyncMock, patch

from fastmcp.exceptions import ToolError

from src.tools.nih_get_project import nih_get_project

# In this FastMCP version, @mcp.tool decorates in-place (function stays callable).
# If a future version wraps it, access via .fn; for now, call directly.
nih_get_project_fn = getattr(nih_get_project, "fn", nih_get_project)

SAMPLE_PROJECT = {
    "appl_id": 10878415,
    "project_num": "1R24GM154192-01",
    "project_title": "Test Project",
    "award_amount": 7709519,
    "project_start_date": "2024-04-24T00:00:00",
    "project_end_date": "2029-03-31T00:00:00",
    "award_notice_date": "2024-05-01T00:00:00",
    "budget_start": "2024-04-24T00:00:00",
    "budget_end": "2025-03-31T00:00:00",
    "date_added": "2024-06-01T00:00:00",
    "abstract_text": "An important abstract.",
    "organization": {"org_name": "Test University"},
    "principal_investigators": [
        {"full_name": "DOE, JANE", "is_contact_pi": True}
    ],
}


def _api_response(*projects):
    """Build a mock API response with the given project dicts."""
    return {
        "meta": {"total": len(projects)},
        "results": list(projects),
    }


@pytest.mark.asyncio
@patch("src.tools.nih_get_project.post_nih_api", new_callable=AsyncMock)
async def test_appl_id_builds_correct_payload(mock_post):
    """appl_id should produce a payload with appl_ids criteria."""
    mock_post.return_value = _api_response(SAMPLE_PROJECT)

    await nih_get_project_fn(appl_id=10878415)

    mock_post.assert_called_once()
    payload = mock_post.call_args[0][1]
    assert payload["criteria"] == {"appl_ids": [10878415]}
    assert "include_fields" not in payload


@pytest.mark.asyncio
@patch("src.tools.nih_get_project.post_nih_api", new_callable=AsyncMock)
async def test_project_num_builds_correct_payload(mock_post):
    """project_num should produce a payload with project_nums criteria."""
    mock_post.return_value = _api_response(SAMPLE_PROJECT)

    await nih_get_project_fn(project_num="1R24GM154192-01")

    payload = mock_post.call_args[0][1]
    assert payload["criteria"] == {"project_nums": ["1R24GM154192-01"]}


@pytest.mark.asyncio
async def test_neither_param_raises_tool_error():
    """Calling with no identifier should raise ToolError."""
    with pytest.raises(ToolError, match="Provide either appl_id"):
        await nih_get_project_fn()


@pytest.mark.asyncio
@patch("src.tools.nih_get_project.post_nih_api", new_callable=AsyncMock)
async def test_no_results_raises_tool_error(mock_post):
    """Empty results should raise a helpful ToolError."""
    mock_post.return_value = _api_response()

    with pytest.raises(ToolError, match="No project found"):
        await nih_get_project_fn(appl_id=99999999)


@pytest.mark.asyncio
@patch("src.tools.nih_get_project.post_nih_api", new_callable=AsyncMock)
async def test_single_result_returns_project_dict(mock_post):
    """A single match should return the project dict directly."""
    mock_post.return_value = _api_response(SAMPLE_PROJECT.copy())

    result = await nih_get_project_fn(appl_id=10878415)

    assert isinstance(result, dict)
    assert result["appl_id"] == 10878415
    assert result["project_title"] == "Test Project"
    # Should NOT have a "note" key -- that's for multiple results
    assert "note" not in result


@pytest.mark.asyncio
@patch("src.tools.nih_get_project.post_nih_api", new_callable=AsyncMock)
async def test_multiple_results_returns_dict_with_note(mock_post):
    """Multiple matches should return a wrapper with note, total, results."""
    p1 = {**SAMPLE_PROJECT, "appl_id": 1}
    p2 = {**SAMPLE_PROJECT, "appl_id": 2}
    mock_post.return_value = _api_response(p1, p2)

    result = await nih_get_project_fn(project_num="5R01CA*")

    assert "note" in result
    assert "Multiple projects matched" in result["note"]
    assert result["total"] == 2
    assert len(result["results"]) == 2


@pytest.mark.asyncio
@patch("src.tools.nih_get_project.post_nih_api", new_callable=AsyncMock)
async def test_dates_are_cleaned(mock_post):
    """Date fields should have time components stripped."""
    mock_post.return_value = _api_response(SAMPLE_PROJECT.copy())

    result = await nih_get_project_fn(appl_id=10878415)

    assert result["project_start_date"] == "2024-04-24"
    assert result["project_end_date"] == "2029-03-31"
    assert result["award_notice_date"] == "2024-05-01"
    assert result["budget_start"] == "2024-04-24"
    assert result["budget_end"] == "2025-03-31"
    assert result["date_added"] == "2024-06-01"


@pytest.mark.asyncio
@patch("src.tools.nih_get_project.post_nih_api", new_callable=AsyncMock)
async def test_ctx_logging(mock_post):
    """When ctx is provided, it should log the lookup."""
    mock_post.return_value = _api_response(SAMPLE_PROJECT.copy())
    ctx = AsyncMock()

    await nih_get_project_fn(appl_id=10878415, ctx=ctx)

    ctx.info.assert_called_once_with("Looking up NIH project: 10878415")
