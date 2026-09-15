# test_ring.py: webhook signature verification and event translation.
# A forged signature must be rejected, and a malformed bbox must degrade to None, never to zeros.

import hashlib
import hmac

from rangyuu import observation_from_event, verify_hmac

SECRET = "shared-secret"
BODY = b'{"type":"motion_detected"}'


def _sign(body=BODY, secret=SECRET):
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def test_valid_signature_is_accepted_with_and_without_prefix():
    assert verify_hmac(BODY, _sign(), SECRET)
    assert verify_hmac(BODY, "sha256=" + _sign(), SECRET)


def test_altered_signature_body_and_secret_are_rejected():
    assert not verify_hmac(BODY, _sign()[:-1] + "0", SECRET)
    assert not verify_hmac(b'{"type":"tampered"}', _sign(), SECRET)
    assert not verify_hmac(BODY, _sign(secret="other"), SECRET)
    assert not verify_hmac(BODY, "", SECRET)


def test_event_translation_accepts_both_bbox_shapes():
    flat = observation_from_event({"device_id": "d", "timestamp": "t", "type": "person",
                                   "data": {"confidence": 0.8, "bounding_box": [1, 2, 3, 4]}})
    assert flat.bbox == (1.0, 2.0, 3.0, 4.0) and flat.confidence == 0.8

    keyed = observation_from_event({"data": {"device_id": "d2", "timestamp": "t2", "type": "vehicle",
                                             "confidence": 0.5,
                                             "bounding_box": {"x": 1, "y": 2, "width": 3, "height": 4}}})
    assert keyed.device_id == "d2" and keyed.kind == "vehicle" and keyed.bbox == (1.0, 2.0, 3.0, 4.0)


def test_missing_or_malformed_fields_do_not_invent_values():
    empty = observation_from_event({})
    assert empty.device_id == "unknown" and empty.confidence == 0.0 and empty.bbox is None
    assert observation_from_event({"data": {"bounding_box": [1, 2]}}).bbox is None
