"""Messages other agents send to Bill Split."""
from typing import Optional

from uagents import Model


class SplitRequest(Model):
    """A receipt photo (base64 JPEG/PNG) and who had what, in plain words."""
    image_b64: str
    message: str
    usual_people: Optional[str] = None   # "Ana, Ben" if the caller already knows who the user splits with
    usual_tip: Optional[str] = None      # "20%"


class SplitReply(Model):
    status: str                          # "split", "flag" (receipt does not add up) or "ask" (a question for the user)
    message: str                         # what to show the user
    shares: dict[str, int] = {}          # person -> amount in the smallest unit (cents, or whole rupiah)
    total: int = 0                       # what the shares add up to, exactly
    currency: Optional[str] = None
    decimals: int = 2
