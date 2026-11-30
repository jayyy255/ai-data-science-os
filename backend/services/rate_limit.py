"""Per-client-IP rate limit for requests that start model training.

Sliding 60-second window. Counts are kept in Redis when REDIS_URL is configured, so every API
replica shares them (one atomic Lua script per request); without Redis they are kept in this
process, which is exact for a single API process only.

Client IP: behind proxies, request.client is the proxy. Set AIDSO_TRUSTED_PROXY_HOPS to the
number of proxies you control in front of the API (each appends to X-Forwarded-For); the client
is the entry that many places from the right. Entries further left are client-supplied and are
never trusted. With 0 (the default), the TCP peer address is used.
"""
import os
import threading
import time
import uuid
from collections import defaultdict, deque

from fastapi import HTTPException, Request

WINDOW_SECONDS = 60

_SLIDING_WINDOW = """
local key, now, window, limit, member = KEYS[1], tonumber(ARGV[1]), tonumber(ARGV[2]), tonumber(ARGV[3]), ARGV[4]
redis.call('ZREMRANGEBYSCORE', key, '-inf', now - window)
if redis.call('ZCARD', key) >= limit then
  local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
  return {0, oldest[2]}
end
redis.call('ZADD', key, now, member)
redis.call('EXPIRE', key, math.ceil(window) + 1)
return {1, ''}
"""

_lock = threading.Lock()
_memory = defaultdict(deque)


def training_limit():
    limit = int(os.getenv('AIDSO_TRAINING_RATE_LIMIT', '2'))
    if limit < 0:
        raise ValueError('AIDSO_TRAINING_RATE_LIMIT must be 0 (off) or more')
    return limit


def client_ip(request: Request) -> str:
    hops = max(0, int(os.getenv('AIDSO_TRUSTED_PROXY_HOPS', '0')))
    peer = request.client.host if request.client else 'unknown'
    if hops:
        chain = [part.strip() for part in request.headers.get('x-forwarded-for', '').split(',') if part.strip()]
        if len(chain) >= hops:
            return chain[-hops]
    return peer


def _redis():
    from services.security import cache_service
    return cache_service.client if getattr(cache_service, 'redis_enabled', False) else None


def _allow_redis(client, key, limit, now):
    allowed, oldest = client.eval(_SLIDING_WINDOW, 1, key, now, WINDOW_SECONDS, limit, f'{now}:{uuid.uuid4().hex}')
    return bool(int(allowed)), float(oldest) if oldest else now


def _allow_memory(key, limit, now):
    with _lock:
        hits = _memory[key]
        while hits and hits[0] <= now - WINDOW_SECONDS:
            hits.popleft()
        if len(hits) >= limit:
            return False, hits[0]
        hits.append(now)
        return True, now


def check(scope: str, ip: str, limit: int, now: float = None):
    """Record one request; returns (allowed, seconds until the next request would be allowed)."""
    now = time.time() if now is None else now
    key = f'aidso:ratelimit:{scope}:{ip}'
    client = _redis()
    allowed = oldest = None
    if client is not None:
        try:
            allowed, oldest = _allow_redis(client, key, limit, now)
        except Exception as error:  # Redis outage: keep limiting, per process
            print(f'Rate limit falling back to in-process counts: {error}')
    if allowed is None:
        allowed, oldest = _allow_memory(key, limit, now)
    return allowed, max(1, int(oldest + WINDOW_SECONDS - now + 0.999))


def enforce_training_limit(request: Request):
    limit = training_limit()
    if not limit:
        return
    allowed, retry_after = check('training', client_ip(request), limit)
    if not allowed:
        raise HTTPException(status_code=429, headers={'Retry-After': str(retry_after)},
                            detail=f'Too many training requests: the limit is {limit} per minute. Try again in {retry_after} seconds.')


def training_rate_limit(request: Request):
    """FastAPI dependency for endpoints that start training (direct Python calls skip it)."""
    enforce_training_limit(request)
