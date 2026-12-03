"""Telegram Mini App initData validation.

Implements the official algorithm:
https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app

secret_key = HMAC_SHA256(key="WebAppData", msg=bot_token)
hash       = hex(HMAC_SHA256(key=secret_key, msg=data_check_string))
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qsl


class InitDataError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class WebAppUser:
    id: int
    first_name: str
    last_name: str | None
    username: str | None
    language_code: str | None


@dataclass(frozen=True, slots=True)
class InitData:
    user: WebAppUser
    auth_date: int
    start_param: str | None
    raw: dict[str, str]


def _secret_key(bot_token: str) -> bytes:
    return hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()


def sign_init_data(fields: dict[str, str], bot_token: str) -> str:
    """Build a signed initData query string (used by tests and local tooling)."""
    from urllib.parse import urlencode

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    digest = hmac.new(_secret_key(bot_token), data_check_string.encode(), hashlib.sha256).hexdigest()
    return urlencode({**fields, "hash": digest})


def validate_init_data(init_data: str, bot_token: str, max_age_seconds: int = 86400) -> InitData:
    if not init_data or not bot_token:
        raise InitDataError("missing init data")
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))
    except ValueError as exc:
        raise InitDataError("malformed init data") from exc

    received_hash = pairs.pop("hash", None)
    if not received_hash:
        raise InitDataError("hash missing")

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    expected = hmac.new(_secret_key(bot_token), data_check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received_hash):
        raise InitDataError("invalid hash")

    try:
        auth_date = int(pairs.get("auth_date", "0"))
    except ValueError as exc:
        raise InitDataError("invalid auth_date") from exc
    now = int(time.time())
    if auth_date <= 0 or (max_age_seconds > 0 and now - auth_date > max_age_seconds):
        raise InitDataError("init data expired")

    try:
        user_obj: dict[str, Any] = json.loads(pairs["user"])
        user = WebAppUser(
            id=int(user_obj["id"]),
            first_name=str(user_obj.get("first_name", ""))[:128],
            last_name=user_obj.get("last_name"),
            username=user_obj.get("username"),
            language_code=user_obj.get("language_code"),
        )
    except (KeyError, ValueError, TypeError) as exc:
        raise InitDataError("invalid user") from exc

    return InitData(user=user, auth_date=auth_date, start_param=pairs.get("start_param"), raw=pairs)
