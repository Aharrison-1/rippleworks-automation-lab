import time
from xmlrpc import client
from xrpl.clients import WebsocketClient
from xrpl.wallet import Wallet
from xrpl.models.requests import BookOffers, AccountOffers, AccountInfo
from xrpl.models.transactions import OfferCreate, OfferCancel
from xrpl.transaction import submit_and_wait


from utils import (
    calculate_prices, inventory_signal, xrp_to_drops_int, log, get_display_name,
    calculate_bollinger, should_trade, position_size, trade_signal,
    min_profitable_size, is_volatile
)
from config import (
    BOT_SEED, WS_URL,
    QUOTE_CURRENCY, QUOTE_ISSUER,
    SPREAD_PERCENT,
    REPRICE_INTERVAL, MAX_LOSS_PERCENT, STARTING_CAPITAL_XRP,
    BOLLINGER_WINDOW, BOLLINGER_STD, RISK_PER_TRADE,
    MIN_SPREAD_PERCENT, MIN_BOOK_DEPTH, INVENTORY_TARGET, INVENTORY_AGGRESSION,
    FEE_PER_TX_XRP, MIN_PROFIT_MARGIN, QUIET_CYCLES_LIMIT,
    COOLDOWN_CYCLES, VOLATILITY_THRESHOLD, DAILY_SUMMARY_INTERVAL
)

def get_display_name(currency):
    from config import CURRENCY_DISPLAY_NAMES
    return CURRENCY_DISPLAY_NAMES.get(currency, currency[:6])

def connect(url):
    client = WebsocketClient(url)
    client.open()
    log(f"Connected to {url}")
    return client

def load_wallet():
    wallet = Wallet.from_seed(BOT_SEED)
    log(f"Bot wallet: {wallet.address}")
    return wallet

def get_mid_price(client):
    try:
        # Try live order book first
        request = BookOffers(
            taker_gets={"currency": "XRP"},
            taker_pays={
                "currency": QUOTE_CURRENCY,
                "issuer": QUOTE_ISSUER
            },
            limit=5
        )
        response = client.request(request)
        offers = response.result.get("offers", [])

        if offers:
            price = float(offers[0]["quality"]) * 1_000_000
            if price > 0.0001:
                log(f"Mid price: {price:.6f} (XRPL order book)")
                return price

        # Fallback to CoinGecko only for XRP/USD
        if QUOTE_CURRENCY == "USD":
            import urllib.request, json
            url = "https://api.coingecko.com/api/v3/simple/price?ids=ripple&vs_currencies=usd"
            with urllib.request.urlopen(url, timeout=5) as r:
                data = json.loads(r.read())
                price = float(data["ripple"]["usd"])
                log(f"Mid price: {price:.6f} USD/XRP (CoinGecko fallback)")
                return price

        log("Order book empty for this pair — skipping cycle.")
        return None

    except Exception as e:
        log(f"Price fetch failed: {e}")
        return None

def get_open_offers(client, wallet):
    try:
        response = client.request(AccountOffers(account=wallet.address))
        return response.result.get("offers", [])
    except Exception as e:
        log(f"Error fetching offers: {e}")
        return []

def cancel_all_offers(client, wallet):
    offers = get_open_offers(client, wallet)
    if not offers:
        log("No open offers to cancel.")
        return
    for offer in offers:
        try:
            tx = OfferCancel(account=wallet.address, offer_sequence=offer["seq"])
            submit_and_wait(tx, client, wallet)
            log(f"Cancelled offer #{offer['seq']}")
        except Exception as e:
            log(f"Failed to cancel offer: {e}")

def place_buy_order(client, wallet, buy_price, size_xrp):
    usd_value = round(buy_price * size_xrp, 6)
    try:
        tx = OfferCreate(
            account=wallet.address,
            taker_gets=xrp_to_drops_int(size_xrp),
            taker_pays={"currency": QUOTE_CURRENCY, "issuer": QUOTE_ISSUER, "value": str(usd_value)}
        )
        submit_and_wait(tx, client, wallet)
        log(f"BUY  placed — {size_xrp} XRP @ {buy_price:.6f} USD")
    except Exception as e:
        log(f"Failed to place buy: {e}")

def place_sell_order(client, wallet, sell_price, size_xrp):
    usd_value = round(sell_price * size_xrp, 6)
    try:
        tx = OfferCreate(
            account=wallet.address,
            taker_gets={"currency": QUOTE_CURRENCY, "issuer": QUOTE_ISSUER, "value": str(usd_value)},
            taker_pays=xrp_to_drops_int(size_xrp)
        )
        submit_and_wait(tx, client, wallet)
        log(f"SELL placed — {size_xrp} XRP @ {sell_price:.6f} USD")
    except Exception as e:
        log(f"Failed to place sell: {e}")    

def get_xrp_balance(client, wallet):
    try:
        response = client.request(AccountInfo(account=wallet.address, ledger_index="current"))
        balance = float(response.result["account_data"]["Balance"]) / 1_000_000
        log(f"XRP balance: {balance:.4f}")
        return balance
    except Exception as e:
        log(f"Error fetching balance: {e}")
        return STARTING_CAPITAL_XRP
def get_token_balance(client, wallet, currency, issuer):
    from xrpl.models.requests import AccountLines
    try:
        response = client.request(AccountLines(account=wallet.address))
        lines = response.result.get("lines", [])
        for line in lines:
            if line["currency"] == currency and line["account"] == issuer:
                balance = float(line["balance"])
                log(f"{currency} balance: {balance:.4f}")
                return balance
        log(f"{currency} balance: 0.0000")
        return 0.0
    except Exception as e:
        log(f"Error fetching {currency} balance: {e}")
        return 0.0
    

def check_stop_loss(balance):
    loss_pct = (STARTING_CAPITAL_XRP - balance) / STARTING_CAPITAL_XRP
    if loss_pct >= MAX_LOSS_PERCENT:
        log(f"STOP LOSS TRIGGERED — {loss_pct*100:.1f}% loss")
        return True
    return False

# ── Profit Tracker ───────────────────────────────────────────────────────────

def log_pnl(cycle: int, start_xrp: float, current_xrp: float):
    pnl = current_xrp - start_xrp
    pnl_pct = (pnl / start_xrp) * 100 if start_xrp > 0 else 0
    line = f"Cycle {cycle:>4} | Balance: {current_xrp:.4f} XRP | P&L: {pnl:+.4f} XRP ({pnl_pct:+.2f}%)"
    log(line)
    with open("pnl_log.txt", "a") as f:
        from datetime import datetime
        f.write(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {line}\n")


# ── Daily Summary ────────────────────────────────────────────────────────────

def log_daily_summary(start_xrp: float, current_xrp: float, cycles: int, total_fees: float):
    from datetime import datetime
    pnl = current_xrp - start_xrp
    summary = (
        f"\n{'='*50}\n"
        f"  DAILY SUMMARY — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"{'='*50}\n"
        f"  Starting XRP : {start_xrp:.4f}\n"
        f"  Current XRP  : {current_xrp:.4f}\n"
        f"  Net P&L      : {pnl:+.4f} XRP\n"
        f"  Total Cycles : {cycles}\n"
        f"  Est. Fees    : {total_fees:.5f} XRP\n"
        f"{'='*50}\n"
    )
    log(summary)
    with open("daily_summary.txt", "a") as f:
        f.write(summary)

# ── Auto Pair Rotation ───────────────────────────────────────────────────────

def find_active_pair(client, pairs: list, current_index: int) -> int:
    """
    Checks each pair's order book depth.
    Returns index of pair with most activity.
    """
    from xrpl.models.requests import BookOffers
    best_index = current_index
    best_depth = 0
    log("Checking all pairs for activity...")
    for i, pair in enumerate(pairs):
        try:
            book = client.request(BookOffers(
                taker_gets={"currency": "XRP"},
                taker_pays={"currency": pair["quote_currency"], "issuer": pair["quote_issuer"]},
                limit=10
            ))
            depth = len(book.result.get("offers", []))
            log(f"  {pair['name']}: {depth} offers")
            if depth > best_depth:
                best_depth = depth
                best_index = i
        except Exception as e:
            log(f"  {pair['name']}: error — {e}")
    log(f"Switching to {pairs[best_index]['name']} (depth: {best_depth})")
    return best_index


def run_bot():
    global QUOTE_CURRENCY, QUOTE_ISSUER
    from config import TRADING_PAIRS
    from test_connection import run_connection_test, mask_address

    # Show live connection status first
    run_connection_test()

    # Show available pairs
    print("Available trading pairs:")
    for i, pair in enumerate(TRADING_PAIRS):
        print(f"  [{i}] {pair['name']}")
    print()

    # Ask which pair to trade
    pair_input = input("Initiate trade on which pair? [0-5]: ").strip()
    try:
        pair_index = int(pair_input)
        if pair_index < 0 or pair_index >= len(TRADING_PAIRS):
            raise ValueError
    except ValueError:
        print("\nInvalid selection. Bot not started.\n")
        return

    selected = TRADING_PAIRS[pair_index]
    confirm = input(f"Initiate trade on {selected['name']}? y/n: ").strip().lower()

    if confirm != "y":
        print()
        return

    # Dynamically set pair
    global QUOTE_CURRENCY, QUOTE_ISSUER
    QUOTE_CURRENCY = selected["quote_currency"]
    QUOTE_ISSUER   = selected["quote_issuer"]

    log(f"=== XRPL Market-Making Bot Starting ===")
    log(f"  Pair:     {selected['name']}")
    log(f"  Currency: {get_display_name(selected['quote_currency'])}")
    log(f"  Issuer:   {selected['quote_issuer'][:6]}........{selected['quote_issuer'][-4:]}")

    wallet = load_wallet()
    client = connect(WS_URL)
    
    global STARTING_CAPITAL_XRP
    STARTING_CAPITAL_XRP = get_xrp_balance(client, wallet)
    log(f"Starting capital set to: {STARTING_CAPITAL_XRP:.4f} XRP")
    
    cycle = 0
    last_price          = 0.0
    quiet_cycles        = 0
    cooldown_remaining  = 0
    total_fees_spent    = 0.0
    last_daily_summary  = time.time()
    bot_start_xrp       = STARTING_CAPITAL_XRP
    last_cycle_xrp      = STARTING_CAPITAL_XRP
    active_pair_index   = pair_index  # from the user input selection

    # Price history for Bollinger Bands
    price_history = []

    while True:
        cycle += 1
        log(f"--- Cycle {cycle} ---")
        try:
            # 1. Stop loss check
            balance = get_xrp_balance(client, wallet)
            if check_stop_loss(balance):
                log("Bot halted.")
                break

            # 2. Cooldown check
            if cooldown_remaining > 0:
                log(f"Cooldown active — skipping {cooldown_remaining} cycle(s) after loss")
                cooldown_remaining -= 1
                time.sleep(REPRICE_INTERVAL)
                continue

            # 3. P&L tracking
            log_pnl(cycle, bot_start_xrp, balance)
            cycle_loss = last_cycle_xrp - balance
            if cycle_loss > 0.0001:
                log(f"Net loss this cycle: {cycle_loss:.4f} XRP — initiating cooldown")
                cooldown_remaining = COOLDOWN_CYCLES
            last_cycle_xrp = balance

            # 4. Daily summary
            if time.time() - last_daily_summary >= DAILY_SUMMARY_INTERVAL:
                log_daily_summary(bot_start_xrp, balance, cycle, total_fees_spent)
                last_daily_summary = time.time()

            # 5. Get mid price
            mid_price = get_mid_price(client)
            if mid_price is None:
                quiet_cycles += 1
                log(f"Empty order book — quiet cycle {quiet_cycles}/{QUIET_CYCLES_LIMIT}")
                if quiet_cycles >= QUIET_CYCLES_LIMIT:
                    log("Too many quiet cycles — rotating pair...")
                    active_pair_index = find_active_pair(client, TRADING_PAIRS, active_pair_index)
                    QUOTE_CURRENCY = TRADING_PAIRS[active_pair_index]["quote_currency"]
                    QUOTE_ISSUER   = TRADING_PAIRS[active_pair_index]["quote_issuer"]
                    quiet_cycles   = 0
                time.sleep(REPRICE_INTERVAL)
                continue
            quiet_cycles = 0

            # 6. Volatility check
            if is_volatile(mid_price, last_price, VOLATILITY_THRESHOLD):
                log("Volatility pause — skipping this cycle")
                last_price = mid_price
                time.sleep(REPRICE_INTERVAL)
                continue
            last_price = mid_price

            # 7. Add to Bollinger history
            price_history.append(mid_price)
            if len(price_history) > 100:
                price_history.pop(0)

            # 8. Display prices
            ticker = get_display_name(QUOTE_CURRENCY)
            log(f"Mid:  1 XRP = {mid_price:.6f} {ticker}")

            # 9. Spread and depth filter
            buy_price, sell_price = calculate_prices(mid_price, SPREAD_PERCENT)
            if not should_trade(
                bid=buy_price,
                ask=sell_price,
                book_depth=len(price_history),
                min_spread=MIN_SPREAD_PERCENT,
                min_depth=MIN_BOOK_DEPTH
            ):
                log(f"Conditions not met — sleeping {REPRICE_INTERVAL}s\n")
                time.sleep(REPRICE_INTERVAL)
                continue

            # 10. Minimum profitable size check
            min_size = min_profitable_size(buy_price, sell_price, FEE_PER_TX_XRP, MIN_PROFIT_MARGIN)

            # 11. Bollinger Bands
            upper, lower, sma = calculate_bollinger(price_history, window=BOLLINGER_WINDOW, num_std=BOLLINGER_STD)
            if upper is None:
                log(f"Building price history — {len(price_history)}/{BOLLINGER_WINDOW} cycles needed")
                log(f"Buy:  1 XRP = {buy_price:.6f} {ticker}  |  1 {ticker} = {1/buy_price:.6f} XRP")
                log(f"Sell: 1 XRP = {sell_price:.6f} {ticker}  |  1 {ticker} = {1/sell_price:.6f} XRP")
            else:
                log(f"Bollinger — Upper: {upper:.6f}  SMA: {sma:.6f}  Lower: {lower:.6f}")
                log(f"Buy:  1 XRP = {buy_price:.6f} {ticker}  |  1 {ticker} = {1/buy_price:.6f} XRP")
                log(f"Sell: 1 XRP = {sell_price:.6f} {ticker}  |  1 {ticker} = {1/sell_price:.6f} XRP")

            # 12. Signal and position size
            signal       = trade_signal(mid_price, lower, upper) if lower else None
            dynamic_size = position_size(balance, RISK_PER_TRADE)

            # 13. Enforce minimum profitable size
            if dynamic_size < min_size:
                log(f"Order size {dynamic_size:.4f} XRP below minimum {min_size:.4f} XRP — skipping")
                time.sleep(REPRICE_INTERVAL)
                continue

            # 14. Inventory signal
            token_balance = get_token_balance(client, wallet, QUOTE_CURRENCY, QUOTE_ISSUER)
            inv_signal, size_mult = inventory_signal(
                token_balance,
                INVENTORY_TARGET.get(QUOTE_CURRENCY, 5.0),
                INVENTORY_AGGRESSION
            )

            final_size = round(dynamic_size * size_mult, 4)
            log(f"Final order size: {final_size:.4f} XRP (base {dynamic_size:.4f} x {size_mult})")

            # 15. Cancel stale orders
            cancel_all_offers(client, wallet)
            total_fees_spent += FEE_PER_TX_XRP

            # 16. Place orders
            if signal == "BUY" or inv_signal == "BUY_TOKENS":
                place_buy_order(client, wallet, buy_price, final_size)
                total_fees_spent += FEE_PER_TX_XRP

            if signal == "SELL" or inv_signal == "SELL_TOKENS":
                tokens_needed = round(sell_price * final_size, 6)
                if token_balance >= tokens_needed:
                    place_sell_order(client, wallet, sell_price, final_size)
                    total_fees_spent += FEE_PER_TX_XRP
                else:
                    log(f"Skipping sell — need {tokens_needed} {ticker}, have {token_balance:.4f}")

            if signal is None and inv_signal == "HOLD":
                place_buy_order(client, wallet, buy_price, dynamic_size)
                total_fees_spent += FEE_PER_TX_XRP
                tokens_needed = round(sell_price * dynamic_size, 6)
                if token_balance >= tokens_needed:
                    place_sell_order(client, wallet, sell_price, dynamic_size)
                    total_fees_spent += FEE_PER_TX_XRP
                else:
                    log(f"Skipping sell — need {tokens_needed} {ticker}, have {token_balance:.4f}")

            log(f"Sleeping {REPRICE_INTERVAL}s...\n")

            # 17. Manual cycle confirmation
            user_input = input("Press Enter for next cycle or type 'q' to quit: ").strip().lower()
            if user_input == "q":
                log("Stopped by user.")
                cancel_all_offers(client, wallet)
                break

        except KeyboardInterrupt:
            log("Stopped by user.")
            cancel_all_offers(client, wallet)
            break
        except Exception as e:
            log(f"Unexpected error: {e}")

        time.sleep(REPRICE_INTERVAL)

    client.close()
    log("Bot shut down cleanly.")


if __name__ == "__main__":
    run_bot()


