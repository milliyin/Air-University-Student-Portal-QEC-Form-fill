import json
import os
import uuid
from typing import Any

from redis.asyncio import Redis

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
SESSION_TTL_SECONDS = int(os.getenv("SESSION_TTL_SECONDS", "600"))
ACTIVE_SESSION_IDLE_SECONDS = int(os.getenv("ACTIVE_SESSION_IDLE_SECONDS", "45"))
COMMAND_TIMEOUT_SECONDS = int(os.getenv("COMMAND_TIMEOUT_SECONDS", "600"))
QUEUE_HEARTBEAT_SECONDS = int(os.getenv("QUEUE_HEARTBEAT_SECONDS", "15"))
NEW_SESSION_QUEUE = "qec:workers:new"
WORKER_SET = "qec:workers:active"


def redis_client() -> Redis:
    return Redis.from_url(REDIS_URL, decode_responses=True)


def worker_queue(worker_id: str) -> str:
    return f"qec:worker:{worker_id}:commands"


def owner_key(session_id: str) -> str:
    return f"qec:session:{session_id}:owner"


def response_key(request_id: str) -> str:
    return f"qec:response:{request_id}"


def progress_key(session_id: str) -> str:
    return f"qec:progress:{session_id}"


def bootstrap_key(session_id: str) -> str:
    return f"qec:session:{session_id}:bootstrap"


def worker_state_key(worker_id: str) -> str:
    return f"qec:worker:{worker_id}:state"


def connection_key(session_id: str) -> str:
    return f"qec:session:{session_id}:connection"


async def send_command(
    redis: Redis,
    queue: str,
    action: str,
    session_id: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    request_id = uuid.uuid4().hex
    command = {
        "request_id": request_id,
        "session_id": session_id,
        "action": action,
        "payload": payload or {},
    }
    await redis.rpush(queue, json.dumps(command))
    result = await redis.blpop(response_key(request_id), timeout=COMMAND_TIMEOUT_SECONDS)
    if result is None:
        raise TimeoutError("The browser worker did not respond in time.")
    return json.loads(result[1])
