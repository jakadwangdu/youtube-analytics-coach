# YouTube Analytics Coach

A private, local-first web app that reads a selected video's YouTube Analytics, compares it with other videos on the channel over the same dates, and creates a copy-ready prompt for planning a student-focused follow-up. It provides evidence and hypotheses, not a promise of viral reach. It does not publish or edit videos.

## What it reports

- Views, estimated watch time, average view duration and average percentage viewed
- Likes, comments, shares, and subscribers gained/lost
- Channel medians for the same date range, using up to 1,000 highest-view videos
- An evidence-based prompt with student audience context and next-video experiments

The YouTube API report used here does not provide impression click-through rate, traffic sources, or the detailed moment-by-moment retention graph. The app does not infer those metrics.

## Setup

1. In Google Cloud Console, create/select a project and enable **YouTube Analytics API** and **YouTube Data API v3**.
2. Configure the OAuth consent screen and add your Google account as a test user if the app remains in testing.
3. Create an OAuth client ID for a **Web application**. Add this exact authorized redirect URI: `http://localhost:8000/oauth/callback`.
4. Copy `.env.example` to `.env`. Set the client ID and secret, then generate `SECRET_KEY` and `TOKEN_ENCRYPTION_KEY` with the commands shown in the example file.
5. Install and start the app:

   ```sh
   python -m venv .venv
   . .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env
   # Edit .env with your Google OAuth credentials and generated keys.
   python app.py
   ```

6. Open `http://localhost:8000`, connect the Google account that owns the channel, enter the video's 11-character ID, choose a reporting window, and optionally describe the intended students and topic.

The app requests only the `yt-analytics.readonly` and `youtube.readonly` scopes. OAuth credentials are encrypted in a local SQLite database using `TOKEN_ENCRYPTION_KEY`; the encryption key and Flask signing key must remain secret. Disconnecting removes the saved token for the current browser session. Keep `.env` and `instance/` private and backed up appropriately.

## Deployment

This repository is configured for local use by default. Do not expose Flask's development server to the internet. For a hosted deployment, use HTTPS behind a production WSGI server such as Gunicorn, set `COOKIE_SECURE=true`, configure the public OAuth callback URL in both Google Cloud Console and `OAUTH_REDIRECT_URI`, and provide persistent secret values and storage. Google may require OAuth app verification or additional consent-screen configuration for non-test users.
