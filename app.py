import json
import os
import re
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from functools import wraps
from urllib.parse import urlencode

import requests
from cryptography.fernet import Fernet
from dotenv import load_dotenv
from flask import Flask, flash, redirect, render_template, request, session, url_for

from analysis import METRICS, build_analysis, row_to_metrics

load_dotenv()
app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", ""),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "false").lower() == "true",
    PERMANENT_SESSION_LIFETIME=timedelta(days=14),
)
if not app.config["SECRET_KEY"]:
    raise RuntimeError("Set SECRET_KEY in the environment before starting the app.")

try:
    cipher = Fernet(os.environ["TOKEN_ENCRYPTION_KEY"].encode())
except KeyError as exc:
    raise RuntimeError("Set TOKEN_ENCRYPTION_KEY in the environment before starting the app.") from exc

CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
REDIRECT_URI = os.environ.get("OAUTH_REDIRECT_URI", "http://localhost:8000/oauth/callback")
DATABASE_PATH = os.environ.get("DATABASE_PATH", "instance/tokens.sqlite3")
OAUTH_SCOPES = [
    "https://www.googleapis.com/auth/yt-analytics.readonly",
    "https://www.googleapis.com/auth/youtube.readonly",
]
OAUTH_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
OAUTH_TOKEN_URL = "https://oauth2.googleapis.com/token"
ANALYTICS_URL = "https://youtubeanalytics.googleapis.com/v2/reports"
YOUTUBE_VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"


@contextmanager
def database():
    os.makedirs(os.path.dirname(DATABASE_PATH) or ".", exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    try:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS oauth_tokens (session_id TEXT PRIMARY KEY, encrypted_credentials BLOB NOT NULL)"
        )
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def session_id():
    if "session_id" not in session:
        session["session_id"] = secrets.token_urlsafe(32)
        session.permanent = True
    return session["session_id"]


def load_credentials():
    with database() as connection:
        row = connection.execute(
            "SELECT encrypted_credentials FROM oauth_tokens WHERE session_id = ?",
            (session_id(),),
        ).fetchone()
    if not row:
        return None
    credentials = json.loads(cipher.decrypt(row[0]).decode())
    if credentials.get("expires_at", 0) <= datetime.now(timezone.utc).timestamp() + 60:
        if not credentials.get("refresh_token"):
            with database() as connection:
                connection.execute("DELETE FROM oauth_tokens WHERE session_id = ?", (session_id(),))
            return None
        response = requests.post(
            OAUTH_TOKEN_URL,
            data={
                "client_id": CLIENT_ID,
                "client_secret": CLIENT_SECRET,
                "refresh_token": credentials["refresh_token"],
                "grant_type": "refresh_token",
            },
            timeout=20,
        )
        response.raise_for_status()
        refreshed = response.json()
        credentials.update(refreshed)
        credentials["refresh_token"] = refreshed.get("refresh_token", credentials.get("refresh_token"))
        credentials["expires_at"] = datetime.now(timezone.utc).timestamp() + refreshed.get("expires_in", 3600)
        save_credentials(credentials)
    return credentials


def save_credentials(credentials):
    encrypted = cipher.encrypt(json.dumps(credentials).encode())
    with database() as connection:
        connection.execute(
            "INSERT INTO oauth_tokens(session_id, encrypted_credentials) VALUES(?, ?) "
            "ON CONFLICT(session_id) DO UPDATE SET encrypted_credentials = excluded.encrypted_credentials",
            (session_id(), encrypted),
        )


def csrf_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("csrf_token") or not secrets.compare_digest(
            request.form.get("csrf_token", ""), session["csrf_token"]
        ):
            flash("Your form session expired. Please try again.", "error")
            return redirect(url_for("index"))
        return view(*args, **kwargs)

    return wrapped


def api_get(url, credentials, params=None):
    headers = {"Authorization": f"Bearer {credentials['access_token']}"}
    response = requests.get(url, headers=headers, params=params, timeout=30)
    response.raise_for_status()
    return response.json()


def query_analytics(credentials, start_date, end_date, video_id=None, start_index=1):
    params = {
        "ids": "channel==MINE",
        "startDate": start_date,
        "endDate": end_date,
        "metrics": ",".join(METRICS),
        "dimensions": "video",
        "sort": "-views",
        "maxResults": 200,
        "startIndex": start_index,
    }
    if video_id:
        params["filters"] = f"video=={video_id}"
    return api_get(ANALYTICS_URL, credentials, params)


def query_channel_peers(credentials, start_date, end_date):
    headers = []
    rows = []
    for start_index in range(1, 1001, 200):
        response = query_analytics(credentials, start_date, end_date, start_index=start_index)
        if not headers:
            headers = response.get("columnHeaders", [])
        page = response.get("rows", [])
        rows.extend(page)
        if len(page) < 200:
            return headers, rows, False
    return headers, rows, True


@app.before_request
def establish_session():
    session_id()
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)


@app.route("/")
def index():
    try:
        credentials = load_credentials()
        connected = credentials is not None
    except requests.RequestException:
        app.logger.exception("Could not refresh the stored Google OAuth token")
        connected = False
        flash("Could not refresh your Google connection. Reconnect and try again.", "error")
    return render_template(
        "index.html",
        connected=connected,
        csrf_token=session["csrf_token"],
        today=date.today(),
        default_days=timedelta(days=30),
    )


@app.route("/connect")
def connect():
    if not CLIENT_ID or not CLIENT_SECRET:
        flash("Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in your environment first.", "error")
        return redirect(url_for("index"))
    state = secrets.token_urlsafe(32)
    session["oauth_state"] = state
    params = {
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(OAUTH_SCOPES),
        "access_type": "offline",
        "include_granted_scopes": "true",
        "prompt": "consent",
        "state": state,
    }
    return redirect(f"{OAUTH_AUTHORIZE_URL}?{urlencode(params)}")


@app.route("/oauth/callback")
def oauth_callback():
    state = request.args.get("state", "")
    expected_state = session.pop("oauth_state", "")
    if not expected_state or not secrets.compare_digest(state, expected_state):
        flash("Google authorization could not be verified. Please reconnect.", "error")
        return redirect(url_for("index"))
    if request.args.get("error"):
        flash("Google authorization was not completed.", "error")
        return redirect(url_for("index"))
    code = request.args.get("code")
    if not code:
        flash("Google did not return an authorization code.", "error")
        return redirect(url_for("index"))
    try:
        response = requests.post(
            OAUTH_TOKEN_URL,
            data={
                "code": code,
                "client_id": CLIENT_ID,
                "client_secret": CLIENT_SECRET,
                "redirect_uri": REDIRECT_URI,
                "grant_type": "authorization_code",
            },
            timeout=20,
        )
        response.raise_for_status()
        credentials = response.json()
        credentials["expires_at"] = datetime.now(timezone.utc).timestamp() + credentials.get("expires_in", 3600)
        save_credentials(credentials)
    except requests.RequestException:
        app.logger.exception("Google OAuth token exchange failed")
        flash("Google sign-in failed while exchanging the authorization code.", "error")
        return redirect(url_for("index"))
    flash("YouTube Analytics is connected with read-only access.", "success")
    return redirect(url_for("index"))


@app.route("/disconnect", methods=["POST"])
@csrf_required
def disconnect():
    with database() as connection:
        connection.execute("DELETE FROM oauth_tokens WHERE session_id = ?", (session_id(),))
    flash("The saved Google token was removed from this app.", "success")
    return redirect(url_for("index"))


@app.route("/analyze", methods=["POST"])
@csrf_required
def analyze():
    video_id = request.form.get("video_id", "").strip()
    audience = request.form.get("audience", "").strip()[:250]
    topic = request.form.get("topic", "").strip()[:500]
    start_date = request.form.get("start_date", "")
    end_date = request.form.get("end_date", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        flash("Enter a valid 11-character YouTube video ID.", "error")
        return redirect(url_for("index"))
    try:
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
    except ValueError:
        flash("Enter valid start and end dates.", "error")
        return redirect(url_for("index"))
    if start > end or (end - start).days > 365 or end > date.today():
        flash("Choose a date range up to 366 days long, ending today or earlier.", "error")
        return redirect(url_for("index"))

    try:
        credentials = load_credentials()
        if not credentials:
            flash("Connect your YouTube account before requesting a report.", "error")
            return redirect(url_for("index"))
        target_report = query_analytics(credentials, start_date, end_date, video_id)
        if not target_report.get("rows"):
            flash("YouTube returned no reportable data for that video and date range.", "error")
            return redirect(url_for("index"))
        headers = [column["name"] for column in target_report["columnHeaders"]]
        target = row_to_metrics(headers, target_report["rows"][0])

        peer_headers, peer_rows, peers_truncated = query_channel_peers(
            credentials, start_date, end_date
        )
        peer_header_names = [column["name"] for column in peer_headers]
        peers = []
        for row in peer_rows:
            row_values = dict(zip(peer_header_names, row))
            if row_values.get("video") != video_id:
                peers.append(row_to_metrics(peer_header_names, row))

        title = f"Video {video_id}"
        title_warning = None
        try:
            video_info = api_get(YOUTUBE_VIDEOS_URL, credentials, {"part": "snippet", "id": video_id})
            if video_info.get("items"):
                title = video_info["items"][0]["snippet"].get("title", title)
        except requests.RequestException:
            app.logger.exception("Could not retrieve the YouTube video title")
            title_warning = "The video title could not be retrieved; the report uses its video ID."

        report = build_analysis(
            video_id,
            title,
            target,
            peers,
            audience,
            topic,
            f"{start_date} through {end_date}",
            peers_truncated,
        )
        report["title_warning"] = title_warning
        report["peers_truncated"] = peers_truncated
        return render_template("report.html", report=report)
    except requests.HTTPError as exc:
        app.logger.exception("YouTube API returned an error")
        response = exc.response
        detail = ""
        if response is not None:
            try:
                detail = response.json().get("error", {}).get("message", "")
            except ValueError:
                detail = ""
        flash(f"YouTube API request failed: {detail or 'check API access, scopes, and quota.'}", "error")
    except requests.RequestException:
        app.logger.exception("YouTube API request failed")
        flash("Could not reach the YouTube API. Check your connection and try again.", "error")
    except (KeyError, ValueError, TypeError):
        app.logger.exception("YouTube returned an unexpected analytics response")
        flash("The YouTube API response did not contain the expected analytics fields.", "error")
    return redirect(url_for("index"))


@app.route("/health")
def health():
    return {"status": "ok"}, 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    app.run(host="127.0.0.1", port=port)
