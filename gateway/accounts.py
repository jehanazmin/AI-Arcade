import hashlib
import re
import secrets
from datetime import timedelta
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from email_validator import EmailNotValidError, validate_email
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
import config
import mailer
import results
import security
from db import RefreshToken, ResetToken, User, as_utc, now

hasher = PasswordHasher()
DUMMY_HASH = hasher.hash(secrets.token_urlsafe(16))

LOGIN_FAILED = "Email or password is wrong."
RESET_REPLY = "If that email has an account, a link is on its way."
BAD_RESET_LINK = "This reset link is invalid or has expired. Please ask for a new one."
GAME_ID_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class AccountError(Exception):
    def __init__(self, message, status=400):
        self.message = message
        self.status = status


def clean_email(email):
    try:
        return validate_email(email.strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError:
        raise AccountError("Type a real email address.")


def check_username(username):
    if not re.fullmatch(config.USERNAME_PATTERN, username or ""):
        raise AccountError("Username must be 3 to 20 characters: letters, numbers or underscore.")
    lowered = username.lower()
    if lowered in {name.lower() for name in config.RESERVED_NAMES}:
        raise AccountError("That username is reserved. Please choose another.")
    if any(part in lowered for part in config.BLOCKED_NAME_PARTS):
        raise AccountError("That username is not allowed. Please choose another.")


def check_password(password, email, username):
    if len(password) < config.MIN_PASSWORD:
        raise AccountError(f"Password must be at least {config.MIN_PASSWORD} characters.")
    if len(password) > config.MAX_PASSWORD:
        raise AccountError(f"Password must be at most {config.MAX_PASSWORD} characters.")
    lowered = password.lower()
    if lowered in {common.lower() for common in config.COMMON_PASSWORDS}:
        raise AccountError("That password is too common. Please choose another.")
    if lowered == (email or "").strip().lower() or lowered == (username or "").strip().lower():
        raise AccountError("Password must not be the same as your email or username.")


def new_game_id():
    return "AR-" + "".join(secrets.choice(GAME_ID_LETTERS) for _ in range(8))


def register(db, email, username, password, again):
    email = clean_email(email or "")
    username = (username or "").strip()
    password = password or ""
    check_username(username)
    check_password(password, email, username)
    if password != (again or ""):
        raise AccountError("The two passwords do not match.")
    user = User(email=email, username=username, game_id=new_game_id(), password_hash=hasher.hash(password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AccountError("That email or username is taken.", 409)
    return user


def find_by_email(db, email):
    return db.scalar(select(User).where(func.lower(User.email) == email.lower()))


def password_matches(stored_hash, password):
    try:
        return hasher.verify(stored_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def login(db, email, password):
    password = (password or "")[: config.MAX_PASSWORD]
    try:
        user = find_by_email(db, clean_email(email or ""))
    except AccountError:
        user = None
    if user is None:
        password_matches(DUMMY_HASH, password)
        raise AccountError(LOGIN_FAILED, 401)
    if not password_matches(user.password_hash, password):
        raise AccountError(LOGIN_FAILED, 401)
    if hasher.check_needs_rehash(user.password_hash):
        user.password_hash = hasher.hash(password)
        db.commit()
    return user


def request_reset(db, email):
    try:
        user = find_by_email(db, clean_email(email or ""))
    except AccountError:
        return
    if user is None:
        return
    token = secrets.token_urlsafe(32)
    db.add(ResetToken(token_hash=digest(token), user_id=user.id,
                      expires_at=now() + timedelta(minutes=config.RESET_MINUTES)))
    db.commit()
    mailer.send_reset_link(user.email, token)


def reset_password(db, token, new_password):
    token = token or ""
    row = db.get(ResetToken, digest(token)) if 0 < len(token) <= 200 else None
    if row is None or row.used_at is not None or as_utc(row.expires_at) <= now():
        raise AccountError(BAD_RESET_LINK)
    user = db.get(User, row.user_id)
    if user is None:
        raise AccountError(BAD_RESET_LINK)
    new_password = new_password or ""
    check_password(new_password, user.email, user.username)
    claimed = db.execute(
        update(ResetToken)
        .where(ResetToken.token_hash == row.token_hash, ResetToken.used_at.is_(None))
        .values(used_at=now())
    )
    if claimed.rowcount != 1:
        db.rollback()
        raise AccountError(BAD_RESET_LINK)
    db.execute(
        update(ResetToken)
        .where(ResetToken.user_id == user.id, ResetToken.used_at.is_(None))
        .values(used_at=now())
    )
    user.password_hash = hasher.hash(new_password)
    db.commit()
    security.revoke_player(db, user.id)
    return user


def require_current_password(db, user, password):
    fresh = db.get(User, user.id)
    if fresh is None or not password_matches(fresh.password_hash, (password or "")[: config.MAX_PASSWORD]):
        raise AccountError("Your current password is wrong.", 403)
    return fresh


def change_password(db, user, current_password, new_password, again):
    user = require_current_password(db, user, current_password)
    new_password = new_password or ""
    check_password(new_password, user.email, user.username)
    if new_password != (again or ""):
        raise AccountError("The two passwords do not match.")
    user.password_hash = hasher.hash(new_password)
    db.commit()
    return user


def change_username(db, user, current_password, new_username):
    user = require_current_password(db, user, current_password)
    new_username = (new_username or "").strip()
    check_username(new_username)
    user.username = new_username
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AccountError("That username is taken.", 409)
    return user


def delete_account(db, user, password):
    user = require_current_password(db, user, password)
    db.execute(delete(ResetToken).where(ResetToken.user_id == user.id))
    db.execute(delete(RefreshToken).where(RefreshToken.user_id == user.id))
    db.delete(user)
    db.commit()
    results.remove_player(db, user.id)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()
