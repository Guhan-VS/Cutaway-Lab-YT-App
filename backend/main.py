"""FastAPI server for ConceptCast Studio and its installable mobile review PWA."""

from __future__ import annotations

import io
import mimetypes
import shutil
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.config import (
    FRONTEND_DIR,
    VIDEO_TEMPLATES,
    VIDEOS_DIR,
    VISUAL_THEMES,
    VOICE_OPTIONS,
    ensure_directories,
    get_lan_ip,
    settings,
)
from backend.connectivity import monitor
from backend.database import (
    create_topic,
    delete_topic,
    delete_video,
    get_runtime_settings,
    get_status_counts,
    get_topic,
    get_video,
    init_db,
    list_child_shorts,
    list_events,
    list_topics,
    list_videos,
    log_event,
    mark_action_processed,
    set_runtime_setting,
    update_topic,
    update_video,
    utc_now,
)
from backend.worker import worker
from backend.youtube_uploader import (
    auth_status,
    disconnect_youtube,
    run_interactive_oauth,
    save_client_secret,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_directories()
    init_db()
    worker.start()
    yield
    worker.stop()


app = FastAPI(title="Cutaway Lab Shorts Studio API", version="2.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _active_pin() -> str:
    rt = get_runtime_settings()
    return str(rt.get("studio_pin", settings.studio_pin) or "").strip()


def require_pin(x_studio_pin: str | None = Header(default=None), pin: str | None = Query(default=None)) -> None:
    expected = _active_pin()
    if not expected:
        return
    provided = (x_studio_pin or pin or "").strip()
    if provided != expected:
        raise HTTPException(status_code=401, detail="Studio PIN required or invalid.")


class TopicCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=140)
    notes: str = ""
    category: str = "Roblox Real-World Physics"
    template: str = "roblox_explainer"
    format: str = "9x16"
    theme: str = "slate_amber"
    voice: str = "en-US-AndrewNeural"
    target_seconds: int = Field(default=45, ge=20, le=58)
    privacy: str = "unlisted"
    priority: int = 0
    generate_now: bool = False


class VideoPatch(BaseModel):
    title: str | None = None
    description: str | None = None
    tags: list[str] | None = None
    privacy: str | None = None


class ReviewAction(BaseModel):
    note: str = ""
    privacy: str | None = None
    title: str | None = None
    description: str | None = None
    tags: list[str] | None = None
    action_id: str | None = None


class SyncBatchRequest(BaseModel):
    actions: list[dict[str, Any]] = Field(default_factory=list)


class SettingsUpdate(BaseModel):
    gemini_api_key: str | None = None
    elevenlabs_api_key: str | None = None
    auto_generate_when_online: bool | None = None
    auto_upload_approved_when_online: bool | None = None
    default_format: str | None = None
    default_theme: str | None = None
    default_voice: str | None = None
    default_privacy: str | None = None
    studio_pin: str | None = None


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"ok": True, "online": monitor.is_online}


@app.get("/api/status", dependencies=[Depends(require_pin)])
def get_status() -> dict[str, Any]:
    rt = get_runtime_settings()
    lan_ip = get_lan_ip()
    mobile_url = f"http://{lan_ip}:{settings.port}"
    gemini_key = str(rt.get("gemini_api_key") or settings.gemini_api_key or "").strip()
    el_key = str(rt.get("elevenlabs_api_key") or settings.elevenlabs_api_key or "").strip()
    return {
        "worker": worker.status(),
        "counts": get_status_counts(),
        "youtube": auth_status(),
        "gemini_configured": bool(gemini_key),
        "elevenlabs_configured": bool(el_key),
        "gemini_model": settings.gemini_model,
        "app_version": "2.1.0",
        "pin_required": bool(_active_pin()),
        "lan_ip": lan_ip,
        "mobile_url": mobile_url,
        "preferences": {
            "auto_generate_when_online": bool(rt.get("auto_generate_when_online", settings.auto_generate_when_online)),
            "auto_upload_approved_when_online": bool(rt.get("auto_upload_approved_when_online", settings.auto_upload_approved_when_online)),
            "default_format": rt.get("default_format", settings.default_format),
            "default_theme": rt.get("default_theme", settings.default_theme),
            "default_voice": rt.get("default_voice", settings.default_voice),
            "default_privacy": rt.get("default_privacy", settings.default_privacy),
        },
        "catalog": {
            "voices": VOICE_OPTIONS,
            "themes": [{"id": k, "label": v["label"], "bg": v["bg"], "accent": v["accent"], "accent2": v["accent2"]} for k, v in VISUAL_THEMES.items()],
            "templates": VIDEO_TEMPLATES,
        },
    }


@app.post("/api/connectivity/check", dependencies=[Depends(require_pin)])
def check_connectivity() -> dict[str, Any]:
    online = monitor.check_now()
    worker.wake()
    return {"online": online, "snapshot": monitor.snapshot()}


@app.get("/api/qr")
def get_mobile_qr() -> Response:
    import qrcode

    url = f"http://{get_lan_ip()}:{settings.port}"
    qr = qrcode.QRCode(version=1, box_size=8, border=2)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#11161D", back_color="#FFFFFF")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


@app.get("/api/apk")
def download_android_apk():
    from backend.config import BASE_DIR

    apk_path = BASE_DIR / "android_app" / "dist" / "ConceptCast.apk"
    if not apk_path.exists():
        raise HTTPException(status_code=404, detail="ConceptCast.apk has not been built yet.")
    return FileResponse(
        apk_path,
        media_type="application/vnd.android.package-archive",
        filename="ConceptCast.apk",
    )


@app.get("/api/topics", dependencies=[Depends(require_pin)])
def api_list_topics(status: str | None = None) -> dict[str, Any]:
    return {"topics": list_topics(status=status)}


@app.post("/api/topics", dependencies=[Depends(require_pin)])
def api_create_topic(payload: TopicCreate) -> dict[str, Any]:
    data = payload.model_dump()
    gen_now = data.pop("generate_now", False)
    # Enforce Shorts-only vertical format & duration cap (< 60s)
    data["format"] = "9x16"
    data["target_seconds"] = min(58, max(20, int(data.get("target_seconds", 45))))
    topic = create_topic(data)
    if gen_now:
        worker.trigger_generate_topic_now(topic)
    else:
        worker.wake()
    return {"topic": topic}


@app.post("/api/topics/{topic_id}/generate", dependencies=[Depends(require_pin)])
def api_generate_topic_now(topic_id: str) -> dict[str, Any]:
    topic = get_topic(topic_id)
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found.")
    if topic["status"] == "generating":
        return {"topic": topic, "started": False, "message": "Already generating."}
    update_topic(topic_id, status="queued", error_message="", retry_count=0)
    topic = get_topic(topic_id)
    assert topic is not None
    worker.trigger_generate_topic_now(topic)
    return {"topic": topic, "started": True}


@app.post("/api/topics/{topic_id}/retry", dependencies=[Depends(require_pin)])
def api_retry_topic(topic_id: str) -> dict[str, Any]:
    topic = get_topic(topic_id)
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found.")
    updated = update_topic(topic_id, status="queued", error_message="", retry_count=0)
    worker.wake()
    return {"topic": updated}


@app.delete("/api/topics/{topic_id}", dependencies=[Depends(require_pin)])
def api_delete_topic(topic_id: str) -> dict[str, Any]:
    if not delete_topic(topic_id):
        raise HTTPException(status_code=404, detail="Topic not found.")
    return {"deleted": True}


@app.get("/api/videos", dependencies=[Depends(require_pin)])
def api_list_videos(status: str | None = None, kind: str | None = None) -> dict[str, Any]:
    items = list_videos(status=status, kind=kind)
    # Strip heavy fields for list payload while keeping everything needed for cards
    compact = []
    for v in items:
        row = dict(v)
        row.pop("captions_vtt", None)
        sb = row.get("storyboard") or {}
        row["scene_count"] = len(sb.get("scenes", []))
        row["short_candidate_count"] = len(sb.get("short_candidates", []))
        row["has_video_file"] = bool(row.get("file_path") and Path(row["file_path"]).exists())
        row["has_thumbnail"] = bool(row.get("thumbnail_path") and Path(row["thumbnail_path"]).exists())
        row.pop("storyboard", None)
        compact.append(row)
    return {"videos": compact}


@app.get("/api/videos/{video_id}", dependencies=[Depends(require_pin)])
def api_get_video(video_id: str) -> dict[str, Any]:
    v = get_video(video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found.")
    v["has_video_file"] = bool(v.get("file_path") and Path(v["file_path"]).exists())
    v["has_thumbnail"] = bool(v.get("thumbnail_path") and Path(v["thumbnail_path"]).exists())
    shorts = list_child_shorts(video_id)
    v["derived_shorts"] = [
        {
            "id": s["id"],
            "title": s["title"],
            "status": s["status"],
            "duration_seconds": s["duration_seconds"],
            "progress": s["progress"],
            "stage_label": s["stage_label"],
        }
        for s in shorts
    ]
    return {"video": v}


@app.post("/api/videos/{video_id}/create-shorts", dependencies=[Depends(require_pin)])
def api_create_shorts_from_video(video_id: str) -> dict[str, Any]:
    try:
        created_ids = worker.trigger_create_shorts(video_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"started": True, "short_ids": created_ids}


@app.patch("/api/videos/{video_id}", dependencies=[Depends(require_pin)])
def api_patch_video(video_id: str, payload: VideoPatch) -> dict[str, Any]:
    v = get_video(video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found.")
    updates = {k: val for k, val in payload.model_dump().items() if val is not None}
    if "title" in updates:
        updates["title"] = updates["title"].strip()[:100]
    if "privacy" in updates and updates["privacy"] not in ("private", "unlisted", "public"):
        raise HTTPException(status_code=400, detail="Privacy must be private, unlisted, or public.")
    updated = update_video(video_id, **updates)
    return {"video": updated}


def _apply_approve(video_id: str, payload: ReviewAction) -> dict[str, Any]:
    v = get_video(video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found.")
    if payload.action_id and not mark_action_processed(payload.action_id):
        return {"video": v, "duplicate": True}
    if not v.get("file_path") or not Path(v["file_path"]).exists():
        raise HTTPException(status_code=400, detail="Rendered video file is missing.")
    updates: dict[str, Any] = {
        "status": "approved",
        "review_note": payload.note.strip(),
        "approved_at": utc_now(),
        "upload_error": "",
        "upload_retries": 0,
    }
    if payload.title is not None and payload.title.strip():
        updates["title"] = payload.title.strip()[:100]
    if payload.description is not None:
        updates["description"] = payload.description
    if payload.tags is not None:
        updates["tags"] = payload.tags
    if payload.privacy in ("private", "unlisted", "public"):
        updates["privacy"] = payload.privacy

    online = monitor.is_online
    yt_connected = auth_status().get("connected")
    if online and yt_connected:
        updates["stage_label"] = "Approved. Starting YouTube upload."
    elif not yt_connected:
        updates["stage_label"] = "Approved. Connect YouTube in Settings to upload."
    else:
        updates["stage_label"] = "Approved. Waiting for internet to upload."

    updated = update_video(video_id, **updates)
    log_event(
        f"Approved for publish: '{updated['title']}' ({updates['stage_label']})",
        source="review",
        video_id=video_id,
    )
    worker.wake()
    return {"video": updated, "queued_for_upload": True}


@app.post("/api/videos/{video_id}/approve", dependencies=[Depends(require_pin)])
def api_approve_video(video_id: str, payload: ReviewAction) -> dict[str, Any]:
    return _apply_approve(video_id, payload)


def _apply_reject(video_id: str, payload: ReviewAction) -> dict[str, Any]:
    v = get_video(video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found.")
    if payload.action_id and not mark_action_processed(payload.action_id):
        return {"video": v, "duplicate": True}
    updated = update_video(
        video_id,
        status="rejected",
        review_note=payload.note.strip(),
        stage_label=payload.note.strip() or "Rejected during mobile review",
    )
    log_event(f"Rejected video: '{updated['title']}'", source="review", video_id=video_id)
    return {"video": updated}


@app.post("/api/videos/{video_id}/reject", dependencies=[Depends(require_pin)])
def api_reject_video(video_id: str, payload: ReviewAction) -> dict[str, Any]:
    return _apply_reject(video_id, payload)


@app.post("/api/videos/{video_id}/regenerate", dependencies=[Depends(require_pin)])
def api_regenerate_video(video_id: str) -> dict[str, Any]:
    v = get_video(video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found.")
    orig_topic = get_topic(v["topic_id"]) if v.get("topic_id") else None
    new_topic = create_topic(
        {
            "title": orig_topic["title"] if orig_topic else v["title"],
            "notes": orig_topic["notes"] if orig_topic else "",
            "category": orig_topic["category"] if orig_topic else "General",
            "template": orig_topic["template"] if orig_topic else "explainer",
            "format": v.get("format", "16x9"),
            "theme": v.get("theme", "slate_amber"),
            "voice": v.get("voice", settings.default_voice),
            "target_seconds": orig_topic["target_seconds"] if orig_topic else 60,
            "privacy": v.get("privacy", "unlisted"),
            "priority": 1,
        }
    )
    worker.trigger_generate_topic_now(new_topic)
    return {"topic": new_topic}


@app.delete("/api/videos/{video_id}", dependencies=[Depends(require_pin)])
def api_delete_video(video_id: str) -> dict[str, Any]:
    v = get_video(video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found.")
    delete_video(video_id)
    folder = VIDEOS_DIR / video_id
    if folder.exists():
        shutil.rmtree(folder, ignore_errors=True)
    return {"deleted": True}


@app.post("/api/sync/actions", dependencies=[Depends(require_pin)])
def api_sync_offline_actions(batch: SyncBatchRequest) -> dict[str, Any]:
    results = []
    for item in batch.actions:
        atype = item.get("type")
        vid = item.get("video_id", "")
        action_id = item.get("action_id")
        try:
            if atype == "approve":
                res = _apply_approve(
                    vid,
                    ReviewAction(
                        note=item.get("note", ""),
                        privacy=item.get("privacy"),
                        title=item.get("title"),
                        description=item.get("description"),
                        tags=item.get("tags"),
                        action_id=action_id,
                    ),
                )
                results.append({"action_id": action_id, "ok": True, "status": res["video"]["status"]})
            elif atype == "reject":
                res = _apply_reject(vid, ReviewAction(note=item.get("note", ""), action_id=action_id))
                results.append({"action_id": action_id, "ok": True, "status": res["video"]["status"]})
            elif atype == "create_topic":
                if action_id and not mark_action_processed(action_id):
                    results.append({"action_id": action_id, "ok": True, "duplicate": True})
                    continue
                tpayload = dict(item.get("topic") or {})
                tpayload.pop("generate_now", None)
                title = str(tpayload.get("title") or "").strip()
                if len(title) < 2:
                    results.append({"action_id": action_id, "ok": False, "error": "Topic title is too short."})
                    continue
                tpayload["title"] = title[:140]
                tpayload["format"] = "9x16"
                tpayload["target_seconds"] = min(58, max(20, int(tpayload.get("target_seconds", 45))))
                created = create_topic(tpayload)
                worker.wake()
                results.append({"action_id": action_id, "ok": True, "topic_id": created["id"]})
            else:
                results.append({"action_id": action_id, "ok": False, "error": f"Unknown action type: {atype}"})
        except Exception as exc:
            results.append({"action_id": action_id, "ok": False, "error": str(exc)})
    return {"results": results}


@app.get("/api/videos/{video_id}/stream")
def stream_video(video_id: str, request: Request, pin: str | None = Query(default=None)):
    expected = _active_pin()
    if expected and (pin or "").strip() != expected:
        raise HTTPException(status_code=401, detail="Studio PIN required.")
    v = get_video(video_id)
    if not v or not v.get("file_path"):
        raise HTTPException(status_code=404, detail="Video not found.")
    path = Path(v["file_path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="Video file missing on disk.")

    file_size = path.stat().st_size
    range_header = request.headers.get("range")
    content_type = mimetypes.guess_type(str(path))[0] or "video/mp4"

    if not range_header:
        return FileResponse(path, media_type=content_type, filename=f"{video_id}.mp4")

    bytes_range = range_header.strip().lower().replace("bytes=", "")
    parts = bytes_range.split("-")
    start = int(parts[0]) if parts[0] else 0
    end = int(parts[1]) if len(parts) > 1 and parts[1] else file_size - 1
    end = min(end, file_size - 1)
    if start >= file_size or start > end:
        raise HTTPException(status_code=416, detail="Requested range not satisfiable")

    chunk_len = end - start + 1

    def iter_range():
        with open(path, "rb") as f:
            f.seek(start)
            remaining = chunk_len
            while remaining > 0:
                data = f.read(min(65536, remaining))
                if not data:
                    break
                remaining -= len(data)
                yield data

    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(chunk_len),
    }
    return StreamingResponse(iter_range(), status_code=206, media_type=content_type, headers=headers)


@app.get("/api/videos/{video_id}/thumbnail")
def get_thumbnail(video_id: str):
    v = get_video(video_id)
    if not v or not v.get("thumbnail_path"):
        raise HTTPException(status_code=404, detail="Thumbnail not found.")
    path = Path(v["thumbnail_path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="Thumbnail file missing.")
    return FileResponse(path, media_type="image/png")


@app.get("/api/videos/{video_id}/captions")
def get_captions(video_id: str):
    v = get_video(video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found.")
    return PlainTextResponse(v.get("captions_vtt", "WEBVTT\n"), media_type="text/vtt")


@app.get("/api/voices/preview")
def preview_voice(voice: str = Query(default="en-US-AndrewNeural")):
    """Return a short realistic mastered voice sample MP3/WAV so users can audition voices."""
    from backend.config import DATA_DIR
    from backend.tts_engine import synthesize_scene_audio

    safe_name = "".join(ch if ch.isalnum() or ch in "-_:" else "_" for ch in voice)[:48]
    preview_dir = DATA_DIR / "voice_previews" / safe_name.replace(":", "_")
    sample_text = (
        "Welcome to ConceptCast Studio. Clear visual figures and natural narration "
        "make complex ideas easy to grasp in under a minute."
    )
    res = synthesize_scene_audio(
        text=sample_text,
        out_dir=preview_dir,
        scene_id=0,
        voice=voice,
        prefer_online=True,
    )
    audio_path: Path = res["audio_path"]
    if not audio_path.exists():
        raise HTTPException(status_code=500, detail="Could not generate voice preview.")
    media = "audio/wav" if audio_path.suffix.lower() == ".wav" else "audio/mpeg"
    return FileResponse(audio_path, media_type=media)


@app.get("/api/events", dependencies=[Depends(require_pin)])
def api_list_events(limit: int = Query(default=40, ge=5, le=200)) -> dict[str, Any]:
    return {"events": list_events(limit=limit)}


@app.post("/api/settings", dependencies=[Depends(require_pin)])
def api_update_settings(payload: SettingsUpdate) -> dict[str, Any]:
    data = payload.model_dump(exclude_none=True)
    for key, val in data.items():
        set_runtime_setting(key, val)
    log_event("Updated studio settings", source="settings")
    worker.wake()
    return {"ok": True}


@app.post("/api/youtube/secret", dependencies=[Depends(require_pin)])
async def api_upload_youtube_secret(file: UploadFile = File(...)) -> dict[str, Any]:
    raw = await file.read()
    try:
        save_client_secret(raw)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    log_event("Saved YouTube OAuth client_secret.json", source="youtube")
    return {"youtube": auth_status()}


@app.post("/api/youtube/connect", dependencies=[Depends(require_pin)])
def api_connect_youtube() -> dict[str, Any]:
    status = auth_status()
    if not status["client_secret_present"]:
        raise HTTPException(
            status_code=400,
            detail="Upload Google OAuth Desktop client_secret.json first.",
        )

    def _run_oauth():
        try:
            res = run_interactive_oauth()
            log_event(
                f"YouTube channel connected: {res.get('channel_title') or 'Authorized'}",
                source="youtube",
            )
            worker.wake()
        except Exception as exc:
            log_event(f"YouTube sign-in failed: {exc}", level="error", source="youtube")

    threading.Thread(target=_run_oauth, daemon=True).start()
    return {"started": True, "message": "Browser sign-in opened on host PC. Finish consent and refresh status."}


@app.post("/api/youtube/disconnect", dependencies=[Depends(require_pin)])
def api_disconnect_youtube() -> dict[str, Any]:
    disconnect_youtube()
    log_event("Disconnected YouTube account", source="youtube")
    return {"youtube": auth_status()}


# Mount frontend assets & SPA fallback
if FRONTEND_DIR.exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIR)), name="assets")


@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API route not found.")
    if FRONTEND_DIR.exists():
        candidate = (FRONTEND_DIR / full_path).resolve()
        if str(candidate).startswith(str(FRONTEND_DIR.resolve())) and candidate.is_file():
            return FileResponse(candidate)
        index = FRONTEND_DIR / "index.html"
        if index.is_file():
            return FileResponse(index)
    return JSONResponse({"message": "ConceptCast backend running. Frontend not built yet."})
