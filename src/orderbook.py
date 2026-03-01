"""Fetch order books for contracts and trim to configured depth."""

from __future__ import annotations

import asyncio
import logging

import config as cfg
from src.client import ClobClient
from src.models import (
    Contract,
    ContractSeries,
    ContractWithOrderBook,
    OrderBook,
    OrderBookLevel,
)

logger = logging.getLogger(__name__)


def _parse_book(raw: dict, outcome: str, question: str, depth: int) -> OrderBook:
    bids = [
        OrderBookLevel(price=float(b["price"]), size=float(b["size"]))
        for b in (raw.get("bids") or [])
    ][:depth]

    asks = [
        OrderBookLevel(price=float(a["price"]), size=float(a["size"]))
        for a in (raw.get("asks") or [])
    ][:depth]

    ltp = raw.get("last_trade_price")
    return OrderBook(
        token_id=raw.get("asset_id", ""),
        outcome=outcome,
        contract_question=question,
        bids=bids,
        asks=asks,
        last_trade_price=float(ltp) if ltp else None,
        timestamp=raw.get("timestamp"),
    )


async def fetch_order_book_for_contract(
    clob: ClobClient,
    contract: Contract,
    depth: int = cfg.ORDERBOOK_DEPTH,
) -> ContractWithOrderBook:
    result = ContractWithOrderBook(contract=contract)

    tasks = []
    token_map: list[tuple[str, str]] = []  # (token_id, outcome)

    # Prefer explicit Up/Down outcomes for BTC up/down markets.
    if contract.up_token_id and contract.down_token_id:
        tasks.append(clob.get_order_book(contract.up_token_id))
        token_map.append((contract.up_token_id, "UP"))
        tasks.append(clob.get_order_book(contract.down_token_id))
        token_map.append((contract.down_token_id, "DOWN"))
    elif contract.yes_token_id and contract.no_token_id:
        tasks.append(clob.get_order_book(contract.yes_token_id))
        token_map.append((contract.yes_token_id, "YES"))
        tasks.append(clob.get_order_book(contract.no_token_id))
        token_map.append((contract.no_token_id, "NO"))
    else:
        # Fallback: fetch first two outcomes available.
        for token in contract.tokens[:2]:
            tasks.append(clob.get_order_book(token.token_id))
            token_map.append((token.token_id, token.outcome.upper()))

    if not tasks:
        return result

    responses = await asyncio.gather(*tasks, return_exceptions=True)

    for (token_id, outcome), resp in zip(token_map, responses):
        if isinstance(resp, Exception):
            logger.warning(
                "Failed to fetch order book for token %s (%s): %s",
                token_id, outcome, resp,
            )
            continue
        book = _parse_book(resp, outcome, contract.question, depth)
        if result.first_book is None:
            result.first_book = book
        else:
            result.second_book = book

    return result


async def fetch_order_books_for_series(
    clob: ClobClient,
    series: ContractSeries,
    depth: int = cfg.ORDERBOOK_DEPTH,
) -> list[ContractWithOrderBook]:
    tasks = [
        fetch_order_book_for_contract(clob, contract, depth)
        for contract in series.contracts
    ]
    return await asyncio.gather(*tasks)
