GAMMA_API_BASE = "https://gamma-api.polymarket.com"
CLOB_API_BASE = "https://clob.polymarket.com"

# Target scope: BTC 5-minute Up/Down contracts
CRYPTO_ASSETS = ["BTC"]
TARGET_TAG_SLUG = "crypto"
BTC_UPDOWN_5M_SLUG_PREFIX = "btc-updown-5m-"

# Keywords used to identify 5-minute crypto contracts in market questions/titles
FIVE_MIN_KEYWORDS = ["5 minute", "5-minute", "5 min", "5-min", "5m"]
UP_DOWN_KEYWORDS = ["up or down", "up/down", "up", "down"]

ORDERBOOK_DEPTH = 2

# Pagination
PAGE_LIMIT = 100

# Concurrency limit for async HTTP requests
MAX_CONCURRENT_REQUESTS = 5

# Stop early after collecting the first N matching contracts.
MAX_CONTRACTS = 10

# Skip this many earliest contracts before showing results.
SKIP_CONTRACTS = 1

# Paper-trading parameters (no real API order submission).
PAPER_ORDER_SIZE = 1.0
PAPER_BUY_BID_INDEX = 0
PAPER_SELL_ASK_INDEX = 1
