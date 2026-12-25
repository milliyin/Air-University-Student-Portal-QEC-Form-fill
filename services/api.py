import asyncio
import json
import time
import uuid
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Response, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, Field
from redis.asyncio import Redis

from services.common import (
    ACTIVE_SESSION_IDLE_SECONDS,
    NEW_SESSION_QUEUE,
    QUEUE_HEARTBEAT_SECONDS,
    SESSION_TTL_SECONDS,
    WORKER_SET,
    bootstrap_key,
    connection_key,
    owner_key,
    progress_key,
    redis_client,
    send_command,
    worker_queue,
    worker_state_key,
)


class LoginRequest(BaseModel):
    registration_id: str = Field(pattern=r"^\d{1,7}$")
    password: str = Field(min_length=1, max_length=200)
    captcha: str = Field(min_length=1, max_length=6)


class EvaluationRequest(BaseModel):
    forms: list[Literal["teacher", "course", "online"]] = Field(min_length=1)
    option: int = Field(ge=1, le=4)
    instructor_message: str = Field(default="", max_length=1000)
    course_message: str = Field(default="", max_length=1000)
    course_worked_best: str = Field(default="", max_length=100)
    course_improvements: str = Field(default="", max_length=100)
    course_same_teacher: str = Field(default="", max_length=100)
    teacher_strengths: str = Field(default="", max_length=100)
    teacher_improvements: str = Field(default="", max_length=100)
    teacher_future_course: str = Field(default="", max_length=100)
    catalog: dict[str, list[str]] = Field(default_factory=dict)
    confirm_submission: bool


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.redis = redis_client()
    yield
    await app.state.redis.aclose()


app = FastAPI(title="QEC Automation API", version="2.0.0", lifespan=lifespan)


def get_redis() -> Redis:
    return app.state.redis


async def dispatch(session_id: str, action: str, payload: dict | None = None) -> dict:
    redis = get_redis()
    owner = await redis.get(owner_key(session_id))
    if owner is None:
        raise HTTPException(status_code=404, detail="Session expired. Start again.")
    await redis.expire(owner_key(session_id), SESSION_TTL_SECONDS)
    try:
        result = await send_command(redis, worker_queue(owner), action, session_id, payload)
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error", "Automation failed."))
    return result


async def release_session(session_id: str) -> None:
    redis = get_redis()
    owner = await redis.get(owner_key(session_id))
    if owner is not None:
        try:
            await send_command(redis, worker_queue(owner), "close", session_id)
        except TimeoutError:
            pass
    else:
        bootstrap = await redis.hgetall(bootstrap_key(session_id))
        if bootstrap.get("command"):
            await redis.lrem(NEW_SESSION_QUEUE, 1, bootstrap["command"])
    await redis.delete(
        owner_key(session_id),
        progress_key(session_id),
        bootstrap_key(session_id),
        connection_key(session_id),
    )


async def touch_session(session_id: str) -> bool:
    redis = get_redis()
    owner = await redis.get(owner_key(session_id))
    if owner is not None:
        try:
            await dispatch(session_id, "heartbeat")
        except HTTPException:
            return False
        await redis.expire(owner_key(session_id), ACTIVE_SESSION_IDLE_SECONDS + 15)
        return True

    bootstrap = await redis.hgetall(bootstrap_key(session_id))
    if not bootstrap:
        return False
    await redis.hset(bootstrap_key(session_id), "last_seen", str(time.time()))
    await redis.expire(bootstrap_key(session_id), SESSION_TTL_SECONDS)
    return True


@app.get("/health")
async def health() -> dict[str, str]:
    await get_redis().ping()
    return {"status": "ok"}


@app.get("/status")
async def service_status() -> dict:
    redis = get_redis()
    await redis.ping()
    cutoff = time.time() - 15
    await redis.zremrangebyscore(WORKER_SET, "-inf", cutoff)
    worker_ids = await redis.zrangebyscore(WORKER_SET, cutoff, "+inf")
    states = await redis.mget([worker_state_key(worker_id) for worker_id in worker_ids]) if worker_ids else []
    worker_states = [json.loads(value) for value in states if value]
    workers = len(worker_ids)
    capacity = sum(item.get("capacity", 0) for item in worker_states)
    active = sum(item.get("active", 0) for item in worker_states)
    queued = await redis.llen(NEW_SESSION_QUEUE)
    connected = 0
    async for _ in redis.scan_iter(match="qec:session:*:connection"):
        connected += 1
    return {
        "status": "operational" if workers > 0 else "degraded",
        "api": "online",
        "redis": "online",
        "workers": workers,
        "active_sessions": active,
        "capacity": capacity,
        "available_slots": max(0, capacity - active),
        "queued": queued,
        "connected_pages": connected,
    }


@app.post("/sessions", status_code=status.HTTP_201_CREATED)
async def create_session() -> dict:
    session_id = uuid.uuid4().hex
    request_id = uuid.uuid4().hex
    command = json.dumps(
        {"request_id": request_id, "session_id": session_id, "action": "create", "payload": {}},
        separators=(",", ":"),
    )
    redis = get_redis()
    await redis.hset(
        bootstrap_key(session_id),
        mapping={"request_id": request_id, "command": command, "last_seen": str(time.time())},
    )
    await redis.expire(bootstrap_key(session_id), SESSION_TTL_SECONDS)
    await redis.rpush(NEW_SESSION_QUEUE, command)
    return {"session_id": session_id, "status": "queued"}


@app.get("/sessions/{session_id}/bootstrap")
async def bootstrap_status(session_id: str) -> dict:
    redis = get_redis()
    bootstrap = await redis.hgetall(bootstrap_key(session_id))
    if not bootstrap:
        raise HTTPException(status_code=404, detail="Queued session expired. Start again.")
    response = await redis.lpop(f"qec:response:{bootstrap['request_id']}")
    if response:
        result = json.loads(response)
        if not result.get("ok"):
            await redis.delete(bootstrap_key(session_id))
            raise HTTPException(status_code=503, detail=result.get("error", "Could not start browser."))
        await redis.set(owner_key(session_id), result["worker_id"], ex=SESSION_TTL_SECONDS)
        await redis.hset(bootstrap_key(session_id), mapping={"status": "ready", "captcha": result["captcha"]})
        await redis.expire(bootstrap_key(session_id), SESSION_TTL_SECONDS)
        return {"status": "ready", "captcha": result["captcha"], "position": 0}
    if bootstrap.get("status") == "ready":
        return {"status": "ready", "captcha": bootstrap["captcha"], "position": 0}
    position = await redis.lpos(NEW_SESSION_QUEUE, bootstrap["command"])
    return {
        "status": "queued" if position is not None else "starting",
        "position": position + 1 if position is not None else 0,
        "heartbeat_timeout": QUEUE_HEARTBEAT_SECONDS,
    }


@app.post("/sessions/{session_id}/captcha")
async def refresh_captcha(session_id: str) -> dict:
    return await dispatch(session_id, "captcha")


@app.post("/sessions/{session_id}/heartbeat")
async def session_heartbeat(session_id: str) -> dict:
    if not await touch_session(session_id):
        raise HTTPException(status_code=404, detail="Session expired. Start again.")
    return {"ok": True}


@app.websocket("/sessions/{session_id}/socket")
async def session_socket(websocket: WebSocket, session_id: str) -> None:
    await websocket.accept()
    redis = get_redis()
    token = uuid.uuid4().hex
    if not await touch_session(session_id):
        await websocket.close(code=4404, reason="Session expired")
        return
    await redis.set(connection_key(session_id), token, ex=40)

    try:
        while True:
            message = await asyncio.wait_for(websocket.receive_text(), timeout=25)
            if message != "ping" or not await touch_session(session_id):
                await websocket.close(code=4404, reason="Session expired")
                return
            await redis.set(connection_key(session_id), token, ex=40)
            await websocket.send_text("pong")
    except (WebSocketDisconnect, asyncio.TimeoutError):
        pass
    finally:
        await asyncio.sleep(3)
        if await redis.get(connection_key(session_id)) == token:
            await release_session(session_id)


@app.post("/sessions/{session_id}/login")
async def login(session_id: str, request: LoginRequest) -> dict:
    return await dispatch(session_id, "login", request.model_dump())


@app.get("/sessions/{session_id}/catalog")
async def catalog(session_id: str) -> dict:
    return await dispatch(session_id, "catalog")


@app.get("/sessions/{session_id}/progress")
async def progress(session_id: str) -> dict:
    if not await get_redis().exists(owner_key(session_id)):
        raise HTTPException(status_code=404, detail="Session expired. Start again.")
    value = await get_redis().get(progress_key(session_id))
    return json.loads(value) if value else {"status": "waiting", "percent": 0, "events": []}


@app.post("/sessions/{session_id}/evaluations")
async def run_evaluations(session_id: str, request: EvaluationRequest) -> dict:
    if not request.confirm_submission:
        raise HTTPException(status_code=400, detail="Submission must be explicitly confirmed.")
    if "course" in request.forms and not all(
        value.strip()
        for value in (
            request.course_worked_best,
            request.course_improvements,
            request.course_same_teacher,
        )
    ):
        raise HTTPException(
            status_code=400,
            detail="All three Student Course open-ended responses are required.",
        )
    if "teacher" in request.forms and not all(
        value.strip()
        for value in (
            request.teacher_strengths,
            request.teacher_improvements,
            request.teacher_future_course,
        )
    ):
        raise HTTPException(
            status_code=400,
            detail="All three Teacher Evaluation open-ended responses are required.",
        )
    return await dispatch(session_id, "evaluate", request.model_dump())


@app.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(session_id: str) -> Response:
    await release_session(session_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
