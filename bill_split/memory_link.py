"""Remember who the user usually splits with and their usual tip, in Agent Memory.

The user says it once ("I always split with Ana and Ben, we always tip 20%"). The model points at the
words; code keeps a value only if those words are really in the message, then stores it in Agent Memory
as the user's lasting value. Any agent the user shares it with gets it too. The models below are
Agent Memory's own message models, copied unchanged (same names and fields, so the same schema digest).
Set AGENT_MEMORY_ADDRESS to use it; without it Bill Split simply works without memory.
"""
from __future__ import annotations

import os
from typing import Optional

from uagents import Context, Model

from .people import FIELDS


class Remember(Model):
    user: str
    key: str
    value: dict
    subject: str = "self"
    scope: str = "profile"          # "profile" = from now on, "task" = this time only
    task_id: Optional[str] = None
    source: str = "agent"           # "user_edit", "user_confirmed" or "agent"
    expected_version: Optional[int] = None
    idempotency_key: Optional[str] = None


class Recall(Model):
    user: str
    keys: list[str]
    subject: str = "self"
    task_id: Optional[str] = None


class MemoryReply(Model):
    ok: bool
    kind: str
    data: dict = {}
    error: Optional[str] = None


def address() -> str:
    return os.environ.get("AGENT_MEMORY_ADDRESS", "")


async def _ask(ctx: Context, msg, request_timeout_s: int):
    reply, _ = await ctx.send_and_receive(address(), msg, response_type=MemoryReply, timeout=request_timeout_s)
    return reply if isinstance(reply, MemoryReply) and reply.ok else None


async def remember(ctx: Context, user: str, values: dict) -> list[str]:
    """Store each value as the user's lasting value; returns the keys Agent Memory saved."""
    saved = []
    if not address():
        return saved
    for key, text in values.items():
        if await _ask(ctx, Remember(user=user, key=key, value={"text": text}), request_timeout_s=20):
            saved.append(key)
    return saved


async def recall(ctx: Context, user: str, task_id: str) -> dict:
    """{"split_with": text, "usual_tip": text}: what the user told this agent, or any agent they shared it with."""
    if not address():
        return {}
    r = await _ask(ctx, Recall(user=user, keys=list(FIELDS), task_id=task_id), request_timeout_s=20)
    items = (r.data or {}).get("items") or [] if r else []
    return {i["key"]: (i.get("value") or {}).get("text") for i in items if (i.get("value") or {}).get("text")}
