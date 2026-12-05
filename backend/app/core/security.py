import base64
import hashlib
import hmac
import json
import secrets
import time
from datetime import datetime, timezone
from typing import Any, Optional

from app.core.config import get_settings


def create_signed_download_token(
    resource_type: str,
    resource_id: str,
    user_id: str,
    ttl_seconds: Optional[int] = None,
) -> tuple[str, datetime]:
    """Create an expiring HMAC-SHA256 token for private file delivery."""
    settings = get_settings()
    ttl = ttl_seconds or settings.DOWNLOAD_LINK_TTL_SECONDS
    exp_ts = int(time.time()) + ttl
    payload_dict = {
        "rt": resource_type,
        "rid": resource_id,
        "uid": user_id,
        "exp": exp_ts,
        "n": secrets.token_hex(8),
    }
    raw_json = json.dumps(payload_dict, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64_payload = base64.urlsafe_b64encode(raw_json).decode("ascii").rstrip("=")
    sig = hmac.new(
        settings.DOWNLOAD_SIGNING_SECRET.encode("utf-8"),
        b64_payload.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    return f"{b64_payload}.{sig}", datetime.fromtimestamp(exp_ts, tz=timezone.utc)


def verify_signed_download_token(token: str) -> Optional[dict[str, Any]]:
    settings = get_settings()
    if "." not in token:
        return None
    b64_payload, provided_sig = token.split(".", 1)
    expected_sig = hmac.new(
        settings.DOWNLOAD_SIGNING_SECRET.encode("utf-8"),
        b64_payload.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        return None

    padding = "=" * ((4 - len(b64_payload) % 4) % 4)
    try:
        raw_json = base64.urlsafe_b64decode(b64_payload + padding)
        payload = json.loads(raw_json.decode("utf-8"))
    except Exception:
        return None

    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    return payload
