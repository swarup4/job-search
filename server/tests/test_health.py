"""The liveness probe: mounted at the root, outside `/api`, and open to anyone."""

from __future__ import annotations

from httpx import AsyncClient


async def test_health_answers_ok_without_a_token(client: AsyncClient) -> None:
    # The client's base URL ends in `/api`; the probe is mounted above it.
    response = await client.get("http://test/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_health_is_not_under_the_api_prefix(client: AsyncClient) -> None:
    assert (await client.get("/health")).status_code == 404
