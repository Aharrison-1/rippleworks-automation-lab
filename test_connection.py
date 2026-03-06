from xrpl.clients import WebsocketClient
from xrpl.wallet import Wallet
from xrpl.models.requests import AccountInfo, AccountOffers, BookOffers, AccountLines
from xrpl.models.currencies.issued_currency import IssuedCurrency
from xrpl.models.currencies.xrp import XRP
from dotenv import load_dotenv
import os


load_dotenv()

BOT_SEED = os.getenv("BOT_SEED")
WS_URL   = "wss://honeycluster.io"

TOKENS = [
    {"name": "USD",   "currency": "USD",                                          "issuer": "rhub8VRN55s94qWKDv6jmDy1pUykJzF3wq"},
    {"name": "SOLO",  "currency": "534F4C4F00000000000000000000000000000000",      "issuer": "rsoLo2S1kiGeCcn6hCUXVrCpGMWLrRrLZz"},
    {"name": "BXE",   "currency": "BXE",                                           "issuer": "rM1J2Mc2eCSFpCz5QXxhDG2KWkGQWgy87r"},
    {"name": "MAG",   "currency": "MAG",                                           "issuer": "rXmagwMmnFtVet3uL26Q2iwk287SRvVMJ"},
    {"name": "FUZZY", "currency": "46555A5A59000000000000000000000000000000",      "issuer": "rhCAT4hRdi2Y9puNdkpMzxrdKa5wkppR62"},
    {"name": "CPL",   "currency": "43504C0000000000000000000000000000000000",      "issuer": "rCPL_ISSUER_VERIFY_THIS"},
]

def mask_address(address):
    return f"{address[:6]}........{address[-4:]}"

def run_connection_test():
    print("\n=== XRPL Connection Test ===\n")


    with WebsocketClient(WS_URL) as client:

        wallet = Wallet.from_seed(BOT_SEED)
        print(f"✅ Wallet:        {mask_address(wallet.address)}\n")

        response = client.request(AccountInfo(account=wallet.address, ledger_index="current"))
        xrp_balance = float(response.result["account_data"]["Balance"]) / 1_000_000
        print(f"✅ XRP Balance:   {xrp_balance:.4f} XRP\n")

        print("--- Token Balances ---")
        lines_resp = client.request(AccountLines(account=wallet.address))
        trust_lines = lines_resp.result.get("lines", [])

        for token in TOKENS:
            balance = 0.0
            for line in trust_lines:
                if line["currency"] == token["currency"] and line["account"] == token["issuer"]:
                    balance = float(line["balance"])
                    break
            try:
                book = client.request(BookOffers(
                    taker_gets=XRP(),
                    taker_pays=IssuedCurrency(
                        currency=token["currency"],
                        issuer=token["issuer"]
                    ),
                    limit=5
                ))
                offers = book.result.get("offers", [])
                if offers:
                    xrp_price = float(offers[0]["quality"]) * 1_000_000
                    xrp_equiv = balance / xrp_price if xrp_price > 0 else 0
                    print(f"  {token['name']:<6}  {balance:>14.4f} {token['name']:<6}  |  1 XRP = {xrp_price:.4f} {token['name']:<6}  |  ≈ {xrp_equiv:.4f} XRP")
                else:
                    print(f"  {token['name']:<6}  {balance:>14.4f} {token['name']:<6}  |  no order book data")
            except Exception as e:
                print(f"  {token['name']:<6}  {balance:>14.4f} {token['name']:<6}  |  error: {e}")

        print()
        offers_resp = client.request(AccountOffers(account=wallet.address))
        open_orders = offers_resp.result.get("offers", [])
        print(f"✅ Open orders:   {len(open_orders)}")
        print("\n=== Connection test complete. ===\n")

if __name__ == "__main__":
    run_connection_test()