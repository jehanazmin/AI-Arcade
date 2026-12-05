import time
from datetime import datetime
from sqlalchemy import DateTime, Index, String, case, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column
from db import Base, User, now

GAMES = ["mystery", "kitchen", "quiz"]
BOARD_SIZE = 10
CACHE_SECONDS = 30
RANKING = {
    "mystery": "Most cases solved, then fewest questions used on solved cases.",
    "kitchen": "Highest total of critic scores for served dishes, then fewest redos on served dishes.",
    "quiz": "Most total points, then most games finished.",
}
WIN = {"mystery": "won", "kitchen": "served", "quiz": "finished"}

_cache = {}


class Result(Base):
    __tablename__ = "results"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int]
    game: Mapped[str] = mapped_column(String(10))
    game_ref: Mapped[str] = mapped_column(String(80), unique=True)
    outcome: Mapped[str] = mapped_column(String(10))
    points: Mapped[int]
    effort: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


Index("results_game_user", Result.game, Result.user_id)


def clock():
    return time.time()


def forget_cache(game=None):
    if game is None:
        _cache.clear()
    else:
        _cache.pop(game, None)


def record_result(db, user_id, game, game_ref, outcome, points, effort):
    if game not in GAMES:
        return False
    db.add(Result(user_id=user_id, game=game, game_ref=game_ref, outcome=outcome, points=points, effort=effort))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return False
    forget_cache(game)
    return True


def remove_player(db, user_id):
    db.execute(delete(Result).where(Result.user_id == user_id))
    db.commit()
    forget_cache()


def standings(db, game):
    won = Result.outcome == WIN[game]
    rows = db.execute(
        select(User.id, User.username, User.game_id,
               func.count(Result.id),
               func.sum(case((won, 1), else_=0)),
               func.sum(case((won, Result.points), else_=0)),
               func.sum(case((won, Result.effort), else_=0)))
        .join(User, User.id == Result.user_id)
        .where(Result.game == game)
        .group_by(User.id, User.username, User.game_id)
    ).all()
    table = []
    for user_id, username, public_id, played, wins, points, effort in rows:
        wins, points, effort = int(wins or 0), int(points or 0), int(effort or 0)
        if game == "mystery":
            stats, order = {"solved": wins, "questions": effort, "played": played}, (-wins, effort)
        elif game == "kitchen":
            stats, order = {"points": points, "redos": effort, "served": wins}, (-points, effort)
        else:
            stats, order = {"points": points, "games": wins}, (-points, -wins)
        table.append({"user_id": user_id, "username": username, "game_id": public_id, "stats": stats,
                      "order": order})
    table.sort(key=lambda row: (*row["order"], row["username"].lower()))
    for position, row in enumerate(table, 1):
        row["rank"] = position
    return table


def cached_standings(db, game):
    saved = _cache.get(game)
    if saved and clock() - saved[0] < CACHE_SECONDS:
        return saved[1]
    table = standings(db, game)
    _cache[game] = (clock(), table)
    return table


def public_row(row):
    return {"rank": row["rank"], "username": row["username"], "game_id": row["game_id"], **row["stats"]}


def board(db, game, player_id):
    table = cached_standings(db, game)
    mine = next((row for row in table if row["user_id"] == player_id), None)
    return {
        "game": game,
        "rule": RANKING[game],
        "top": [public_row(row) for row in table[:BOARD_SIZE]],
        "me": public_row(mine) if mine else None,
        "players": len(table),
        "cached_seconds": CACHE_SECONDS,
    }
