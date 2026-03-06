from xrpl.utils import drops_to_xrp
import numpy as np
import pandas as pd
from datetime import datetime


def xrp_to_drops_int(xrp_amount: float) -> str:
    return str(int(xrp_amount * 1_000_000))


def drops_to_xrp_float(drops: str) -> float:
    return float(drops_to_xrp(drops))


def calculate_prices(mid_price: float, spread_percent: float) -> tuple:
    buy_price  = mid_price * (1 - spread_percent)
    sell_price = mid_price * (1 + spread_percent)
    return round(buy_price, 6), round(sell_price, 6)

def log(msg: str):
    from datetime import datetime
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")


def get_display_name(currency: str) -> str:
    from config import CURRENCY_DISPLAY_NAMES
    return CURRENCY_DISPLAY_NAMES.get(currency, currency[:6])


# ── Bollinger Bands ──────────────────────────────────────────────────────────

def calculate_bollinger(prices: list, window: int = 20, num_std: float = 2):
    """
    Takes a list of recent prices, returns (upper_band, lower_band, sma).
    Returns None if not enough data yet.
    """
    if len(prices) < window:
        return None, None, None

    series = pd.Series(prices)
    sma    = series.rolling(window).mean().iloc[-1]
    std    = series.rolling(window).std().iloc[-1]
    upper  = sma + (num_std * std)
    lower  = sma - (num_std * std)
    return round(upper, 6), round(lower, 6), round(sma, 6)


# ── Spread & Depth Filter ────────────────────────────────────────────────────

def should_trade(bid: float, ask: float, book_depth: int, min_spread: float, min_depth: int) -> bool:
    """
    Returns True only if market conditions are good enough to place orders.
    Checks spread width and order book depth.
    """
    if bid <= 0:
        return False
    spread = (ask - bid) / bid
    if spread >= min_spread and book_depth >= min_depth:
        log(f"Market OK — spread: {spread*100:.3f}%  depth: {book_depth} offers")
        return True
    log(f"Skipping — spread too tight or book too thin (spread: {spread*100:.3f}%, depth: {book_depth})")
    return False


# ── Position Sizing ──────────────────────────────────────────────────────────

def position_size(xrp_balance: float, risk_percent: float) -> float:
    """
    Returns how much XRP to trade based on current balance and risk setting.
    Example: 6.9 XRP balance * 0.05 = 0.345 XRP per trade
    """
    size = round(xrp_balance * risk_percent, 4)
    log(f"Position size: {size:.4f} XRP ({risk_percent*100:.0f}% of {xrp_balance:.4f} XRP)")
    return size


# ── Trade Signal Logic ───────────────────────────────────────────────────────

def trade_signal(price: float, lower_band: float, upper_band: float) -> str | None:
    """
    Returns 'BUY', 'SELL', or None based on Bollinger Band position.
    BUY  when price touches or breaks below lower band (oversold)
    SELL when price touches or breaks above upper band (overbought)
    """
    if price <= lower_band:
        log(f"Signal: BUY  — price {price:.6f} at/below lower band {lower_band:.6f}")
        return "BUY"
    elif price >= upper_band:
        log(f"Signal: SELL — price {price:.6f} at/above upper band {upper_band:.6f}")
        return "SELL"
    else:
        log(f"Signal: HOLD — price {price:.6f} inside bands [{lower_band:.6f} – {upper_band:.6f}]")
        return None
def inventory_signal(token_balance: float, target: float, aggression: float) -> tuple:
    """
    Compares current token balance against target.
    Returns (signal, size_multiplier):
      - "SELL_TOKENS" if overweight — sell tokens to earn XRP
      - "BUY_TOKENS"  if underweight — buy tokens to replenish float
      - "HOLD"        if close to target
    Size multiplier increases order size when far from target.
    """
    if target <= 0:
        return "HOLD", 1.0

    ratio = token_balance / target

    if ratio > 1.3:
        # Overweight tokens — sell them for XRP
        size_mult = min(round((ratio - 1.0) * aggression, 2), 3.0)
        log(f"Inventory: OVERWEIGHT ({token_balance:.4f} vs target {target:.4f}) — bias SELL x{size_mult}")
        return "SELL_TOKENS", size_mult

    elif ratio < 0.7:
        # Underweight tokens — buy more with XRP
        size_mult = min(round((1.0 - ratio) * aggression, 2), 3.0)
        log(f"Inventory: UNDERWEIGHT ({token_balance:.4f} vs target {target:.4f}) — bias BUY x{size_mult}")
        return "BUY_TOKENS", size_mult

    else:
        log(f"Inventory: BALANCED ({token_balance:.4f} vs target {target:.4f}) — HOLD")
        return "HOLD", 1.0

        # ── Minimum Trade Size ───────────────────────────────────────────────────────

def min_profitable_size(buy_price: float, sell_price: float, fee_per_tx: float, min_margin: float) -> float:
    """
    Returns minimum XRP order size that covers fees and still profits.
    Formula: size * (sell - buy) > fees + min_margin
    """
    spread = sell_price - buy_price
    if spread <= 0:
        return 999.0  # Negative spread — don't trade
    min_size = round((fee_per_tx * 3 + min_margin) / spread, 4)
    log(f"Min profitable size: {min_size:.4f} XRP (spread: {spread:.6f})")
    return min_size


        # ── Volatility Check ─────────────────────────────────────────────────────────

def is_volatile(current_price: float, last_price: float, threshold: float) -> bool:
    """
    Returns True if price moved more than threshold % since last cycle.
    """
    if last_price <= 0:
        return False
    change = abs(current_price - last_price) / last_price
    if change >= threshold:
        log(f"Volatility detected — price moved {change*100:.2f}% (limit: {threshold*100:.0f}%)")
        return True
    return False