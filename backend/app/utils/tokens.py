"""Secure token generation and Telegram start-parameter parsing."""
from __future__ import annotations

import re
import secrets
from dataclasses import dataclass

# Telegram deep-link payloads allow [A-Za-z0-9_-], max 64 chars.
_ALPHABET = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
TOKEN_LENGTH = 12
START_PREFIXES = ("tree", "quiz", "gift", "ref")
_START_RE = re.compile(r"^(tree|quiz|gift|ref)_([A-Za-z0-9]{6,32})$")


def generate_token(length: int = TOKEN_LENGTH) -> str:
    """Cryptographically secure, URL/deep-link safe, unambiguous characters."""
    return "".join(secrets.choice(_ALPHABET) for _ in range(length))


@dataclass(frozen=True, slots=True)
class StartPayload:
    kind: str
    token: str


def parse_start_payload(raw: str | None) -> StartPayload | None:
    """Return a validated payload or None for anything malformed."""
    if not raw or len(raw) > 64:
        return None
    match = _START_RE.match(raw.strip())
    if not match:
        return None
    return StartPayload(kind=match.group(1), token=match.group(2))
