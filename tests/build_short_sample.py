"""Generate a fresh native 9:16 Shorts-only Cutaway Lab video (< 60s) with realistic voice."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.config import ensure_directories
from backend.database import create_topic, create_video_record, init_db, update_topic, update_video
from backend.video_builder import build_video_for_topic


def main() -> None:
    ensure_directories()
    init_db()
    topic = create_topic(
        {
            "title": "What Happens Right Before a Bone Snaps",
            "notes": "Fast punchy 9:16 Short showing macro zoom dive, layered compression cutaway, and slow-mo snap.",
            "category": "Curiosity Cutaways",
            "template": "cutaway_explainer",
            "format": "9x16",
            "theme": "slate_amber",
            "voice": "en-US-AndrewNeural",
            "target_seconds": 45,
            "privacy": "unlisted",
        }
    )
    vrec = create_video_record(topic, status="generating", stage_label="Building 9:16 Short", video_kind="short")
    update_topic(topic["id"], video_id=vrec["id"], status="generating")
    res = build_video_for_topic(
        topic,
        vrec["id"],
        online=True,
        progress_cb=lambda p, m: print(f"SHORT [{p:3d}%] {m}", flush=True),
    )
    update_video(
        vrec["id"],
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
    update_topic(topic["id"], status="completed")
    print(f"DONE_SHORT={vrec['id']} | DUR={res['duration_seconds']}s | TITLE={res['title']} | VOICE={res['voice_source']}")


if __name__ == "__main__":
    main()
