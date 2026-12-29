"""YouTube Data API v3 OAuth2 authentication and resumable video uploader."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from backend.config import settings

YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]


def auth_status() -> dict[str, Any]:
    secret_path = settings.resolved_client_secret_path()
    token_path = settings.resolved_token_path()
    has_secret = secret_path.exists()
    has_token = token_path.exists()
    channel_title = ""
    channel_id = ""
    valid = False

    if has_token:
        try:
            from google.oauth2.credentials import Credentials

            creds = Credentials.from_authorized_user_file(str(token_path), YOUTUBE_SCOPES)
            valid = bool(creds and (creds.valid or creds.refresh_token))
            meta_file = token_path.parent / "channel_meta.json"
            if meta_file.exists():
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
                channel_title = meta.get("title", "")
                channel_id = meta.get("id", "")
        except Exception:
            valid = False

    return {
        "client_secret_present": has_secret,
        "client_secret_path": str(secret_path),
        "connected": valid,
        "channel_title": channel_title,
        "channel_id": channel_id,
    }


def save_client_secret(raw_bytes: bytes) -> None:
    # Validate JSON structure before saving
    data = json.loads(raw_bytes.decode("utf-8"))
    if "installed" not in data and "web" not in data:
        raise ValueError("Invalid Google OAuth client_secret.json (missing 'installed' or 'web' key).")
    secret_path = settings.resolved_client_secret_path()
    secret_path.parent.mkdir(parents=True, exist_ok=True)
    secret_path.write_bytes(raw_bytes)


def get_credentials():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    token_path = settings.resolved_token_path()
    if not token_path.exists():
        raise RuntimeError("YouTube account not connected. Run OAuth sign-in in Settings.")
    creds = Credentials.from_authorized_user_file(str(token_path), YOUTUBE_SCOPES)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        token_path.write_text(creds.to_json(), encoding="utf-8")
    if not creds.valid:
        raise RuntimeError("YouTube OAuth token is invalid. Reconnect your account in Settings.")
    return creds


def run_interactive_oauth() -> dict[str, Any]:
    """Open local browser OAuth flow on the Windows host and persist refresh token."""
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    secret_path = settings.resolved_client_secret_path()
    token_path = settings.resolved_token_path()
    if not secret_path.exists():
        raise FileNotFoundError(
            f"Place your Google Cloud Desktop OAuth client_secret.json at {secret_path}"
        )

    flow = InstalledAppFlow.from_client_secrets_file(str(secret_path), YOUTUBE_SCOPES)
    creds = flow.run_local_server(
        port=0,
        prompt="consent",
        access_type="offline",
        success_message="Callback received by ConceptCast Studio. Check your terminal or chat for connection status.",
    )
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(creds.to_json(), encoding="utf-8")

    # Fetch connected channel info for honest display in Settings
    meta = {"title": "", "id": ""}
    try:
        yt = build("youtube", "v3", credentials=creds)
        resp = yt.channels().list(part="snippet", mine=True).execute()
        items = resp.get("items", [])
        if items:
            meta["id"] = items[0].get("id", "")
            meta["title"] = items[0].get("snippet", {}).get("title", "")
    except Exception:
        pass
    (token_path.parent / "channel_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return auth_status()


def disconnect_youtube() -> None:
    token_path = settings.resolved_token_path()
    meta_file = token_path.parent / "channel_meta.json"
    if token_path.exists():
        token_path.unlink()
    if meta_file.exists():
        meta_file.unlink()


def upload_video_to_youtube(
    video_path: Path,
    title: str,
    description: str,
    tags: list[str],
    privacy_status: str = "unlisted",
    category_id: str | None = None,
    thumbnail_path: Path | None = None,
    progress_cb: Callable[[int, str], None] | None = None,
) -> dict[str, str]:
    """Upload a rendered MP4 via YouTube Data API v3 resumable upload."""
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    if not video_path.exists():
        raise FileNotFoundError(f"Video file missing: {video_path}")

    creds = get_credentials()
    youtube = build("youtube", "v3", credentials=creds)

    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:4900],
            "tags": tags[:15],
            "categoryId": category_id or settings.youtube_category_id,
        },
        "status": {
            "privacyStatus": privacy_status if privacy_status in ("private", "unlisted", "public") else "unlisted",
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(str(video_path), mimetype="video/mp4", chunksize=2 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    if progress_cb:
        progress_cb(5, "Starting YouTube upload")

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status and progress_cb:
            pct = int(10 + status.progress() * 82)
            progress_cb(pct, f"Uploading to YouTube ({int(status.progress() * 100)}%)")

    video_id = response.get("id", "")
    if not video_id:
        raise RuntimeError(f"YouTube upload completed without returning a video id: {response}")

    # Upload custom thumbnail when available
    if thumbnail_path and thumbnail_path.exists():
        try:
            if progress_cb:
                progress_cb(94, "Uploading custom thumbnail")
            thumb_media = MediaFileUpload(str(thumbnail_path), mimetype="image/png")
            youtube.thumbnails().set(videoId=video_id, media_body=thumb_media).execute()
        except Exception:
            # Thumbnail upload requires verified channel on YouTube; keep video publish successful
            pass

    if progress_cb:
        progress_cb(100, "Published to YouTube")

    return {
        "youtube_video_id": video_id,
        "youtube_url": f"https://www.youtube.com/watch?v={video_id}",
    }
