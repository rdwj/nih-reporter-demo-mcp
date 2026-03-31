"""Tests for nih_search_projects tool."""

import pytest
from unittest.mock import AsyncMock, patch

from fastmcp.exceptions import ToolError

from src.tools.nih_search_projects import (
    nih_search_projects,
    _parse_pi_name,
    _build_criteria,
    _summarize_result,
    _SEARCH_FIELD_MAP,
)
from src.tools.nih_client import SUMMARY_FIELDS

# In FastMCP 3.x the decorator returns the original function with __fastmcp__
# metadata attached, so we can call it directly.
nih_search_projects_fn = nih_search_projects


def _make_api_response(results=None, total=1, search_id="abc123"):
    """Build a mock NIH API response."""
    return {
        "meta": {
            "search_id": search_id,
            "total": total,
            "offset": 0,
            "limit": 10,
            "properties": {
                "URL": f"https://reporter.nih.gov/search/{search_id}/projects"
            },
        },
        "results": results or [],
    }


def _make_project(**overrides):
    """Build a minimal project result dict."""
    base = {
        "appl_id": 12345,
        "project_num": "5R01GM123456-03",
        "core_project_num": "R01GM123456",
        "project_title": "Test Project Title",
        "award_amount": 500000,
        "activity_code": "R01",
        "fiscal_year": 2025,
        "principal_investigators": [
            {
                "profile_id": 999,
                "first_name": "Jane",
                "last_name": "Doe",
                "full_name": "JANE DOE",
                "is_contact_pi": True,
            }
        ],
        "organization": {
            "org_name": "UNIVERSITY OF TESTING",
            "org_city": "Testville",
            "org_state": "CA",
        },
        "project_start_date": "2023-04-01T00:00:00",
        "project_end_date": "2028-03-31T00:00:00",
    }
    base.update(overrides)
    return base


# -- Unit tests for helper functions --


class TestParsePiName:
    def test_last_comma_first(self):
        assert _parse_pi_name("Smith, John") == {
            "first_name": "John",
            "last_name": "Smith",
        }

    def test_single_name_uses_any_name(self):
        assert _parse_pi_name("Smith") == {"any_name": "Smith"}

    def test_extra_spaces_stripped(self):
        result = _parse_pi_name("  Doe ,  Jane  ")
        assert result == {"first_name": "Jane", "last_name": "Doe"}

    def test_name_with_multiple_commas(self):
        """Only the first comma is used as the split point."""
        result = _parse_pi_name("Smith, John, III")
        assert result["last_name"] == "Smith"
        assert result["first_name"] == "John, III"


class TestBuildCriteria:
    def _defaults(self, **overrides):
        base = {
            "text": None,
            "text_operator": "and",
            "text_fields": "all",
            "pi_name": None,
            "organization": None,
            "activity_codes": None,
            "agencies": None,
            "fiscal_years": None,
            "funding_mechanism": None,
            "spending_categories": None,
            "states": None,
            "award_amount_min": None,
            "award_amount_max": None,
            "project_start_after": None,
            "project_start_before": None,
            "exclude_subprojects": True,
            "include_active_only": False,
            "sort_by": "relevance",
        }
        base.update(overrides)
        return base

    def test_text_search_builds_advanced_text_search(self):
        criteria = _build_criteria(**self._defaults(text="machine learning"))
        ats = criteria["advanced_text_search"]
        assert ats["operator"] == "and"
        assert ats["search_field"] == ""  # "all" maps to ""
        assert ats["search_text"] == "machine learning"

    def test_text_fields_title_maps_correctly(self):
        criteria = _build_criteria(
            **self._defaults(text="cancer", text_fields="title")
        )
        assert criteria["advanced_text_search"]["search_field"] == "projecttitle"

    def test_text_fields_abstract_maps_correctly(self):
        criteria = _build_criteria(
            **self._defaults(text="cancer", text_fields="abstract")
        )
        assert criteria["advanced_text_search"]["search_field"] == "abstracttext"

    def test_text_operator_or(self):
        criteria = _build_criteria(
            **self._defaults(text="brain disorder", text_operator="or")
        )
        assert criteria["advanced_text_search"]["operator"] == "or"

    def test_pi_name_last_first(self):
        criteria = _build_criteria(**self._defaults(pi_name="Smith, John"))
        assert criteria["pi_names"] == [
            {"first_name": "John", "last_name": "Smith"}
        ]

    def test_pi_name_single(self):
        criteria = _build_criteria(**self._defaults(pi_name="Smith"))
        assert criteria["pi_names"] == [{"any_name": "Smith"}]

    def test_organization(self):
        criteria = _build_criteria(**self._defaults(organization="Johns Hopkins"))
        assert criteria["org_names"] == ["Johns Hopkins"]

    def test_states_mapped_to_org_states(self):
        criteria = _build_criteria(**self._defaults(states=["CA", "NY"]))
        assert criteria["org_states"] == ["CA", "NY"]

    def test_fiscal_years(self):
        criteria = _build_criteria(**self._defaults(fiscal_years=[2024, 2025]))
        assert criteria["fiscal_years"] == [2024, 2025]

    def test_agencies(self):
        criteria = _build_criteria(**self._defaults(agencies=["NCI", "NIMH"]))
        assert criteria["agencies"] == ["NCI", "NIMH"]

    def test_activity_codes(self):
        criteria = _build_criteria(**self._defaults(activity_codes=["R01", "R21"]))
        assert criteria["activity_codes"] == ["R01", "R21"]

    def test_funding_mechanism(self):
        criteria = _build_criteria(**self._defaults(funding_mechanism=["RP", "SB"]))
        assert criteria["funding_mechanism"] == ["RP", "SB"]

    def test_spending_categories(self):
        criteria = _build_criteria(
            **self._defaults(spending_categories=[132, 443])
        )
        assert criteria["spending_categories"] == {
            "values": [132, 443],
            "match_all": False,
        }

    def test_award_amount_range_both(self):
        criteria = _build_criteria(
            **self._defaults(award_amount_min=100000, award_amount_max=500000)
        )
        assert criteria["award_amount_range"] == {
            "min_amount": 100000,
            "max_amount": 500000,
        }

    def test_award_amount_range_min_only(self):
        criteria = _build_criteria(**self._defaults(award_amount_min=100000))
        assert criteria["award_amount_range"] == {"min_amount": 100000}

    def test_award_amount_range_max_only(self):
        criteria = _build_criteria(**self._defaults(award_amount_max=500000))
        assert criteria["award_amount_range"] == {"max_amount": 500000}

    def test_date_range_both(self):
        criteria = _build_criteria(
            **self._defaults(
                project_start_after="2023-01-01",
                project_start_before="2024-12-31",
            )
        )
        assert criteria["project_start_date"] == {
            "from_date": "2023-01-01",
            "to_date": "2024-12-31",
        }

    def test_date_range_after_only(self):
        criteria = _build_criteria(
            **self._defaults(project_start_after="2023-01-01")
        )
        assert criteria["project_start_date"] == {"from_date": "2023-01-01"}

    def test_exclude_subprojects_true(self):
        criteria = _build_criteria(**self._defaults(exclude_subprojects=True))
        assert criteria["exclude_subprojects"] is True

    def test_exclude_subprojects_false_omitted(self):
        criteria = _build_criteria(**self._defaults(exclude_subprojects=False))
        assert "exclude_subprojects" not in criteria

    def test_include_active_only(self):
        criteria = _build_criteria(**self._defaults(include_active_only=True))
        assert criteria["include_active_projects"] is True

    def test_include_active_only_false_omitted(self):
        criteria = _build_criteria(**self._defaults(include_active_only=False))
        assert "include_active_projects" not in criteria

    def test_sort_by_relevance_sets_use_relevance(self):
        criteria = _build_criteria(**self._defaults(sort_by="relevance"))
        assert criteria["use_relevance"] is True

    def test_sort_by_date_no_use_relevance(self):
        criteria = _build_criteria(**self._defaults(sort_by="date"))
        assert "use_relevance" not in criteria

    def test_sort_by_amount_no_use_relevance(self):
        criteria = _build_criteria(**self._defaults(sort_by="amount"))
        assert "use_relevance" not in criteria

    def test_empty_criteria(self):
        """With no search params, only exclude_subprojects and use_relevance set."""
        criteria = _build_criteria(**self._defaults())
        assert criteria == {"exclude_subprojects": True, "use_relevance": True}


class TestSummarizeResult:
    def test_extracts_key_fields(self):
        project = _make_project()
        summary = _summarize_result(project)
        assert summary["appl_id"] == 12345
        assert summary["project_num"] == "5R01GM123456-03"
        assert summary["core_project_num"] == "R01GM123456"
        assert summary["project_title"] == "Test Project Title"
        assert summary["award_amount"] == 500000
        assert summary["activity_code"] == "R01"
        assert summary["fiscal_year"] == 2025
        assert summary["pi_names"] == ["JANE DOE"]
        assert summary["organization"] == "UNIVERSITY OF TESTING"
        assert summary["project_start_date"] == "2023-04-01"
        assert summary["project_end_date"] == "2028-03-31"

    def test_missing_organization(self):
        project = _make_project(organization=None)
        summary = _summarize_result(project)
        assert summary["organization"] is None

    def test_missing_investigators(self):
        project = _make_project(principal_investigators=None)
        summary = _summarize_result(project)
        assert summary["pi_names"] == []

    def test_pi_without_full_name_falls_back(self):
        project = _make_project(
            principal_investigators=[
                {"first_name": "John", "last_name": "Smith"}
            ]
        )
        summary = _summarize_result(project)
        assert summary["pi_names"] == ["John Smith"]


# -- Integration tests for the tool function --


@patch("src.tools.nih_search_projects.post_nih_api")
async def test_basic_text_search_payload(mock_post):
    """Text search builds correct API payload with advanced_text_search."""
    mock_post.return_value = _make_api_response(
        results=[_make_project()], total=1
    )

    result = await nih_search_projects_fn(text="machine learning")

    mock_post.assert_called_once()
    _, payload = mock_post.call_args.args
    criteria = payload["criteria"]
    assert criteria["advanced_text_search"]["search_text"] == "machine learning"
    assert criteria["advanced_text_search"]["operator"] == "and"
    assert criteria["use_relevance"] is True
    assert payload["include_fields"] == SUMMARY_FIELDS
    assert result["total"] == 1
    assert len(result["results"]) == 1


@patch("src.tools.nih_search_projects.post_nih_api")
async def test_pi_name_last_first_parsing(mock_post):
    """'Smith, John' parses into first_name/last_name."""
    mock_post.return_value = _make_api_response()

    await nih_search_projects_fn(pi_name="Smith, John")

    _, payload = mock_post.call_args.args
    assert payload["criteria"]["pi_names"] == [
        {"first_name": "John", "last_name": "Smith"}
    ]


@patch("src.tools.nih_search_projects.post_nih_api")
async def test_pi_name_single_uses_any_name(mock_post):
    """Single name uses any_name field."""
    mock_post.return_value = _make_api_response()

    await nih_search_projects_fn(pi_name="Smith")

    _, payload = mock_post.call_args.args
    assert payload["criteria"]["pi_names"] == [{"any_name": "Smith"}]


async def test_no_criteria_raises_tool_error():
    """Calling with no criteria and no search_id raises ToolError."""
    with pytest.raises(ToolError, match="At least one search criterion"):
        await nih_search_projects_fn()


@patch("src.tools.nih_search_projects.post_nih_api")
async def test_detail_level_summary_uses_include_fields(mock_post):
    """Summary mode sends include_fields in the payload."""
    mock_post.return_value = _make_api_response(results=[_make_project()])

    await nih_search_projects_fn(text="test", detail_level="summary")

    _, payload = mock_post.call_args.args
    assert payload["include_fields"] == SUMMARY_FIELDS


@patch("src.tools.nih_search_projects.post_nih_api")
async def test_detail_level_full_omits_include_fields(mock_post):
    """Full mode does not send include_fields."""
    mock_post.return_value = _make_api_response(
        results=[_make_project(
            award_notice_date="2023-05-15T00:00:00",
            budget_start="2023-04-01T00:00:00",
            budget_end="2024-03-31T00:00:00",
        )]
    )

    result = await nih_search_projects_fn(text="test", detail_level="full")

    _, payload = mock_post.call_args.args
    assert "include_fields" not in payload
    # Dates should still be cleaned
    proj = result["results"][0]
    assert proj["project_start_date"] == "2023-04-01"
    assert proj["award_notice_date"] == "2023-05-15"


@patch("src.tools.nih_search_projects.post_nih_api")
async def test_sort_by_relevance(mock_post):
    """sort_by='relevance' sets use_relevance and no sort_field."""
    mock_post.return_value = _make_api_response()

    await nih_search_projects_fn(text="test", sort_by="relevance")

    _, payload = mock_post.call_args.args
    assert payload["criteria"]["use_relevance"] is True
    assert "sort_field" not in payload


@patch("src.tools.nih_search_projects.post_nih_api")
async def test_sort_by_date(mock_post):
    """sort_by='date' maps to sort_field=project_start_date desc."""
    mock_post.return_value = _make_api_response()

    await nih_search_projects_fn(text="test", sort_by="date")

    _, payload = mock_post.call_args.args
    assert payload["sort_field"] == "project_start_date"
    assert payload["sort_order"] == "desc"
    assert "use_relevance" not in payload["criteria"]


@patch("src.tools.nih_search_projects.post_nih_api")
async def test_sort_by_amount(mock_post):
    """sort_by='amount' maps to sort_field=award_amount desc."""
    mock_post.return_value = _make_api_response()

    await nih_search_projects_fn(text="test", sort_by="amount")

    _, payload = mock_post.call_args.args
    assert payload["sort_field"] == "award_amount"
    assert payload["sort_order"] == "desc"


@patch("src.tools.nih_search_projects.post_nih_api")
async def test_date_range_construction(mock_post):
    """Date parameters build project_start_date range object."""
    mock_post.return_value = _make_api_response()

    await nih_search_projects_fn(
        text="test",
        project_start_after="2020-01-01",
        project_start_before="2024-12-31",
    )

    _, payload = mock_post.call_args.args
    assert payload["criteria"]["project_start_date"] == {
        "from_date": "2020-01-01",
        "to_date": "2024-12-31",
    }


@patch("src.tools.nih_search_projects.post_nih_api")
async def test_search_id_bypasses_criteria_requirement(mock_post):
    """Passing search_id alone is valid (no other criteria needed)."""
    mock_post.return_value = _make_api_response(search_id="existing123")

    result = await nih_search_projects_fn(search_id="existing123", offset=10)

    _, payload = mock_post.call_args.args
    assert payload["search_id"] == "existing123"
    assert "criteria" not in payload
    assert payload["offset"] == 10


@patch("src.tools.nih_search_projects.post_nih_api")
async def test_search_id_in_response(mock_post):
    """Response includes search_id and reporter_url from meta."""
    mock_post.return_value = _make_api_response(
        search_id="xyz789", total=42
    )

    result = await nih_search_projects_fn(text="test")

    assert result["search_id"] == "xyz789"
    assert result["total"] == 42
    assert "xyz789" in result["reporter_url"]


@patch("src.tools.nih_search_projects.post_nih_api")
async def test_summary_result_cleans_dates(mock_post):
    """Summary results have ISO date times stripped to date-only."""
    mock_post.return_value = _make_api_response(
        results=[_make_project(
            project_start_date="2023-04-01T00:00:00",
            project_end_date="2028-03-31T00:00:00",
        )]
    )

    result = await nih_search_projects_fn(text="test")
    proj = result["results"][0]
    assert proj["project_start_date"] == "2023-04-01"
    assert proj["project_end_date"] == "2028-03-31"


@patch("src.tools.nih_search_projects.post_nih_api")
async def test_limit_and_offset_passed_through(mock_post):
    """limit and offset are passed directly to the API payload."""
    mock_post.return_value = _make_api_response()

    await nih_search_projects_fn(text="test", limit=25, offset=50)

    _, payload = mock_post.call_args.args
    assert payload["limit"] == 25
    assert payload["offset"] == 50


@patch("src.tools.nih_search_projects.post_nih_api")
async def test_spending_categories_payload(mock_post):
    """spending_categories builds correct nested object."""
    mock_post.return_value = _make_api_response()

    await nih_search_projects_fn(
        text="test", spending_categories=[132, 443]
    )

    _, payload = mock_post.call_args.args
    assert payload["criteria"]["spending_categories"] == {
        "values": [132, 443],
        "match_all": False,
    }


@patch("src.tools.nih_search_projects.post_nih_api")
async def test_organization_maps_to_org_names(mock_post):
    """organization param maps to org_names list."""
    mock_post.return_value = _make_api_response()

    await nih_search_projects_fn(organization="Johns Hopkins")

    _, payload = mock_post.call_args.args
    assert payload["criteria"]["org_names"] == ["Johns Hopkins"]


@patch("src.tools.nih_search_projects.post_nih_api")
async def test_ctx_info_called_when_provided(mock_post):
    """When ctx is provided, ctx.info is called."""
    mock_post.return_value = _make_api_response()
    ctx = AsyncMock()

    await nih_search_projects_fn(text="test", ctx=ctx)

    ctx.info.assert_called_once()


@patch("src.tools.nih_search_projects.post_nih_api")
async def test_empty_results_handled(mock_post):
    """Empty result set returns empty list with total=0."""
    mock_post.return_value = _make_api_response(results=[], total=0)

    result = await nih_search_projects_fn(text="nonexistent query")

    assert result["total"] == 0
    assert result["results"] == []


@patch("src.tools.nih_search_projects.post_nih_api")
async def test_large_result_set_includes_warning(mock_post):
    """Results exceeding 15,000 include a warning about pagination limits."""
    mock_post.return_value = _make_api_response(
        results=[_make_project()], total=25000
    )

    result = await nih_search_projects_fn(text="common term")

    assert result["total"] == 25000
    assert "warning" in result
    assert "15,000" in result["warning"]


@patch("src.tools.nih_search_projects.post_nih_api")
async def test_small_result_set_no_warning(mock_post):
    """Results under 15,000 do not include a warning."""
    mock_post.return_value = _make_api_response(
        results=[_make_project()], total=500
    )

    result = await nih_search_projects_fn(text="specific term")

    assert "warning" not in result


@patch("src.tools.nih_search_projects.post_nih_api")
async def test_multiple_criteria_combined(mock_post):
    """Multiple criteria are all included in the payload."""
    mock_post.return_value = _make_api_response()

    await nih_search_projects_fn(
        text="cancer",
        agencies=["NCI"],
        fiscal_years=[2025],
        activity_codes=["R01"],
        states=["CA"],
    )

    _, payload = mock_post.call_args.args
    criteria = payload["criteria"]
    assert "advanced_text_search" in criteria
    assert criteria["agencies"] == ["NCI"]
    assert criteria["fiscal_years"] == [2025]
    assert criteria["activity_codes"] == ["R01"]
    assert criteria["org_states"] == ["CA"]
