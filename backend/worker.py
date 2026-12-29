"""Connectivity-aware background worker automating video generation and YouTube uploads."""

from __future__ import annotations

import threading
import time
import traceback
from pathlib import Path
from typing import Any

from backend.config import settings
from backend.connectivity import monitor
from backend.database import (
    create_video_record,
    get_runtime_settings,
    get_video,
    list_child_shorts,
    log_event,
    next_approved_video,
    next_queued_topic,
    reset_interrupted_jobs,
    update_topic,
    update_video,
)
from backend.video_builder import build_short_from_parent, build_video_for_topic
from backend.youtube_uploader import auth_status, upload_video_to_youtube


class StudioWorker:
    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_online_state: bool | None = None
        self._busy_label: str = "Idle"
        self._lock = threading.Lock()
        self._last_check_ts = 0.0

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        reset_interrupted_jobs()
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="ConceptCastWorker", daemon=True)
        self._thread.start()
        log_event("Background worker started (monitors internet automatically)", source="worker")

    def stop(self) -> None:
        self._stop_event.set()
        self._wake_event.set()
        if self._thread:
            self._thread.join(timeout=5)

    def wake(self) -> None:
        """Immediately wake the worker after a new topic, approval, or manual trigger."""
        self._wake_event.set()

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "running": bool(self._thread and self._thread.is_alive()),
                "busy_label": self._busy_label,
                "connectivity": monitor.snapshot(),
            }

    def _set_busy(self, label: str) -> None:
        with self._lock:
            self._busy_label = label

    def _get_pref(self, key: str, default: Any) -> Any:
        rt = get_runtime_settings()
        return rt.get(key, default)

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                now = time.monotonic()
                if now - self._last_check_ts >= settings.connectivity_check_interval or self._last_online_state is None:
                    online = monitor.check_now()
                    self._last_check_ts = now
                    if self._last_online_state is not None and online != self._last_online_state:
                        if online:
                            log_event("Internet connected. Resuming queued generation and uploads.", source="network")
                        else:
                            log_event("Internet offline. Pausing cloud uploads until connection returns.", level="warn", source="network")
                    self._last_online_state = online
                else:
                    online = monitor.is_online

                auto_gen = bool(self._get_pref("auto_generate_when_online", settings.auto_generate_when_online))
                auto_upload = bool(self._get_pref("auto_upload_approved_when_online", settings.auto_upload_approved_when_online))

                # Priority 1: Upload approved videos when internet is connected & YouTube is authorized
                did_work = False
                if online and auto_upload and auth_status().get("connected"):
                    approved = next_approved_video()
                    if approved:
                        did_work = True
                        self._handle_upload(approved)

                # Priority 2: Generate next queued topic when internet is connected (or manual trigger offline)
                if not did_work and online and auto_gen:
                    topic = next_queued_topic()
                    if topic:
                        did_work = True
                        self._handle_generate(topic, online=True)

                if not did_work:
                    self._set_busy("Idle" if online else "Waiting for internet connection")
            except Exception as exc:
                self._set_busy("Recovering from error")
                log_event(f"Worker loop error: {exc}", level="error", source="worker")

            self._wake_event.wait(timeout=settings.worker_poll_interval)
            self._wake_event.clear()

    def _handle_generate(self, topic: dict[str, Any], online: bool) -> None:
        self._set_busy(f"Generating: {topic['title']}")
        update_topic(topic["id"], status="generating", error_message="")
        video_rec = create_video_record(topic, status="generating", stage_label="Starting Short pipeline", video_kind="short")
        update_topic(topic["id"], video_id=video_rec["id"])
        log_event(f"Started generating '{topic['title']}'", source="generator", video_id=video_rec["id"], topic_id=topic["id"])

        rt = get_runtime_settings()
        api_key = rt.get("gemini_api_key") or settings.gemini_api_key

        def on_progress(pct: int, label: str) -> None:
            update_video(video_rec["id"], progress=pct, stage_label=label)

        try:
            result = build_video_for_topic(
                topic=topic,
                video_id=video_rec["id"],
                online=online,
                gemini_api_key=api_key,
                progress_cb=on_progress,
            )
            update_video(
                video_rec["id"],
                title=result["title"],
                description=result["description"],
                tags=result["tags"],
                duration_seconds=result["duration_seconds"],
                file_path=result["file_path"],
                thumbnail_path=result["thumbnail_path"],
                storyboard=result["storyboard"],
                captions_vtt=result["captions_vtt"],
                script_source=result["script_source"],
                voice_source=result["voice_source"],
                progress=100,
                status="pending_review",
                stage_label="Ready for review on mobile",
            )
            update_topic(topic["id"], status="completed", error_message="")
            log_event(
                f"Video ready for review: '{result['title']}' ({result['duration_seconds']:.1f}s)",
                source="generator",
                video_id=video_rec["id"],
                topic_id=topic["id"],
            )
        except Exception as exc:
            err = f"{exc}"
            traceback.print_exc()
            update_video(
                video_rec["id"],
                status="generation_failed",
                stage_label=f"Generation failed: {err[:160]}",
            )
            retries = int(topic.get("retry_count", 0)) + 1
            update_topic(
                topic["id"],
                status="failed" if retries >= 3 else "queued",
                retry_count=retries,
                error_message=err[:400],
            )
            log_event(
                f"Failed generating '{topic['title']}': {err[:200]}",
                level="error",
                source="generator",
                video_id=video_rec["id"],
                topic_id=topic["id"],
            )
        finally:
            self._set_busy("Idle")

    def _handle_upload(self, video: dict[str, Any]) -> None:
        self._set_busy(f"Uploading: {video['title']}")
        update_video(video["id"], status="uploading", progress=5, stage_label="Connecting to YouTube")
        log_event(f"Uploading approved video '{video['title']}' to YouTube", source="youtube", video_id=video["id"])

        def on_progress(pct: int, label: str) -> None:
            update_video(video["id"], progress=pct, stage_label=label)

        try:
            res = upload_video_to_youtube(
                video_path=Path(video["file_path"]),
                title=video["title"],
                description=video.get("description", ""),
                tags=video.get("tags", []),
                privacy_status=video.get("privacy", settings.default_privacy),
                thumbnail_path=Path(video["thumbnail_path"]) if video.get("thumbnail_path") else None,
                progress_cb=on_progress,
            )
            from backend.database import utc_now

            update_video(
                video["id"],
                status="published",
                progress=100,
                stage_label="Published to YouTube",
                youtube_video_id=res["youtube_video_id"],
                youtube_url=res["youtube_url"],
                upload_error="",
                published_at=utc_now(),
            )
            log_event(
                f"Published '{video['title']}' -> {res['youtube_url']}",
                source="youtube",
                video_id=video["id"],
            )
        except Exception as exc:
            err = f"{exc}"
            retries = int(video.get("upload_retries", 0)) + 1
            update_video(
                video["id"],
                status="upload_failed" if retries >= 3 else "approved",
                upload_error=err[:400],
                upload_retries=retries,
                stage_label=f"Upload retry pending ({retries}/3): {err[:120]}",
            )
            log_event(
                f"Upload failed for '{video['title']}': {err[:200]}",
                level="error",
                source="youtube",
                video_id=video["id"],
            )
        finally:
            self._set_busy("Idle")

    def trigger_generate_topic_now(self, topic: dict[str, Any]) -> None:
        """Run one topic immediately in a background thread (works online or with local fallback)."""
        online = monitor.check_now()
        t = threading.Thread(
            target=self._handle_generate,
            args=(topic, online),
            daemon=True,
        )
        t.start()

    def trigger_create_shorts(self, parent_video_id: str) -> list[str]:
        """Slice a completed long 16:9 video into native vertical 9:16 YouTube Shorts in the background."""
        parent = get_video(parent_video_id)
        if not parent:
            raise ValueError("Parent video not found.")
        sb = parent.get("storyboard") or {}
        candidates = list(sb.get("short_candidates") or [])
        if not candidates:
            # Auto-pick 2-scene middle slices if storyboard had no explicit short_candidates
            mid = [s for s in sb.get("scenes", []) if (s.get("figure") or {}).get("kind") not in ("title_card", "outro_card")]
            for i in range(0, len(mid) - 1, 2):
                slice_s = mid[i : i + 2]
                if len(slice_s) >= 2:
                    candidates.append(
                        {
                            "title": f"{slice_s[0].get('title', 'Highlight')} #shorts",
                            "hook": str(slice_s[0].get("narration", ""))[:120],
                            "scene_ids": [int(s["id"]) for s in slice_s],
                        }
                    )
        if not candidates:
            raise ValueError("Not enough scenes to slice into Shorts.")

        created_ids: list[str] = []
        created_records: list[tuple[dict[str, Any], dict[str, Any]]] = []
        for idx, spec in enumerate(candidates[:3], start=1):
            rec = create_video_record(
                {
                    "id": parent.get("topic_id"),
                    "title": spec.get("title") or f"{parent['title']} Short {idx} #shorts",
                    "format": "9x16",
                    "theme": parent.get("theme", "slate_amber"),
                    "voice": parent.get("voice", settings.default_voice),
                    "privacy": parent.get("privacy", "unlisted"),
                    "template": parent.get("template", "cutaway_explainer"),
                },
                status="generating",
                stage_label="Queued for 9:16 Short render",
                video_kind="short",
                parent_video_id=parent_video_id,
            )
            created_ids.append(rec["id"])
            created_records.append((rec, spec))

        def _run_shorts_job() -> None:
            self._set_busy(f"Slicing Shorts: {parent['title']}")
            for rec, spec in created_records:
                try:
                    def on_prog(pct: int, label: str, _vid=rec["id"]) -> None:
                        update_video(_vid, progress=pct, stage_label=label)

                    res = build_short_from_parent(
                        parent_video=parent,
                        short_spec=spec,
                        short_video_id=rec["id"],
                        progress_cb=on_prog,
                    )
                    update_video(
                        rec["id"],
                        title=res["title"],
                        description=res["description"],
                        tags=res["tags"],
                        duration_seconds=res["duration_seconds"],
                        file_path=res["file_path"],
                        thumbnail_path=res["thumbnail_path"],
                        storyboard=res["storyboard"],
                        captions_vtt=res["captions_vtt"],
                        script_source=res["script_source"],
                        voice_source=res["voice_source"],
                        progress=100,
                        status="pending_review",
                        stage_label="9:16 Short ready for review",
                    )
                    log_event(
                        f"Created 9:16 Short: '{res['title']}' ({res['duration_seconds']:.1f}s)",
                        source="shorts",
                        video_id=rec["id"],
                    )
                except Exception as exc:
                    update_video(
                        rec["id"],
                        status="generation_failed",
                        stage_label=f"Short failed: {str(exc)[:140]}",
                    )
                    log_event(f"Short render failed: {exc}", level="error", source="shorts", video_id=rec["id"])
            self._set_busy("Idle")

        threading.Thread(target=_run_shorts_job, daemon=True).start()
        return created_ids


worker = StudioWorker()
