import json
import time

import httpx
import pytest
from sqlalchemy import select, text

import accounts
import config
import results
from conftest import EMAIL, PASSWORD, USERNAME, sign_in, sign_up
from db import RefreshToken, User

INTERNAL = "test-internal-secret-0123456789abcdef"
JWT_SECRET = "test-only-secret-that-is-long-enough-0123456789"
PORTS = {8301: "mystery", 8302: "kitchen", 8303: "quiz"}


class FakeGames:
    def __init__(self):
        self.calls = []
        self.replies = {}

    def reply(self, game, method, path, status=200, body=None, stream=None):
        self.replies[(game, method, path)] = (status, body, stream)

    def __call__(self, request):
        game = PORTS[request.url.port]
        self.calls.append({"game": game, "method": request.method, "path": request.url.path,
                           "headers": dict(request.headers), "body": request.content})
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        status, body, stream = self.replies.get((game, request.method, request.url.path),
                                                (200, {"id": "abc", "status": "playing"}, None))
        if isinstance(status, Exception):
            raise status
        if stream is not None:
            return httpx.Response(status, content=stream.encode(), headers={"content-type": "application/x-ndjson"})
        if isinstance(body, str):
            return httpx.Response(status, content=body.encode(), headers={"content-type": "text/plain"})
        return httpx.Response(status, json=body)


@pytest.fixture
def games(monkeypatch):
    import proxy
    fake = FakeGames()
    monkeypatch.setattr(proxy, "TRANSPORT", httpx.MockTransport(fake))
    return fake


@pytest.fixture
def player(client, db):
    sign_up(client)
    sign_in(client)
    return db.scalar(select(User).where(User.username == USERNAME))


def make_player(db, number):
    return accounts.register(db, f"player{number}@mail.com", f"player_{number}", PASSWORD, PASSWORD)


class TestForwarding:
    def test_call_is_forwarded_with_the_secret_and_the_public_game_id(self, client, games, player):
        reply = client.post("/games/mystery/games/abc/search", json={"room": "r1"})
        assert reply.status_code == 200
        call = games.calls[-1]
        assert call["game"] == "mystery" and call["path"] == "/games/abc/search"
        assert call["headers"]["x-internal-secret"] == INTERNAL
        assert call["headers"]["x-player-id"] == player.game_id
        assert call["headers"]["x-request-id"] == reply.headers["x-request-id"]
        assert "cookie" not in call["headers"] and "authorization" not in call["headers"]
        assert json.loads(call["body"]) == {"room": "r1"}

    @pytest.mark.parametrize("path", ["/games/mystery/admin", "/games/mystery/games/abc/delete",
                                      "/games/mystery/games/../../admin", "/games/chess/games",
                                      "/games/kitchen/orders/abc/secret", "/games/quiz/games/a%2Fb"])
    def test_paths_that_are_not_listed_are_404_and_never_reach_a_game(self, client, games, player, path):
        assert client.get(path).status_code == 404
        assert games.calls == []

    def test_game_errors_keep_one_simple_shape(self, client, games, player):
        games.reply("quiz", "POST", "/games/abc/answer", 400,
                    {"message": "You already answered this question.", "code": "bad_input", "trace": "x"})
        reply = client.post("/games/quiz/games/abc/answer", json={"choice": 1})
        assert reply.status_code == 400
        assert reply.json() == {"message": "You already answered this question.", "code": "bad_input"}

    def test_a_stopped_game_says_it_is_not_running(self, client, player):
        reply = client.get("/games/kitchen/pantry")
        assert reply.status_code == 503
        assert reply.json()["code"] == "game_offline"

    def test_a_slow_game_times_out_with_a_message(self, client, games, player):
        games.reply("quiz", "POST", "/games/abc/next", httpx.ReadTimeout("slow"))
        reply = client.post("/games/quiz/games/abc/next")
        assert reply.status_code == 504 and reply.json()["code"] == "game_slow"

    def test_unreadable_game_reply_is_502(self, client, games, player):
        games.reply("kitchen", "GET", "/pantry", 200, "<html>oops</html>")
        assert client.get("/games/kitchen/pantry").status_code == 502

    def test_suspect_replies_stream_through_the_gateway(self, client, games, player):
        lines = '{"type": "token", "text": "I "}\n{"type": "token", "text": "was"}\n{"type": "done", "game": {}}\n'
        games.reply("mystery", "POST", "/games/abc/ask", stream=lines)
        reply = client.post("/games/mystery/games/abc/ask", json={"suspect": "s1", "question": "Where?"})
        assert reply.status_code == 200
        assert reply.headers["content-type"].startswith("application/x-ndjson")
        assert reply.text == lines

    def test_oversized_and_non_json_bodies_are_refused(self, client, games, player):
        assert client.post("/games/quiz/games", content=b"x" * 20_000,
                           headers={"content-type": "application/json"}).status_code == 413
        assert client.post("/games/quiz/games", content=b"not json",
                           headers={"content-type": "application/json"}).status_code == 400
        assert games.calls == []

    def test_daily_model_budget_applies_to_model_calls_only(self, client, games, player, monkeypatch):
        monkeypatch.setattr(config, "DAILY_MODEL_ACTIONS", 1)
        assert client.post("/games/mystery/games/abc/files", json={"question": "cause of death"}).status_code == 200
        used_up = client.post("/games/mystery/games/abc/files", json={"question": "cause of death"})
        assert used_up.status_code == 429 and "budget" in used_up.json()["message"]
        assert client.get("/games/mystery/games/abc").status_code == 200
        assert client.post("/games/mystery/games/abc/accuse", json={"suspect": "s1", "weapon": "w1"}).status_code == 200


class TestResults:
    def finish(self, games, game, method, path, body):
        games.reply(game, method, path, 200, body)

    def test_finished_game_is_recorded_once(self, client, games, player, db):
        self.finish(games, "mystery", "POST", "/games/g1/confirm",
                    {"id": "g1", "status": "won", "result": {"outcome": "won", "points": 1, "effort": 4}})
        client.post("/games/mystery/games/g1/confirm", json={"sure": True})
        client.post("/games/mystery/games/g1/confirm", json={"sure": True})
        self.finish(games, "mystery", "GET", "/games/g1",
                    {"id": "g1", "status": "won", "result": {"outcome": "won", "points": 1, "effort": 4}})
        client.get("/games/mystery/games/g1")
        rows = db.execute(text("SELECT game, game_ref, outcome, points, effort FROM results")).all()
        assert [tuple(row) for row in rows] == [("mystery", "mystery:g1", "won", 1, 4)]

    def test_kitchen_result_is_read_from_the_finished_job(self, client, games, player, db):
        self.finish(games, "kitchen", "GET", "/orders/j1",
                    {"id": "j1", "status": "served",
                     "result": {"result": {"outcome": "served", "points": 8, "effort": 1}}})
        client.get("/games/kitchen/orders/j1")
        assert db.execute(text("SELECT points, effort FROM results WHERE game='kitchen'")).one() == (8, 1)

    def test_unfinished_games_record_nothing(self, client, games, player, db):
        self.finish(games, "quiz", "GET", "/games/q1", {"id": "q1", "status": "playing", "result": None})
        self.finish(games, "kitchen", "GET", "/orders/j2", {"id": "j2", "status": "cooking", "result": None})
        client.get("/games/quiz/games/q1")
        client.get("/games/kitchen/orders/j2")
        assert db.execute(text("SELECT COUNT(*) FROM results")).scalar_one() == 0

    @pytest.mark.parametrize("method, path", [("post", "/leaderboard/mystery"), ("post", "/results"),
                                              ("put", "/leaderboard/quiz"), ("post", "/results/kitchen")])
    def test_the_page_can_never_send_a_score(self, client, player, method, path, db):
        reply = getattr(client, method)(path, json={"game": "quiz", "points": 9999})
        assert reply.status_code in (403, 404)
        assert db.execute(text("SELECT COUNT(*) FROM results")).scalar_one() == 0


class TestLeaderboards:
    def test_each_game_has_its_own_board(self, client, player, db):
        alice = player
        bob, cara = make_player(db, 1), make_player(db, 2)
        results.record_result(db, alice.id, "mystery", "mystery:a", "won", 1, 5)
        results.record_result(db, bob.id, "kitchen", "kitchen:b", "served", 9, 0)
        results.record_result(db, cara.id, "quiz", "quiz:c", "finished", 40, 4)
        names = {game: [row["username"] for row in client.get(f"/leaderboard/{game}").json()["top"]]
                 for game in results.GAMES}
        assert names == {"mystery": [USERNAME], "kitchen": ["player_1"], "quiz": ["player_2"]}

    def test_mystery_ranks_cases_solved_then_fewest_questions(self, db):
        a, b, c = make_player(db, 1), make_player(db, 2), make_player(db, 3)
        results.record_result(db, a.id, "mystery", "m:1", "won", 1, 9)
        results.record_result(db, b.id, "mystery", "m:2", "won", 1, 3)
        results.record_result(db, c.id, "mystery", "m:3", "won", 1, 8)
        results.record_result(db, c.id, "mystery", "m:4", "won", 1, 8)
        results.record_result(db, b.id, "mystery", "m:5", "lost", 0, 2)
        top = results.board(db, "mystery", a.id)["top"]
        assert [row["username"] for row in top] == ["player_3", "player_2", "player_1"]
        assert top[0]["solved"] == 2 and top[1]["questions"] == 3

    def test_kitchen_ranks_served_scores_then_fewest_redos(self, db):
        a, b = make_player(db, 1), make_player(db, 2)
        results.record_result(db, a.id, "kitchen", "k:1", "served", 8, 2)
        results.record_result(db, b.id, "kitchen", "k:2", "served", 8, 0)
        results.record_result(db, a.id, "kitchen", "k:3", "refused", 0, 2)
        assert [r["username"] for r in results.board(db, "kitchen", a.id)["top"]] == ["player_2", "player_1"]

    def test_quiz_ranks_points_then_games_finished(self, db):
        a, b = make_player(db, 1), make_player(db, 2)
        results.record_result(db, a.id, "quiz", "q:1", "finished", 30, 3)
        results.record_result(db, b.id, "quiz", "q:2", "finished", 20, 2)
        results.record_result(db, b.id, "quiz", "q:3", "finished", 10, 1)
        top = results.board(db, "quiz", a.id)["top"]
        assert [r["username"] for r in top] == ["player_2", "player_1"]
        assert top[0] == {"rank": 1, "username": "player_2", "game_id": top[0]["game_id"], "points": 30, "games": 2}

    def test_top_ten_and_my_own_rank_outside_it(self, client, player, db):
        for number in range(11):
            someone = make_player(db, number)
            results.record_result(db, someone.id, "quiz", f"q:{number}", "finished", 100 + number, 1)
        results.record_result(db, player.id, "quiz", "q:me", "finished", 5, 1)
        board = client.get("/leaderboard/quiz").json()
        assert len(board["top"]) == 10
        assert board["me"]["rank"] == 12 and board["me"]["username"] == USERNAME
        assert board["players"] == 12

    def test_board_shows_username_and_game_id_only(self, client, player, db):
        results.record_result(db, player.id, "mystery", "m:x", "won", 1, 2)
        reply = client.get("/leaderboard/mystery")
        assert set(reply.json()["top"][0]) == {"rank", "username", "game_id", "solved", "questions", "played"}
        assert "@" not in reply.text and "user_id" not in reply.text

    def test_deleting_an_account_removes_the_player_from_every_board(self, client, player, db):
        for game in results.GAMES:
            results.record_result(db, player.id, game, f"{game}:del", results.WIN[game], 5, 1)
        assert client.post("/account/delete", json={"password": PASSWORD}).status_code == 200
        assert db.execute(text("SELECT COUNT(*) FROM results")).scalar_one() == 0
        for game in results.GAMES:
            assert results.board(db, game, player.id)["top"] == []

    def test_boards_are_cached_for_thirty_seconds(self, db, monkeypatch):
        moment = [1000.0]
        monkeypatch.setattr(results, "clock", lambda: moment[0])
        a, b = make_player(db, 1), make_player(db, 2)
        results.record_result(db, a.id, "quiz", "q:1", "finished", 10, 1)
        assert len(results.board(db, "quiz", a.id)["top"]) == 1
        db.add(results.Result(user_id=b.id, game="quiz", game_ref="q:sneaky", outcome="finished", points=1, effort=0))
        db.commit()
        moment[0] += 10
        assert len(results.board(db, "quiz", a.id)["top"]) == 1
        moment[0] += results.CACHE_SECONDS
        assert len(results.board(db, "quiz", a.id)["top"]) == 2

    def test_unknown_board_and_signed_out_board(self, client, player):
        assert client.get("/leaderboard/chess").status_code == 404
        client.cookies.clear()
        assert client.get("/leaderboard/quiz").status_code == 401


class TestPrivateTraffic:
    def test_security_headers_on_every_reply(self, client):
        for reply in (client.get("/health"), client.get("/me"), client.get("/nowhere")):
            assert reply.headers["cache-control"] == "no-store"
            assert reply.headers["x-content-type-options"] == "nosniff"
            assert reply.headers["x-frame-options"] == "DENY"
            assert reply.headers["strict-transport-security"].startswith("max-age=")
            assert reply.headers["x-request-id"].startswith("req_")

    def test_health_of_each_game(self, client, games):
        assert client.get("/health/games").json() == {"games": {"mystery": "up", "kitchen": "up", "quiz": "up"}}

    def test_no_reply_leaks_secrets(self, client, second_client, games, db, outbox):
        replies = []
        sign_up(second_client, email="other@mail.com", username="other_player")
        replies.append(sign_up(client))
        replies.append(client.post("/auth/login", json={"email": EMAIL, "password": "wrong-password-9"}))
        replies.append(sign_in(client))
        replies.append(client.get("/me"))
        replies.append(client.post("/auth/forgot", json={"email": EMAIL}))
        replies.append(client.post("/auth/register", json={"email": EMAIL}))
        replies.append(client.get("/games/mystery/games/abc"))
        replies.append(client.get("/games/mystery/nope"))
        replies.append(client.get("/leaderboard/quiz"))
        replies.append(client.post("/auth/refresh"))
        replies.append(client.post("/account/password", json={"current_password": "bad-current-9",
                                                               "password": "x", "password_again": "x"}))
        stored = db.execute(text("SELECT password_hash FROM users")).scalars().all()
        token_hashes = [row.token_hash for row in db.query(RefreshToken).all()]
        token_hashes += db.execute(text("SELECT token_hash FROM reset_tokens")).scalars().all()
        forbidden = [PASSWORD, "$argon2", INTERNAL, JWT_SECRET, "Traceback", "other@mail.com", *stored, *token_hashes]
        for reply in replies:
            for secret in forbidden:
                assert secret not in reply.text, f"{secret[:12]}... leaked by {reply.request.url}"
