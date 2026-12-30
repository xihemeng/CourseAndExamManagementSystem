"""Apply limits atomically. The database also enforces one open turn per conversation."""

from dataclasses import dataclass
from functools import lru_cache

from redis import Redis, RedisError

from app.core.errors import Conflict, DomainError
from app.db.session import engine
from app.services.common import now
from app.services.rag import config


class RateLimited(DomainError):
    pass


@lru_cache(maxsize=1)
def client():
    return Redis.from_url(
        config.redis_url.get_secret_value(), socket_timeout=1, socket_connect_timeout=1
    )


@dataclass
class Lease:
    key: str
    owner: str

    def release(self):
        if not self.key:
            return
        try:
            client().eval(
                "if redis.call('get',KEYS[1]) == ARGV[1] then return redis.call('del',KEYS[1]) end",
                1,
                self.key,
                self.owner,
            )
        except RedisError:
            pass


def acquire(student, course, chat, owner):
    if config.app_env == "test":
        return Lease("", owner)
    prefix = f"rag:{engine.url.database}:{student}:{course}"
    key = f"{prefix}:chat:{chat}"
    try:
        result = client().eval(
            """
            if redis.call('exists',KEYS[1])==1 then return -1 end
            local n=redis.call('incr',KEYS[2])
            if n==1 then redis.call('expire',KEYS[2],60) end
            if n>tonumber(ARGV[2]) then return 0 end
            redis.call('set',KEYS[1],ARGV[1],'EX',180)
            return 1
            """,
            2,
            key,
            prefix + ":minute",
            owner,
            config.rag_per_minute,
        )
    except (RedisError, ValueError):
        return Lease("", owner)
    if result == -1:
        raise Conflict("本会话已有回答正在生成")
    if result == 0:
        raise RateLimited("提问过于频繁，请稍后再试")
    return Lease(key, owner)


def reserve(lease):
    # Charge the configured worst-case one fen before each attempt, including failures.
    if not lease.key:
        return False
    try:
        return bool(
            client().eval(
                """
            if redis.call('get',KEYS[1])~=ARGV[1] then return 0 end
            local n=redis.call('incr',KEYS[2])
            if n==1 then redis.call('expire',KEYS[2],172800) end
            if n>tonumber(ARGV[2]) then return 0 end
            return 1
            """,
                2,
                lease.key,
                f"rag:{engine.url.database}:daily:{now().date()}",
                lease.owner,
                config.rag_daily_budget_fen,
            )
        )
    except RedisError:
        return False
