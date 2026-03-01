"""Async HTTP client wrappers for Polymarket Gamma API and CLOB API."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

import config as cfg

logger = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(30.0, connect=10.0)


class GammaClient:
    """Client for the Gamma API (markets, events, series metadata)."""

    def __init__(self, base_url: str = cfg.GAMMA_API_BASE) -> None:
        self._base = base_url.rstrip("/")

    async def _get(
        self, path: str, params: dict[str, Any] | None = None
    ) -> Any:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            url = f"{self._base}{path}"
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            return resp.json()

    async def list_events(
        self,
        *,
        limit: int = cfg.PAGE_LIMIT,
        offset: int = 0,
        active: bool = True,
        closed: bool = False,
        tag_slug: str | None = None,
    ) -> list[dict]:
        params: dict[str, Any] = {
            "limit": limit,
            "offset": offset,
            "active": str(active).lower(),
            "closed": str(closed).lower(),
        }
        if tag_slug:
            params["tag_slug"] = tag_slug
        return await self._get("/events", params)

    async def list_markets(
        self,
        *,
        limit: int = cfg.PAGE_LIMIT,
        offset: int = 0,
        closed: bool = False,
    ) -> list[dict]:
        params: dict[str, Any] = {
            "limit": limit,
            "offset": offset,
            "closed": str(closed).lower(),
        }
        return await self._get("/markets", params)

    async def list_series(
        self,
        *,
        limit: int = cfg.PAGE_LIMIT,
        offset: int = 0,
        closed: bool = False,
    ) -> list[dict]:
        params: dict[str, Any] = {
            "limit": limit,
            "offset": offset,
            "closed": str(closed).lower(),
        }
        return await self._get("/series", params)


class ClobClient:
    """Client for the CLOB API (order books, prices)."""

    def __init__(self, base_url: str = cfg.CLOB_API_BASE) -> None:
        self._base = base_url.rstrip("/")
        self._semaphore = asyncio.Semaphore(cfg.MAX_CONCURRENT_REQUESTS)

    async def get_order_book(self, token_id: str) -> dict:
        async with self._semaphore:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
                resp = await client.get(
                    f"{self._base}/book",
                    params={"token_id": token_id},
                )
                resp.raise_for_status()
                return resp.json()

    async def get_order_books_batch(self, token_ids: list[str]) -> list[dict]:
        """Fetch multiple order books via POST /books."""
        payload = [{"token_id": tid} for tid in token_ids]
        async with self._semaphore:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
                resp = await client.post(
                    f"{self._base}/books",
                    json=payload,
                )
                resp.raise_for_status()
                return resp.json()
