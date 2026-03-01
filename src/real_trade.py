"""Real trading helper for posting limit orders to Polymarket CLOB."""

from __future__ import annotations

import os
import re
from typing import Any

import config as cfg
from src.models import PaperOrder


def _env_str(name: str, default: str = "") -> str:
    return (os.getenv(name, default) or "").strip()


def _is_hex(value: str) -> bool:
    return bool(re.fullmatch(r"[0-9a-fA-F]+", value))


def _validate_private_key(value: str) -> None:
    if not value:
        raise RuntimeError("Missing env var for real trading: PRIVATE_KEY")

    trimmed = value.strip()
    if trimmed.startswith("0x") and len(trimmed) == 42 and _is_hex(trimmed[2:]):
        raise RuntimeError(
            "PRIVATE_KEY looks like a wallet address (0x + 40 hex). "
            "Use the private key, not the public address."
        )

    hex_part = trimmed[2:] if trimmed.startswith("0x") else trimmed
    if len(hex_part) != 64 or not _is_hex(hex_part):
        raise RuntimeError(
            "Invalid PRIVATE_KEY format. Expected 64 hex chars "
            "(optionally prefixed with 0x)."
        )


def _validate_funder_address(value: str) -> None:
    if not value:
        raise RuntimeError("Missing env var for real trading: POLY_FUNDER")

    if value.startswith("0x") and len(value) == 42 and _is_hex(value[2:]):
        return

    raise RuntimeError(
        "Invalid POLY_FUNDER format. Expected wallet address: 0x + 40 hex chars. "
        "This is not a username."
    )


def _init_client():
    try:
        from py_clob_client.client import ClobClient
    except Exception as exc:  # pragma: no cover - runtime dependency
        raise RuntimeError(
            "py-clob-client is not installed. Run: pip install -r requirements.txt"
        ) from exc

    private_key = _env_str("PRIVATE_KEY")
    _validate_private_key(private_key)

    signature_type = int(_env_str("POLY_SIGNATURE_TYPE", "2"))
    chain_id = int(_env_str("POLY_CHAIN_ID", "137"))
    funder = _env_str("POLY_FUNDER")

    if not funder:
        if signature_type == 0:
            try:
                from eth_account import Account

                funder = Account.from_key(private_key).address
            except Exception as exc:  # pragma: no cover - runtime validation
                raise RuntimeError(
                    "POLY_FUNDER is missing and PRIVATE_KEY is not a valid EOA key."
                ) from exc
        else:
            raise RuntimeError(
                "Missing POLY_FUNDER. For signature type 1/2, set your proxy/funder "
                "wallet address from Polymarket account profile."
            )
    else:
        _validate_funder_address(funder)

    temp_client = ClobClient(
        cfg.CLOB_API_BASE,
        key=private_key,
        chain_id=chain_id,
    )
    creds = temp_client.create_or_derive_api_creds()

    return ClobClient(
        cfg.CLOB_API_BASE,
        key=private_key,
        chain_id=chain_id,
        creds=creds,
        signature_type=signature_type,
        funder=funder,
    )


def post_real_limit_orders(paper_orders: list[PaperOrder]) -> list[dict[str, Any]]:
    """
    Convert simulated orders into real limit orders and submit them.

    Only orders with status=SIMULATED and non-null price are submitted.
    """
    from py_clob_client.clob_types import OrderArgs, OrderType

    client = _init_client()
    results: list[dict[str, Any]] = []

    for order in paper_orders:
        if order.status != "SIMULATED" or order.price is None:
            results.append(
                {
                    "status": "SKIPPED",
                    "side": order.side,
                    "outcome": order.outcome,
                    "token_id": order.token_id,
                    "price": order.price,
                    "size": order.size,
                    "note": order.note or "Not eligible for submission",
                }
            )
            continue

        try:
            order_args = OrderArgs(
                token_id=order.token_id,
                price=order.price,
                size=order.size,
                side=order.side,
            )
            signed_order = client.create_order(order_args)
            response = client.post_order(signed_order, OrderType.FOK)
            results.append(
                {
                    "status": "POSTED",
                    "side": order.side,
                    "outcome": order.outcome,
                    "token_id": order.token_id,
                    "price": order.price,
                    "size": order.size,
                    "response": response,
                }
            )
        except Exception as exc:  # pragma: no cover - network/runtime
            results.append(
                {
                    "status": "FAILED",
                    "side": order.side,
                    "outcome": order.outcome,
                    "token_id": order.token_id,
                    "price": order.price,
                    "size": order.size,
                    "error": str(exc),
                }
            )

    return results
