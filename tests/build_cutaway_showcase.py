"""Build the upgraded cinematic Cutaway Lab showcase long video + derived 9:16 Short."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.config import ensure_directories
from backend.database import create_topic, create_video_record, get_video, init_db, update_topic, update_video
from backend.video_builder import build_short_from_parent, build_video_for_topic


def main() -> None:
    ensure_directories()
    init_db()
    topic = create_topic(
        {
            "title": "What Actually Happens Right Before a Bone or Beam Snaps",
            "notes": "Cinematic cutaway zoom dive, layered compression cutaway, pulsing pressure spike with ECG, and slow-mo fracture snap.",
            "category": "Curiosity Cutaways",
            "template": "cutaway_explainer",
            "format": "16x9",
            "theme": "slate_amber",
            "voice": "en-US-AndrewNeural",
            "target_seconds": 90,
            "privacy": "unlisted",
        }
    )
    vrec = create_video_record(topic, status="generating", stage_label="Building Cutaway Lab showcase", video_kind="long")
    update_topic(topic["id"], video_id=vrec["id"], status="generating")
    res = build_video_for_topic(
        topic, vrec["id"], online=True,
        progress_cb=lambda p, m: print(f"CUTAWAY [{p:3d}%] {m}", flush=True),
    )
    update_video(
        vrec["id"],
        title=res["title"], description=res["description"], tags=res["tags"],
        duration_seconds=res["duration_seconds"], file_path=res["file_path"],
        thumbnail_path=res["thumbnail_path"], storyboard=res["storyboard"],
        captions_vtt=res["captions_vtt"], script_source=res["script_source"],
        voice_source=res["voice_source"], progress=100, status="pending_review",
        stage_label="Ready for mobile review",
    )
    update_topic(topic["id"], status="completed")

    parent = get_video(vrec["id"])
    assert parent is not None
    # Slice the dramatic Cross-Section Cutaway + Slow-Mo Fracture & Snap into a killer 9:16 Short!
    short_spec = {
        "title": "Inside the Exact Moment It Snaps #shorts",
        "hook": "Watch compression heat up the core until it fractures in slow motion.",
        "scene_ids": [3, 5],
    }
    srec = create_video_record(
        {
            "id": topic["id"], "title": short_spec["title"], "format": "9x16",
            "theme": "slate_amber", "voice": "en-US-AndrewNeural", "privacy": "unlisted",
            "template": "cutaway_explainer",
        },
        status="generating", stage_label="Slicing cinematic Short",
        video_kind="short", parent_video_id=vrec["id"],
    )
    sres = build_short_from_parent(
        parent, short_spec, srec["id"],
        progress_cb=lambda p, m: print(f"SHORT [{p:3d}%] {m}", flush=True),
    )
    update_video(
        srec["id"],
        title=sres["title"], description=sres["description"], tags=sres["tags"],
        duration_seconds=sres["duration_seconds"], file_path=sres["file_path"],
        thumbnail_path=sres["thumbnail_path"], storyboard=sres["storyboard"],
        captions_vtt=sres["captions_vtt"], script_source=sres["script_source"],
        voice_source=sres["voice_source"], progress=100, status="pending_review",
        stage_label="9:16 Short ready for review",
    )
    print(f"DONE LONG={vrec['id']} ({res['duration_seconds']}s, {res['voice_source']}) | SHORT={srec['id']} ({sres['duration_seconds']}s)")


if __name__ == "__main__":
    main()
