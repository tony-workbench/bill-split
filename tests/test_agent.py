"""The Fetch.ai agent builds with its three protocols, and reads only data: photos without storage."""
import base64
from uuid import uuid4

from uagents_core.contrib.protocols.chat import Resource, ResourceContent

from bill_split.agent import build, image_from_resource, summary
from bill_split.store import Store


def test_agent_builds_with_chat_payment_and_split_protocols():
    a = build(Store(), local=True, port=8199, seed="bill split test seed " + "x" * 20)
    names = {p.name for p in a.protocols.values()}
    assert a.address.startswith("agent1")
    assert names == {"AgentChatProtocol", "AgentPaymentProtocol", "bill-split"}


def test_photo_from_data_uri():
    img = b"\xff\xd8\xff" + b"0" * 100
    item = ResourceContent(type="resource", resource_id=uuid4(),
                           resource=Resource(uri="data:image/jpeg;base64," + base64.b64encode(img).decode(), metadata={}))
    assert image_from_resource(item, None) == img


def test_summary_of_a_flag_has_the_sums():
    r = {"status": "flag", "reason": "total", "reading": {"lines": [{"item": "A", "price": "1.00"}]},
         "sums": {"items": 100, "subtotal": None, "charges": [], "total": 150, "adds_to": 100}}
    s = summary(r)
    assert s["status"] == "flag" and s["sums"]["total"] == 150 and s["lines"][0]["who"] == {}
