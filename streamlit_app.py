import base64
import json
import os
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from html import escape

import httpx
import streamlit as st
import streamlit.components.v1 as components

API_URL = os.getenv("API_URL") or st.secrets.get("API_URL", "http://api:8000")
SITE_URL = "https://auqec.milliyin.dev"
SEO_TITLE = "Air University QEC Automation | Fast, Free and Private"
SEO_DESCRIPTION = (
    "Complete pending Air University teacher, course and online-learning QEC evaluations "
    "quickly. Free to use, no database, and no credentials or responses stored."
)
FORM_LABELS = {
    "teacher": "Teacher Evaluation",
    "course": "Student Course Evaluation",
    "online": "Online Learning Feedback",
}
RATING_LABELS = {
    1: "A - Strongly Agree",
    2: "B - Agree",
    3: "C - Disagree",
    4: "D - Strongly Disagree",
}
CREATOR_FOOTER = """
<div style="margin-top:2rem;padding:1.2rem;text-align:center;border-top:1px solid #d7e2f1;color:#5f718c;">
  Built for Air University students by
  <a href="https://github.com/milliyin" target="_blank" rel="noopener noreferrer"><strong>milliyin</strong></a>
  &nbsp;&middot;&nbsp;
  <a href="https://github.com/milliyin" target="_blank" rel="noopener noreferrer">GitHub</a>
  &nbsp;&middot;&nbsp;
  <a href="https://www.linkedin.com/in/illiyin/" target="_blank" rel="noopener noreferrer">LinkedIn</a>
  <br><small>Unofficial student utility. Not affiliated with or endorsed by Air University.</small>
</div>
"""
CLARITY_TRACKING = """
<script type="text/javascript">
    (function(c,l,a,r,i,t,y){
        c[a]=c[a]||function(){(c[a].q=c[a].q||[]).push(arguments)};
        t=l.createElement(r);t.async=1;t.src="https://www.clarity.ms/tag/"+i;
        y=l.getElementsByTagName(r)[0];y.parentNode.insertBefore(t,y);
    })(window, document, "clarity", "script", "zx8hgb02kd");
</script>
"""
SEO_STRUCTURED_DATA = {
    "@context": "https://schema.org",
    "@type": "WebApplication",
    "name": "Air University QEC Automation",
    "description": SEO_DESCRIPTION,
    "url": SITE_URL,
    "applicationCategory": "EducationalApplication",
    "operatingSystem": "Web",
    "isAccessibleForFree": True,
    "offers": {"@type": "Offer", "price": "0", "priceCurrency": "PKR"},
    "author": {
        "@type": "Person",
        "name": "Milliyin",
        "url": "https://milliyin.dev",
        "sameAs": [
            "https://github.com/milliyin",
            "https://www.linkedin.com/in/illiyin/",
        ],
    },
}
SEO_HEAD = f"""
<script>
(function() {{
  const head = window.parent.document.head;
  const upsertMeta = (selector, attrs) => {{
    let element = head.querySelector(selector);
    if (!element) {{ element = window.parent.document.createElement('meta'); head.appendChild(element); }}
    Object.entries(attrs).forEach(([key, value]) => element.setAttribute(key, value));
  }};
  const upsertLink = (rel, href) => {{
    let element = head.querySelector(`link[rel="${{rel}}"]`);
    if (!element) {{ element = window.parent.document.createElement('link'); head.appendChild(element); }}
    element.setAttribute('rel', rel); element.setAttribute('href', href);
  }};
  window.parent.document.title = {json.dumps(SEO_TITLE)};
  upsertMeta('meta[name="description"]', {{name:'description', content:{json.dumps(SEO_DESCRIPTION)}}});
  upsertMeta('meta[name="author"]', {{name:'author', content:'Milliyin'}});
  upsertMeta('meta[name="robots"]', {{name:'robots', content:'index, follow, max-image-preview:large'}});
  upsertMeta('meta[property="og:type"]', {{property:'og:type', content:'website'}});
  upsertMeta('meta[property="og:site_name"]', {{property:'og:site_name', content:'Air University QEC Automation'}});
  upsertMeta('meta[property="og:title"]', {{property:'og:title', content:{json.dumps(SEO_TITLE)}}});
  upsertMeta('meta[property="og:description"]', {{property:'og:description', content:{json.dumps(SEO_DESCRIPTION)}}});
  upsertMeta('meta[property="og:url"]', {{property:'og:url', content:{json.dumps(SITE_URL)}}});
  upsertMeta('meta[name="twitter:card"]', {{name:'twitter:card', content:'summary'}});
  upsertMeta('meta[name="twitter:title"]', {{name:'twitter:title', content:{json.dumps(SEO_TITLE)}}});
  upsertMeta('meta[name="twitter:description"]', {{name:'twitter:description', content:{json.dumps(SEO_DESCRIPTION)}}});
  upsertLink('canonical', {json.dumps(SITE_URL)});
  upsertLink('sitemap', '/sitemap.xml');
  let schema = head.querySelector('#qec-structured-data');
  if (!schema) {{ schema = window.parent.document.createElement('script'); schema.id='qec-structured-data'; schema.type='application/ld+json'; head.appendChild(schema); }}
  schema.textContent = {json.dumps(json.dumps(SEO_STRUCTURED_DATA, separators=(',', ':')))};
}})();
</script>
"""

st.set_page_config(
    page_title="Air University QEC Automation",
    page_icon="AU",
    layout="wide",
    initial_sidebar_state="collapsed",
)
st.markdown(
    """
    <style>
    html, body, .stApp { color-scheme: light !important; }
    .stApp {
        color: #10233f !important;
        background: linear-gradient(135deg, #f6f9ff 0%, #eef3fb 100%);
    }
    [data-testid="stHeader"] { background: transparent; height: 0; }
    [data-testid="stToolbar"] { display: none; }
    [data-stale="true"], [data-stale="true"] * { opacity: 1 !important; }
    .stApp p, .stApp label, .stApp h1, .stApp h2, .stApp h3, .stApp h4,
    .stApp [data-testid="stMarkdownContainer"] { color: #10233f; }
    .stApp [data-testid="stAlert"] p { color: inherit !important; }
    .block-container { max-width: 1080px; padding-top: 2rem; padding-bottom: 3rem; }
    .hero {
        padding: 2rem 2.2rem; border-radius: 22px; color: white;
        background: linear-gradient(120deg, #071f49 0%, #124b8c 60%, #1d70b8 100%);
        box-shadow: 0 16px 40px rgba(7, 31, 73, .18); margin-bottom: 1.5rem;
    }
    .hero h1 { margin: 0; font-size: 2.35rem; letter-spacing: -.03em; }
    .hero p { margin: .55rem 0 0; color: #dbeafe; font-size: 1.03rem; }
    .privacy-card {
        padding: 1rem 1.2rem; border: 1px solid #cbdcf3; border-radius: 14px;
        background: rgba(255,255,255,.84); color: #17345f; margin-bottom: 1rem;
    }
    .journey {
        display: grid; grid-template-columns: repeat(4, 1fr); gap: .55rem;
        margin: 0 0 1.3rem;
    }
    .journey-step {
        padding: .7rem .8rem; border-radius: 12px; text-align: center;
        background: rgba(255,255,255,.74); border: 1px solid #d7e2f1;
        color: #687994; font-size: .86rem; font-weight: 650;
    }
    .journey-step.active { background: #123f78; color: white; border-color: #123f78; }
    .journey-step.done { background: #e5f7ee; color: #11643c; border-color: #b9e6ce; }
    .feature-grid {
        display: grid; grid-template-columns: repeat(3, 1fr); gap: .8rem; margin: 1rem 0 1.5rem;
    }
    .feature-card {
        background: rgba(255,255,255,.86); border: 1px solid #d7e2f1;
        border-radius: 16px; padding: 1rem; box-shadow: 0 5px 20px rgba(23,52,95,.05);
    }
    .feature-card strong { display: block; color: #143b6b; margin-bottom: .25rem; }
    .feature-card span { color: #687994; font-size: .88rem; line-height: 1.45; }
    .pulse-line {
        height: 5px; border-radius: 99px; margin: .8rem 0 1.2rem;
        background: linear-gradient(90deg, #d8e7f8 10%, #1d70b8 45%, #d8e7f8 80%);
        background-size: 220% 100%; animation: loading 1.5s linear infinite;
    }
    @keyframes loading { from { background-position: 100% 0; } to { background-position: -100% 0; } }
    .ready-card {
        padding: 1rem 1.2rem; border-radius: 15px; margin: .75rem 0 1rem;
        color: #17345f; background: linear-gradient(100deg, #eaf4ff, #eefbf5);
        border: 1px solid #c6ddf3;
    }
    .rating-guide {
        display: grid; grid-template-columns: repeat(4, 1fr); gap: .65rem; margin: .5rem 0 1rem;
    }
    .rating-item {
        background: white; border: 1px solid #d7e2f1; border-radius: 12px;
        padding: .75rem; text-align: center; color: #17345f; font-weight: 600;
    }
    .catalog-grid {
        display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
        gap: .75rem; margin: .8rem 0 1rem;
    }
    .catalog-card {
        display: flex; align-items: center; justify-content: space-between; gap: .75rem;
        min-height: 64px; padding: .8rem 1rem; background: white;
        border: 1px solid #d7e2f1; border-radius: 14px;
        box-shadow: 0 3px 12px rgba(23, 52, 95, .05);
    }
    .catalog-card:hover { border-color: #8db3df; box-shadow: 0 5px 16px rgba(23, 52, 95, .1); }
    .catalog-name { color: #17345f; font-weight: 600; line-height: 1.3; }
    .pending-badge {
        flex: 0 0 auto; padding: .25rem .55rem; border-radius: 999px;
        background: #e8f2ff; color: #145da0; font-size: .78rem; font-weight: 700;
    }
    .catalog-empty {
        padding: 1.2rem; text-align: center; color: #5f718c;
        background: rgba(255,255,255,.65); border: 1px dashed #b9cbe0; border-radius: 14px;
    }
    div[data-testid="stForm"] { background: white; border-radius: 18px; padding: 1rem; }
    div[data-testid="stMetric"] { background: white; border: 1px solid #dce6f3; padding: .7rem; border-radius: 14px; }
    div[data-testid="stImage"] img { max-width: 100%; height: auto; }
    @media (max-width: 700px) {
        .block-container { padding: .65rem .75rem 2rem; }
        [data-testid="stHorizontalBlock"] { flex-wrap: wrap !important; gap: .75rem !important; }
        [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
            flex: 1 1 100% !important;
            width: 100% !important;
            min-width: 100% !important;
        }
        .hero { padding: 1.25rem; border-radius: 16px; margin-bottom: .8rem; }
        .rating-guide { grid-template-columns: repeat(2, 1fr); }
        .feature-grid { grid-template-columns: 1fr; }
        .journey { grid-template-columns: repeat(2, 1fr); }
        .hero h1 { font-size: 1.75rem; }
        .hero p { font-size: .94rem; }
        .privacy-card { padding: .85rem; font-size: .9rem; }
        div[data-testid="stForm"] { padding: .45rem; border-radius: 14px; }
        div[data-testid="stMetric"] { padding: .45rem; }
        .catalog-grid { grid-template-columns: 1fr; }
        button { min-height: 44px; }
        input, textarea { font-size: 16px !important; }
        [data-testid="stAlert"] { padding: .8rem !important; }
        [data-testid="stAlert"] p { font-size: .9rem !important; line-height: 1.45 !important; }
    }
    </style>
    <div class="hero">
      <h1>Air University QEC Automation</h1>
      <p>Finish pending QEC evaluations quickly, securely, and without the repetitive work.</p>
    </div>
    <div class="privacy-card">
      <strong>Free and private by design:</strong> there is no user database, no saved password,
      and no stored evaluation data. Your details exist only inside a temporary browser session
      and disappear when it closes.
    </div>
    """,
    unsafe_allow_html=True,
)
components.html(CLARITY_TRACKING, height=0, width=0)
components.html(SEO_HEAD, height=0, width=0)


def api(method: str, path: str, **kwargs) -> dict:
    try:
        response = httpx.request(method, f"{API_URL}{path}", timeout=600, **kwargs)
        response.raise_for_status()
        return response.json() if response.content else {}
    except httpx.HTTPStatusError as exc:
        try:
            detail = exc.response.json().get("detail", exc.response.text)
        except ValueError:
            detail = exc.response.text
        raise RuntimeError(detail) from exc
    except httpx.HTTPError as exc:
        raise RuntimeError("The automation service is unavailable.") from exc


def render_service_status() -> None:
    try:
        status = api("GET", "/status")
    except RuntimeError:
        if API_URL == "http://api:8000":
            st.error(
                "Backend API is not configured. Add API_URL in Streamlit Cloud secrets "
                "after deploying the Docker backend."
            )
        else:
            st.error("Automation server is offline. Login and submissions are temporarily unavailable.")
        return

    workers = status.get("workers", 0)
    if status.get("status") == "operational":
        st.success(
            f"Server online | {status.get('active_sessions', 0)}/{status.get('capacity', 0)} "
            f"browser slots active | {status.get('queued', 0)} waiting | "
            f"{status.get('connected_pages', 0)} connected | "
            f"{workers} worker{'s' if workers != 1 else ''}"
        )
    else:
        st.warning("Server reachable, but no browser workers are currently available.")


def close_session() -> None:
    session_id = st.session_state.get("qec_session_id")
    if session_id:
        try:
            api("DELETE", f"/sessions/{session_id}")
        except RuntimeError:
            pass
    for key in (
        "qec_session_id",
        "captcha",
        "authenticated",
        "catalog",
        "queue_started_at",
        "login_lockout_until",
    ):
        st.session_state.pop(key, None)


def start_secure_session() -> None:
    result = api("POST", "/sessions")
    st.session_state.qec_session_id = result["session_id"]
    st.session_state.queue_started_at = time.monotonic()
    st.session_state.pop("captcha", None)
    st.session_state.pop("authenticated", None)
    st.session_state.pop("catalog", None)


def render_catalog(items: list[str], empty_message: str) -> None:
    if not items:
        st.markdown(f'<div class="catalog-empty">{escape(empty_message)}</div>', unsafe_allow_html=True)
        return

    counts = Counter(items)
    cards = []
    for name, count in counts.items():
        badge = f'<span class="pending-badge">{count} pending</span>' if count > 1 else ""
        cards.append(
            f'<div class="catalog-card"><span class="catalog-name">{escape(name)}</span>{badge}</div>'
        )
    st.markdown(f'<div class="catalog-grid">{"".join(cards)}</div>', unsafe_allow_html=True)


def render_journey(active_step: int) -> None:
    labels = ("Connect", "Sign in", "Review", "Complete")
    steps = []
    for index, label in enumerate(labels, start=1):
        state = "done" if index < active_step else "active" if index == active_step else ""
        steps.append(f'<div class="journey-step {state}">{index}. {label}</div>')
    st.markdown(f'<div class="journey">{"".join(steps)}</div>', unsafe_allow_html=True)


def render_session_socket(session_id: str) -> None:
    socket_path = f"/qec-ws/sessions/{session_id}"
    components.html(
        f"""
        <script>
        const host = window.parent;
        const sessionId = {json.dumps(session_id)};
        const socketPath = {json.dumps(socket_path)};

        if (host.__qecSocketSession !== sessionId ||
            !host.__qecSocket || host.__qecSocket.readyState > WebSocket.OPEN) {{
            if (host.__qecSocket) host.__qecSocket.close(1000, "session changed");
            if (host.__qecSocketTimer) host.clearInterval(host.__qecSocketTimer);

            const protocol = host.location.protocol === "https:" ? "wss:" : "ws:";
            const socket = new host.WebSocket(`${{protocol}}//${{host.location.host}}${{socketPath}}`);
            host.__qecSocket = socket;
            host.__qecSocketSession = sessionId;

            socket.addEventListener("open", () => {{
                socket.send("ping");
                host.__qecSocketTimer = host.setInterval(() => {{
                    if (socket.readyState === WebSocket.OPEN) socket.send("ping");
                }}, 10000);
            }});
            socket.addEventListener("close", () => host.clearInterval(host.__qecSocketTimer));
        }}

        if (!host.__qecSocketCloseInstalled) {{
            host.__qecSocketCloseInstalled = true;
            host.addEventListener("pagehide", () => {{
                if (host.__qecSocket) host.__qecSocket.close(1000, "page closed");
            }});
        }}
        </script>
        """,
        height=0,
        width=0,
    )


@st.fragment(run_every=1.2)
def render_queue_wait(session_id: str) -> None:
    try:
        bootstrap = api("GET", f"/sessions/{session_id}/bootstrap")
        service = api("GET", "/status")
    except RuntimeError as exc:
        st.error(str(exc))
        if st.button("Return to start", use_container_width=True):
            close_session()
            st.rerun(scope="app")
        return

    if bootstrap["status"] == "ready":
        st.session_state.captcha = bootstrap["captcha"]
        st.session_state.authenticated = False
        st.session_state.pop("queue_started_at", None)
        st.rerun(scope="app")

    position = bootstrap.get("position", 0)
    elapsed = int(time.monotonic() - st.session_state.get("queue_started_at", time.monotonic()))
    if bootstrap["status"] == "starting":
        st.info("Your browser slot is being prepared now. The university portal can take 10-30 seconds to respond.")
        st.markdown('<div class="pulse-line"></div>', unsafe_allow_html=True)
    else:
        st.info(f"You are in the queue at position **{position}**. Keep this page open.")

    first, second, third = st.columns(3)
    first.metric("Queue position", position or "Starting")
    second.metric("Waiting time", f"{elapsed} sec")
    third.metric("Active capacity", f"{service.get('active_sessions', 0)}/{service.get('capacity', 0)}")
    st.caption("No slot yet? Stay on this page; leaving removes your request automatically.")
    if st.button("Cancel queued request", use_container_width=True):
        close_session()
        st.rerun(scope="app")


if completion := st.session_state.get("completion_result"):
    render_journey(4)
    render_service_status()
    if not st.session_state.get("celebrated"):
        st.balloons()
        st.session_state.celebrated = True
    st.success("QEC automation completed successfully. The temporary browser session was destroyed.")
    total_completed = sum(completion["completed"].values())
    summary_one, summary_two, summary_three = st.columns(3)
    summary_one.metric("Total completed", total_completed)
    summary_two.metric("Response used", RATING_LABELS[completion["option"]])
    summary_three.metric("Time taken", f"{completion['elapsed']} sec")

    st.subheader("Completion summary")
    columns = st.columns(max(1, len(completion["completed"])))
    for column, (form, count) in zip(columns, completion["completed"].items()):
        column.metric(FORM_LABELS[form], count, "Completed")

    st.info("Session cleared. Scan again to check anything still pending.")
    if st.button("Scan for remaining evaluations", type="primary", use_container_width=True):
        try:
            st.session_state.pop("completion_result", None)
            st.session_state.pop("celebrated", None)
            start_secure_session()
            st.rerun()
        except RuntimeError as exc:
            st.error(str(exc))
    st.markdown(CREATOR_FOOTER, unsafe_allow_html=True)
    st.stop()


if "qec_session_id" not in st.session_state:
    render_journey(1)
    render_service_status()
    st.markdown(
        """
        <div style="text-align:center;margin:.5rem auto 1.1rem;max-width:720px;">
          <h2 style="color:#143b6b;margin-bottom:.35rem;">Finish QEC without the headache.</h2>
          <p style="color:#687994;margin:0;line-height:1.6;">
            Sign in, review, choose a response, and run. Fast, free, and private.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        """
        <div class="feature-grid">
          <div class="feature-card"><strong>Save time</strong><span>One guided run for pending forms.</span></div>
          <div class="feature-card"><strong>Free</strong><span>No install. No payment.</span></div>
          <div class="feature-card"><strong>Nothing stored</strong><span>No database, passwords, or answers saved.</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    left, center, right = st.columns([1, 1.45, 1])
    with center:
        st.subheader("Ready to save time?")
        st.write("Open a private session and finish pending forms.")
        if st.button("Start QEC now - it is free", type="primary", use_container_width=True):
            try:
                start_secure_session()
                st.rerun()
            except RuntimeError as exc:
                st.error(str(exc))
    st.markdown(CREATOR_FOOTER, unsafe_allow_html=True)
    st.stop()

session_id = st.session_state.qec_session_id
render_session_socket(session_id)

if "captcha" not in st.session_state:
    render_journey(1)
    render_service_status()
    st.subheader("Waiting for a secure browser")
    render_queue_wait(session_id)
    st.markdown(CREATOR_FOOTER, unsafe_allow_html=True)
    st.stop()

if not st.session_state.get("authenticated"):
    render_journey(2)
    render_service_status()
    st.subheader("Sign in to the QEC portal")
    st.caption("Unused sessions close after 10 minutes.")
    st.info(
        "Your **QEC account is separate from the Student Portal account**. "
        "If you have not created a QEC account, [create one here](https://portals.au.edu.pk/QEC/Default.aspx)."
    )
    lockout_until = st.session_state.get("login_lockout_until", 0.0)
    lockout_remaining = max(0, int(lockout_until - time.time()))
    if lockout_remaining:
        minutes, seconds = divmod(lockout_remaining, 60)
        st.warning(
            f"The QEC portal temporarily locked this account after repeated failed attempts. "
            f"Wait about {minutes}m {seconds}s before trying again. Do not keep refreshing or retrying."
        )
    login_column, captcha_column = st.columns([1.25, 1], gap="large")
    with captcha_column:
        st.markdown("#### Security code")
        st.image(base64.b64decode(st.session_state.captcha), width=330)
        if st.button("Refresh security code", use_container_width=True):
            try:
                result = api("POST", f"/sessions/{session_id}/captcha")
                st.session_state.captcha = result["captcha"]
                st.rerun()
            except RuntimeError as exc:
                st.error(str(exc))
    with login_column:
        st.caption("Use the credentials created specifically on the QEC portal.")
        with st.form("login", clear_on_submit=True):
            registration_id = st.text_input("AU Registration ID", max_chars=7, placeholder="Enter registration number")
            password = st.text_input("Password", type="password", placeholder="Enter portal password")
            captcha = st.text_input("Security code", max_chars=6, placeholder="Enter 6 characters")
            submitted = st.form_submit_button(
                "Sign in securely",
                type="primary",
                use_container_width=True,
                disabled=lockout_remaining > 0,
            )
        if submitted:
            validation_error = None
            if not registration_id or not password or not captcha:
                validation_error = "Enter your registration ID, password, and security code."
            elif not registration_id.isdigit() or len(registration_id) > 7:
                validation_error = "Registration ID must contain up to 7 numbers only."
            elif len(captcha) > 6:
                validation_error = "Security code must contain no more than 6 characters."

            if validation_error:
                st.error(validation_error)
            else:
                with st.spinner("Signing in and reading pending evaluations..."):
                    try:
                        result = api(
                            "POST",
                            f"/sessions/{session_id}/login",
                            json={"registration_id": registration_id, "password": password, "captcha": captcha},
                        )
                        if result["authenticated"]:
                            st.session_state.authenticated = True
                            catalog = api("GET", f"/sessions/{session_id}/catalog")
                            st.session_state.catalog = catalog["catalog"]
                            st.rerun()
                        st.session_state.captcha = result["captcha"]
                        st.session_state.login_error = result["error"]
                        st.rerun()
                    except RuntimeError as exc:
                        st.error(str(exc))
        if login_error := st.session_state.pop("login_error", None):
            lockout_match = re.search(
                r"locked for\s+(\d+)\s+minute\(s\)\s+and\s+(\d+)\s+second",
                login_error,
                re.IGNORECASE,
            )
            if lockout_match:
                lockout_seconds = int(lockout_match.group(1)) * 60 + int(lockout_match.group(2))
                st.session_state.login_lockout_until = time.time() + lockout_seconds
                st.warning(login_error)
                st.caption("Wait for the portal cooldown to finish. Repeated attempts can extend the lockout.")
                time.sleep(0.2)
                st.rerun()
            else:
                st.error(login_error)
                st.caption("A new security code has been generated. Enter the new code before trying again.")
    if st.button("Cancel and clear session"):
        close_session()
        st.rerun()
    st.markdown(CREATOR_FOOTER, unsafe_allow_html=True)
    st.stop()

catalog = st.session_state.get("catalog", {"teachers": [], "courses": [], "online_courses": []})
render_journey(3)
render_service_status()
st.success("Signed in successfully. Pending portal information is shown below.")
st.caption("Session closes after 10 minutes of inactivity.")

teacher_count = len(catalog["teachers"])
course_count = len(catalog["courses"])
online_count = len(catalog["online_courses"])
unique_teacher_count = len(set(catalog["teachers"]))
metric_one, metric_two, metric_three = st.columns(3)
metric_one.metric("Teacher evaluations", teacher_count, f"{unique_teacher_count} unique teachers")
metric_two.metric("Course subjects", course_count)
metric_three.metric("Online subjects", online_count)

st.subheader("Pending evaluations")
teacher_tab, course_tab, online_tab = st.tabs(
    [
        f"Teachers ({teacher_count})",
        f"Course subjects ({course_count})",
        f"Online subjects ({online_count})",
    ]
)
with teacher_tab:
    render_catalog(catalog["teachers"], "No pending teacher evaluations were found.")
with course_tab:
    render_catalog(catalog["courses"], "No pending course evaluations were found.")
with online_tab:
    render_catalog(catalog["online_courses"], "No pending online-learning evaluations were found.")

st.subheader("Choose your response")
st.markdown(
    """
    <div class="rating-guide">
      <div class="rating-item">A<br>Strongly Agree</div>
      <div class="rating-item">B<br>Agree</div>
      <div class="rating-item">C<br>Disagree</div>
      <div class="rating-item">D<br>Strongly Disagree</div>
    </div>
    """,
    unsafe_allow_html=True,
)

available_forms = []
if teacher_count:
    available_forms.append("teacher")
if course_count:
    available_forms.append("course")
if online_count:
    available_forms.append("online")

total_pending = teacher_count + course_count + online_count
st.markdown(
    f"""
    <div class="ready-card">
      <strong>Ready when you are.</strong> The portal currently shows
      <strong>{total_pending} pending evaluation{'s' if total_pending != 1 else ''}</strong>.
      Choose a response, add required feedback, and run.
    </div>
    """,
    unsafe_allow_html=True,
)

with st.form("evaluation"):
    forms = st.multiselect(
        "Evaluation types to complete",
        options=available_forms,
        default=available_forms,
        format_func=lambda value: FORM_LABELS[value],
        help="Only evaluation types currently detected on the portal are shown.",
    )
    option = st.radio(
        "Apply this answer to all rating questions",
        options=[1, 2, 3, 4],
        format_func=lambda value: RATING_LABELS[value],
        horizontal=True,
    )
    if "online" in forms:
        instructor_message = st.text_area(
            "Online learning feedback",
            max_chars=1000,
            placeholder="Optional feedback about the online learning experience",
        )
    else:
        instructor_message = ""
    course_message = ""
    if "course" in forms:
        st.markdown("#### Required Student Course feedback")
        st.caption("The QEC portal now requires these three responses for every selected course (100 characters each).")
        course_worked_best = st.text_area(
            "What worked best in this course?",
            max_chars=100,
            placeholder="Example: Clear explanations and practical examples",
        )
        course_improvements = st.text_area(
            "What specific improvements would you suggest?",
            max_chars=100,
            placeholder="Example: More practical sessions and revision material",
        )
        course_same_teacher = st.text_area(
            "Would you prefer to study with the same teacher next semester?",
            max_chars=100,
            placeholder="Example: Yes, the teaching style supported my learning",
        )
    else:
        course_worked_best = ""
        course_improvements = ""
        course_same_teacher = ""
    if "teacher" in forms:
        st.markdown("#### Required Teacher Evaluation feedback")
        st.caption("These three teacher responses are submitted with each pending teacher evaluation (100 characters each).")
        teacher_strengths = st.text_area(
            "What are the instructor's key strengths?",
            max_chars=100,
            placeholder="Example: Clear explanations and supportive teaching",
        )
        teacher_improvements = st.text_area(
            "What one area of teaching can be improved?",
            max_chars=100,
            placeholder="Example: Add more practical examples and revision time",
        )
        teacher_future_course = st.text_area(
            "Would you be interested in another course taught by this instructor?",
            max_chars=100,
            placeholder="Example: Yes, I would be interested in another course",
        )
    else:
        teacher_strengths = ""
        teacher_improvements = ""
        teacher_future_course = ""
    st.warning("Review carefully. Starting automation submits the selected pending forms to the portal.")
    confirm = st.checkbox("I reviewed my choices and authorize these QEC submissions.")
    run = st.form_submit_button("Run QEC automation", type="primary", use_container_width=True)

if run:
    if not forms:
        st.error("Select at least one available evaluation type.")
    elif not confirm:
        st.error("Confirm the submission before continuing.")
    elif "course" in forms and not all(
        value.strip() for value in (course_worked_best, course_improvements, course_same_teacher)
    ):
        st.error("Complete all three required Student Course feedback responses before continuing.")
    elif "teacher" in forms and not all(
        value.strip() for value in (teacher_strengths, teacher_improvements, teacher_future_course)
    ):
        st.error("Complete all three required Teacher Evaluation feedback responses before continuing.")
    else:
        st.subheader("Automation progress")
        progress_bar = st.progress(0, text="Preparing selected evaluations...")
        status_box = st.empty()
        metric_one, metric_two, metric_three = st.columns(3)
        completed_metric = metric_one.empty()
        total_metric = metric_two.empty()
        elapsed_metric = metric_three.empty()
        activity_box = st.empty()
        started_at = time.monotonic()

        payload = {
            "forms": forms,
            "option": option,
            "instructor_message": instructor_message,
            "course_message": course_message,
            "course_worked_best": course_worked_best,
            "course_improvements": course_improvements,
            "course_same_teacher": course_same_teacher,
            "teacher_strengths": teacher_strengths,
            "teacher_improvements": teacher_improvements,
            "teacher_future_course": teacher_future_course,
            "catalog": catalog,
            "confirm_submission": confirm,
        }

        try:
            with ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(
                    api,
                    "POST",
                    f"/sessions/{session_id}/evaluations",
                    json=payload,
                )
                while not future.done():
                    elapsed = int(time.monotonic() - started_at)
                    try:
                        progress = api("GET", f"/sessions/{session_id}/progress")
                    except RuntimeError:
                        progress = {"percent": 0, "message": "Preparing browser automation...", "events": []}

                    percent = max(0, min(100, progress.get("percent", 0)))
                    progress_bar.progress(percent, text=progress.get("message", "Working..."))
                    status_box.info(f"Current step: **{progress.get('stage', 'starting').replace('_', ' ').title()}**")
                    completed_metric.metric("Completed", progress.get("completed", 0))
                    total_metric.metric("Detected total", progress.get("total", 0))
                    elapsed_metric.metric("Elapsed", f"{elapsed} sec")
                    events = progress.get("events", [])
                    if events:
                        activity_box.code("\n".join(f"DONE: {event}" for event in events), language=None)
                    time.sleep(0.8)

                result = future.result()

            elapsed = int(time.monotonic() - started_at)
            progress_bar.progress(100, text="All selected evaluations finished.")
            close_session()
            st.session_state.completion_result = {
                "completed": result["completed"],
                "option": option,
                "elapsed": elapsed,
            }
            st.rerun()
        except RuntimeError as exc:
            st.error(str(exc))

if st.button("Sign out without submitting"):
    close_session()
    st.rerun()

st.markdown(CREATOR_FOOTER, unsafe_allow_html=True)
