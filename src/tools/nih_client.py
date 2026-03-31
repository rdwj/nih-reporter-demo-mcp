"""Shared HTTP client for NIH RePORTER API v2.

Provides a rate-limited async client that respects NIH's 1 request/second policy.
"""

import asyncio
import time

import httpx
from fastmcp.exceptions import ToolError

BASE_URL = "https://api.reporter.nih.gov/v2"
PROJECTS_ENDPOINT = f"{BASE_URL}/projects/search"
PUBLICATIONS_ENDPOINT = f"{BASE_URL}/publications/search"

# Summary fields: PascalCase names for include_fields
SUMMARY_FIELDS = [
    "ApplId",
    "ProjectNum",
    "CoreProjectNum",
    "ProjectTitle",
    "AwardAmount",
    "ActivityCode",
    "ProjectStartDate",
    "ProjectEndDate",
    "Organization",
    "PrincipalInvestigators",
    "FiscalYear",
]

_last_request_time: float = 0.0
_lock = asyncio.Lock()


async def _rate_limit() -> None:
    """Enforce 1 request per second to respect NIH rate policy."""
    global _last_request_time
    async with _lock:
        now = time.monotonic()
        elapsed = now - _last_request_time
        if elapsed < 1.0:
            await asyncio.sleep(1.0 - elapsed)
        _last_request_time = time.monotonic()


async def post_nih_api(endpoint: str, payload: dict) -> dict:
    """Send a POST request to the NIH RePORTER API.

    Args:
        endpoint: Full URL of the API endpoint.
        payload: JSON body to send.

    Returns:
        Parsed JSON response as a dict.

    Raises:
        ToolError: On HTTP errors, timeouts, or API error responses.
    """
    await _rate_limit()

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                endpoint,
                json=payload,
                headers={"Content-Type": "application/json"},
            )
    except httpx.TimeoutException:
        raise ToolError(
            "NIH API request timed out after 30 seconds. "
            "Try a narrower search or retry in a moment."
        )
    except httpx.ConnectError:
        raise ToolError(
            "Could not connect to NIH RePORTER API at api.reporter.nih.gov. "
            "The service may be temporarily unavailable."
        )

    if response.status_code == 429:
        raise ToolError(
            "NIH API rate limit reached. Please wait a moment before retrying."
        )

    if response.status_code == 405:
        raise ToolError("NIH API returned 405 Method Not Allowed. This is a bug.")

    if response.status_code == 500:
        raise ToolError(
            "NIH API returned a server error. "
            "This often means the search criteria were empty or malformed. "
            "Ensure at least one search criterion is provided."
        )

    if response.status_code != 200:
        raise ToolError(
            f"NIH API returned HTTP {response.status_code}. "
            "Try simplifying your search criteria."
        )

    data = response.json()

    # The API returns error arrays for validation failures
    if isinstance(data, list) and data and isinstance(data[0], str):
        raise ToolError(f"NIH API validation error: {data[0]}")

    if isinstance(data, dict) and "error" in data:
        msg = data["error"].get("message", str(data["error"]))
        raise ToolError(f"NIH API error: {msg}")

    return data


def clean_date(value: str | None) -> str | None:
    """Strip the time component from ISO 8601 datetime strings.

    '2024-04-24T00:00:00' -> '2024-04-24'
    """
    if value and "T" in value:
        return value.split("T")[0]
    return value
