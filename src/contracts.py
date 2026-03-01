"""Fetch and filter 5-minute crypto contracts from Polymarket Gamma API."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

import config as cfg
from src.client import GammaClient
from src.models import Contract, ContractSeries, Token

logger = logging.getLogger(__name__)


def _parse_tokens(raw_market: dict) -> list[Token]:
    """Extract YES/NO tokens from a Gamma market object."""
    clob_ids_raw = raw_market.get("clobTokenIds")
    outcomes_raw = raw_market.get("outcomes")
    prices_raw = raw_market.get("outcomePrices")

    if not clob_ids_raw or not outcomes_raw:
        return []

    try:
        clob_ids = json.loads(clob_ids_raw) if isinstance(clob_ids_raw, str) else clob_ids_raw
        outcomes = json.loads(outcomes_raw) if isinstance(outcomes_raw, str) else outcomes_raw
        prices = json.loads(prices_raw) if isinstance(prices_raw, str) and prices_raw else [None] * len(outcomes)
    except (json.JSONDecodeError, TypeError):
        return []

    tokens = []
    for i, outcome in enumerate(outcomes):
        tid = clob_ids[i] if i < len(clob_ids) else None
        price = float(prices[i]) if i < len(prices) and prices[i] is not None else None
        if tid:
            tokens.append(Token(token_id=tid, outcome=outcome, price=price))
    return tokens


def _detect_asset(text: str) -> str | None:
    """Detect which crypto asset (BTC/ETH/SOL) a market question refers to."""
    upper = text.upper()
    for asset in cfg.CRYPTO_ASSETS:
        if asset in upper:
            return asset
        full_names = {
            "BTC": ["BITCOIN"],
            "ETH": ["ETHEREUM", "ETHER"],
            "SOL": ["SOLANA"],
        }
        for name in full_names.get(asset, []):
            if name in upper:
                return asset
    return None


def _is_five_minute(text: str) -> bool:
    lower = text.lower()
    return any(kw in lower for kw in cfg.FIVE_MIN_KEYWORDS)


def _is_up_down(text: str) -> bool:
    lower = text.lower()
    return any(kw in lower for kw in cfg.UP_DOWN_KEYWORDS)


def _is_slug_template_match(text: str) -> bool:
    return cfg.BTC_UPDOWN_5M_SLUG_PREFIX in text.lower()


def _is_target_btc_5min_updown(text: str) -> bool:
    # Primary signal: event/market slug follows template btc-updown-5m-...
    if _is_slug_template_match(text):
        return True
    asset = _detect_asset(text)
    return asset == "BTC" and _is_five_minute(text) and _is_up_down(text)


def _parse_datetime(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        return datetime.fromisoformat(raw)
    except (ValueError, TypeError):
        return None


def _market_to_contract(raw: dict) -> Contract | None:
    question = raw.get("question") or raw.get("title") or ""
    description = raw.get("description") or ""
    slug = str(raw.get("slug") or "")
    ticker = str(raw.get("ticker") or "")
    title = str(raw.get("title") or "")
    combined_text = f"{question} {description} {slug} {ticker} {title}"

    asset = _detect_asset(combined_text)
    if not asset:
        return None

    if not _is_target_btc_5min_updown(combined_text):
        return None

    tokens = _parse_tokens(raw)
    if len(tokens) < 2:
        return None

    is_active = raw.get("active", False)
    is_closed = raw.get("closed", False)
    if is_closed or not is_active:
        return None

    end_date = _parse_datetime(raw.get("endDate") or raw.get("endDateIso"))
    if end_date and end_date < datetime.now(timezone.utc):
        return None

    events = raw.get("events") or []
    event_id = str(events[0].get("id")) if events else None

    return Contract(
        condition_id=raw.get("conditionId", ""),
        question_id=raw.get("questionID") or raw.get("id", ""),
        question=question,
        slug=slug,
        tokens=tokens,
        active=is_active,
        closed=is_closed,
        end_date=end_date,
        asset=asset,
        event_id=event_id,
        market_id=str(raw.get("id", "")),
    )


async def fetch_all_markets(gamma: GammaClient) -> list[dict]:
    """Paginate through all open markets from the Gamma API."""
    all_markets: list[dict] = []
    offset = 0
    while True:
        batch = await gamma.list_markets(
            limit=cfg.PAGE_LIMIT,
            offset=offset,
            closed=False,
        )
        if not batch:
            break
        all_markets.extend(batch)
        logger.info("Fetched %d markets (offset=%d)", len(batch), offset)
        if len(batch) < cfg.PAGE_LIMIT:
            break
        offset += cfg.PAGE_LIMIT
    return all_markets


async def fetch_crypto_markets_fast(gamma: GammaClient) -> list[dict]:
    """
    Fetch crypto-tagged events and extract nested markets.

    This is much faster than scanning all open markets globally.
    """
    markets_by_id: dict[str, dict] = {}
    offset = 0
    target_count = cfg.SKIP_CONTRACTS + cfg.MAX_CONTRACTS

    while True:
        events = await gamma.list_events(
            limit=cfg.PAGE_LIMIT,
            offset=offset,
            active=True,
            closed=False,
            tag_slug=cfg.TARGET_TAG_SLUG,
        )
        if not events:
            break

        extracted = 0
        for event in events:
            event_text = " ".join(
                [
                    str(event.get("title") or ""),
                    str(event.get("ticker") or ""),
                    str(event.get("slug") or ""),
                    str(event.get("description") or ""),
                ]
            )
            if not _is_target_btc_5min_updown(event_text):
                continue

            event_markets = event.get("markets") or []
            for market in event_markets:
                market_text = " ".join(
                    [
                        str(market.get("question") or ""),
                        str(market.get("title") or ""),
                        str(market.get("ticker") or ""),
                        str(market.get("slug") or ""),
                    ]
                )
                if not _is_target_btc_5min_updown(market_text):
                    continue

                # Keep only markets that already satisfy full contract-level checks
                # so early stopping is based on real matches, not loose candidates.
                if _market_to_contract(market) is None:
                    continue

                market_id = str(market.get("id", ""))
                if not market_id:
                    continue
                markets_by_id[market_id] = market
                extracted += 1
                if len(markets_by_id) >= target_count:
                    logger.info(
                        "Reached target=%d (skip=%d + max=%d) during fast fetch; stopping early.",
                        target_count,
                        cfg.SKIP_CONTRACTS,
                        cfg.MAX_CONTRACTS,
                    )
                    return list(markets_by_id.values())

        logger.info(
            "Fetched %d crypto events (offset=%d), extracted %d markets",
            len(events),
            offset,
            extracted,
        )

        if len(events) < cfg.PAGE_LIMIT:
            break
        offset += cfg.PAGE_LIMIT

    return list(markets_by_id.values())


async def get_crypto_5min_series(
    gamma: GammaClient,
) -> dict[str, ContractSeries]:
    """
    Fetch all active 5-minute crypto contracts and group them by asset.

    Returns a dict like {"BTC": ContractSeries(...), "ETH": ..., "SOL": ...}.
    """
    raw_markets = await fetch_crypto_markets_fast(gamma)
    logger.info("Total crypto markets fetched from events: %d", len(raw_markets))

    # Safety fallback if API shape changes and events no longer include markets.
    if not raw_markets:
        logger.warning(
            "No markets extracted from crypto events; falling back to full markets scan."
        )
        raw_markets = await fetch_all_markets(gamma)
        logger.info("Total open markets fetched via fallback: %d", len(raw_markets))

    series: dict[str, ContractSeries] = {
        asset: ContractSeries(asset=asset) for asset in cfg.CRYPTO_ASSETS
    }

    target_count = cfg.SKIP_CONTRACTS + cfg.MAX_CONTRACTS

    for raw in raw_markets:
        contract = _market_to_contract(raw)
        if contract is None:
            continue
        series[contract.asset].contracts.append(contract)
        if len(series[contract.asset].contracts) >= target_count:
            logger.info(
                "Reached target=%d (skip=%d + max=%d) for %s; stopping contract parsing.",
                target_count,
                cfg.SKIP_CONTRACTS,
                cfg.MAX_CONTRACTS,
                contract.asset,
            )
            break

    for asset, s in series.items():
        s.contracts.sort(key=lambda c: c.end_date or datetime.max.replace(tzinfo=timezone.utc))
        start = cfg.SKIP_CONTRACTS
        end = start + cfg.MAX_CONTRACTS
        s.contracts = s.contracts[start:end]
        logger.info("Asset %s: %d active 5-min contracts", asset, s.count)

    return series
