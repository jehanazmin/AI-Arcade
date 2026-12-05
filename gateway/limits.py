import hashlib
import math
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
import redis
from fastapi import HTTPException
import config
import logs
from arcade import setting

BUDGET_USED = "You have used today's AI budget. Please come back tomorrow."


class MemoryWindow:
    def __init__(self):
        self.hits = {}
        self.lock = threading.Lock()

    def hit(self, key, size, window, moment):
        with self.lock:
            recent = [t for t in self.hits.get(key, []) if t > moment - window]
            if len(recent) >= size:
                self.hits[key] = recent
                return recent[0] + window - moment
            recent.append(moment)
            self.hits[key] = recent
            return 0

    def clear(self):
        with self.lock:
            self.hits.clear()


class RedisWindow:
    def __init__(self, url):
        self.redis = redis.Redis.from_url(url, decode_responses=True)

    def hit(self, key, size, window, moment):
        member = f"{moment}:{uuid.uuid4().hex}"
        pipe = self.redis.pipeline(transaction=True)
        pipe.zremrangebyscore(key, 0, moment - window)
        pipe.zadd(key, {member: moment})
        pipe.zcard(key)
        pipe.zrange(key, 0, 0, withscores=True)
        pipe.expire(key, int(window) + 1)
        _, _, count, oldest, _ = pipe.execute()
        if count <= size:
            return 0
        self.redis.zrem(key, member)
        return oldest[0][1] + window - moment

    def clear(self):
        pass


def make_client():
    url = setting("REDIS_URL")
    if url.startswith("memory"):
        return MemoryWindow()
    return RedisWindow(url)


client = make_client()


def clock():
    return time.time()


def key_for(rule, who):
    return f"limit:{rule}:" + hashlib.sha256(str(who).strip().lower().encode()).hexdigest()[:32]


def client_ip(request):
    peer = request.client.host if request.client else "unknown"
    trusted = {address.strip() for address in setting("TRUSTED_PROXIES", "127.0.0.1").split(",") if address.strip()}
    forwarded = request.headers.get("x-forwarded-for", "")
    if peer in trusted and forwarded:
        return forwarded.split(",")[-1].strip()
    return peer


def too_many(wait, message="Too many requests. Please wait a moment."):
    return HTTPException(429, message, headers={"Retry-After": str(max(1, wait))})


def take(rule, who):
    size, window = config.LIMITS[rule]
    wait = client.hit(key_for(rule, who), size, window, clock())
    if wait > 0:
        logs.log_event("WARNING", "rate_limited", rule=rule, retry_after_s=math.ceil(wait))
        raise too_many(math.ceil(wait))


def take_daily_model_action(player_id):
    moment = clock()
    today = datetime.fromtimestamp(moment, timezone.utc)
    midnight = (today + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    wait = client.hit(key_for("daily:" + today.date().isoformat(), player_id),
                      config.DAILY_MODEL_ACTIONS, 86400, moment)
    if wait > 0:
        logs.log_event("WARNING", "daily_budget_used_up")
        raise too_many(math.ceil((midnight - today).total_seconds()), BUDGET_USED)
