import re
import time

import pytest

from app.localization import SUPPORTED_LANGUAGES, load_catalog, t, t_list
from app.utils.telegram_auth import InitDataError, sign_init_data, validate_init_data
from app.utils.tokens import generate_token, parse_start_payload

PLACEHOLDER = re.compile(r"{(\w+)}")


def test_all_languages_have_same_keys_and_placeholders():
    base = load_catalog("en")
    for lang in SUPPORTED_LANGUAGES:
        catalog = load_catalog(lang)
        assert set(catalog) == set(base), f"{lang}: {set(base) ^ set(catalog)}"
        for key, value in base.items():
            if isinstance(value, str):
                assert set(PLACEHOLDER.findall(value)) == set(PLACEHOLDER.findall(catalog[key])), (lang, key)
            else:
                assert len(value) == len(catalog[key]), (lang, key)


def test_tree_has_ten_questions_in_every_language():
    for lang in SUPPORTED_LANGUAGES:
        assert len(t_list("tree.questions", lang)) == 10


def test_translate_fallback_and_format():
    assert t("start.welcome_back", "ru", name="Ali") == "🎅 С возвращением, <b>Ali</b>!"
    assert t("no.such.key", "uz") == "no.such.key"


def test_tokens_and_payload_parsing():
    token = generate_token()
    assert len(token) == 12 and token.isalnum()
    assert parse_start_payload(f"tree_{token}").token == token
    assert parse_start_payload(f"quiz_{token}").kind == "quiz"
    for bad in (None, "", "tree_", "hack_abcdefgh", "tree_abc$def12", "tree_" + "a" * 40, "tree_abc"):
        assert parse_start_payload(bad) is None


BOT_TOKEN = "123456:TEST"


def _signed(auth_date: int | None = None) -> str:
    return sign_init_data(
        {
            "auth_date": str(auth_date or int(time.time())),
            "query_id": "AAH",
            "user": '{"id":42,"first_name":"Ali","username":"ali","language_code":"uz"}',
        },
        BOT_TOKEN,
    )


def test_init_data_valid():
    data = validate_init_data(_signed(), BOT_TOKEN)
    assert data.user.id == 42 and data.user.username == "ali"


def test_init_data_tampered_rejected():
    raw = _signed().replace("%22id%22%3A42", "%22id%22%3A43")
    with pytest.raises(InitDataError):
        validate_init_data(raw, BOT_TOKEN)


def test_init_data_wrong_token_and_expired_rejected():
    with pytest.raises(InitDataError):
        validate_init_data(_signed(), "999:OTHER")
    with pytest.raises(InitDataError):
        validate_init_data(_signed(int(time.time()) - 100_000), BOT_TOKEN, max_age_seconds=3600)


def test_database_url_normalized_for_hosting_providers():
    from app.config import Settings

    assert Settings(database_url="postgres://u:p@h:5432/d").database_url == "postgresql+asyncpg://u:p@h:5432/d"
    assert Settings(database_url="postgresql://u:p@h/d").database_url == "postgresql+asyncpg://u:p@h/d"
    assert Settings(database_url="sqlite+aiosqlite:///t.db").database_url == "sqlite+aiosqlite:///t.db"
