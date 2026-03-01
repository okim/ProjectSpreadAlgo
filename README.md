# ProjectSpreadAlgo — Polymarket BTC 5-Min Up/Down Scanner

Fetches active BTC 5-minute Up/Down contracts from Polymarket and retrieves the order book (top 5 levels) for each outcome.

## Setup

```bash
pip install -r requirements.txt
```

## Run

```bash
python main.py
```

Only contract names (faster, no order books):

```bash
python main.py --names-only
```

Paper-trade simulation (no real order placement):

```bash
python main.py --paper-trade
```

Real trading (posts live limit orders, time-in-force: FOK):

```bash
python main.py --real-trade
```

Required env vars for real trading:

- `PRIVATE_KEY`
- `POLY_FUNDER`
- optional: `POLY_SIGNATURE_TYPE` (default `2`)
- optional: `POLY_CHAIN_ID` (default `137`)

## Configuration

Edit `config.py` to change assets, keywords, order book depth, etc.
