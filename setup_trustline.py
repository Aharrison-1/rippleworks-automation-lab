from xrpl.clients import WebsocketClient
from xrpl.wallet import Wallet
from xrpl.models.transactions import TrustSet
from xrpl.transaction import submit_and_wait
from dotenv import load_dotenv
import os

load_dotenv()

BOT_SEED = os.getenv("BOT_SEED")
WS_URL = "wss://honeycluster.io"

# --- All trust lines to set up ---
TRUST_LINES = [
    {
        "name": "USD (Bitstamp)",
        "currency": "USD",
        "issuer": "rhub8VRN55s94qWKDv6jmDy1pUykJzF3wq",
        "limit": "10000"
    },
    {
        "name": "SOLO (Sologenic)",
        "currency": "SOLO",
        "issuer": "rsoLo2S1kiGeCcn6hCUXVrCpGMWLrRrLZz",
        "limit": "10000"
    },
    {
        "name": "BXE (Banxchange)",
        "currency": "BXE",
        "issuer": "rM1J2Mc2eCSFpCz5QXxhDG2KWkGQWgy87r",
        "limit": "10000"
    },
    {
        "name": "MAG (Magnetic)",
        "currency": "MAG",
        "issuer": "rXmagwMmnFtVet3uL26Q2iwk287SRvVMJ",
        "limit": "10000"
    },
    {
        "name": "FUZZY (FuzzyBear)",
        "currency": "FUZZY",
        "issuer": "rhCAT4hRdi2Y9puNdkpMzxrdKa5wkppR62",
        "limit": "10000"
    },
    {
        "name": "PHNIX (Phoenix)",
        "currency": "PHNIX",
        "issuer": "rDFXbW2ZZCG5WgPtqwNiA2xZokLMm9ivmN",
        "limit": "10000"
    },
]

print("\n=== Setting Up Trust Lines ===\n")

with WebsocketClient(WS_URL) as client:
    wallet = Wallet.from_seed(BOT_SEED)
    print(f"Wallet: {wallet.address}\n")

    for token in TRUST_LINES:
        try:
            trust_tx = TrustSet(
                account=wallet.address,
                limit_amount={
                    "currency": token["currency"],
                    "issuer": token["issuer"],
                    "value": token["limit"]
                }
            )
            result = submit_and_wait(trust_tx, client, wallet)
            status = result.result["meta"]["TransactionResult"]

            if status == "tesSUCCESS":
                print(f"✅ {token['name']} — trust line set")
            else:
                print(f"⚠️  {token['name']} — {status}")

        except Exception as e:
            print(f"❌ {token['name']} — Error: {e}")

print("\n=== Trust Line Setup Complete ===\n")
print("You can now trade USD, SOLO, BXE and MAG with your bot.")
print("Switch pairs in config.py by changing ACTIVE_PAIR number.\n")