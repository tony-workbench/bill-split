"""Paid calls: a free allowance per calling agent, then packs bought with the Payment Protocol.

Price, currency and pack size come from the environment, so they can follow
whatever money the marketplace uses:
  BILL_SPLIT_FREE_CALLS (20)  BILL_SPLIT_PACK_CALLS (100)
  BILL_SPLIT_PRICE ("1")   BILL_SPLIT_PAY_METHOD ("fet_direct")
  BILL_SPLIT_NETWORK ("testnet": TESTFET on the Fetch.ai test ledger; "mainnet": FET)

A payment counts only after the transaction is found on the Fetch.ai ledger,
succeeded, carries the offer's reference as its memo, and moved at least the
price to this agent's wallet.
"""
import os
import uuid
from decimal import Decimal, InvalidOperation

import httpx

AFET_PER_FET = Decimal(10) ** 18
NETWORKS = {
    "testnet": {"currency": "TESTFET", "denom": "atestfet", "ledger": "https://rest-dorado.fetch.ai"},
    "mainnet": {"currency": "FET", "denom": "afet", "ledger": "https://rest-fetchhub.fetch.ai"},
}


def settings():
    return {
        "free": int(os.environ.get("BILL_SPLIT_FREE_CALLS", "20")),
        "pack": int(os.environ.get("BILL_SPLIT_PACK_CALLS", "100")),
        "price": os.environ.get("BILL_SPLIT_PRICE", "1"),
        **NETWORKS[os.environ.get("BILL_SPLIT_NETWORK", "testnet")],
        "method": os.environ.get("BILL_SPLIT_PAY_METHOD", "fet_direct"),
    }


def amount(x):
    """A finite, non-negative Decimal, or None."""
    try:
        d = Decimal(str(x))
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() and d >= 0 else None


def _db(store):
    db = store.db
    db.execute("CREATE TABLE IF NOT EXISTS credits (caller TEXT PRIMARY KEY, calls INTEGER NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS offers (reference TEXT PRIMARY KEY, caller TEXT NOT NULL, used INTEGER DEFAULT 0)")
    db.execute("CREATE TABLE IF NOT EXISTS payments (transaction_id TEXT PRIMARY KEY, caller TEXT, reference TEXT,"
               " amount TEXT, currency TEXT, calls INTEGER)")
    return db


def left(store, caller):
    """Calls this caller may still make before paying."""
    db = _db(store)
    s = settings()
    used = db.execute("SELECT COUNT(*) FROM calls WHERE caller=?", (caller,)).fetchone()[0]
    bought = db.execute("SELECT calls FROM credits WHERE caller=?", (caller,)).fetchone()
    return s["free"] + (bought[0] if bought else 0) - used


def offer(store, caller):
    """A payment request for one pack. Returns (reference, funds dict, description)."""
    s = settings()
    db = _db(store)
    open_offer = db.execute("SELECT reference FROM offers WHERE caller=? AND used=0", (caller,)).fetchone()
    ref = open_offer[0] if open_offer else uuid.uuid4().hex
    if not open_offer:
        db.execute("INSERT INTO offers(reference, caller) VALUES (?,?)", (ref, caller))
    return ref, {"amount": s["price"], "currency": s["currency"], "payment_method": s["method"]}, \
        f"{s['pack']} receipts split by Bill Split"


def verify(transaction_id, recipient, price, reference):
    """True only if the ledger shows a successful transfer of at least price to recipient,
    made for this offer (its memo is the offer reference)."""
    s = settings()
    try:
        r = httpx.get(f"{s['ledger']}/cosmos/tx/v1beta1/txs/{transaction_id}", timeout=15)
        tx = r.json().get("tx_response") or {}
    except (httpx.HTTPError, ValueError):
        return False
    if r.status_code != 200 or tx.get("code") != 0:
        return False
    if str(tx.get("txhash", "")).lower() != transaction_id:
        return False
    memo = ((r.json().get("tx") or {}).get("body") or {}).get("memo")
    if memo != reference:
        return False  # a transfer made for something else cannot be claimed for this offer
    need = price * AFET_PER_FET
    for ev in tx.get("events", []):
        if ev.get("type") != "transfer":
            continue
        attrs = {a.get("key"): a.get("value") for a in ev.get("attributes", [])}
        got = attrs.get("amount") or ""
        if attrs.get("recipient") == recipient and got.endswith(s["denom"]):
            paid = amount(got[:-len(s["denom"])])
            if paid is not None and paid >= need:
                return True
    return False


def accept(store, caller, reference, transaction_id, funds, recipient):
    """Credit one pack if the commit answers our offer, pays the price, and was not used before."""
    db = _db(store)
    s = settings()
    row = db.execute("SELECT used FROM offers WHERE reference=? AND caller=?", (reference, caller)).fetchone()
    if row is None or row[0]:
        return False, "no open offer with this reference"
    paid, price = amount(funds.get("amount")), amount(s["price"])
    if str(funds.get("currency")) != s["currency"] or paid is None or price is None or paid < price:
        return False, "amount or currency does not match the offer"
    transaction_id = str(transaction_id or "").strip().lower()  # ledger hashes ignore case
    if not transaction_id:
        return False, "no transaction id"
    if db.execute("SELECT 1 FROM payments WHERE transaction_id=?", (transaction_id,)).fetchone():
        return False, "this transaction was already used"
    if not verify(transaction_id, recipient, price, reference):
        return False, "payment could not be verified"
    db.execute("UPDATE offers SET used=1 WHERE reference=?", (reference,))
    db.execute("INSERT INTO payments VALUES (?,?,?,?,?,?)",
               (transaction_id, caller, reference, str(funds.get("amount")), s["currency"], s["pack"]))
    db.execute("INSERT INTO credits(caller, calls) VALUES (?, ?) ON CONFLICT(caller) DO UPDATE SET calls = calls + ?",
               (caller, s["pack"], s["pack"]))
    return True, f"{s['pack']} calls added"


def sales(store):
    db = _db(store)
    r = db.execute("SELECT COUNT(*), COUNT(DISTINCT caller) FROM payments").fetchone()
    return {"payments": r[0], "paying_agents": r[1]}
