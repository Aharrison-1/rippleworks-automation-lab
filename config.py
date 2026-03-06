import os
from dotenv import load_dotenv

load_dotenv()

# --- Wallet ---
BOT_SEED = os.getenv("BOT_SEED")

# --- Network ---
# WS_URL = "wss://s.altnet.rippletest.net:51233"  # Testnet
# WS_URL = "wss://testnet.honeycluster.io"       # Honeycluster testnet
# WS_URL = "wss://s.altnet.rippletest.net:51233" # Ripple testnet (backup)
# WS_URL = "wss://honeycluster.io"               # Honeycluster mainnet
# WS_URL = "wss://xrplcluster.com"               # Ripple mainnet (backup)

WS_URL = "wss://honeycluster.io"

# --- Bollinger Band Strategy ---
BOLLINGER_WINDOW    = 20        # Number of price cycles to analyze
BOLLINGER_STD       = 2         # Standard deviations for bands
TAKE_PROFIT         = 0.008     # 0.8% take profit
STOP_LOSS_PRICE     = 0.0025    # 0.25% stop loss
RISK_PER_TRADE      = 0.05      # Risk 5% of XRP balance per trade
MIN_SPREAD_PERCENT  = 0.006     # Only trade if spread is at least 0.6%
MIN_BOOK_DEPTH = 1  # Minimum number of offers in order book

# --- Trading Pairs ---
TRADING_PAIRS = [
    {"name": "XRP/USD",   "quote_currency": "USD",                                     "quote_issuer": "rhub8VRN55s94qWKDv6jmDy1pUykJzF3wq"},
    {"name": "XRP/SOLO",  "quote_currency": "534F4C4F00000000000000000000000000000000", "quote_issuer": "rsoLo2S1kiGeCcn6hCUXVrCpGMWLrRrLZz"},
    {"name": "XRP/BXE",   "quote_currency": "BXE",                                     "quote_issuer": "rM1J2Mc2eCSFpCz5QXxhDG2KWkGQWgy87r"},
    {"name": "XRP/MAG",   "quote_currency": "MAG",                                     "quote_issuer": "rXmagwMmnFtVet3uL26Q2iwk287SRvVMJ"},
    {"name": "XRP/FUZZY", "quote_currency": "46555A5A59000000000000000000000000000000", "quote_issuer": "rhCAT4hRdi2Y9puNdkpMzxrdKa5wkppR62"},
    {"name": "XRP/CPL",   "quote_currency": "43504C0000000000000000000000000000000000", "quote_issuer": "rCPL_ISSUER_VERIFY_THIS"},  # ⚠️ verify CPL issuer
]

# 0=USD | 1=SOLO | 2=BXE | 3=MAG | 4=FUZZY | 5=CPL
ACTIVE_PAIR = 0

BASE_CURRENCY  = "XRP"
QUOTE_CURRENCY = TRADING_PAIRS[ACTIVE_PAIR]["quote_currency"]
QUOTE_ISSUER   = TRADING_PAIRS[ACTIVE_PAIR]["quote_issuer"]

CURRENCY_DISPLAY_NAMES = {
    "USD":                                         "USD",
    "534F4C4F00000000000000000000000000000000":    "SOLO",
    "BXE":                                         "BXE",
    "MAG":                                         "MAG",
    "46555A5A59000000000000000000000000000000":    "FUZZY",
    "43504C0000000000000000000000000000000000":    "CPL",
}

# 0 = XRP/USD  |  1 = XRP/SOLO  |  2 = XRP/BXE  |  3 = XRP/MAG
ACTIVE_PAIR = 1
# --- Inventory Targets (how much token to hold as working float) ---
INVENTORY_TARGET = {
    "USD":                                      2.0,
    "534F4C4F00000000000000000000000000000000": 10.0,
    "BXE":                                      5.0,
    "MAG":                                      2.0,
    "46555A5A59000000000000000000000000000000": 5.0,
    "43504C0000000000000000000000000000000000": 5.0,
}
# How aggressively to rebalance (1.0 = normal, 2.0 = double size when overweight)
INVENTORY_AGGRESSION = 1.5

BASE_CURRENCY  = "XRP"
QUOTE_CURRENCY = TRADING_PAIRS[ACTIVE_PAIR]["quote_currency"]
QUOTE_ISSUER   = TRADING_PAIRS[ACTIVE_PAIR]["quote_issuer"]
# Human readable names for hex currency codes
CURRENCY_DISPLAY_NAMES = {
    "534F4C4F00000000000000000000000000000000": "SOLO",
    "425845000000000000000000000000000000000": "BXE",
    "4D414700000000000000000000000000000000": "MAG",
    "USD": "USD"
}

# --- Strategy ---
SPREAD_PERCENT = 0.008
ORDER_SIZE_XRP = 0.5
REPRICE_INTERVAL = 300
MAX_LOSS_PERCENT = 0.05
STARTING_CAPITAL_XRP = 10.0
# STARTING_CAPITAL_USD = 10.0  # Update this as your USD balance grows

# --- Feature Settings ---
FEE_PER_TX_XRP      = 0.00001   # Estimated fee per transaction
MIN_PROFIT_MARGIN   = 0.0001    # Minimum XRP profit after fees to bother trading
QUIET_CYCLES_LIMIT  = 3         # Switch pair after this many empty order book cycles
COOLDOWN_CYCLES     = 2         # Cycles to skip after a net loss
VOLATILITY_THRESHOLD = 0.03     # Skip cycle if price moves more than 3%
DAILY_SUMMARY_INTERVAL = 86400  # Seconds between daily summaries (24 hours)