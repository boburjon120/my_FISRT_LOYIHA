import json
import time

import httpx
import pytest_asyncio

from app.config import get_settings
from app.main import create_app
from app.utils.telegram_auth import sign_init_data


def auth(telegram_id: int, first_name: str = "User", username: str | None = None, lang: str = "en") -> dict[str, str]:
    user = {"id": telegram_id, "first_name": first_name, "language_code": lang}
    if username:
        user["username"] = username
    init = sign_init_data(
        {"auth_date": str(int(time.time())), "user": json.dumps(user, separators=(",", ":"))},
        get_settings().bot_token.get_secret_value(),
    )
    return {"Authorization": f"tma {init}"}


@pytest_asyncio.fixture
async def client(engine, monkeypatch):  # type: ignore[no-untyped-def]
    from app.api import notifier

    monkeypatch.setattr(notifier, "get_bot", lambda: None)  # no real Telegram calls in tests
    app = create_app()
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            yield c


async def test_auth_required(client):
    assert (await client.get("/api/health")).json() == {"status": "ok"}
    assert (await client.get("/api/me")).status_code == 401
    bad = {"Authorization": "tma user=%7B%22id%22%3A1%7D&auth_date=1&hash=deadbeef"}
    assert (await client.get("/api/me", headers=bad)).status_code == 401


async def test_profile_and_language(client):
    me = (await client.get("/api/me", headers=auth(10, "Ali", lang="ru"))).json()
    assert me["telegram_id"] == 10 and me["language"] == "ru" and me["referral_link"].startswith("https://t.me/")
    r = await client.patch("/api/me", json={"language": "uz", "display_name": "Ali Qorbobo"}, headers=auth(10))
    assert r.json()["language"] == "uz" and r.json()["name"] == "Ali Qorbobo"
    assert (await client.patch("/api/me", json={"language": "xx"}, headers=auth(10))).status_code == 422


async def test_tree_flow(client):
    owner, friend = auth(1, "Owner"), auth(2, "Friend")
    meta = (await client.get("/api/trees/meta", headers=owner)).json()
    assert len(meta["questions"]) == 10 and "premium" in meta["themes"]
    assert (await client.get("/api/trees/me", headers=owner)).json() is None
    tree = (
        await client.post(
            "/api/trees", json={"display_name": "Owner", "answers": ["a"] * 10, "theme": "golden"}, headers=owner
        )
    ).json()
    token = tree["token"]
    assert tree["is_owner"] and tree["link"].endswith(f"tree_{token}")

    visit = (await client.get(f"/api/trees/{token}?visit=true", headers=friend)).json()
    assert not visit["is_owner"] and visit["views"] == 1
    assert (await client.post(f"/api/trees/{token}/messages", json={"text": "Happy New Year!"}, headers=friend)).status_code == 201
    assert (await client.post(f"/api/trees/{token}/decorations", json={"kind": "star"}, headers=friend)).status_code == 201
    dup = await client.post(f"/api/trees/{token}/decorations", json={"kind": "ball"}, headers={**friend, "X-Language": "uz"})
    assert dup.status_code == 400 and dup.json()["detail"]["code"] == "already_decorated"
    assert "bezagansiz" in dup.json()["detail"]["message"]
    assert (await client.post(f"/api/trees/{token}/reactions", json={"emoji": "🎄"}, headers=friend)).json() == {"emoji": "🎄"}

    # greetings are visible only to the owner
    assert (await client.get(f"/api/trees/{token}/messages", headers=friend)).status_code == 403
    msgs = (await client.get(f"/api/trees/{token}/messages", headers=owner)).json()
    assert msgs[0]["text"] == "Happy New Year!" and msgs[0]["author"] == "Friend"

    image = await client.get(f"/api/trees/{token}/image?lang=ru")
    assert image.status_code == 200 and image.content.startswith(b"\x89PNG")
    assert (await client.get("/api/trees/nope/image")).status_code == 404


async def test_quiz_flow_and_privacy(client):
    owner, friend = auth(1, "Owner"), auth(2, "Friend")
    bank = (await client.get("/api/quizzes/bank", headers=owner)).json()
    questions = [{"text": q["text"], "options": q["options"], "correct_index": 1, "bank_key": q["key"]} for q in bank[:10]]
    quiz = (await client.post("/api/quizzes", json={"questions": questions}, headers=owner)).json()
    token = quiz["token"]

    view = (await client.get(f"/api/quizzes/{token}", headers=friend)).json()
    assert len(view["questions"]) == 10
    assert "is_correct" not in json.dumps(view)  # answers never leak to the client
    answers = {q["id"]: q["options"][1]["id"] for q in view["questions"]}
    result = (await client.post(f"/api/quizzes/{token}/attempt", json={"answers": answers}, headers=friend)).json()
    assert result == {"score": 10, "total": 10, "percent": 100, "rank": 1}
    again = await client.post(f"/api/quizzes/{token}/attempt", json={"answers": answers}, headers=friend)
    assert again.json()["detail"]["code"] == "already_taken"
    own = await client.post(f"/api/quizzes/{token}/attempt", json={"answers": answers}, headers=owner)
    assert own.json()["detail"]["code"] == "own_quiz"

    assert (await client.get(f"/api/quizzes/{token}/results", headers=friend)).status_code == 403
    results = (await client.get(f"/api/quizzes/{token}/results", headers=owner)).json()
    assert results == [{"rank": 1, "name": "Friend", "score": 10, "total": 10, "percent": 100}]
    mine = (await client.get("/api/quizzes/mine", headers=owner)).json()
    assert mine[0]["participants"] == 1


async def test_gift_flow_anonymity(client):
    sender, friend, other = auth(1, "Santa"), auth(2, "Friend"), auth(3, "Other")
    created = (await client.post("/api/gifts", json={"gift_type": "mystery_box", "message": "Hi", "is_anonymous": True}, headers=sender)).json()
    token = created["token"]
    assert created["delivered_to"] is None and created["link"].endswith(f"gift_{token}")
    assert (await client.post(f"/api/gifts/{token}/claim", headers=friend)).status_code == 200
    taken = await client.post(f"/api/gifts/{token}/claim", headers=other)
    assert taken.json()["detail"]["code"] == "gift_taken"
    assert (await client.get(f"/api/gifts/{token}/image")).status_code == 404  # not opened yet
    opened = (await client.post(f"/api/gifts/{token}/open", headers=friend)).json()
    assert opened["status"] == "opened" and opened["sender_name"] is None
    received = (await client.get("/api/gifts/received", headers=friend)).json()
    assert "Santa" not in json.dumps(received)
    assert (await client.get(f"/api/gifts/{token}/image")).content.startswith(b"\x89PNG")
    sent = (await client.get("/api/gifts/sent", headers=sender)).json()
    assert sent[0]["recipient_name"] == "Friend"

    # delivery by @username
    await client.get("/api/me", headers=auth(4, "Named", username="named_user"))
    direct = (await client.post("/api/gifts", json={"gift_type": "golden_star", "recipient_username": "@Named_User"}, headers=sender)).json()
    assert direct["delivered_to"] == "Named"


async def test_cards_predictions_leaderboard_admin(client):
    user = auth(5, "Card")
    templates = (await client.get("/api/greetings/templates")).json()
    assert len(templates) == 8
    card = (await client.post("/api/greetings", json={"recipient_name": "Aziza", "text": "Yangi yil muborak!", "template": templates[3]}, headers=user)).json()
    assert (await client.get(card["image_url"])).content.startswith(b"\x89PNG")
    bad = await client.post("/api/greetings", json={"recipient_name": "Aziza", "text": "Hello", "template": "nope"}, headers=user)
    assert bad.json()["detail"]["code"] == "invalid_template"

    p = (await client.post("/api/predictions", json={"category": "travel"}, headers=user)).json()
    assert p["category"] == "travel"
    assert (await client.get(p["image_url"])).status_code == 200
    assert (await client.post("/api/predictions", json={"category": "weather"}, headers=user)).status_code == 400

    board = (await client.get("/api/leaderboard/activity?period=daily", headers=user)).json()
    assert board[0]["is_me"] and board[0]["value"] == 1
    assert (await client.get("/api/leaderboard/nope", headers=user)).status_code == 404

    assert (await client.get("/api/admin/stats", headers=user)).status_code == 403
    stats = (await client.get("/api/admin/stats", headers=auth(900001, "Admin"))).json()
    assert stats["greetings_total"] == 1 and stats["users_total"] >= 2


async def test_delete_me(client):
    user = auth(7, "Bye")
    await client.post("/api/trees", json={"display_name": "Bye", "answers": ["a"] * 10, "theme": "ice"}, headers=user)
    assert (await client.delete("/api/me", headers=user)).status_code == 204
    me = (await client.get("/api/me", headers=user)).json()  # re-registers as a fresh user
    assert me["has_tree"] is False
