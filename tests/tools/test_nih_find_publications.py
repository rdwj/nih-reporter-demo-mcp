"""Tests for nih_find_publications tool."""

import pytest
from unittest.mock import AsyncMock, patch

from fastmcp.exceptions import ToolError

from src.tools.nih_find_publications import nih_find_publications

# In this FastMCP version, @mcp.tool returns the original function
# with __fastmcp__ metadata -- no .fn wrapper needed.
nih_find_publications_fn = nih_find_publications

MOCK_API_RESPONSE = {
    "meta": {"total": 2},
    "results": [
        {"coreproject": "R01CA123456", "pmid": 33298401, "applid": 11092316},
        {"coreproject": "R01CA123456", "pmid": 34501234, "applid": 11092316},
    ],
}


@pytest.fixture
def mock_post():
    with patch("src.tools.nih_find_publications.post_nih_api", new_callable=AsyncMock) as m:
        m.return_value = MOCK_API_RESPONSE
        yield m


@pytest.mark.asyncio
async def test_core_project_nums_builds_correct_payload(mock_post):
    await nih_find_publications_fn(core_project_nums=["R01CA123456"])

    mock_post.assert_called_once()
    _, payload = mock_post.call_args.args
    assert payload["criteria"] == {"core_project_nums": ["R01CA123456"]}


@pytest.mark.asyncio
async def test_pmids_builds_correct_payload(mock_post):
    await nih_find_publications_fn(pmids=[33298401, 34501234])

    payload = mock_post.call_args.args[1]
    assert payload["criteria"] == {"pmids": [33298401, 34501234]}


@pytest.mark.asyncio
async def test_appl_ids_builds_correct_payload(mock_post):
    await nih_find_publications_fn(appl_ids=[11092316])

    payload = mock_post.call_args.args[1]
    assert payload["criteria"] == {"appl_ids": [11092316]}


@pytest.mark.asyncio
async def test_multiple_criteria_combined(mock_post):
    await nih_find_publications_fn(
        core_project_nums=["R01CA*"], pmids=[33298401]
    )

    payload = mock_post.call_args.args[1]
    assert payload["criteria"]["core_project_nums"] == ["R01CA*"]
    assert payload["criteria"]["pmids"] == [33298401]


@pytest.mark.asyncio
async def test_no_criteria_raises_tool_error():
    with pytest.raises(ToolError, match="At least one search criterion"):
        await nih_find_publications_fn()


@pytest.mark.asyncio
async def test_response_fields_normalized(mock_post):
    result = await nih_find_publications_fn(core_project_nums=["R01CA123456"])

    assert result["total"] == 2
    first = result["results"][0]
    assert "core_project_num" in first
    assert "appl_id" in first
    assert "coreproject" not in first
    assert "applid" not in first
    assert first["core_project_num"] == "R01CA123456"
    assert first["appl_id"] == 11092316
    assert first["pmid"] == 33298401


@pytest.mark.asyncio
async def test_pagination_params_passed(mock_post):
    await nih_find_publications_fn(
        pmids=[12345], limit=100, offset=200
    )

    payload = mock_post.call_args.args[1]
    assert payload["offset"] == 200
    assert payload["limit"] == 100


@pytest.mark.asyncio
async def test_empty_results(mock_post):
    mock_post.return_value = {"meta": {"total": 0}, "results": []}

    result = await nih_find_publications_fn(core_project_nums=["NONEXISTENT"])

    assert result["total"] == 0
    assert result["results"] == []


@pytest.mark.asyncio
async def test_unknown_fields_preserved(mock_post):
    """Fields not in the rename map pass through unchanged."""
    mock_post.return_value = {
        "meta": {"total": 1},
        "results": [
            {"coreproject": "R01X", "pmid": 111, "applid": 222, "extra_field": "val"}
        ],
    }

    result = await nih_find_publications_fn(pmids=[111])

    first = result["results"][0]
    assert first["extra_field"] == "val"
    assert first["core_project_num"] == "R01X"
