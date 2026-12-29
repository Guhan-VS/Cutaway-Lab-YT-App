"""Smoke test for ConceptCast backend pipeline and FastAPI routes."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.config import ensure_directories
from backend.database import create_topic, get_video, init_db, list_topics, list_videos, create_video_record, update_video, update_topic
from backend.video_builder import build_video_for_topic


def main() -> None:
    ensure_directories()
    init_db()

    # Check if sample already exists
    existing = [t for t in list_topics() if t["title"] == "How Neural Networks Learn"]
    if existing and existing[0].get("video_id"):
        v = get_video(existing[0]["video_id"])
        if v and v.get("file_path") and Path(v["file_path"]).exists():
            print(f"Sample already exists: {v['id']} -> {v['file_path']} ({v['duration_seconds']}s)")
            return

    topic = create_topic(
        {
            "title": "How Neural Networks Learn",
            "notes": "Explain forward pass, loss curve, gradient descent equation, and feedback loop.",
            "category": "Machine Learning",
            "template": "math_science",
            "format": "16x9",
            "theme": "slate_amber",
            "voice": "en-US-AndrewNeural",
            "target_seconds": 60,
            "privacy": "unlisted",
        }
    )
    video_rec = create_video_record(topic, status="generating", stage_label="Test build")
    update_topic(topic["id"], video_id=video_rec["id"], status="generating")

    use_online = "--online" in sys.argv
    def progress(pct: int, msg: str) -> None:
        print(f"  [{pct:3d}%] {msg}")

    result = build_video_for_topic(
        topic=topic,
        video_id=video_rec["id"],
        online=use_online,
        progress_cb=progress,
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
    update_topic(topic["id"], status="completed")

    mp4 = Path(result["file_path"])
    thumb = Path(result["thumbnail_path"])
    assert mp4.exists() and mp4.stat().st_size > 20_000, f"MP4 missing or tiny: {mp4}"
    assert thumb.exists() and thumb.stat().st_size > 5_000, f"Thumbnail missing: {thumb}"
    print(f"SUCCESS: {mp4} ({mp4.stat().st_size // 1024} KB, {result['duration_seconds']}s)")
    print(f"THUMB:   {thumb} ({thumb.stat().st_size // 1024} KB)")
    print(f"VOICE:   {result['voice_source']} | SCRIPT: {result['script_source']}")
    print(f"VIDEOS:  {len(list_videos())}")


if __name__ == "__main__":
    main()
