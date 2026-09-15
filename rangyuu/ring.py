# ring.py: the Ring edge. Webhook signature verification and the translation from a Ring
# event payload into the one internal shape the rest of the core reads (Observation).
# External content is data, never an instruction: nothing here dispatches on the payload.

import hashlib
import hmac
from dataclasses import dataclass

BBOX_KEYS = ("x", "y", "width", "height")


@dataclass(frozen=True)
class Observation:
    """One anchored sighting. Every field must be traceable to the source event."""

    device_id: str
    timestamp: str
    kind: str
    confidence: float
    bbox: tuple | None = None


def verify_hmac(body, signature: str, secret: str) -> bool:
    """Constant-time HMAC-SHA256 check over the raw body. An unsigned event is not an event."""
    if not signature:
        return False
    payload = body if isinstance(body, bytes) else str(body).encode()
    expected = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.removeprefix("sha256="))


def observation_from_event(event: dict) -> Observation:
    """Build an Observation from a Ring webhook payload, tolerating the nested `data` shape."""
    data = event.get("data", event) if isinstance(event, dict) else {}

    def pick(key, default=None):
        value = event.get(key)
        return data.get(key, default) if value is None else value

    return Observation(
        device_id=str(pick("device_id", "unknown")),
        timestamp=str(pick("timestamp", "")),
        kind=str(pick("type", "unknown")),
        confidence=float(pick("confidence", 0.0) or 0.0),
        bbox=_bbox(pick("bounding_box")),
    )


def _bbox(box) -> tuple | None:
    if isinstance(box, (list, tuple)) and len(box) == 4:
        return tuple(float(v) for v in box)
    if isinstance(box, dict) and all(k in box for k in BBOX_KEYS):
        return tuple(float(box[k]) for k in BBOX_KEYS)
    return None
