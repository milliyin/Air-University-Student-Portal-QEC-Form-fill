import asyncio
import base64
import json
import os
import socket
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from playwright.async_api import Browser, BrowserContext, Error as PlaywrightError, Page, async_playwright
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
    redis_client,
    progress_key,
    response_key,
    worker_queue,
    worker_state_key,
)

BASE_URL = "https://portals.au.edu.pk/qec"
LOGIN_URL = f"{BASE_URL}/login.aspx"
FORM_CONFIG = {
    "teacher": {
        "url": f"{BASE_URL}/p10.aspx",
        "dropdown": "#ctl00_ContentPlaceHolder2_ddlTeacher",
        "questions": 13,
        "prefix": "ctl00_ContentPlaceHolder2",
    },
    "course": {
        "url": f"{BASE_URL}/p1.aspx",
        "dropdown": "#ctl00_ContentPlaceHolder2_cmb_courses",
        "questions": 8,
        "prefix": "ctl00_ContentPlaceHolder2",
    },
    "online": {
        "url": f"{BASE_URL}/p10a_learning_online_form.aspx",
        "dropdown": "#ctl00_ContentPlaceHolder1_cmb_courses",
        "questions": 15,
        "prefix": "ctl00_ContentPlaceHolder1",
    },
}


@dataclass
class BrowserSession:
    context: BrowserContext
    page: Page
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    busy: bool = False
    last_seen: float = field(default_factory=time.monotonic)
    lease_grace_until: float = field(default_factory=lambda: time.monotonic() + 20)


class AutomationWorker:
    def __init__(self) -> None:
        self.worker_id = f"{socket.gethostname()}-{uuid.uuid4().hex[:8]}"
        self.redis: Redis = redis_client()
        self.browser: Browser | None = None
        self.sessions: dict[str, BrowserSession] = {}
        self.capacity = int(os.getenv("WORKER_MAX_SESSIONS", "4"))
        self.pending_creates = 0

    async def captcha(self, page: Page) -> str:
        image = page.locator("#ctl00_ContentPlaceHolder2_imgCaptcha")
        await image.wait_for(state="visible", timeout=30_000)
        return base64.b64encode(await image.screenshot(type="png")).decode("ascii")

    def touch_session(self, session_id: str) -> None:
        session = self.sessions[session_id]
        session.last_seen = time.monotonic()

    async def expire_idle_sessions(self) -> None:
        now = time.monotonic()
        expired = []
        for session_id, session in self.sessions.items():
            if session.busy:
                continue
            has_socket_lease = await self.redis.exists(connection_key(session_id))
            if not has_socket_lease and now >= session.lease_grace_until:
                expired.append(session_id)
                continue
            if now - session.last_seen >= ACTIVE_SESSION_IDLE_SECONDS:
                expired.append(session_id)
        for session_id in expired:
            await self.close_session(session_id)

    async def close_session(self, session_id: str) -> None:
        session = self.sessions.pop(session_id, None)
        if session is None:
            return
        await session.context.close()
        await self.redis.delete(owner_key(session_id))

    async def publish_progress(self, session_id: str, progress: dict[str, Any]) -> None:
        await self.redis.set(progress_key(session_id), json.dumps(progress), ex=SESSION_TTL_SECONDS)

    async def handle_create(self, session_id: str) -> dict[str, Any]:
        assert self.browser is not None
        bootstrap = await self.redis.hgetall(bootstrap_key(session_id))
        last_seen = float(bootstrap.get("last_seen", "0"))
        if not bootstrap or time.time() - last_seen > QUEUE_HEARTBEAT_SECONDS:
            await self.redis.delete(bootstrap_key(session_id))
            return {"ok": False, "error": "Queued request expired because the user left the page."}
        context = await self.browser.new_context(ignore_https_errors=False)
        page = await context.new_page()

        async def skip_nonessential(route) -> None:
            if route.request.resource_type in {"font", "media", "stylesheet"}:
                await route.abort()
            else:
                await route.continue_()

        await page.route("**/*", skip_nonessential)
        try:
            for attempt in range(2):
                await page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=45_000)
                image = page.locator("#ctl00_ContentPlaceHolder2_imgCaptcha")
                if await image.count():
                    break
                if attempt == 0:
                    await page.wait_for_timeout(1_000)
            else:
                title = (await page.title()).strip()
                raise RuntimeError(
                    f"The university login page did not provide a CAPTCHA ({title or page.url}). "
                    "Please try again shortly."
                )

            captcha = await self.captcha(page)
            self.sessions[session_id] = BrowserSession(context=context, page=page)
            await self.redis.set(owner_key(session_id), self.worker_id, ex=SESSION_TTL_SECONDS)
            return {"ok": True, "worker_id": self.worker_id, "captcha": captcha}
        except Exception:
            await context.close()
            raise

    async def process_new_session(self, raw: str) -> None:
        try:
            await self.process(raw)
        finally:
            self.pending_creates -= 1

    async def handle_captcha(self, session_id: str) -> dict[str, Any]:
        session = self.sessions[session_id]
        await session.page.evaluate("refreshLoginCaptcha()")
        await session.page.wait_for_timeout(500)
        self.touch_session(session_id)
        return {"ok": True, "captcha": await self.captcha(session.page)}

    async def handle_login(self, session_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        session = self.sessions[session_id]
        page = session.page
        await page.locator("#ctl00_ContentPlaceHolder2_txt_regid").fill(payload["registration_id"])
        await page.locator("#ctl00_ContentPlaceHolder2_txt_password").fill(payload["password"])
        await page.locator("#ctl00_ContentPlaceHolder2_txtCaptcha").fill(payload["captcha"].upper())
        await page.locator("#ctl00_ContentPlaceHolder2_btnAccountlogin").click()
        await page.wait_for_load_state("domcontentloaded")
        self.touch_session(session_id)
        if await page.locator("#ctl00_ContentPlaceHolder2_txtCaptcha").count():
            error = (await page.locator("#ctl00_ContentPlaceHolder2_lblError").inner_text()).strip()
            await page.evaluate("refreshLoginCaptcha()")
            await page.wait_for_timeout(500)
            return {
                "ok": True,
                "authenticated": False,
                "error": error or "Login failed. Check the credentials and security code.",
                "captcha": await self.captcha(page),
            }
        return {"ok": True, "authenticated": True}

    async def available_options(self, page: Page, form: str) -> list[str]:
        config = FORM_CONFIG[form]
        await page.goto(config["url"], wait_until="domcontentloaded", timeout=30_000)
        if "login.aspx" in page.url.lower():
            raise RuntimeError("Portal session expired. Start again.")
        dropdown = page.locator(config["dropdown"])
        if not await dropdown.count():
            return []
        options = await dropdown.locator("option").all_inner_texts()
        return [text.strip() for text in options[1:] if text.strip()]

    async def handle_catalog(self, session_id: str) -> dict[str, Any]:
        session = self.sessions[session_id]
        catalog = {
            "teachers": await self.available_options(session.page, "teacher"),
            "courses": await self.available_options(session.page, "course"),
            "online_courses": await self.available_options(session.page, "online"),
        }
        self.touch_session(session_id)
        return {"ok": True, "catalog": catalog}

    async def fill_current_form(self, page: Page, config: dict[str, Any], payload: dict[str, Any]) -> bool:
        dropdown = page.locator(config["dropdown"])
        if not await dropdown.count():
            return False
        pending_before = await dropdown.locator("option").count()
        if pending_before <= 1:
            return False
        await dropdown.select_option(index=1)
        await page.wait_for_timeout(1200)
        prefix = config["prefix"]
        for question in range(1, config["questions"] + 1):
            answer = page.locator(f"#{prefix}_q{question}_{payload['option']}")
            if await answer.count():
                await answer.check(force=True)
        instructor = page.locator(f"#{prefix}_q20")
        if await instructor.count() and payload["instructor_message"]:
            await instructor.fill(payload["instructor_message"])
        course = page.locator(f"#{prefix}_q21")
        if await course.count() and payload["course_message"]:
            await course.fill(payload["course_message"])
        if config is FORM_CONFIG["course"]:
            course_responses = {
                "q9": payload["course_worked_best"],
                "q10": payload["course_improvements"],
                "q11": payload["course_same_teacher"],
            }
            for field, value in course_responses.items():
                response = page.locator(f"#{prefix}_{field}")
                if not await response.count():
                    raise RuntimeError(f"Required Student Course field {field} was not found.")
                await response.fill(value[:100])
        if config is FORM_CONFIG["teacher"]:
            teacher_responses = {
                "q14": payload["teacher_strengths"],
                "q15": payload["teacher_improvements"],
                "q16": payload["teacher_future_course"],
            }
            for field, value in teacher_responses.items():
                response = page.locator(f"#{prefix}_{field}")
                if not await response.count():
                    raise RuntimeError(f"Required Teacher Evaluation field {field} was not found.")
                await response.fill(value[:100])
        save = page.locator(f"#{prefix}_btnSave")
        page.once("dialog", lambda dialog: asyncio.create_task(dialog.accept()))
        await save.click()
        try:
            await page.wait_for_load_state("domcontentloaded", timeout=10_000)
        except PlaywrightError:
            pass

        pending_after = pending_before
        for _ in range(3):
            try:
                await page.goto(config["url"], wait_until="domcontentloaded", timeout=30_000)
                current_dropdown = page.locator(config["dropdown"])
                pending_after = (
                    await current_dropdown.locator("option").count()
                    if await current_dropdown.count()
                    else 0
                )
                break
            except PlaywrightError:
                await page.wait_for_timeout(500)
        if pending_after >= pending_before:
            portal_error = page.locator(
                "#ctl00_ContentPlaceHolder2_lblerror, #ctl00_ContentPlaceHolder2_lblError, "
                "#ctl00_ContentPlaceHolder1_lblerror, #ctl00_ContentPlaceHolder1_lblError"
            )
            error_text = (await portal_error.first.inner_text()).strip() if await portal_error.count() else ""
            raise RuntimeError(error_text or "The portal did not accept this form. Review the required responses.")
        return True

    async def evaluate_form(
        self,
        session_id: str,
        page: Page,
        form: str,
        payload: dict[str, Any],
        expected_count: int,
        total_expected: int,
        overall_completed: int,
        events: list[str],
    ) -> int:
        config = FORM_CONFIG[form]
        completed = 0
        max_forms = int(os.getenv("MAX_FORMS_PER_TYPE", "50"))
        form_limit = min(expected_count, max_forms)
        for _ in range(form_limit):
            await page.goto(config["url"], wait_until="domcontentloaded", timeout=30_000)
            if "login.aspx" in page.url.lower():
                raise RuntimeError("Portal session expired. Start again.")
            if not await self.fill_current_form(page, config, payload):
                break
            completed += 1
            current_total = overall_completed + completed
            events.append(f"Completed {form} evaluation {completed}.")
            await self.publish_progress(
                session_id,
                {
                    "status": "running",
                    "stage": form,
                    "message": f"Completed {completed} {form} evaluation{'s' if completed != 1 else ''}.",
                    "completed": current_total,
                    "total": total_expected,
                    "percent": min(99, int(current_total / max(total_expected, 1) * 100)),
                    "events": events[-12:],
                },
            )
        return completed

    async def handle_evaluate(self, session_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        session = self.sessions[session_id]
        session.busy = True
        results: dict[str, int] = {}
        catalog = payload.get("catalog", {})
        expected_by_form = {
            "teacher": len(catalog.get("teachers", [])),
            "course": len(catalog.get("courses", [])),
            "online": len(catalog.get("online_courses", [])),
        }
        total_expected = sum(expected_by_form[form] for form in payload["forms"])
        overall_completed = 0
        events = ["Automation started."]
        await self.publish_progress(
            session_id,
            {
                "status": "running",
                "stage": "starting",
                "message": "Preparing the selected QEC forms...",
                "completed": 0,
                "total": total_expected,
                "percent": 2,
                "events": events,
            },
        )
        try:
            for form in payload["forms"]:
                events.append(f"Started {form} evaluations.")
                await self.publish_progress(
                    session_id,
                    {
                        "status": "running",
                        "stage": form,
                        "message": f"Processing {form} evaluations...",
                        "completed": overall_completed,
                        "total": total_expected,
                        "percent": min(99, int(overall_completed / max(total_expected, 1) * 100)),
                        "events": events[-12:],
                    },
                )
                results[form] = await self.evaluate_form(
                    session_id,
                    session.page,
                    form,
                    payload,
                    expected_by_form[form],
                    total_expected,
                    overall_completed,
                    events,
                )
                overall_completed += results[form]
            events.append("All selected evaluations finished.")
            await self.publish_progress(
                session_id,
                {
                    "status": "completed",
                    "stage": "completed",
                    "message": "All selected evaluations finished.",
                    "completed": overall_completed,
                    "total": total_expected,
                    "percent": 100,
                    "events": events[-12:],
                },
            )
            return {"ok": True, "completed": results}
        except Exception as exc:
            events.append(f"Stopped: {exc}")
            await self.publish_progress(
                session_id,
                {
                    "status": "failed",
                    "stage": "error",
                    "message": str(exc),
                    "completed": overall_completed,
                    "total": total_expected,
                    "percent": min(99, int(overall_completed / max(total_expected, 1) * 100)),
                    "events": events[-12:],
                },
            )
            raise
        finally:
            await self.close_session(session_id)

    async def execute(self, command: dict[str, Any]) -> dict[str, Any]:
        session_id = command["session_id"]
        action = command["action"]
        if action == "create":
            return await self.handle_create(session_id)
        if session_id not in self.sessions:
            return {"ok": False, "error": "Browser session expired. Start again."}
        session = self.sessions[session_id]
        async with session.lock:
            if action == "captcha":
                return await self.handle_captcha(session_id)
            if action == "heartbeat":
                self.touch_session(session_id)
                return {"ok": True, "expires_in": ACTIVE_SESSION_IDLE_SECONDS}
            if action == "login":
                return await self.handle_login(session_id, command["payload"])
            if action == "catalog":
                return await self.handle_catalog(session_id)
            if action == "evaluate":
                return await self.handle_evaluate(session_id, command["payload"])
            if action == "close":
                await self.close_session(session_id)
                return {"ok": True}
        return {"ok": False, "error": "Unsupported worker command."}

    async def process(self, raw: str) -> None:
        command = json.loads(raw)
        try:
            result = await self.execute(command)
        except Exception as exc:
            result = {"ok": False, "error": str(exc)}
            if command["action"] != "create":
                await self.close_session(command["session_id"])
        key = response_key(command["request_id"])
        await self.redis.rpush(key, json.dumps(result))
        await self.redis.expire(key, 60)

    async def run(self) -> None:
        async with async_playwright() as playwright:
            self.browser = await playwright.chromium.launch(headless=True)
            try:
                while True:
                    await self.expire_idle_sessions()
                    await self.redis.zadd(WORKER_SET, {self.worker_id: time.time()})
                    await self.redis.set(
                        worker_state_key(self.worker_id),
                        json.dumps(
                            {
                                "active": len(self.sessions) + self.pending_creates,
                                "capacity": self.capacity,
                            }
                        ),
                        ex=15,
                    )
                    queues = [worker_queue(self.worker_id)]
                    if len(self.sessions) + self.pending_creates < self.capacity:
                        queues.append(NEW_SESSION_QUEUE)
                    item = await self.redis.blpop(queues, timeout=5)
                    if item:
                        if item[0] == NEW_SESSION_QUEUE:
                            self.pending_creates += 1
                            asyncio.create_task(self.process_new_session(item[1]))
                        else:
                            asyncio.create_task(self.process(item[1]))
            finally:
                await self.redis.zrem(WORKER_SET, self.worker_id)
                await self.redis.delete(worker_state_key(self.worker_id))
                await asyncio.gather(*(self.close_session(key) for key in list(self.sessions)))
                await self.browser.close()
                await self.redis.aclose()


if __name__ == "__main__":
    asyncio.run(AutomationWorker().run())
