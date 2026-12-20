# Project context for coding assistants

## Purpose

YouTube Analytics Coach is a small Flask web application for a YouTube creator. It retrieves read-only analytics for a selected video, compares it with other videos on the same channel over the same date range, and produces a copy-ready prompt for planning a student-focused follow-up video.

The app suggests evidence-based experiments; it cannot promise viral reach. It does not upload, edit, or publish videos.

## Repository map

- `app.py` — Flask routes, Google OAuth flow, encrypted-token storage, YouTube API requests, input validation, and report rendering.
- `analysis.py` — metric parsing, channel medians, observations, and generation of the next-video planning prompt.
- `templates/index.html` — account connection and analysis form.
- `templates/report.html` — metrics, observations, and copyable prompt.
- `tests/test_analysis.py` — focused tests for metric parsing, median comparison, and prompt content.
- `requirements.txt` — Python runtime dependencies.
- `.env.example` — names of required environment variables with placeholders; copy to `.env` for local setup.
- `README.md` — Google Cloud/OAuth setup, local run instructions, and deployment cautions.

## Current behavior

1. The user connects the Google account that owns the channel through OAuth.
2. OAuth requests `yt-analytics.readonly` and `youtube.readonly`; it does not request upload or edit permissions.
3. The app stores OAuth credentials encrypted in SQLite using `TOKEN_ENCRYPTION_KEY`. Flask's signed session cookie identifies the current browser session.
4. The user provides an 11-character video ID, start/end dates, and optional student-audience/topic context.
5. The app requests views, estimated minutes watched, average view duration, average view percentage, likes, comments, shares, subscribers gained, and subscribers lost.
6. It compares the selected video with the median of other channel videos returned for the same date window. Comparison retrieval is paginated and capped at 1,000 videos; the report marks this limitation.
7. It displays the report and a prompt with evidence, caveats, content-angle ideas, a hook, outline, and an experiment proposal.

Impression click-through rate, traffic sources, and the moment-by-moment retention curve are not included. Do not claim these are known from the current API report. Aggregate metrics and same-window medians are observational, not proof of causation.

## Local development

Follow `README.md`. In brief: configure Google Cloud OAuth and enable YouTube Analytics API plus YouTube Data API v3; copy `.env.example` to `.env`; set OAuth credentials and newly generated signing/encryption keys; create a virtual environment; install `requirements.txt`; run `python app.py`; open `http://localhost:8000`.

Never commit `.env`, OAuth credentials, signing keys, encryption keys, or the local `instance/` database. The example environment file contains placeholders only. For a hosted service, use HTTPS and a production WSGI server; the Flask development server is intended for local use.

## Verification

Focused checks that have passed during development:

```sh
python -m unittest discover -s tests -v
python -m py_compile app.py analysis.py
```

The Flask home page and `/health` endpoint were also exercised using Flask's test client. No live Google OAuth/API request or hosted deployment has been tested; those require the owner's Google Cloud credentials and deployment configuration.

## Notes for future contributors

- Keep OAuth scopes read-only and preserve the no-publishing boundary unless the product requirements are explicitly changed.
- Never add real credentials to code, tests, documentation, commits, or issue text.
- Keep date and video-ID validation, OAuth state validation, CSRF checks on POST forms, and explicit API error reporting intact.
- Add tests for changed behavior and document operational/setup changes in `README.md`.
