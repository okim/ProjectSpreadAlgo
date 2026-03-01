"""
Polymarket BTC 5-Minute Up/Down Contracts Scanner

Fetches active BTC 5-minute Up/Down contracts and their order books
(top 5 levels of bids/asks).
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from dotenv import load_dotenv

import config as cfg
from src.client import ClobClient, GammaClient
from src.contracts import get_crypto_5min_series
from src.models import ContractSeries, ContractWithOrderBook, OrderBook, PaperOrder
from src.orderbook import fetch_order_books_for_series
from src.paper_trade import build_paper_orders
from src.real_trade import post_real_limit_orders

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fetch BTC 5-min Up/Down contracts from Polymarket."
    )
    parser.add_argument(
        "--names-only",
        action="store_true",
        help="Print only contract names (skip order book fetching).",
    )
    parser.add_argument(
        "--paper-trade",
        action="store_true",
        help="Simulate limit orders (no real trades).",
    )
    parser.add_argument(
        "--real-trade",
        action="store_true",
        help="Place real limit orders in Polymarket CLOB.",
    )
    return parser.parse_args()


def _print_contract_names(series_map: dict[str, ContractSeries]) -> None:
    print(f"\n{'=' * 70}")
    print("  Contract Names (active 5-min)")
    print(f"{'=' * 70}")
    for asset in cfg.CRYPTO_ASSETS:
        series = series_map.get(asset)
        contracts = series.contracts if series else []
        print(f"\n  [{asset}] {len(contracts)} contract(s)")
        if not contracts:
            print("    (none)")
            continue
        for idx, contract in enumerate(contracts, cfg.SKIP_CONTRACTS + 1):
            print(f"    {idx}. {contract.question}")


def _print_book(book: OrderBook | None, label: str) -> None:
    if not book or (not book.bids and not book.asks):
        print(f"    {label}: no orders")
        return

    print(f"    {label}  (last trade: {book.last_trade_price})")
    print(f"      {'BIDS':<30s} {'ASKS'}")
    max_levels = max(len(book.bids), len(book.asks))
    for i in range(max_levels):
        bid_str = ""
        ask_str = ""
        if i < len(book.bids):
            b = book.bids[i]
            bid_str = f"  {b.size:>10.2f} @ {b.price:.4f}"
        if i < len(book.asks):
            a = book.asks[i]
            ask_str = f"  {a.price:.4f} @ {a.size:>10.2f}"
        print(f"      {bid_str:<30s} {ask_str}")


def _print_results(
    all_results: dict[str, list[ContractWithOrderBook]],
) -> None:
    for asset in cfg.CRYPTO_ASSETS:
        results = all_results.get(asset, [])
        print(f"\n{'=' * 70}")
        print(f"  {asset}  —  {len(results)} active 5-min contract(s)")
        print(f"{'=' * 70}")
        if not results:
            print("  (none found)")
            continue

        for idx, cwb in enumerate(results, cfg.SKIP_CONTRACTS + 1):
            c = cwb.contract
            print(f"\n  [{idx}] {c.question}")
            print(f"      condition_id: {c.condition_id}")
            if c.end_date:
                print(f"      expires:      {c.end_date.isoformat()}")
            first_label = cwb.first_book.outcome if cwb.first_book else "OUTCOME_1"
            second_label = cwb.second_book.outcome if cwb.second_book else "OUTCOME_2"
            _print_book(cwb.first_book, first_label)
            _print_book(cwb.second_book, second_label)


def _print_paper_orders(orders: list[PaperOrder]) -> None:
    print(f"\n{'=' * 70}")
    print("  Paper Trade Orders (SIMULATION ONLY)")
    print(f"{'=' * 70}")
    if not orders:
        print("  (no paper orders)")
        return

    for idx, order in enumerate(orders, 1):
        price_str = f"{order.price:.4f}" if order.price is not None else "N/A"
        print(
            f"  [{idx}] {order.status:<9s} {order.side:<4s} "
            f"{order.size:.2f} @ {price_str} | {order.outcome:<5s} | {order.note}"
        )
        print(f"      {order.contract_question}")


def _print_real_trade_results(results: list[dict]) -> None:
    print(f"\n{'=' * 70}")
    print("  Real Trade Results")
    print(f"{'=' * 70}")
    if not results:
        print("  (no results)")
        return

    for idx, item in enumerate(results, 1):
        status = str(item.get("status", "UNKNOWN"))
        side = str(item.get("side", ""))
        outcome = str(item.get("outcome", ""))
        size = float(item.get("size", 0.0))
        price = item.get("price")
        price_str = f"{float(price):.4f}" if price is not None else "N/A"
        print(
            f"  [{idx}] {status:<7s} {side:<4s} {size:.2f} @ {price_str} "
            f"| {outcome:<5s} | token={item.get('token_id', '')}"
        )
        if "error" in item:
            print(f"      error: {item['error']}")


async def main() -> None:
    args = _parse_args()

    gamma = GammaClient()

    logger.info("Fetching active BTC 5-minute Up/Down contracts...")
    series_map = await get_crypto_5min_series(gamma)

    total_contracts = sum(s.count for s in series_map.values())
    logger.info("Found %d contracts across %s", total_contracts, list(series_map.keys()))
    _print_contract_names(series_map)

    if total_contracts == 0:
        logger.warning(
            "No active 5-minute crypto contracts found. "
            "This can happen if no such BTC up/down markets are currently live on Polymarket."
        )
        return

    if args.names_only:
        logger.info("Names-only mode enabled; skipping order book fetch.")
        return

    clob = ClobClient()
    logger.info("Fetching order books (top %d levels)...", cfg.ORDERBOOK_DEPTH)
    all_results: dict[str, list[ContractWithOrderBook]] = {}
    for asset, series in series_map.items():
        if series.count == 0:
            all_results[asset] = []
            continue
        results = await fetch_order_books_for_series(clob, series)
        all_results[asset] = list(results)

    _print_results(all_results)

    flat_results: list[ContractWithOrderBook] = []
    for asset in cfg.CRYPTO_ASSETS:
        flat_results.extend(all_results.get(asset, []))
    paper_orders = build_paper_orders(flat_results)

    if args.paper_trade:
        _print_paper_orders(paper_orders)

    if args.real_trade:
        logger.warning(
            "REAL TRADE mode enabled: posting live orders to Polymarket."
        )
        real_results = post_real_limit_orders(paper_orders)
        _print_real_trade_results(real_results)

    logger.info("Done.")


if __name__ == "__main__":
    asyncio.run(main())
