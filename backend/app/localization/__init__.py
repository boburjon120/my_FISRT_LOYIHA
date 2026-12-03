"""JSON-based i18n. All user-facing bot text lives in uz.json / ru.json / en.json."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

LOCALES_DIR = Path(__file__).resolve().parent
SUPPORTED_LANGUAGES = ("uz", "ru", "en")
DEFAULT_LANGUAGE = "uz"
FALLBACK_LANGUAGE = "en"


def _flatten(data: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in data.items():
        full = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            out.update(_flatten(value, full))
        else:
            out[full] = value
    return out


@lru_cache
def load_catalog(lang: str) -> dict[str, Any]:
    with open(LOCALES_DIR / f"{lang}.json", encoding="utf-8") as fh:
        return _flatten(json.load(fh))


def normalize_language(code: str | None) -> str:
    if not code:
        return DEFAULT_LANGUAGE
    code = code.lower()[:2]
    return code if code in SUPPORTED_LANGUAGES else FALLBACK_LANGUAGE


def t(key: str, lang: str = DEFAULT_LANGUAGE, /, **kwargs: Any) -> str:
    """Translate `key`. Placeholders use str.format syntax; kwargs must be pre-escaped for HTML."""
    lang = lang if lang in SUPPORTED_LANGUAGES else FALLBACK_LANGUAGE
    value = load_catalog(lang).get(key)
    if value is None:
        value = load_catalog(FALLBACK_LANGUAGE).get(key, key)
    if isinstance(value, list):
        value = "\n".join(value)
    if kwargs:
        try:
            return str(value).format(**kwargs)
        except (KeyError, IndexError):
            return str(value)
    return str(value)


def t_list(key: str, lang: str) -> list[Any]:
    value = load_catalog(lang if lang in SUPPORTED_LANGUAGES else FALLBACK_LANGUAGE).get(key)
    return list(value) if isinstance(value, list) else []


def all_variants(key: str) -> set[str]:
    """Every translation of a key (used to match reply-keyboard buttons in any language)."""
    return {t(key, lang) for lang in SUPPORTED_LANGUAGES}


class Translator:
    """Bound translator injected into handlers as `_`."""

    __slots__ = ("lang",)

    def __init__(self, lang: str) -> None:
        self.lang = lang

    def __call__(self, key: str, /, **kwargs: Any) -> str:
        return t(key, self.lang, **kwargs)
