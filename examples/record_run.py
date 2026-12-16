"""Play one real run and save every message to data/run.json.

Three Fetch.ai agents, each its own process with its own endpoint: Agent Memory (from its repo),
Bill Split, and a user agent playing the person who paid. Real models read every photo and message.

    ~/.local/run_ipv4.sh python examples/record_run.py          (needs BILL_SPLIT_SEED, BILL_USER_SEED,
                                                                 AGENT_MEMORY_SEED, FAL_KEY_B64, ASI_ONE_API_KEY)
Photos: data/receipts/ (real receipts from Wikimedia Commons, see data/receipts/SOURCES.md).
"""
import asyncio
import base64
import io
import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from uuid import uuid4

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from PIL import Image  # noqa: E402
from uagents import Agent, Context, Protocol  # noqa: E402
from uagents.crypto import Identity  # noqa: E402
from uagents_core.contrib.protocols.chat import (  # noqa: E402
    ChatAcknowledgement, ChatMessage, MetadataContent, Resource, ResourceContent, TextContent, chat_protocol_spec)

from bill_split import llm  # noqa: E402

MEMORY_REPO = os.environ.get("AGENT_MEMORY_REPO", os.path.join(os.path.dirname(ROOT), "agent-memory"))
OUT = os.environ.get("RUN_OUT", os.path.join(ROOT, "data", "run.json"))
PHOTOS = os.path.join(ROOT, "data", "receipts")

# (step, new chat?, photo or None, what the person says)
SCRIPT = [
    ("first", True, "loro-di-napoli.jpg",
     "Ana had the meatballs, Ben and I split the margherita, the tiramisu was mine. "
     "I always split with Ana and Ben, and we always tip 20%."),
    ("next_time", True, "taqueria-maria.jpg", "Usual crew, split it all evenly."),
    ("bad_read", True, "boulevard.jpg", "Ken and I split everything."),
    ("fixed", False, None, "The card slip says 249.82, so that is the total."),
]


def address(seed):
    return Identity.from_seed(seed, 0).address


def photo_uri(name):
    im = Image.open(os.path.join(PHOTOS, name)).convert("RGB")
    im.thumbnail((1400, 1400))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def start(cmd, cwd, env, log):
    with open(log, "w") as output:
        return subprocess.Popen(cmd, cwd=cwd, env=env, stdout=output, stderr=subprocess.STDOUT)


def main():
    tmp = tempfile.mkdtemp(prefix="bill-split-run-")
    env = dict(os.environ)          # keeps PYTHONPATH (the IPv4 shim) for the children
    mem_addr, bill_addr = address(env["AGENT_MEMORY_SEED"]), address(env["BILL_SPLIT_SEED"])
    procs = [
        start([os.path.join(MEMORY_REPO, ".venv", "bin", "python"), "-m", "agent_memory", "serve", "--local"], MEMORY_REPO,
              {**env, "AGENT_MEMORY_DB": os.path.join(tmp, "memory.db"), "AGENT_MEMORY_PORT": "8131"}, os.path.join(tmp, "memory.log")),
        start([sys.executable, "-m", "bill_split", "serve", "--local"], ROOT,
              {**env, "BILL_SPLIT_DB": os.path.join(tmp, "bill.db"), "BILL_SPLIT_PORT": "8132",
               "AGENT_MEMORY_ADDRESS": mem_addr}, os.path.join(tmp, "bill.log")),
    ]
    names = {mem_addr: "Agent Memory", bill_addr: "Bill Split"}
    user = Agent(name="payer", seed=env["BILL_USER_SEED"], port=8133, endpoint=["http://127.0.0.1:8133/submit"])
    inbox: asyncio.Queue = asyncio.Queue()
    chat = Protocol(spec=chat_protocol_spec)

    @chat.on_message(ChatMessage)
    async def got(ctx: Context, sender: str, msg: ChatMessage):
        await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
        meta = next((json.loads(c.metadata["bill_split"]) for c in msg.content
                     if isinstance(c, MetadataContent) and "bill_split" in c.metadata), None)
        await inbox.put((sender, msg.text(), meta))

    @chat.on_message(ChatAcknowledgement)
    async def ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
        pass

    user.include(chat)

    @user.on_event("startup")
    async def play(ctx: Context):
        exit_code = 1
        try:
            await asyncio.sleep(12)          # let both agents start and register their endpoints
            run = {"vision_model": llm.VISION_MODEL, "text_model": llm.TEXT_MODEL, "agents": names, "steps": []}
            for sid, new_chat, photo, text in SCRIPT:
                if new_chat:
                    ctx._session = uuid4()
                content = [TextContent(text=text)]
                if photo:
                    content.append(ResourceContent(type="resource", resource_id=uuid4(),
                                                   resource=Resource(uri=photo_uri(photo), metadata={"mime_type": "image/jpeg"})))
                t0 = time.time()
                await ctx.send(bill_addr, ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(), content=content))
                while True:
                    sender, reply, meta = await asyncio.wait_for(inbox.get(), timeout=600)
                    if sender == bill_addr:
                        break
                run["steps"].append({"id": sid, "photo": photo, "user_says": text, "reply": reply, "result": meta,
                                     "seconds": round(time.time() - t0, 1)})
                ctx.logger.info(f"{sid}: {reply}")
            await asyncio.to_thread(Path(OUT).write_text, json.dumps(run, indent=1, ensure_ascii=False), encoding="utf-8")
            ctx.logger.info(f"saved {OUT}; agent logs in {tmp}")
            exit_code = 0
        except (Exception, asyncio.CancelledError) as exc:
            ctx.logger.error(f"Recording failed ({type(exc).__name__})")
        finally:
            for p in procs:
                p.terminate()
            os._exit(exit_code)

    user.run()


if __name__ == "__main__":
    main()
