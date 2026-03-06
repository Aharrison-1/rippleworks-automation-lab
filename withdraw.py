from xrpl.clients import WebsocketClient
from xrpl.wallet import Wallet
from xrpl.models.transactions import Payment
from xrpl.transaction import submit_and_wait
from xrpl.utils import xrp_to_drops
from dotenv import load_dotenv
import os

load_dotenv()

BOT_SEED = os.getenv("BOT_SEED")
WS_URL = "wss://honeycluster.io"

# ✏️ Paste your XAMAN wallet address here
DESTINATION = "rfJ91mYqrzADGH5hobCaz3qJaeTjtK5HFj"

# ✏️ How much XRP to send
AMOUNT_XRP = 10.0

with WebsocketClient(WS_URL) as client:
    wallet = Wallet.from_seed(BOT_SEED)
    print(f"Sending {AMOUNT_XRP} XRP from {wallet.address} to {DESTINATION}")

    tx = Payment(
        account=wallet.address,
        destination=DESTINATION,
        amount=xrp_to_drops(AMOUNT_XRP)
    )

    result = submit_and_wait(tx, client, wallet)
    print("Result:", result.result["meta"]["TransactionResult"])
    print("Done.")