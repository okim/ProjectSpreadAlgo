"""Paper-trading utilities (simulation only, no real order submission)."""

from __future__ import annotations

import config as cfg
from src.models import ContractWithOrderBook, OrderBook, PaperOrder


def _build_buy_order(book: OrderBook) -> PaperOrder:
    bid_idx = cfg.PAPER_BUY_BID_INDEX
    if len(book.bids) <= bid_idx:
        return PaperOrder(
            contract_question=book.contract_question,
            token_id=book.token_id,
            outcome=book.outcome,
            side="BUY",
            size=cfg.PAPER_ORDER_SIZE,
            price=None,
            status="SKIPPED",
            note=f"Missing bids[{bid_idx}]",
        )

    return PaperOrder(
        contract_question=book.contract_question,
        token_id=book.token_id,
        outcome=book.outcome,
        side="BUY",
        size=cfg.PAPER_ORDER_SIZE,
        price=book.bids[bid_idx].price,
        status="SIMULATED",
        note=f"buy {cfg.PAPER_ORDER_SIZE}@bids[{bid_idx}]",
    )


def _build_sell_order(book: OrderBook) -> PaperOrder:
    ask_idx = cfg.PAPER_SELL_ASK_INDEX
    if len(book.asks) <= ask_idx:
        return PaperOrder(
            contract_question=book.contract_question,
            token_id=book.token_id,
            outcome=book.outcome,
            side="SELL",
            size=cfg.PAPER_ORDER_SIZE,
            price=None,
            status="SKIPPED",
            note=f"Missing asks[{ask_idx}] (increase ORDERBOOK_DEPTH)",
        )

    return PaperOrder(
        contract_question=book.contract_question,
        token_id=book.token_id,
        outcome=book.outcome,
        side="SELL",
        size=cfg.PAPER_ORDER_SIZE,
        price=book.asks[ask_idx].price,
        status="SIMULATED",
        note=f"sell {cfg.PAPER_ORDER_SIZE}@asks[{ask_idx}]",
    )


def build_paper_orders(results: list[ContractWithOrderBook]) -> list[PaperOrder]:
    """
    Build simulated limit orders for each orderbook:
      1) BUY  1 @ bids[0]
      2) SELL 1 @ asks[1]
    """
    orders: list[PaperOrder] = []
    for cwb in results:
        books = [b for b in (cwb.first_book, cwb.second_book) if b is not None]
        for book in books:
            orders.append(_build_buy_order(book))
            orders.append(_build_sell_order(book))
    return orders
