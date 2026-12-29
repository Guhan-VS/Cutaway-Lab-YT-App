"""Build Science of Stupid + Curiosity Cutaway animated figure sample long videos and derived 9:16 Shorts."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.config import ensure_directories
from backend.database import create_topic, create_video_record, get_video, init_db, update_topic, update_video
from backend.video_builder import build_short_from_parent, build_video_for_topic


def build_pair(title: str, notes: str, category: str, template: str) -> None:
    topic = create_topic(
        {
            "title": title,
            "notes": notes,
            "category": category,
            "template": template,
            "format": "16x9",
            "theme": "slate_amber",
            "voice": "en-US-AndrewNeural",
            "target_seconds": 90,
            "privacy": "unlisted",
        }
    )
    vrec = create_video_record(topic, status="generating", stage_label="Building animated video", video_kind="long")
    update_topic(topic["id"], video_id=vrec["id"], status="generating")
    res = build_video_for_topic(
        topic,
        vrec["id"],
        online=True,
        progress_cb=lambda p, m: print(f"{template} [{p:3d}%] {m}", flush=True),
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
        stage_label="Ready for mobile review",
    )
    update_topic(topic["id"], status="completed")

    parent = get_video(vrec["id"])
    assert parent is not None
    cand = parent["storyboard"]["short_candidates"][0]
    srec = create_video_record(
        {
            "id": topic["id"],
            "title": cand["title"],
            "format": "9x16",
            "theme": "slate_amber",
            "voice": "en-US-AndrewNeural",
            "privacy": "unlisted",
            "template": template,
        },
        status="generating",
        stage_label="Slicing Short",
        video_kind="short",
        parent_video_id=vrec["id"],
    )
    sres = build_short_from_parent(
        parent,
        cand,
        srec["id"],
        progress_cb=lambda p, m: print(f"{template}-SHORT [{p:3d}%] {m}", flush=True),
    )
    update_video(
        srec["id"],
        title=sres["title"],
        description=sres["description"],
        tags=sres["tags"],
        duration_seconds=sres["duration_seconds"],
        file_path=sres["file_path"],
        thumbnail_path=sres["thumbnail_path"],
        storyboard=sres["storyboard"],
        captions_vtt=sres["captions_vtt"],
        script_source=sres["script_source"],
        voice_source=sres["voice_source"],
        progress=100,
        status="pending_review",
        stage_label="9:16 Short ready for review",
    )
    print(f"DONE {template}: LONG={vrec['id']} ({res['duration_seconds']}s, {res['voice_source']}) | SHORT={srec['id']} ({sres['duration_seconds']}s)")


def main() -> None:
    ensure_directories()
    init_db()
    build_pair(
        "SOS Animated: Why Jumping Off a Swing Ends Badly",
        "Slow-motion articulated figure swinging, releasing early, tipping center of mass, and smart landing fix.",
        "Science of Stupid",
        "science_of_fails",
    )
    build_pair(
        "What Happens Right Before Something Snaps",
        "Domino chain reaction, impact and recoil shockwave, stress curve, and expectation vs reality.",
        "Curiosity Cutaways",
        "cutaway_explainer",
    )


if __name__ == "__main__":
    main()
