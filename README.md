# Air University QEC Automation (Legacy)

> [!WARNING]
> **Deprecated and no longer functional with the current Air University portal.**
>
> In December 2026, Air University moved Student Portal and QEC authentication to Google OAuth. This project was built for the previous QEC registration ID, password, and CAPTCHA flow. Do not deploy it for current students or enter Google credentials into it.

## Why it stopped working

The original workflow was:

```text
QEC registration ID + password + CAPTCHA -> QEC forms
```

The current workflow is:

```text
Student Portal -> Google OAuth -> authenticated Student Portal session -> QEC Feedback
```

Google OAuth is interactive and may require account selection, two-factor authentication, passkeys, or device approval. The resulting session belongs to the user's browser, not a remote Playwright worker. Automating Google sign-in on a shared server would be unreliable and would create unacceptable credential and account-security risks.

## Repository status

This repository is retained as a historical and educational reference. It contains:

- Original Selenium QEC fillers.
- A Streamlit interface.
- FastAPI coordination.
- Redis-backed capacity-aware queuing.
- Isolated Playwright browser contexts.
- WebSocket session ownership and cleanup.
- Docker Compose and Nginx deployment examples.

The code reflects the old portal and should not be expected to run against the current authentication flow or page structure.

## Safe future direction

A browser extension would be the appropriate replacement:

1. The student signs into the official Student Portal with Google normally.
2. The student opens **QEC Feedback**.
3. The extension operates locally in that already-authenticated browser session.
4. The student reviews all answers before submission.

This avoids collecting Google credentials, moving authenticated cookies to a server, or maintaining remote browser sessions.

## Privacy warning

Do not modify this legacy project to collect Google usernames, passwords, two-factor codes, passkeys, OAuth tokens, or Student Portal cookies. Never send those values to a third-party server.

## Historical form support

Before the authentication change, the project handled:

- Teacher evaluations with 13 rating questions and required open-ended responses.
- Student course evaluations with 8 rating questions and required open-ended responses.
- Online-learning feedback forms.

Portal selectors and questionnaire structures may have changed since then.

## Credits

Created by [milliyin](https://github.com/milliyin). Follow on [GitHub](https://github.com/milliyin) and [LinkedIn](https://www.linkedin.com/in/illiyin/).

Thanks to `@TheFlash2k` for the foundations of the earlier scripts.
