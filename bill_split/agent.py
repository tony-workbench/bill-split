"""The Fetch.ai agent: chat for people (ASI:One), a typed message for agents, payment per pack of receipts.

    python -m bill_split serve            # mailbox (Agentverse), the default
    python -m bill_split serve --local    # local endpoint on BILL_SPLIT_PORT
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import json
import os
from datetime import datetime, timezone
from uuid import uuid4

from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement, ChatMessage, EndSessionContent, MetadataContent, ResourceContent, TextContent, chat_protocol_spec)
from uagents_core.contrib.protocols.payment import (
    CancelPayment, CommitPayment, CompletePayment, Funds, RejectPayment, RequestPayment, payment_protocol_spec)

from . import billing, llm, memory_link
from .bill import split_bill
from .people import habits, map_people
from .protocol import SplitReply, SplitRequest
from .store import Store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LISTING = os.path.join(ROOT, "docs", "LISTING.md")
MAX_ANSWERS = 10                     # follow-up answers about one receipt
MAX_IMAGE = 8 * 1024 * 1024
LABEL = {"split_with": "you split with", "usual_tip": "your tip is"}
HELLO = "Send a photo of the receipt and tell me who had what, like: Ana had the pasta, Ben and I split the pizza, tip 20%."


def image_from_resource(item: ResourceContent, storage) -> bytes | None:
    """The photo in a chat message: a data: URI, or an Agentverse storage asset (what ASI:One sends).
    Other URLs are not fetched."""
    res = item.resource[0] if isinstance(item.resource, list) else item.resource
    uri = res.uri or ""
    if uri.startswith("data:image/") and ";base64," in uri:
        data = base64.b64decode(uri.split(";base64,", 1)[1], validate=True)
    elif storage is not None:
        got = storage.download(str(item.resource_id))
        if not str(got.get("mime_type", "")).startswith("image/"):
            return None
        data = base64.b64decode(got["contents"])
    else:
        return None
    return data if len(data) <= MAX_IMAGE else None


def summary(r: dict) -> dict:
    """What a screen needs to draw the answer: each line with who had it, each share, the check."""
    lines = (r.get("reading") or {}).get("lines") or []
    who = r.get("who") or [{} for _ in lines]
    return {"status": r["status"], "reason": r.get("reason"), "currency": r.get("currency"), "decimals": r.get("decimals"),
            "lines": [{"item": l.get("item"), "price": l.get("price"), "who": w} for l, w in zip(lines, who)],
            "receipt_total": r.get("receipt_total"), "tip": r.get("tip"), "tip_note": r.get("tip_note"), "total": r.get("total"),
            "shares": [{"person": s["person"], "amount": s["amount"], "shown": s["shown"]} for s in r.get("shares", [])],
            "check": r.get("check"), "sums": r.get("sums"), "remembered": r.get("usual") or {}}


def build(store: Store | None = None, local: bool = False, port: int | None = None, seed: str | None = None) -> Agent:
    store = store or Store(os.environ.get("BILL_SPLIT_DB", "bill_split.db"))
    seed = seed or os.environ.get("BILL_SPLIT_SEED")
    if not seed:
        raise RuntimeError("Set BILL_SPLIT_SEED in the environment")
    port = port or int(os.environ.get("BILL_SPLIT_PORT", "8121"))
    kw = {"endpoint": [f"http://127.0.0.1:{port}/submit"]} if local else {"mailbox": True}
    agent = Agent(name="bill-split", seed=seed, port=port, publish_agent_details=True,
                  readme_path=LISTING if os.path.exists(LISTING) else None, **kw)
    agent.store = store
    storage = None
    if not local:
        from uagents_core.storage import ExternalStorage
        storage = ExternalStorage(identity=agent._identity, storage_url=os.environ.get(
            "AGENTVERSE_STORAGE_URL", "https://agentverse.ai/v1/storage"))

    async def ask_to_pay(ctx, sender):
        ref, funds, what = billing.offer(store, sender)
        await ctx.send(sender, RequestPayment(accepted_funds=[Funds(**funds)], recipient=str(agent.wallet.address()),
                                              deadline_seconds=600, reference=ref,
                                              description=f"{what}. Put {ref} in the transfer memo."))

    # ---- agents: one typed message ----
    api = Protocol(name="bill-split", version="1.0.0")

    @api.on_message(SplitRequest, replies=SplitReply)
    async def on_split(ctx: Context, sender: str, m: SplitRequest):
        if billing.left(store, sender) <= 0:
            await ctx.send(sender, SplitReply(status="ask", message="payment_required: free receipts used up"))
            await ask_to_pay(ctx, sender)
            return
        try:
            image = base64.b64decode(m.image_b64, validate=True)
            if len(image) > MAX_IMAGE:
                raise ValueError("image too large")
            r = await asyncio.to_thread(split_bill, image, m.message, m.usual_people, m.usual_tip)
            store.log_call(sender, "split")          # only a receipt that was read counts
            reply = SplitReply(status=r["status"], message=r["message"], currency=r.get("currency"),
                               decimals=r.get("decimals", 2), total=r.get("total", 0),
                               shares={s["person"]: s["amount"] for s in r.get("shares", [])})
        except llm.ReplyError:
            reply = SplitReply(status="ask", message="I couldn't read that receipt this time. Please send it again.")
        except (binascii.Error, ValueError) as e:
            reply = SplitReply(status="ask", message=f"Could not use that photo ({e}).")
        except Exception as e:  # never leave a caller waiting
            ctx.logger.exception("split failed")
            reply = SplitReply(status="ask", message=f"Busy for a moment ({type(e).__name__}). Please try again.")
        await ctx.send(sender, reply)

    agent.include(api, publish_manifest=True)

    # ---- people: chat in ASI:One ----
    chat = Protocol(spec=chat_protocol_spec)

    async def say(ctx, to, text, end=True, result=None):
        content = [TextContent(text=text)]
        if result is not None:          # the same answer as data, for agents and apps that read chat
            content.append(MetadataContent(type="metadata", metadata={"bill_split": json.dumps(summary(result))}))
        content += [EndSessionContent()] if end else []
        await ctx.send(to, ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(), content=content))

    @chat.on_message(ChatMessage)
    async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
        await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
        text = msg.text().strip()
        session = str(ctx.session)
        images = []
        for item in msg.content:
            if isinstance(item, ResourceContent):
                try:
                    got = await asyncio.to_thread(image_from_resource, item, storage)
                except Exception:
                    ctx.logger.exception("could not fetch the photo")
                    got = None
                if got:
                    images.append(got)
                else:               # a photo was sent but cannot be used: never apply its words to an older bill
                    await say(ctx, sender, "I couldn't open that photo. Please send it again as a picture.")
                    return
        answering = not images and text and store.bill(sender, str(ctx.session)) is not None
        if not answering and billing.left(store, sender) <= 0:   # answers about an open bill are part of that receipt
            await say(ctx, sender, "Your free receipts are used up. I sent a payment request for the next pack.")
            await ask_to_pay(ctx, sender)
            return
        try:
            task = f"bill-{session}"
            usual = await memory_link.recall(ctx, sender, task)
            open_bill = store.bill(sender, session)
            if images:
                r = await asyncio.to_thread(split_bill, images[0], text, usual.get("split_with"), usual.get("usual_tip"))
                store.open_bill(sender, session, r["reading"], text)
                store.log_call(sender, "chat")             # one receipt, one call, however many answers follow
            elif open_bill and text and len(open_bill[1]) > MAX_ANSWERS:
                r = {"status": "ask", "message": "That's a lot of answers for one receipt. Please send the photo again to start over."}
                store.close_bill(sender, session)
            elif open_bill and text:
                reading, earlier = open_bill
                store.add_message(sender, session, text)
                r = await asyncio.to_thread(split_bill, None, "\n".join(earlier + [text]), usual.get("split_with"),
                                            usual.get("usual_tip"), reading)
            elif text:                  # no bill: maybe a habit to keep ("from now on we tip 18%")
                mapping, _ = await asyncio.to_thread(map_people, text, [])
                r = {"keep": habits(text, mapping)}
            else:
                r = {}
            r["usual"] = {k: v for k, v in usual.items() if v}      # what memory supplied for this bill
            new = {k: v for k, v in (r.get("keep") or {}).items() if v != usual.get(k)}   # already known: say nothing
            saved = await memory_link.remember(ctx, sender, new)
            note = ("Got it, from now on: " + "; ".join(f"{LABEL[k]} {new[k]}" for k in saved) + ".") if saved else ""
            if "status" not in r:
                if saved:                                  # a habit kept counts like a receipt; small talk does not
                    store.log_call(sender, "chat")
                await say(ctx, sender, note or HELLO)
                return
            if r["status"] == "split":
                store.close_bill(sender, session)
            await say(ctx, sender, (note + " " if note else "") + r["message"], end=r["status"] == "split", result=r)
        except Exception as e:  # never leave the user waiting
            ctx.logger.exception("chat failed")
            await say(ctx, sender, f"Busy for a moment ({type(e).__name__}). Please send it again.")

    @chat.on_message(ChatAcknowledgement)
    async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
        pass

    agent.include(chat, publish_manifest=True)

    # ---- payment for more receipts ----
    pay = Protocol(spec=payment_protocol_spec, role="seller")

    @pay.on_message(CommitPayment)
    async def on_commit(ctx: Context, sender: str, m: CommitPayment):
        ok, why = await asyncio.to_thread(billing.accept, store, sender, m.reference or "", m.transaction_id,
                                          m.funds.dict(), str(agent.wallet.address()))
        ctx.logger.info(f"payment from {sender[:16]}: {why}")
        await ctx.send(sender, CompletePayment(transaction_id=m.transaction_id) if ok else
                       CancelPayment(transaction_id=m.transaction_id, reason=why))

    @pay.on_message(RejectPayment)
    async def on_reject(ctx: Context, sender: str, m: RejectPayment):
        ctx.logger.info(f"payment declined by {sender[:16]}: {m.reason}")

    agent.include(pay, publish_manifest=True)
    return agent
