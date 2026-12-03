import pytest
from sqlalchemy import func, select

from app.database.models import Achievement, Gift, Referral, Tree, TreeMessage, User
from app.services import gifts, group_games, leaderboard, predictions, quizzes, referrals, render, trees, users
from app.services.gifts import GiftError
from app.services.quizzes import QuestionInput, QuizError
from app.services.trees import TreeError
from app.utils.tokens import StartPayload

ANSWERS = [f"answer {i}" for i in range(10)]


async def _tree(session, owner, theme="classic"):
    return await trees.create_or_update_tree(session, owner, display_name="Ali", answers=ANSWERS, theme=theme)


def _questions(n=3):
    return [QuestionInput(text=f"Question {i}?", options=["A", "B", "C"], correct_index=i % 3) for i in range(n)]


# --------------------------------------------------------------------------- trees
async def test_tree_create_keeps_token_on_recreate(session, make_user):
    owner = await make_user(1)
    tree = await _tree(session, owner)
    token = tree.token
    again = await _tree(session, owner, theme="neon")
    assert again.token == token and again.theme == "neon"
    assert await session.scalar(select(func.count(Tree.id))) == 1
    assert "tree_owner" in (await users.profile_stats(session, owner)).achievements


async def test_tree_validation(session, make_user):
    owner = await make_user(1)
    with pytest.raises(TreeError, match="invalid_theme"):
        await trees.create_or_update_tree(session, owner, display_name="Ali", answers=ANSWERS, theme="pink")
    with pytest.raises(TreeError, match="answers_required"):
        await trees.create_or_update_tree(session, owner, display_name="Ali", answers=ANSWERS[:5], theme="classic")
    with pytest.raises(TreeError, match="name_too_short"):
        await trees.create_or_update_tree(session, owner, display_name=" ", answers=ANSWERS, theme="classic")


async def test_tree_messages_limit_and_decorations_unique(session, make_user):
    owner, friend = await make_user(1), await make_user(2)
    tree = await _tree(session, owner)
    for i in range(3):
        await trees.add_message(session, tree, friend, f"Happy new year {i}")
    with pytest.raises(TreeError, match="message_limit"):
        await trees.add_message(session, tree, friend, "one more")
    deco = await trees.add_decoration(session, tree, friend, "star")
    assert 0 <= deco.slot < trees.DECORATION_SLOTS
    with pytest.raises(TreeError, match="already_decorated"):
        await trees.add_decoration(session, tree, friend, "ball")
    await trees.set_reaction(session, tree, friend, "❤️")
    await trees.set_reaction(session, tree, friend, "🔥")  # changes, does not duplicate
    info = await trees.summary(session, tree)
    assert (info.messages, info.decorations, info.reactions) == (3, 1, {"🔥": 1})


async def test_tree_full(session, make_user):
    owner = await make_user(1)
    tree = await _tree(session, owner)
    for i in range(trees.DECORATION_SLOTS):
        await trees.add_decoration(session, tree, await make_user(100 + i), "ball")
    with pytest.raises(TreeError, match="tree_full"):
        await trees.add_decoration(session, tree, await make_user(999), "ball")


# --------------------------------------------------------------------------- quizzes
async def test_quiz_flow_scoring_ranking_and_duplicates(session, make_user):
    owner, a, b = await make_user(1, "Owner"), await make_user(2, "Aziz"), await make_user(3, "Bek")
    quiz = await quizzes.create_quiz(session, owner, title="T", language="en", questions=_questions(3))
    quiz = await quizzes.get_by_token(session, quiz.token)

    with pytest.raises(QuizError, match="own_quiz"):
        await quizzes.start_attempt(session, quiz, owner)

    correct = {q.id: next(o.id for o in q.options if o.is_correct) for q in quiz.questions}
    wrong = {q.id: next(o.id for o in q.options if not o.is_correct) for q in quiz.questions}

    attempt_a = await quizzes.submit_all(session, quiz, a, correct)
    assert (attempt_a.score, attempt_a.total, attempt_a.percent) == (3, 3, 100)
    mixed = dict(correct)
    mixed[quiz.questions[0].id] = wrong[quiz.questions[0].id]
    attempt_b = await quizzes.submit_all(session, quiz, b, mixed)
    assert attempt_b.percent == 67

    with pytest.raises(QuizError, match="already_taken"):
        await quizzes.submit_all(session, quiz, a, correct)

    results = await quizzes.ranked_results(session, quiz)
    assert [(r.rank, r.name, r.score) for r in results] == [(1, "Aziz", 3), (2, "Bek", 2)]
    assert await quizzes.rank_of(session, quiz, attempt_b) == 2
    assert "true_friend" in (await users.profile_stats(session, a)).achievements


async def test_quiz_rejects_foreign_option_and_double_answer(session, make_user):
    owner, friend = await make_user(1), await make_user(2)
    q1 = await quizzes.create_quiz(session, owner, title="1", language="en", questions=_questions(3))
    q2 = await quizzes.create_quiz(session, owner, title="2", language="en", questions=_questions(3))
    q1, q2 = await quizzes.get_by_token(session, q1.token), await quizzes.get_by_token(session, q2.token)
    progress = await quizzes.start_attempt(session, q1, friend)
    question = q1.questions[0]
    with pytest.raises(QuizError, match="invalid_answer"):
        await quizzes.record_answer(session, q1, progress, question.id, q2.questions[0].options[0].id)
    await quizzes.record_answer(session, q1, progress, question.id, question.options[0].id)
    with pytest.raises(QuizError, match="already_answered"):
        await quizzes.record_answer(session, q1, progress, question.id, question.options[1].id)
    with pytest.raises(QuizError, match="not_finished"):
        await quizzes.finish_attempt(session, q1, progress)


async def test_quiz_validation():
    with pytest.raises(QuizError, match="options_duplicate"):
        quizzes.validate_question(QuestionInput(text="Color?", options=["Red", "red"], correct_index=0))
    with pytest.raises(QuizError, match="options_count"):
        quizzes.validate_question(QuestionInput(text="Color?", options=["Red"], correct_index=0))
    with pytest.raises(QuizError, match="correct_required"):
        quizzes.validate_question(QuestionInput(text="Color?", options=["Red", "Blue"], correct_index=3))
    assert len(quizzes.load_bank("uz")) >= 10


# --------------------------------------------------------------------------- gifts
async def test_anonymous_gift_hides_sender_and_link_claim_is_exclusive(session, make_user):
    sender, first, second = await make_user(1, "Santa"), await make_user(2), await make_user(3)
    gift = await gifts.create_gift(session, sender, gift_type="mystery_box", message="Hi!", is_anonymous=True)
    assert gift.status == "pending"
    with pytest.raises(GiftError, match="own_gift"):
        await gifts.claim_gift(session, gift, sender)
    await gifts.claim_gift(session, gift, first)
    with pytest.raises(GiftError, match="gift_taken"):
        await gifts.claim_gift(session, gift, second)
    with pytest.raises(GiftError, match="not_your_gift"):
        await gifts.open_gift(session, gift, second)
    await gifts.open_gift(session, gift, first)
    [received] = await gifts.received(session, first)
    view = gifts.recipient_view(received)
    assert view.sender_name is None and view.status == "opened"
    assert "Santa" not in repr(view)


async def test_named_gift_by_username(session, make_user):
    sender, friend = await make_user(1, "Santa"), await make_user(2, username="Friend_1")
    recipient = await users.get_by_username(session, "@friend_1")
    assert recipient.id == friend.id
    gift = await gifts.create_gift(session, sender, gift_type="golden_star", message="", is_anonymous=False, recipient=recipient)
    assert gift.status == "delivered"
    await session.refresh(gift, ["sender"])
    assert gifts.recipient_view(gift).sender_name == "Santa"
    with pytest.raises(GiftError, match="invalid_gift_type"):
        await gifts.create_gift(session, sender, gift_type="car", message="", is_anonymous=False)


# --------------------------------------------------------------------------- referrals
async def test_referral_counts_once_only_for_new_users(session, make_user):
    owner = await make_user(1)
    tree = await _tree(session, owner)
    payload = StartPayload(kind="tree", token=tree.token)

    newcomer = await make_user(2)
    assert await referrals.register_referral(session, newcomer, payload, is_new_user=True)
    # same user again (second /start) -> not counted
    assert await referrals.register_referral(session, newcomer, payload, is_new_user=True) is None
    # existing user -> not counted
    old = await make_user(3)
    assert await referrals.register_referral(session, old, payload, is_new_user=False) is None
    # self-referral via own link -> not counted
    assert await referrals.register_referral(session, owner, StartPayload("ref", owner.referral_code), is_new_user=True) is None
    # invalid token -> not counted
    assert await referrals.register_referral(session, await make_user(4), StartPayload("tree", "doesnotexist"), is_new_user=True) is None
    assert await referrals.count_referrals(session, owner.id) == 1
    assert await session.scalar(select(func.count(Referral.id))) == 1


async def test_connector_achievement(session, make_user):
    owner = await make_user(1)
    for i in range(3):
        await referrals.register_referral(session, await make_user(10 + i), StartPayload("ref", owner.referral_code), is_new_user=True)
    assert "connector" in (await users.profile_stats(session, owner)).achievements


# --------------------------------------------------------------------------- predictions
async def test_predictions_seed_and_no_immediate_repeat(session, make_user):
    added = await predictions.seed_predictions(session)
    assert added == 7 * 5 * 3
    assert await predictions.seed_predictions(session) == 0  # idempotent
    user = await make_user(1, lang="ru")
    previous = None
    for _ in range(25):
        p = await predictions.random_prediction(session, user, "luck")
        assert p.language == "ru" and p.category == "luck"
        assert p.id != previous
        previous = p.id


# --------------------------------------------------------------------------- leaderboard
async def test_leaderboards(session, make_user):
    owner, f1, f2 = await make_user(1, "Owner"), await make_user(2, "F1"), await make_user(3, "F2")
    tree = await _tree(session, owner)
    await trees.add_message(session, tree, f1, "Hello there")
    await trees.add_message(session, tree, f2, "Hello there")
    await trees.add_decoration(session, tree, f1, "ball")
    await referrals.register_referral(session, f1, StartPayload("tree", tree.token), is_new_user=True)
    for board in leaderboard.BOARDS:
        for period in leaderboard.PERIODS:
            await leaderboard.leaderboard(session, board, period)
    greetings = await leaderboard.leaderboard(session, "greetings", "daily")
    assert [(r.name, r.value) for r in greetings] == [("Ali", 2)]
    popular = await leaderboard.leaderboard(session, "trees", "all")
    assert popular[0].value == 3
    refs = await leaderboard.leaderboard(session, "referrals", "all")
    assert [(r.name, r.value) for r in refs] == [("Ali", 1)]
    active = await leaderboard.leaderboard(session, "activity", "all")
    assert active[0].name == "F1" and active[0].value == 2


# --------------------------------------------------------------------------- data deletion
async def test_delete_user_cascades(session, make_user):
    owner, friend = await make_user(1), await make_user(2)
    tree = await _tree(session, owner)
    await trees.add_message(session, tree, friend, "Hello!!")
    await gifts.create_gift(session, owner, gift_type="friendship", message="x", is_anonymous=False, recipient=friend)
    await session.commit()
    await users.delete_user_data(session, owner)
    await session.commit()
    assert await session.scalar(select(func.count(User.id))) == 1
    for model in (Tree, TreeMessage, Gift, Achievement):
        assert await session.scalar(select(func.count(model.id))) == 0, model


# --------------------------------------------------------------------------- group games
async def test_trivia_single_winner_and_team_points(session, make_user):
    a, b, c = await make_user(1, "A"), await make_user(2, "B"), await make_user(3, "C")
    teams = await group_games.start_joinable(session, -100, group_games.TEAMS, a.telegram_id)
    await group_games.join(session, -100, teams.id, group_games.TEAMS, a)
    with pytest.raises(group_games.GroupGameError, match="teams_need_two"):
        await group_games.split_teams(session, -100, teams.id)
    await group_games.join(session, -100, teams.id, group_games.TEAMS, b)
    snow, fire = await group_games.split_teams(session, -100, teams.id)
    assert sorted(snow + fire) == ["A", "B"]

    game, question = await group_games.start_trivia(session, -100, "en", a.telegram_id)
    wrong = (question.answer + 1) % len(question.options)
    assert (await group_games.answer_trivia(session, -100, game.id, c, wrong)).result == "wrong"
    with pytest.raises(group_games.GroupGameError, match="trivia_already"):
        await group_games.answer_trivia(session, -100, game.id, c, question.answer)
    won = await group_games.answer_trivia(session, -100, game.id, a, question.answer)
    assert won.result == "won" and won.team in ("snow", "fire")
    with pytest.raises(group_games.GroupGameError, match="trivia_closed"):
        await group_games.answer_trivia(session, -100, game.id, b, question.answer)
    assert await group_games.top(session, -100) == [("A", 1)]
    assert sum((await group_games.team_score(session, -100)).values()) == 1


async def test_giveaway(session, make_user):
    a, b = await make_user(1, "A"), await make_user(2, "B")
    game = await group_games.start_joinable(session, -5, group_games.GIVEAWAY, a.telegram_id)
    with pytest.raises(group_games.GroupGameError, match="draw_empty"):
        await group_games.draw_winner(session, -5, game.id)
    await group_games.join(session, -5, game.id, group_games.GIVEAWAY, a)
    await group_games.join(session, -5, game.id, group_games.GIVEAWAY, b)
    with pytest.raises(group_games.GroupGameError, match="already_joined"):
        await group_games.join(session, -5, game.id, group_games.GIVEAWAY, b)
    winner, count = await group_games.draw_winner(session, -5, game.id)
    assert winner in ("A", "B") and count == 2


# --------------------------------------------------------------------------- rendering
def test_render_outputs_png():
    pngs = [
        render.render_tree(theme=theme, seed="s", title="Ёлка: Ali", subtitle="1 · 2 · 3", footer="Sehrli Yangi yil do‘stlar bilan!", decorations=[("ball", 0), ("heart", 35)])
        for theme in render.TREE_STYLES
    ]
    pngs += [
        render.render_greeting_card(template=name, seed="s", headline="С Новым годом!", salutation="Aziz 🎄,", body="x " * 300, signature="— Ali")
        for name in render.CARD_TEMPLATES
    ]
    pngs.append(render.render_prediction_card(category="love", category_label="Love", text="Text", disclaimer="Fun only", seed="1"))
    pngs.append(render.render_gift_card(gift_type="golden_star", title="Star", message="", sender_line="From: 🎅 Santa", seed="1"))
    assert len(render.CARD_TEMPLATES) >= 8
    assert all(p.startswith(b"\x89PNG") for p in pngs)
