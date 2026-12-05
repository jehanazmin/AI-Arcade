import hashlib
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone
import jwt
from fastapi import HTTPException
from sqlalchemy import delete, update
import config
from arcade import setting
from db import RefreshToken, RevokedToken, User, as_utc, now

SIGN_IN = "Please sign in."
SIGN_IN_AGAIN = "Please sign in again."


def secret():
    value = setting("JWT_SECRET")
    if len(value.encode()) < 32:
        raise RuntimeError("JWT_SECRET must be at least 32 random characters. Add a longer one to .env")
    return value


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def make_access_token(user):
    issued = int(time.time())
    claims = {
        "sub": str(user.id),
        "iat": issued,
        "exp": issued + config.ACCESS_MINUTES * 60,
        "jti": uuid.uuid4().hex,
        "role": user.role,
        "ver": user.token_version,
    }
    return jwt.encode(claims, secret(), algorithm=config.JWT_ALGORITHM)


def read_token(token):
    try:
        return jwt.decode(token, secret(), algorithms=[config.JWT_ALGORITHM],
                          options={"require": ["exp", "sub", "jti"]})
    except jwt.InvalidTokenError:
        raise HTTPException(401, SIGN_IN_AGAIN)


def make_refresh_token(db, user, family=None):
    token = secrets.token_urlsafe(32)
    db.add(RefreshToken(token_hash=digest(token), user_id=user.id, family=family or uuid.uuid4().hex,
                        version=user.token_version,
                        expires_at=now() + timedelta(days=config.REFRESH_DAYS)))
    db.commit()
    return token


def revoke_family(db, family):
    db.execute(update(RefreshToken).where(RefreshToken.family == family).values(revoked=True))
    db.commit()


def rotate_refresh_token(db, token):
    token = token or ""
    row = db.get(RefreshToken, digest(token)) if 0 < len(token) <= 200 else None
    if row is None:
        raise HTTPException(401, SIGN_IN_AGAIN)
    if row.revoked or row.used_at is not None:
        revoke_family(db, row.family)
        raise HTTPException(401, SIGN_IN_AGAIN)
    if as_utc(row.expires_at) <= now():
        raise HTTPException(401, SIGN_IN_AGAIN)
    user = db.get(User, row.user_id)
    if user is None or row.version != user.token_version:
        raise HTTPException(401, SIGN_IN_AGAIN)
    claimed = db.execute(
        update(RefreshToken)
        .where(RefreshToken.token_hash == row.token_hash, RefreshToken.used_at.is_(None),
               RefreshToken.revoked.is_(False))
        .values(used_at=now())
    )
    if claimed.rowcount != 1:
        db.rollback()
        revoke_family(db, row.family)
        raise HTTPException(401, SIGN_IN_AGAIN)
    db.commit()
    return user, make_refresh_token(db, user, row.family)


def revoke_player(db, user_id):
    user = db.get(User, user_id)
    if user is None:
        return
    user.token_version += 1
    db.execute(update(RefreshToken).where(RefreshToken.user_id == user_id).values(revoked=True))
    db.commit()


def revoke_access(db, claims):
    db.execute(delete(RevokedToken).where(RevokedToken.expires_at < now()))
    db.merge(RevokedToken(jti=claims["jti"], expires_at=datetime.fromtimestamp(claims["exp"], timezone.utc)))
    db.commit()


def current_player(request, db):
    token = request.cookies.get(config.ACCESS_COOKIE)
    if not token:
        raise HTTPException(401, SIGN_IN)
    claims = read_token(token)
    try:
        user_id = int(claims["sub"])
    except (TypeError, ValueError):
        raise HTTPException(401, SIGN_IN_AGAIN)
    user = db.get(User, user_id)
    if user is None or claims.get("ver") != user.token_version:
        raise HTTPException(401, SIGN_IN_AGAIN)
    if db.get(RevokedToken, claims["jti"]) is not None:
        raise HTTPException(401, SIGN_IN_AGAIN)
    return user
