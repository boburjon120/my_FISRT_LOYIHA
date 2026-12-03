from __future__ import annotations

import html
import re

_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def clean_text(value: str | None, max_len: int) -> str:
    """Strip control chars and surrounding whitespace, cap the length."""
    if not value:
        return ""
    value = _CONTROL.sub("", value).strip()
    return value[:max_len]


def esc(value: object) -> str:
    """HTML-escape user content before putting it in an HTML-mode message."""
    return html.escape(str(value), quote=False)
