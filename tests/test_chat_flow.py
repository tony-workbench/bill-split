"""The ASI:One chat flow end to end with a fake context: the two models are replaced by scripted copies (no key)."""
import asyncio
import base64
from uuid import uuid4

from uagents_core.contrib.protocols.chat import ChatAcknowledgement, ChatMessage, Resource, ResourceContent, TextContent

from bill_split import agent as agent_mod
from bill_split import bill as bill_mod
from bill_split.store import Store

READING = {"currency": "USD", "lines": [{"item": "Pasta", "price": "14.00"}, {"item": "Pizza", "price": "18.00"}],
           "subtotal": "32.00", "charges": [{"label": "Tax", "kind": "tax", "amount": "3.00"}], "total": "35.00"}


class Ctx:
    def __init__(self, session):
        self.session, self.sent = session, []
        self.logger = type("L", (), {"exception": lambda *a, **k: None, "info": lambda *a, **k: None,
                                     "warning": lambda *a, **k: None})()

    async def send(self, to, msg):
        self.sent.append(msg)


def texts(ctx):
    return [c.text for m in ctx.sent if isinstance(m, ChatMessage) for c in m.content if isinstance(c, TextContent)]


def setup(monkeypatch, reading=READING, mapping_for=None):
    calls = {"read": 0}

    def read(image):
        calls["read"] += 1
        return dict(reading), "raw"

    def mapping(message, lines, usual=None):
        return (mapping_for or (lambda m: {}))(message), "raw"

    memory = {}

    async def recall(ctx, user, task):
        return dict(memory.get(user, {}))

    async def remember(ctx, user, values):
        memory.setdefault(user, {}).update(values)
        return list(values)

    monkeypatch.setattr(bill_mod, "read_receipt", read)
    monkeypatch.setattr(bill_mod, "map_people", mapping)
    monkeypatch.setattr(agent_mod.memory_link, "recall", recall)
    monkeypatch.setattr(agent_mod.memory_link, "remember", remember)
    store = Store()
    a = agent_mod.build(store, local=True, port=8198, seed="bill split chat test seed " + "y" * 20)
    chat = next(p for p in a.protocols.values() if p.name == "AgentChatProtocol")
    handler = next(f for f in chat._signed_message_handlers.values() if f.__name__ == "on_chat")
    return handler, store, calls


PHOTO = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff" + b"0" * 50).decode()


def msg(text, photo=None):
    content = [TextContent(type="text", text=text)]
    if photo:
        content.append(ResourceContent(type="resource", resource_id=uuid4(), resource=Resource(uri=photo, metadata={})))
    return ChatMessage(content=content)


LOOP = asyncio.new_event_loop()      # one loop for every test: agents built later still find one
asyncio.set_event_loop(LOOP)


def run(handler, ctx, sender, m):
    LOOP.run_until_complete(handler(ctx, sender, m))


WHO = lambda m: {"people": ["ana", "you"], "lines": [{"line": 1, "who": ["ana"]}, {"line": 2, "who": ["you"]}]}  # noqa: E731


def test_every_message_is_acknowledged_and_a_split_comes_back(monkeypatch):
    handler, store, calls = setup(monkeypatch, mapping_for=WHO)
    ctx = Ctx("s1")
    run(handler, ctx, "alice", msg("Ana had the pasta, the pizza was mine", PHOTO))
    assert isinstance(ctx.sent[0], ChatAcknowledgement)
    assert "Ana $15.31" in texts(ctx)[-1] and calls["read"] == 1


def test_a_correction_in_the_same_chat_reuses_the_reading(monkeypatch):
    bad = {**READING, "total": "85.00"}
    fix = lambda m: {**WHO(m), "fixes": [{"what": "total", "amount": "35.00"}] if "35" in m else []}  # noqa: E731
    handler, store, calls = setup(monkeypatch, reading=bad, mapping_for=fix)
    ctx = Ctx("s1")
    run(handler, ctx, "alice", msg("Ana had the pasta, the pizza was mine", PHOTO))
    assert "won't split" in texts(ctx)[-1]
    run(handler, ctx, "alice", msg("the total is 35.00"))
    assert "Adds up to $35.00" in texts(ctx)[-1] and calls["read"] == 1


def test_a_yes_to_the_tip_question_does_not_loop(monkeypatch):
    tipped = {**READING, "charges": READING["charges"] + [{"label": "Gratuity", "kind": "tip", "amount": "5.00"}], "total": "40.00"}
    m = lambda t: {**WHO(t), "tip": {"percent": "10"}, "tip_confirmed": "yes" in t}  # noqa: E731
    handler, _, _ = setup(monkeypatch, reading=tipped, mapping_for=m)
    ctx = Ctx("s1")
    run(handler, ctx, "alice", msg("Ana had the pasta, the pizza was mine, add 10% tip", PHOTO))
    assert "already has a tip line" in texts(ctx)[-1]
    run(handler, ctx, "alice", msg("yes, add it on top"))
    assert "Adds up to" in texts(ctx)[-1]


def test_another_chat_or_sender_does_not_see_the_open_bill(monkeypatch):
    handler, _, calls = setup(monkeypatch, reading={**READING, "total": "85.00"}, mapping_for=WHO)
    run(handler, Ctx("s1"), "alice", msg("Ana had the pasta", PHOTO))
    other = Ctx("s2")
    run(handler, other, "alice", msg("the total is 35.00"))
    stranger = Ctx("s1")
    run(handler, stranger, "mallory", msg("the total is 35.00"))
    assert not any("Adds up" in t for t in texts(other) + texts(stranger))


def test_a_photo_that_cannot_be_opened_is_refused_not_applied_to_an_older_bill(monkeypatch):
    handler, _, calls = setup(monkeypatch, reading={**READING, "total": "85.00"}, mapping_for=WHO)
    ctx = Ctx("s1")
    run(handler, ctx, "alice", msg("Ana had the pasta", PHOTO))
    run(handler, ctx, "alice", msg("here is the right one: the total is 35.00", "https://example.com/r.jpg"))
    assert texts(ctx)[-1].startswith("I couldn't open that photo") and calls["read"] == 1


def test_answers_about_one_receipt_count_as_one_call(monkeypatch):
    handler, store, _ = setup(monkeypatch, reading={**READING, "total": "85.00"}, mapping_for=WHO)
    ctx = Ctx("s1")
    run(handler, ctx, "alice", msg("Ana had the pasta", PHOTO))
    run(handler, ctx, "alice", msg("hmm"))
    run(handler, ctx, "alice", msg("still checking"))
    assert store.db.execute("select count(*) from calls where caller = ?", ("alice",)).fetchone()[0] == 1


def test_a_habit_is_kept_once_not_on_every_answer(monkeypatch):
    m = lambda t: {**WHO(t), "remember": {"usual_tip": "20%", "evidence": "we always tip 20%"}}  # noqa: E731
    handler, _, _ = setup(monkeypatch, reading={**READING, "total": "85.00"}, mapping_for=m)
    ctx = Ctx("s1")
    run(handler, ctx, "alice", msg("Ana had the pasta. we always tip 20%", PHOTO))
    run(handler, ctx, "alice", msg("not sure yet"))
    run(handler, ctx, "alice", msg("still looking"))
    said = texts(ctx)
    assert sum(t.startswith("Got it, from now on") for t in said) == 1


def test_a_tip_habit_is_not_added_on_top_of_a_printed_tip(monkeypatch):
    tipped = {**READING, "charges": READING["charges"] + [{"label": "Gratuity", "kind": "tip", "amount": "5.00"}], "total": "40.00"}
    m = lambda t: {**WHO(t), "remember": {"usual_tip": "20%", "evidence": "we always tip 20%"}}  # noqa: E731
    handler, _, _ = setup(monkeypatch, reading=tipped, mapping_for=m)
    ctx = Ctx("s1")
    run(handler, ctx, "alice", msg("Ana had the pasta, the pizza was mine. we always tip 20%", PHOTO))
    assert "Adds up to $40.00" in texts(ctx)[-1]         # a printed tip line: the habit tip is not added on top


def test_a_long_back_and_forth_is_cut_off(monkeypatch):
    handler, store, calls = setup(monkeypatch, reading={**READING, "total": "85.00"}, mapping_for=WHO)
    ctx = Ctx("s1")
    run(handler, ctx, "alice", msg("Ana had the pasta", PHOTO))
    for i in range(11):
        run(handler, ctx, "alice", msg(f"answer {i}"))
    assert "send the photo again" in texts(ctx)[-1]
    run(handler, ctx, "alice", msg("thanks"))                # small talk after that costs no free receipt
    assert store.db.execute("select count(*) from calls where caller = ?", ("alice",)).fetchone()[0] == 1
