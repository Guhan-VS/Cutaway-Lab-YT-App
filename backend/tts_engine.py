"""Realistic neural TTS synthesis with Edge Neural, optional Gemini/ElevenLabs Studio voices,
consistent fallback, and YouTube broadcast loudness mastering via ffmpeg.
"""

from __future__ import annotations

import asyncio
import base64
import math
import subprocess
import time
import wave
from pathlib import Path
from typing import Any

import httpx

from backend.config import settings

# Verified live Edge Neural voices used as automatic realistic fallbacks (same gender/style priority)
REALISTIC_EDGE_FALLBACKS = [
    "en-US-AndrewNeural",
    "en-US-AvaNeural",
    "en-US-BrianNeural",
    "en-US-EmmaNeural",
]


def _fmt_vtt_ts(seconds: float) -> str:
    seconds = max(0.0, seconds)
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    ms = int(round((seconds - int(seconds)) * 1000))
    if ms >= 1000:
        secs += 1
        ms -= 1000
    return f"{hrs:02d}:{mins:02d}:{secs:02d}.{ms:03d}"


def _find_ffmpeg() -> str | None:
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def get_audio_duration(audio_path: Path, ffmpeg_exe: str | None = None) -> float:
    """Measure audio duration reliably using wave (for WAV) or ffmpeg probe."""
    if audio_path.suffix.lower() == ".wav":
        try:
            with wave.open(str(audio_path), "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                if rate > 0:
                    return frames / float(rate)
        except Exception:
            pass

    exe = ffmpeg_exe or _find_ffmpeg()
    if exe:
        try:
            proc = subprocess.run(
                [exe, "-i", str(audio_path)],
                capture_output=True,
                text=True,
                timeout=15,
            )
            for line in proc.stderr.splitlines():
                if "Duration:" in line:
                    part = line.split("Duration:", 1)[1].split(",", 1)[0].strip()
                    h, m, s = part.split(":")
                    return int(h) * 3600 + int(m) * 60 + float(s)
        except Exception:
            pass

    try:
        return max(2.5, audio_path.stat().st_size / 16000.0)
    except OSError:
        return 4.0


def _master_voice_audio(raw_path: Path, mastered_wav: Path, pad_tail: float = 0.4) -> Path:
    """Apply clean broadcast mastering for warm, consistent YouTube narration (-16 LUFS)."""
    exe = _find_ffmpeg()
    if not exe:
        return raw_path

    # High-pass to remove sub-bass rumble, subtle warmth/clarity EQ, loudnorm to YouTube -16 LUFS,
    # plus gentle breathing tail so scenes don't slam abruptly into each other.
    af = (
        "highpass=f=75,"
        "equalizer=f=180:width_type=o:width=1.2:g=1.5,"
        "equalizer=f=3200:width_type=o:width=1.5:g=1.2,"
        "loudnorm=I=-16:TP=-1.5:LRA=9,"
        f"apad=pad_dur={pad_tail:.2f}"
    )
    cmd = [
        exe,
        "-y",
        "-i", str(raw_path),
        "-af", af,
        "-ar", "44100",
        "-ac", "2",
        "-c:a", "pcm_s16le",
        str(mastered_wav),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if proc.returncode == 0 and mastered_wav.exists() and mastered_wav.stat().st_size > 1000:
        return mastered_wav
    return raw_path


def _split_caption_chunks(text: str, total_duration: float, max_words: int = 10) -> list[dict[str, Any]]:
    words = text.split()
    if not words:
        return []
    chunks = [" ".join(words[i : i + max_words]) for i in range(0, len(words), max_words)]
    total_chars = sum(max(1, len(c)) for c in chunks)
    timings: list[dict[str, Any]] = []
    cursor = 0.0
    for c in chunks:
        share = (max(1, len(c)) / total_chars) * total_duration
        timings.append({"start": cursor, "end": min(total_duration, cursor + share), "text": c})
        cursor += share
    return timings


async def _edge_synthesize_async(
    text: str,
    voice: str,
    out_mp3: Path,
    rate: str = "-4%",
) -> list[dict[str, Any]]:
    import edge_tts

    # Use a fresh temp file so failed attempts never leave a 0-byte final file behind
    communicate = edge_tts.Communicate(
        text=text,
        voice=voice,
        rate=rate,
        boundary="WordBoundary",
    )
    boundaries: list[dict[str, Any]] = []
    audio_chunks = 0

    with open(out_mp3, "wb") as f:
        async for chunk in communicate.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                data = chunk["data"]
                if data:
                    f.write(data)
                    audio_chunks += 1
            elif ctype == "SentenceBoundary":
                offset_s = float(chunk.get("offset", 0)) / 10_000_000.0
                dur_s = float(chunk.get("duration", 0)) / 10_000_000.0
                sentence = str(chunk.get("text", "")).strip()
                if sentence:
                    boundaries.append(
                        {"start": offset_s, "end": offset_s + max(0.3, dur_s), "text": sentence}
                    )
            elif ctype == "WordBoundary":
                offset_s = float(chunk.get("offset", 0)) / 10_000_000.0
                dur_s = float(chunk.get("duration", 0)) / 10_000_000.0
                word = str(chunk.get("text", "")).strip()
                if word:
                    boundaries.append(
                        {"start": offset_s, "end": offset_s + max(0.08, dur_s), "text": word, "kind": "word"}
                    )

    if audio_chunks == 0 or not out_mp3.exists() or out_mp3.stat().st_size < 1000:
        raise RuntimeError(f"Edge TTS returned empty audio stream for voice {voice}")
    return boundaries


def _normalize_cues(cues: list[dict[str, Any]], max_end: float | None = None) -> list[dict[str, Any]]:
    """Ensure captions are strictly sorted and non-overlapping."""
    cleaned = [
        {"start": max(0.0, float(c["start"])), "end": max(0.05, float(c["end"])), "text": str(c["text"]).strip()}
        for c in cues
        if str(c.get("text", "")).strip()
    ]
    cleaned.sort(key=lambda c: c["start"])
    for i in range(len(cleaned)):
        if cleaned[i]["end"] <= cleaned[i]["start"]:
            cleaned[i]["end"] = cleaned[i]["start"] + 0.25
        if i + 1 < len(cleaned) and cleaned[i]["end"] > cleaned[i + 1]["start"]:
            cleaned[i]["end"] = max(cleaned[i]["start"] + 0.1, cleaned[i + 1]["start"] - 0.01)
        if max_end is not None and cleaned[i]["end"] > max_end:
            cleaned[i]["end"] = max_end
    return cleaned


def _group_boundaries(boundaries: list[dict[str, Any]], original_text: str = "", max_words: int = 9) -> list[dict[str, Any]]:
    if not boundaries:
        return []
    words_only = [b for b in boundaries if b.get("kind") == "word"]
    if words_only:
        # Preserve original punctuation from narration text when matching WordBoundary tokens
        orig_tokens = original_text.split()
        use_orig = len(orig_tokens) == len(words_only)

        grouped: list[dict[str, Any]] = []
        buf: list[dict[str, Any]] = []
        for idx, wb in enumerate(words_only):
            tok = orig_tokens[idx] if use_orig else wb["text"]
            buf.append({"start": wb["start"], "end": wb["end"], "text": tok})
            ends_sentence = tok.endswith((".", "?", "!"))
            ends_clause = tok.endswith((",", ";", ":")) and len(buf) >= 4
            # Also split cleanly when there's a real speaking pause (> 0.32s)
            has_pause = (
                idx + 1 < len(words_only)
                and (words_only[idx + 1]["start"] - wb["end"]) >= 0.32
                and len(buf) >= 3
            )
            if ends_sentence or ends_clause or has_pause or len(buf) >= max_words:
                grouped.append(
                    {
                        "start": buf[0]["start"],
                        "end": buf[-1]["end"],
                        "text": " ".join(x["text"] for x in buf),
                    }
                )
                buf = []
        if buf:
            grouped.append(
                {
                    "start": buf[0]["start"],
                    "end": buf[-1]["end"],
                    "text": " ".join(x["text"] for x in buf),
                }
            )
        return _normalize_cues(grouped)

    sentences = [b for b in boundaries if b.get("kind") != "word"]
    out: list[dict[str, Any]] = []
    for s in sentences:
        words = s["text"].split()
        if len(words) <= 11:
            out.append({"start": s["start"], "end": s["end"], "text": s["text"]})
        else:
            dur = max(0.6, s["end"] - s["start"])
            chunks = [" ".join(words[i : i + max_words]) for i in range(0, len(words), max_words)]
            tot = sum(max(1, len(c)) for c in chunks)
            cur = s["start"]
            for c in chunks:
                share = (max(1, len(c)) / tot) * dur
                out.append({"start": cur, "end": cur + share, "text": c})
                cur += share
    return _normalize_cues(out)


def _try_edge_voice(text: str, voice: str, out_mp3: Path, attempts: int = 4) -> list[dict[str, Any]] | None:
    tmp_path = out_mp3.with_suffix(".tmp.mp3")
    for attempt in range(attempts):
        try:
            if tmp_path.exists():
                tmp_path.unlink()
            bounds = asyncio.run(_edge_synthesize_async(text, voice, tmp_path, rate="-4%"))
            if tmp_path.exists() and tmp_path.stat().st_size > 1000:
                tmp_path.replace(out_mp3)
                return bounds
        except Exception:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
            if attempt < attempts - 1:
                time.sleep(1.5 * (attempt + 1))
    return None


def _try_gemini_tts(text: str, voice_name: str, api_key: str, out_wav: Path) -> bool:
    """Synthesize expressive studio voice via Gemini 2.5 Flash TTS when API key is configured."""
    if not api_key.strip():
        return False
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key.strip())
        prompt = (
            "Read the following educational concept explainer narration in a warm, clear, "
            "natural, engaging human voice at a comfortable pace. Do not add extra words:\n\n"
            + text
        )
        resp = client.models.generate_content(
            model="gemini-2.5-flash-preview-tts",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(
                            voice_name=voice_name or "Charon"
                        )
                    )
                ),
            ),
        )
        part = resp.candidates[0].content.parts[0]
        raw = part.inline_data.data
        pcm = base64.b64decode(raw) if isinstance(raw, str) else bytes(raw)
        if len(pcm) < 2000:
            return False
        # Gemini TTS returns 24kHz 16-bit mono PCM
        with wave.open(str(out_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(24000)
            wf.writeframes(pcm)
        return out_wav.exists() and out_wav.stat().st_size > 2000
    except Exception:
        return False


def _try_elevenlabs_tts(text: str, api_key: str, voice_id: str, out_mp3: Path) -> bool:
    """Synthesize ultra-realistic voice via ElevenLabs API when ELEVENLABS_API_KEY is configured."""
    if not api_key.strip():
        return False
    try:
        vid = voice_id.strip() or settings.elevenlabs_voice_id
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{vid}"
        headers = {"xi-api-key": api_key.strip(), "Content-Type": "application/json"}
        body = {
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {"stability": 0.45, "similarity_boost": 0.78, "style": 0.25},
        }
        with httpx.Client(timeout=45.0) as client:
            resp = client.post(url, headers=headers, json=body)
            if resp.status_code == 200 and len(resp.content) > 2000:
                out_mp3.write_bytes(resp.content)
                return True
    except Exception:
        pass
    return False


def _pyttsx3_synthesize(text: str, out_wav: Path) -> bool:
    try:
        import pyttsx3

        engine = pyttsx3.init()
        engine.setProperty("rate", 162)
        engine.save_to_file(text, str(out_wav))
        engine.runAndWait()
        engine.stop()
        return out_wav.exists() and out_wav.stat().st_size > 1000
    except Exception:
        return False


def _write_silence_wav(out_wav: Path, duration: float, sample_rate: int = 24000) -> None:
    frames = max(1, int(duration * sample_rate))
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * frames)


def _runtime_keys() -> tuple[str, str]:
    try:
        from backend.database import get_runtime_settings

        rt = get_runtime_settings()
        gemini_key = str(rt.get("gemini_api_key") or settings.gemini_api_key or "").strip()
        el_key = str(rt.get("elevenlabs_api_key") or settings.elevenlabs_api_key or "").strip()
        return gemini_key, el_key
    except Exception:
        return settings.gemini_api_key, settings.elevenlabs_api_key


def synthesize_scene_audio(
    text: str,
    out_dir: Path,
    scene_id: int,
    voice: str | None = None,
    prefer_online: bool = True,
) -> dict[str, Any]:
    """Synthesize natural realistic narration for one scene with broadcast loudness mastering."""
    out_dir.mkdir(parents=True, exist_ok=True)
    voice_name = (voice or settings.default_voice).strip()
    clean_text = " ".join(text.split())
    mastered_wav = out_dir / f"scene_{scene_id:02d}_master.wav"
    gemini_key, el_key = _runtime_keys()

    # 1. Optional ElevenLabs ultra-realistic voice
    if prefer_online and voice_name.startswith("elevenlabs:") and el_key:
        raw_mp3 = out_dir / f"scene_{scene_id:02d}_el.mp3"
        vid = voice_name.split(":", 1)[1]
        if vid == "default":
            vid = settings.elevenlabs_voice_id
        if _try_elevenlabs_tts(clean_text, el_key, vid, raw_mp3):
            final_path = _master_voice_audio(raw_mp3, mastered_wav, pad_tail=0.4)
            duration = max(2.2, get_audio_duration(final_path))
            speech_dur = max(1.8, duration - 0.4)
            return {
                "audio_path": final_path,
                "duration": duration,
                "captions": _split_caption_chunks(clean_text, speech_dur),
                "source": f"elevenlabs:{vid[:8]}",
            }

    # 2. Optional Gemini Studio AI Voice
    if prefer_online and voice_name.startswith("gemini:") and gemini_key:
        raw_wav = out_dir / f"scene_{scene_id:02d}_gemini.wav"
        g_voice = voice_name.split(":", 1)[1] or "Charon"
        if _try_gemini_tts(clean_text, g_voice, gemini_key, raw_wav):
            final_path = _master_voice_audio(raw_wav, mastered_wav, pad_tail=0.4)
            duration = max(2.2, get_audio_duration(final_path))
            speech_dur = max(1.8, duration - 0.4)
            return {
                "audio_path": final_path,
                "duration": duration,
                "captions": _split_caption_chunks(clean_text, speech_dur),
                "source": f"gemini-tts:{g_voice}",
            }

    # 3. Primary zero-cost realistic voice: Microsoft Edge Neural TTS
    if prefer_online:
        target_edge = (
            voice_name
            if not voice_name.startswith(("gemini:", "elevenlabs:"))
            else settings.default_voice
        )
        # Prefer non-multilingual AndrewNeural over flaky multilingual alias
        if target_edge == "en-US-AndrewMultilingualNeural":
            target_edge = "en-US-AndrewNeural"

        candidates = [target_edge] + [v for v in REALISTIC_EDGE_FALLBACKS if v != target_edge]
        for candidate in candidates:
            mp3_path = out_dir / f"scene_{scene_id:02d}.mp3"
            bounds = _try_edge_voice(clean_text, candidate, mp3_path, attempts=4 if candidate == target_edge else 2)
            if bounds is not None and mp3_path.exists() and mp3_path.stat().st_size > 1000:
                speech_dur = max(1.8, get_audio_duration(mp3_path))
                final_path = _master_voice_audio(mp3_path, mastered_wav, pad_tail=0.4)
                duration = max(speech_dur, get_audio_duration(final_path))
                timings = _group_boundaries(bounds, original_text=clean_text) or _normalize_cues(
                    _split_caption_chunks(clean_text, speech_dur), max_end=speech_dur
                )
                word_times = [
                    {"start": float(b["start"]), "end": float(b["end"]), "text": str(b["text"])}
                    for b in bounds
                    if b.get("kind") == "word"
                ]
                return {
                    "audio_path": final_path,
                    "duration": duration,
                    "speech_duration": speech_dur,
                    "captions": _normalize_cues(timings, max_end=duration),
                    "words": word_times,
                    "source": f"edge-tts:{candidate}",
                }

    # 4. Offline-only fallback via Windows SAPI5 (pyttsx3)
    wav_path = out_dir / f"scene_{scene_id:02d}.wav"
    if _pyttsx3_synthesize(clean_text, wav_path):
        final_path = _master_voice_audio(wav_path, mastered_wav, pad_tail=0.35)
        duration = max(2.2, get_audio_duration(final_path))
        return {
            "audio_path": final_path,
            "duration": duration,
            "captions": _split_caption_chunks(clean_text, max(1.8, duration - 0.35)),
            "source": "pyttsx3:local",
        }

    # 5. Last-resort silence so headless offline tests still finish
    est_duration = max(3.5, math.ceil(len(clean_text.split()) / 2.4))
    _write_silence_wav(wav_path, est_duration)
    return {
        "audio_path": wav_path,
        "duration": est_duration,
        "captions": _split_caption_chunks(clean_text, est_duration),
        "source": "silent_placeholder",
    }


def build_webvtt(all_scene_captions: list[dict[str, Any]]) -> str:
    """Create a complete WebVTT subtitle file from scene-offset caption cues."""
    lines = ["WEBVTT", ""]
    idx = 1
    for cue in all_scene_captions:
        start = _fmt_vtt_ts(cue["start"])
        end = _fmt_vtt_ts(cue["end"])
        text = cue["text"].strip()
        if not text:
            continue
        lines.append(str(idx))
        lines.append(f"{start} --> {end}")
        lines.append(text)
        lines.append("")
        idx += 1
    return "\n".join(lines)
