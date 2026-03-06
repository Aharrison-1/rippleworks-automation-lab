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
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")


def get_display_name(currency: str) -> str:
    from config import CURRENCY_DISPLAY_NAMES
    return CURRENCY_DISPLAY_NAMES.get(currency, currency[:6])


# ── Bollinger Bands ──────────────────────────────────────────────────────────

def calculate_bollinger(prices: list, window: int = 20, num_std: float = 2):
    if len(prices) < window:
        return None, None, None
    series = pd.Series(prices)
    sma    = series.rolling(window).mean().iloc[-1]
    std    = series.rolling(window).std().iloc[-1]
    upper  = sma + (num_std * std)
    lower  = sma - (num_std * std)
    return round(upper, 6), round(lower, 6), round(sma, 6)


# ── RSI ──────────────────────────────────────────────────────────────────────

def calculate_rsi(prices: list, period: int = 14) -> float | None:
    """
    Calculates the Relative Strength Index (RSI).
    Returns a value 0-100, or None if not enough data.
      < 30 = oversold  → confirms BUY signal
      > 70 = overbought → confirms SELL signal
      30-70 = neutral
    """
    if len(prices) < period + 1:
        return None

    series   = pd.Series(prices)
    delta    = series.diff()
    gain     = delta.clip(lower=0).rolling(period).mean()
    loss     = (-delta.clip(upper=0)).rolling(period).mean()
    rs       = gain / loss.replace(0, float('inf'))
    rsi      = 100 - (100 / (1 + rs))
    value    = round(float(rsi.iloc[-1]), 2)
    log(f"RSI({period}): {value:.2f}  {'🔴 OVERBOUGHT' if value > 70 else '🟢 OVERSOLD' if value < 30 else '⚪ NEUTRAL'}")
    return value


def rsi_signal(rsi: float | None) -> str | None:
    """
    Returns 'BUY', 'SELL', or None based on RSI thresholds.
    Used to confirm or filter Bollinger Band signals.
    """
    if rsi is None:
        return None
    if rsi < 30:
        return "BUY"
    elif rsi > 70:
        return "SELL"
    return None


def combined_signal(bollinger_sig: str | None, rsi_sig: str | None) -> str | None:
    """
    Only trade when BOTH Bollinger Bands AND RSI agree.
    If they disagree, skip the trade (return None).
    This dramatically reduces false signals.
    """
    if bollinger_sig is None:
        return None
    if rsi_sig is None:
        # Not enough RSI data yet — fall back to Bollinger only
        log("RSI not ready — using Bollinger signal only")
        return bollinger_sig
    if bollinger_sig == rsi_sig:
        log(f"✅ Confirmed signal: {bollinger_sig} (Bollinger + RSI agree)")
        return bollinger_sig
    log(f"⚠️  Signal conflict — Bollinger says {bollinger_sig}, RSI says {rsi_sig} — skipping")
    return None


# ── Trailing Stop Loss ───────────────────────────────────────────────────────

class TrailingStop:
    """
    Tracks a trailing stop loss for an open position.
    The stop price rises as the market price rises (for longs),
    locking in profits. If price falls back through the stop, triggers exit.

    Usage:
        ts = TrailingStop(entry_price=2.50, trail_percent=0.015)
        ts.update(current_price)   # call every cycle
        if ts.is_triggered(current_price):
            # close the position
    """
    def __init__(self, entry_price: float, trail_percent: float):
        self.entry_price   = entry_price
        self.trail_percent = trail_percent
        self.peak_price    = entry_price
        self.stop_price    = round(entry_price * (1 - trail_percent), 6)
        log(f"Trailing stop set — entry: {entry_price:.6f}, stop: {self.stop_price:.6f} ({trail_percent*100:.1f}% trail)")

    def update(self, current_price: float):
        """Call every cycle with the latest price to ratchet the stop up."""
        if current_price > self.peak_price:
            self.peak_price = current_price
            self.stop_price = round(current_price * (1 - self.trail_percent), 6)
            log(f"Trailing stop updated — new peak: {self.peak_price:.6f}, stop: {self.stop_price:.6f}")

    def is_triggered(self, current_price: float) -> bool:
        """Returns True if price has fallen through the trailing stop."""
        if current_price <= self.stop_price:
            log(f"🛑 Trailing stop TRIGGERED — price {current_price:.6f} ≤ stop {self.stop_price:.6f}")
            return True
        return False

    def profit_pct(self, current_price: float) -> float:
        return round((current_price - self.entry_price) / self.entry_price * 100, 3)


# ── Take Profit ──────────────────────────────────────────────────────────────

class TakeProfit:
    """
    Monitors an open position and signals when the take-profit target is hit.

    Usage:
        tp = TakeProfit(entry_price=2.50, target_percent=0.008)
        if tp.is_hit(current_price):
            # close the position, cancel orders
    """
    def __init__(self, entry_price: float, target_percent: float):
        self.entry_price    = entry_price
        self.target_percent = target_percent
        self.target_price   = round(entry_price * (1 + target_percent), 6)
        log(f"Take profit set — entry: {entry_price:.6f}, target: {self.target_price:.6f} (+{target_percent*100:.2f}%)")

    def is_hit(self, current_price: float) -> bool:
        if current_price >= self.target_price:
            profit_pct = (current_price - self.entry_price) / self.entry_price * 100
            log(f"🎯 Take profit HIT — price {current_price:.6f} ≥ target {self.target_price:.6f} (+{profit_pct:.2f}%)")
            return True
        return False


# ── Dynamic Spread ───────────────────────────────────────────────────────────

def dynamic_spread(base_spread: float, price_history: list, 
                   volatility_threshold: float = 0.015,
                   min_spread: float = 0.004,
                   max_spread: float = 0.025) -> float:
    """
    Adjusts the spread based on recent price volatility.
    - High volatility → wider spread (more protection, more profit per trade)
    - Low volatility  → tighter spread (more competitive, more fills)

    Returns the adjusted spread as a decimal (e.g. 0.012 = 1.2%).
    """
    if len(price_history) < 5:
        return base_spread

    recent   = price_history[-10:]
    series   = pd.Series(recent)
    returns  = series.pct_change().dropna().abs()
    avg_move = float(returns.mean())

    if avg_move > volatility_threshold:
        # Volatile — widen spread proportionally
        multiplier   = 1 + (avg_move / volatility_threshold - 1) * 0.5
        new_spread   = min(round(base_spread * multiplier, 4), max_spread)
        log(f"📊 Dynamic spread WIDENED — volatility {avg_move*100:.2f}% → spread {new_spread*100:.2f}%")
    else:
        # Calm — tighten toward minimum
        tighten_by = (1 - avg_move / volatility_threshold) * 0.2
        new_spread = max(round(base_spread * (1 - tighten_by), 4), min_spread)
        log(f"📊 Dynamic spread TIGHTENED — volatility {avg_move*100:.2f}% → spread {new_spread*100:.2f}%")

    return new_spread


# ── Spread & Depth Filter ────────────────────────────────────────────────────

def should_trade(bid: float, ask: float, book_depth: int, min_spread: float, min_depth: int) -> bool:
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
    size = round(xrp_balance * risk_percent, 4)
    log(f"Position size: {size:.4f} XRP ({risk_percent*100:.0f}% of {xrp_balance:.4f} XRP)")
    return size


# ── Trade Signal (Bollinger only) ────────────────────────────────────────────

def trade_signal(price: float, lower_band: float, upper_band: float) -> str | None:
    if price <= lower_band:
        log(f"Bollinger: BUY  — price {price:.6f} at/below lower band {lower_band:.6f}")
        return "BUY"
    elif price >= upper_band:
        log(f"Bollinger: SELL — price {price:.6f} at/above upper band {upper_band:.6f}")
        return "SELL"
    else:
        log(f"Bollinger: HOLD — price {price:.6f} inside bands [{lower_band:.6f} – {upper_band:.6f}]")
        return None


# ── Inventory Signal ─────────────────────────────────────────────────────────

def inventory_signal(token_balance: float, target: float, aggression: float) -> tuple:
    if target <= 0:
        return "HOLD", 1.0
    ratio = token_balance / target
    if ratio > 1.3:
        size_mult = min(round((ratio - 1.0) * aggression, 2), 3.0)
        log(f"Inventory: OVERWEIGHT ({token_balance:.4f} vs target {target:.4f}) — bias SELL x{size_mult}")
        return "SELL_TOKENS", size_mult
    elif ratio < 0.7:
        size_mult = min(round((1.0 - ratio) * aggression, 2), 3.0)
        log(f"Inventory: UNDERWEIGHT ({token_balance:.4f} vs target {target:.4f}) — bias BUY x{size_mult}")
        return "BUY_TOKENS", size_mult
    else:
        log(f"Inventory: BALANCED ({token_balance:.4f} vs target {target:.4f}) — HOLD")
        return "HOLD", 1.0


# ── Minimum Trade Size ───────────────────────────────────────────────────────

def min_profitable_size(buy_price: float, sell_price: float, fee_per_tx: float, min_margin: float) -> float:
    spread = sell_price - buy_price
    if spread <= 0:
        return 999.0
    min_size = round((fee_per_tx * 3 + min_margin) / spread, 4)
    log(f"Min profitable size: {min_size:.4f} XRP (spread: {spread:.6f})")
    return min_size


# ── Volatility Check ─────────────────────────────────────────────────────────

def is_volatile(current_price: float, last_price: float, threshold: float) -> bool:
    if last_price <= 0:
        return False
    change = abs(current_price - last_price) / last_price
    if change >= threshold:
        log(f"Volatility detected — price moved {change*100:.2f}% (limit: {threshold*100:.0f}%)")
        return True
    return False