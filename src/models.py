from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Token:
    token_id: str
    outcome: str
    price: float | None = None


@dataclass
class Contract:
    condition_id: str
    question_id: str
    question: str
    slug: str
    tokens: list[Token]
    active: bool
    closed: bool
    end_date: datetime | None
    asset: str
    event_id: str | None = None
    series_id: str | None = None
    market_id: str | None = None

    def _token_id_by_aliases(self, aliases: tuple[str, ...]) -> str | None:
        alias_set = {a.upper() for a in aliases}
        for token in self.tokens:
            if token.outcome.upper() in alias_set:
                return token.token_id
        return None

    @property
    def yes_token_id(self) -> str | None:
        return self._token_id_by_aliases(("YES",))

    @property
    def no_token_id(self) -> str | None:
        return self._token_id_by_aliases(("NO",))

    @property
    def up_token_id(self) -> str | None:
        return self._token_id_by_aliases(("UP",))

    @property
    def down_token_id(self) -> str | None:
        return self._token_id_by_aliases(("DOWN",))


@dataclass
class ContractSeries:
    asset: str
    contracts: list[Contract] = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.contracts)


@dataclass
class OrderBookLevel:
    price: float
    size: float


@dataclass
class OrderBook:
    token_id: str
    outcome: str
    contract_question: str
    bids: list[OrderBookLevel]
    asks: list[OrderBookLevel]
    last_trade_price: float | None = None
    timestamp: str | None = None


@dataclass
class ContractWithOrderBook:
    contract: Contract
    first_book: OrderBook | None = None
    second_book: OrderBook | None = None


@dataclass
class PaperOrder:
    contract_question: str
    token_id: str
    outcome: str
    side: str
    size: float
    price: float | None
    status: str
    note: str = ""
