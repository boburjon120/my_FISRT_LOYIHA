"""Print a signed Telegram initData string for LOCAL development and testing.

The Mini App API only accepts requests signed with the bot token, exactly as
Telegram signs them. To exercise the API from curl or a desktop browser without
Telegram, sign a fake user with the token from your local .env:

    cd backend && python ../scripts/dev_initdata.py --id 1001 --name Test --lang uz
    curl -H "Authorization: tma <output>" http://localhost:8000/api/me

Never use this with a production token on a shared machine: anyone holding the
output can act as that user until it expires (INIT_DATA_TTL_SECONDS).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.config import get_settings  # noqa: E402
from app.utils.telegram_auth import sign_init_data  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--id", type=int, required=True, help="Telegram user id to impersonate")
    parser.add_argument("--name", default="Dev User")
    parser.add_argument("--username", default=None)
    parser.add_argument("--lang", default="uz", choices=["uz", "ru", "en"])
    parser.add_argument("--start-param", default=None, help="e.g. tree_ABC123def456")
    args = parser.parse_args()

    token = get_settings().bot_token.get_secret_value()
    if not token:
        sys.exit("BOT_TOKEN is not set (put it in .env)")
    user = {"id": args.id, "first_name": args.name, "language_code": args.lang}
    if args.username:
        user["username"] = args.username
    fields = {"auth_date": str(int(time.time())), "user": json.dumps(user, separators=(",", ":"))}
    if args.start_param:
        fields["start_param"] = args.start_param
    print(sign_init_data(fields, token))


if __name__ == "__main__":
    main()
