"""End-to-end video builder: animated figures + synced voiceover + captions -> MP4."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

from PIL import Image

from backend.config import VIDEOS_DIR, settings
from backend.figure_renderer import render_scene_frame, render_thumbnail
from backend.script_gen import Storyboard, generate_storyboard
from backend.tts_engine import build_webvtt, get_audio_duration, synthesize_scene_audio


ProgressCallback = Callable[[int, str], None]


def get_ffmpeg_exe() -> str:
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def _dimensions(video_format: str) -> tuple[int, int]:
    if video_format == "9x16":
        return 720, 1280
    return 1280, 720


_STOPWORDS = {
    "the", "and", "for", "with", "from", "into", "that", "this", "your", "each",
    "over", "time", "step", "how", "what", "when", "then", "also", "more", "most",
    "about", "every", "makes", "make", "core", "data", "using", "used", "will",
}


def _word_tokens(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", str(text).lower()) if len(w) >= 3 and w not in _STOPWORDS]


def _token_matches(kw: str, spoken: str) -> bool:
    if kw == spoken:
        return True
    # Simple stem match so "weighted" matches "weights", "prediction" matches "predict", "backprop" matches "backward"
    prefix_len = min(5, len(kw), len(spoken))
    if prefix_len >= 4 and kw[:prefix_len] == spoken[:prefix_len]:
        return True
    if kw.startswith("back") and (spoken.startswith("back") or spoken.startswith("prop")):
        return True
    return False


def _build_sync_knots(
    scene: dict[str, Any],
    words: list[dict[str, Any]],
    speech_duration: float,
) -> list[tuple[float, float]]:
    """Map real spoken word timestamps (local_t) -> figure reveal progress (0.0..1.0)."""
    fig = scene.get("figure") or {}
    kind = str(fig.get("kind", "key_points")).lower()
    items = fig.get("items") or []
    n = len(items)
    end_t = max(1.8, speech_duration * 0.92)

    if kind.startswith(("animated_", "cutaway_")):
        # Smooth continuous 0->1 timeline across the full narration for character & cutaway animation
        return [(0.0, 0.0), (max(1.5, speech_duration), 1.0)]

    if kind in ("title_card", "chart_line") or n < 2 or not words:
        return [(0.0, 0.0), (max(1.8, speech_duration * 0.78), 1.0)]

    spoken_tokens = [(float(w["start"]), _word_tokens(w["text"])) for w in words]
    anchors: list[float | None] = [None] * n
    min_t = 0.0

    for i, item in enumerate(items):
        kws = _word_tokens(f"{item.get('label', '')} {item.get('detail', '')}")
        matched_t: float | None = None
        for wt, wtoks in spoken_tokens:
            if wt < min_t:
                continue
            if any(_token_matches(kw, st) for kw in kws for st in wtoks):
                matched_t = wt
                break
        if matched_t is not None:
            # Lead slightly ahead of the spoken keyword so the box is already visible as it is named
            anchors[i] = max(0.05, matched_t - 0.32)
            min_t = matched_t + 0.25

    # Fill missing anchors linearly between matched neighbors (or start/end)
    known = [(i, t) for i, t in enumerate(anchors) if t is not None]
    if not known:
        return [(0.0, 0.0), (end_t, 1.0)]

    filled: list[float] = [0.0] * n
    for i in range(n):
        if anchors[i] is not None:
            filled[i] = float(anchors[i])  # type: ignore[arg-type]
        else:
            prev_k = [k for k in known if k[0] < i]
            next_k = [k for k in known if k[0] > i]
            if prev_k and next_k:
                pi, pt = prev_k[-1]
                ni, nt = next_k[0]
                filled[i] = pt + (nt - pt) * ((i - pi) / (ni - pi))
            elif prev_k:
                pi, pt = prev_k[-1]
                filled[i] = min(end_t, pt + max(0.6, (end_t - pt) * ((i - pi) / max(1, n - pi))))
            else:
                ni, nt = next_k[0]
                filled[i] = max(0.0, nt * (i / max(1, ni)))

    # Match the exact start_t thresholds used by figure_renderer: i / (n + 0.5)
    denom = float(n + 0.5)
    knots: list[tuple[float, float]] = [(0.0, 0.0)]
    last_t = 0.0
    for i, t_val in enumerate(filled):
        tv = max(last_t + 0.08, t_val)
        knots.append((tv, i / denom))
        last_t = tv
    final_t = max(last_t + 0.35, min(speech_duration, last_t + 0.9))
    knots.append((final_t, 1.0))
    return knots


def _eval_sync_progress(knots: list[tuple[float, float]], local_t: float) -> float:
    if local_t <= knots[0][0]:
        return knots[0][1]
    if local_t >= knots[-1][0]:
        return knots[-1][1]
    for (t0, p0), (t1, p1) in zip(knots, knots[1:]):
        if t0 <= local_t <= t1:
            span = max(0.001, t1 - t0)
            return p0 + (p1 - p0) * ((local_t - t0) / span)
    return 1.0


def _active_caption(captions: list[dict[str, Any]], local_t: float) -> str:
    """Return the exact caption cue active at local_t with zero lingering overlap."""
    for cue in captions:
        if cue["start"] <= local_t <= cue["end"]:
            return cue["text"]
    return ""


def _render_scene_mp4(
    ffmpeg_exe: str,
    scene: dict[str, Any],
    scene_index: int,
    scene_total: int,
    width: int,
    height: int,
    fps: int,
    theme_id: str,
    audio_path: Path,
    duration: float,
    speech_duration: float,
    captions: list[dict[str, Any]],
    words: list[dict[str, Any]],
    global_start: float,
    total_duration: float,
    out_mp4: Path,
) -> None:
    """Pipe word-synced animated figure frames straight into ffmpeg H.264/AAC encoder."""
    total_frames = max(int(round(duration * fps)), fps)
    knots = _build_sync_knots(scene, words, speech_duration)
    cmd = [
        ffmpeg_exe,
        "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{width}x{height}",
        "-r", str(fps),
        "-i", "-",
        "-i", str(audio_path),
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "128k",
        "-ar", "44100",
        "-ac", "2",
        "-shortest",
        "-movflags", "+faststart",
        str(out_mp4),
    ]

    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    assert proc.stdin is not None

    prev_frame_bytes: bytes | None = None
    last_reveal_bucket = -1
    last_caption = None
    last_prog_bucket = -1

    is_animated_char = str((scene.get("figure") or {}).get("kind", "")).lower().startswith(("animated_", "cutaway_", "roblox_"))
    try:
        for frame_i in range(total_frames):
            local_t = frame_i / float(fps)
            reveal_raw = _eval_sync_progress(knots, local_t)
            # True 24fps continuous motion for animated physics characters
            reveal_bucket = int(round(reveal_raw * (240 if is_animated_char else 60)))
            caption = _active_caption(captions, local_t)
            global_prog = (global_start + local_t) / max(0.1, total_duration)
            prog_bucket = int(round(global_prog * 200))

            if (
                prev_frame_bytes is None
                or reveal_bucket != last_reveal_bucket
                or caption != last_caption
                or prog_bucket != last_prog_bucket
            ):
                img = render_scene_frame(
                    scene=scene,
                    scene_index=scene_index,
                    scene_total=scene_total,
                    width=width,
                    height=height,
                    theme_id=theme_id,
                    reveal_progress=reveal_bucket / (240.0 if is_animated_char else 60.0),
                    global_progress=global_prog,
                    caption_text=caption,
                )
                prev_frame_bytes = img.tobytes()
                last_reveal_bucket = reveal_bucket
                last_caption = caption
                last_prog_bucket = prog_bucket

            proc.stdin.write(prev_frame_bytes)
        proc.stdin.close()
    except BrokenPipeError:
        pass

    stderr = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
    code = proc.wait()
    if code != 0:
        raise RuntimeError(f"ffmpeg scene encode failed (code {code}): {stderr[-800:]}")


def _concat_mp4s(ffmpeg_exe: str, clip_paths: list[Path], out_mp4: Path, work_dir: Path) -> None:
    list_file = work_dir / "concat.txt"
    lines = []
    for p in clip_paths:
        escaped = str(p.resolve()).replace("'", "'\\''")
        lines.append(f"file '{escaped}'")
    list_file.write_text("\n".join(lines), encoding="utf-8")

    cmd = [
        ffmpeg_exe,
        "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(list_file),
        "-c", "copy",
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg concat failed: {proc.stderr[-800:]}")


def build_video_for_topic(
    topic: dict[str, Any],
    video_id: str,
    online: bool = True,
    gemini_api_key: str | None = None,
    progress_cb: ProgressCallback | None = None,
) -> dict[str, Any]:
    """Generate storyboard, voiceover, animated figures, thumbnail, and final MP4."""

    def report(pct: int, label: str) -> None:
        if progress_cb:
            progress_cb(pct, label)

    work_dir = VIDEOS_DIR / video_id
    clips_dir = work_dir / "clips"
    audio_dir = work_dir / "audio"
    work_dir.mkdir(parents=True, exist_ok=True)
    clips_dir.mkdir(parents=True, exist_ok=True)
    audio_dir.mkdir(parents=True, exist_ok=True)

    video_format = "9x16"  # Shorts-only vertical 9:16 (720x1280)
    theme_id = topic.get("theme") or settings.default_theme
    voice = topic.get("voice") or settings.default_voice
    width, height = _dimensions(video_format)
    fps = int(settings.default_fps)
    ffmpeg_exe = get_ffmpeg_exe()

    report(8, "Writing concept script and figure storyboard")
    storyboard: Storyboard = generate_storyboard(
        topic_title=topic["title"],
        notes=topic.get("notes", ""),
        category=topic.get("category", "General"),
        template=topic.get("template", "explainer"),
        target_seconds=int(topic.get("target_seconds", 60)),
        video_format=video_format,
        api_key_override=gemini_api_key,
    )

    storyboard_dict = storyboard.model_dump()
    (work_dir / "storyboard.json").write_text(
        json.dumps(storyboard_dict, indent=2), encoding="utf-8"
    )

    scenes = storyboard_dict["scenes"]
    total_scenes = len(scenes)
    audio_results: list[dict[str, Any]] = []
    voice_sources: set[str] = set()

    for idx, scene in enumerate(scenes, start=1):
        pct = 15 + int((idx - 1) / max(1, total_scenes) * 28)
        report(pct, f"Generating voiceover ({idx}/{total_scenes})")
        res = synthesize_scene_audio(
            text=scene["narration"],
            out_dir=audio_dir,
            scene_id=idx,
            voice=voice,
            prefer_online=online,
        )
        # Mastered audio already includes a clean 0.4s breathing tail between scenes
        res["padded_duration"] = float(res["duration"])
        audio_results.append(res)
        voice_sources.add(res["source"])

    total_duration = sum(r["padded_duration"] for r in audio_results)

    # Save exact audio metadata so Long -> 9:16 Shorts slicing reuses mastered neural voice instantaneously
    audio_meta = []
    for scene, ares in zip(scenes, audio_results):
        audio_meta.append(
            {
                "scene_id": scene["id"],
                "audio_path": str(ares["audio_path"]),
                "duration": float(ares["duration"]),
                "speech_duration": float(ares.get("speech_duration", ares["duration"])),
                "captions": ares["captions"],
                "words": list(ares.get("words", [])),
                "source": ares["source"],
            }
        )
    (work_dir / "audio_manifest.json").write_text(json.dumps(audio_meta, indent=2), encoding="utf-8")

    # Offset captions globally for WebVTT
    global_captions: list[dict[str, Any]] = []
    clip_paths: list[Path] = []
    cursor = 0.0

    for idx, (scene, ares) in enumerate(zip(scenes, audio_results), start=1):
        pct = 45 + int((idx - 1) / max(1, total_scenes) * 42)
        report(pct, f"Animating figure scene ({idx}/{total_scenes})")

        for c in ares["captions"]:
            global_captions.append(
                {
                    "start": cursor + c["start"],
                    "end": cursor + c["end"],
                    "text": c["text"],
                }
            )

        out_clip = clips_dir / f"scene_{idx:02d}.mp4"
        _render_scene_mp4(
            ffmpeg_exe=ffmpeg_exe,
            scene=scene,
            scene_index=idx,
            scene_total=total_scenes,
            width=width,
            height=height,
            fps=fps,
            theme_id=theme_id,
            audio_path=ares["audio_path"],
            duration=ares["duration"],
            speech_duration=float(ares.get("speech_duration", ares["duration"])),
            captions=ares["captions"],
            words=list(ares.get("words", [])),
            global_start=cursor,
            total_duration=total_duration,
            out_mp4=out_clip,
        )
        clip_paths.append(out_clip)
        # Advance by exact encoded clip duration to eliminate cumulative drift across scenes
        actual_clip_dur = get_audio_duration(out_clip, ffmpeg_exe=ffmpeg_exe)
        cursor += actual_clip_dur if actual_clip_dur > 0.5 else ares["duration"]

    report(90, "Stitching video scenes and captions")
    final_mp4 = work_dir / "video.mp4"
    _concat_mp4s(ffmpeg_exe, clip_paths, final_mp4, work_dir)

    vtt_text = build_webvtt(global_captions)
    (work_dir / "captions.vtt").write_text(vtt_text, encoding="utf-8")

    report(95, "Rendering YouTube thumbnail")
    thumb_path = work_dir / "thumbnail.png"
    first_sub = scenes[0]["figure"].get("subtitle", "") if scenes else ""
    render_thumbnail(
        title=storyboard.title,
        subtitle=first_sub,
        category=topic.get("category", "Concept"),
        theme_id=theme_id,
        out_path=thumb_path,
    )

    # Clean up intermediate scene clips, WAV/MP3 files, and concat list to avoid disk bloat
    for temp_dir in (clips_dir, audio_dir):
        shutil.rmtree(temp_dir, ignore_errors=True)
    concat_file = work_dir / "concat.txt"
    if concat_file.exists():
        concat_file.unlink(missing_ok=True)

    report(100, "Ready for mobile review")
    return {
        "title": storyboard.title,
        "description": storyboard.description,
        "tags": storyboard.tags,
        "duration_seconds": round(cursor, 2),
        "file_path": str(final_mp4),
        "thumbnail_path": str(thumb_path),
        "storyboard": storyboard_dict,
        "captions_vtt": vtt_text,
        "script_source": storyboard.source,
        "voice_source": ", ".join(sorted(voice_sources)),
    }


def build_short_from_parent(
    parent_video: dict[str, Any],
    short_spec: dict[str, Any],
    short_video_id: str,
    progress_cb: ProgressCallback | None = None,
) -> dict[str, Any]:
    """Re-render selected scenes from a finished 16:9 long video into a native vertical 9:16 YouTube Short."""

    def report(pct: int, label: str) -> None:
        if progress_cb:
            progress_cb(pct, label)

    parent_dir = VIDEOS_DIR / parent_video["id"]
    manifest_file = parent_dir / "audio_manifest.json"
    if not manifest_file.exists():
        raise FileNotFoundError("Parent video audio manifest missing; regenerate the long video first.")

    audio_manifest = {int(a["scene_id"]): a for a in json.loads(manifest_file.read_text(encoding="utf-8"))}
    storyboard = parent_video.get("storyboard") or {}
    all_scenes = {int(s["id"]): s for s in storyboard.get("scenes", [])}
    selected_ids = [int(i) for i in short_spec.get("scene_ids", []) if int(i) in all_scenes and int(i) in audio_manifest]
    if not selected_ids:
        raise ValueError("No valid scenes selected for this Short.")

    work_dir = VIDEOS_DIR / short_video_id
    clips_dir = work_dir / "clips"
    work_dir.mkdir(parents=True, exist_ok=True)
    clips_dir.mkdir(parents=True, exist_ok=True)

    width, height = _dimensions("9x16")
    fps = int(settings.default_fps)
    theme_id = parent_video.get("theme") or settings.default_theme
    ffmpeg_exe = get_ffmpeg_exe()

    selected_scenes = [all_scenes[sid] for sid in selected_ids]
    selected_audio = [audio_manifest[sid] for sid in selected_ids]
    total_duration = sum(float(a["duration"]) for a in selected_audio)

    global_captions: list[dict[str, Any]] = []
    clip_paths: list[Path] = []
    cursor = 0.0
    total_n = len(selected_scenes)

    for idx, (scene, ares) in enumerate(zip(selected_scenes, selected_audio), start=1):
        pct = 15 + int((idx - 1) / max(1, total_n) * 70)
        report(pct, f"Rendering vertical Short scene ({idx}/{total_n})")

        for c in ares["captions"]:
            global_captions.append(
                {
                    "start": cursor + float(c["start"]),
                    "end": cursor + float(c["end"]),
                    "text": c["text"],
                }
            )

        out_clip = clips_dir / f"short_scene_{idx:02d}.mp4"
        _render_scene_mp4(
            ffmpeg_exe=ffmpeg_exe,
            scene=scene,
            scene_index=idx,
            scene_total=total_n,
            width=width,
            height=height,
            fps=fps,
            theme_id=theme_id,
            audio_path=Path(ares["audio_path"]),
            duration=float(ares["duration"]),
            speech_duration=float(ares.get("speech_duration", ares["duration"])),
            captions=ares["captions"],
            words=list(ares.get("words", [])),
            global_start=cursor,
            total_duration=total_duration,
            out_mp4=out_clip,
        )
        clip_paths.append(out_clip)
        actual_dur = get_audio_duration(out_clip, ffmpeg_exe=ffmpeg_exe)
        cursor += actual_dur if actual_dur > 0.5 else float(ares["duration"])

    report(90, "Stitching 9:16 YouTube Short")
    final_mp4 = work_dir / "video.mp4"
    _concat_mp4s(ffmpeg_exe, clip_paths, final_mp4, work_dir)

    vtt_text = build_webvtt(global_captions)
    (work_dir / "captions.vtt").write_text(vtt_text, encoding="utf-8")

    short_title = str(short_spec.get("title") or f"{parent_video['title']} #shorts")[:95]
    if "#shorts" not in short_title.lower() and len(short_title) <= 87:
        short_title = f"{short_title} #shorts"

    thumb_path = work_dir / "thumbnail.png"
    render_thumbnail(
        title=short_title.replace("#shorts", "").strip(),
        subtitle=str(short_spec.get("hook") or f"Clipped from: {parent_video['title']}")[:90],
        category="YOUTUBE SHORT",
        theme_id=theme_id,
        out_path=thumb_path,
    )

    short_sb = {
        "title": short_title,
        "description": (
            f"{short_title}\n\n"
            f"Clipped from the full explainer: {parent_video['title']}\n\n"
            "#shorts #science #explainer"
        ),
        "tags": list(set((parent_video.get("tags") or []) + ["shorts", "youtubeshorts"]))[:15],
        "hook": short_spec.get("hook", ""),
        "scenes": selected_scenes,
        "short_candidates": [],
        "source": parent_video.get("script_source", "derived_short"),
    }
    (work_dir / "storyboard.json").write_text(json.dumps(short_sb, indent=2), encoding="utf-8")

    report(100, "9:16 Short ready for mobile review")
    return {
        "title": short_title,
        "description": short_sb["description"],
        "tags": short_sb["tags"],
        "duration_seconds": round(cursor, 2),
        "file_path": str(final_mp4),
        "thumbnail_path": str(thumb_path),
        "storyboard": short_sb,
        "captions_vtt": vtt_text,
        "script_source": short_sb["source"],
        "voice_source": parent_video.get("voice_source", ""),
    }
