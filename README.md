# Air University QEC Automation

A Streamlit website that fills Air University teacher, student course, and online-learning QEC forms. It is backed by isolated Playwright workers, and users solve the portal CAPTCHA themselves. Credentials and responses are held only long enough to perform a run; Redis persistence is disabled and no database is used.

## Run locally

```powershell
docker compose up --build --scale worker=3
```

Open <http://localhost:8501>. Each worker can maintain multiple isolated browser contexts, and additional workers can be added with `--scale worker=N`.

Session creation uses a capacity-aware Redis queue. Each worker admits at most `WORKER_MAX_SESSIONS` active browser contexts (4 by default); additional users see their live queue position until a slot becomes available.

After login, the application reads the currently available teacher, course, and online-learning dropdowns and shows them before the user confirms a submission. Ratings are presented as A (Strongly Agree), B (Agree), C (Disagree), and D (Strongly Disagree).

The Student Course questionnaire supports the current eight rating questions and its three required open-ended responses, each limited to 100 characters.

The Teacher Evaluation supports the current thirteen rating questions and its three open-ended responses, each limited to 100 characters.

The QEC account is separate from the Student Portal account. New users can register at <https://portals.au.edu.pk/QEC/Default.aspx>.

## Privacy model

- HTTPS must be configured at the deployment proxy.
- Passwords are sent only in a short-lived Redis command consumed by the assigned worker.
- Redis snapshots and append-only persistence are disabled.
- Each tab owns a dedicated FastAPI WebSocket. Normal tab closes release queued or active slots after a three-second reconnect grace; 10-second ping/pong messages and a 25-second socket timeout handle suspended phones and lost networks. The worker's 45-second sweeper remains a final fallback.
- Workers also require a live Redis WebSocket lease for every non-busy context. Missing leases close contexts after a 20-second startup grace, independently of Streamlit polling or browser lifecycle behavior.
- Do not enable request-body logging at the proxy or hosting provider.

This architecture does not mean credentials stay on the user's device; they temporarily pass through the host's server memory.

## Deployment

Deploy `compose.yaml` on a Docker-capable VPS or a platform that supports private services and replicas. Expose only the `web` service. Keep Redis, API, and workers on the private network. Put an HTTPS reverse proxy in front of port 8501.

The portal markup can change. Verify the selectors against a test account before public deployment.

## Streamlit Community Cloud

Streamlit Community Cloud can host `streamlit_app.py`, but it cannot run this complete Docker Compose stack. The FastAPI coordinator, Redis, and Playwright workers must first be deployed on a Docker-capable host such as Railway, Render, Fly.io, or a VPS.

`requirements.txt` contains only the Streamlit UI dependencies for Community Cloud. Docker installs `requirements-backend.txt`, which adds FastAPI, Redis, and Playwright for the backend services.

After deploying the backend, set the Streamlit Community Cloud secret:

```toml
API_URL = "https://your-api.example.com"
```

The application reads `API_URL` from either an environment variable or Streamlit secrets.

## Credits

Created by [milliyin](https://github.com/milliyin). Follow on [GitHub](https://github.com/milliyin) and [LinkedIn](https://www.linkedin.com/in/illiyin/).

## Traffic analytics

Microsoft Clarity project `zx8hgb02kd` is loaded by the Streamlit UI for traffic analytics. Keep passwords, CAPTCHA values, registration IDs, and free-text feedback masked in the Clarity project settings, and disclose analytics usage in the published privacy notice.

## SEO

The Streamlit UI injects canonical, description, robots, Open Graph, Twitter Card, author, and `WebApplication` JSON-LD metadata for `https://auqec.milliyin.dev`. For crawler-visible server-rendered tags, include `seo/nginx-seo.conf` inside the domain's Nginx `server` block; it also serves `robots.txt` and `sitemap.xml`.

The original Selenium scripts remain available at the repository root and in `main/` for historical reference. Thanks to `@TheFlash2k` for the earlier script foundations.
