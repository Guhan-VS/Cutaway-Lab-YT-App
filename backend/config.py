"""Application settings and path helpers for ConceptCast Studio."""

from __future__ import annotations

import socket
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
VIDEOS_DIR = DATA_DIR / "videos"
SECRETS_DIR = DATA_DIR / "secrets"
FRONTEND_DIR = BASE_DIR / "frontend"
DB_PATH = DATA_DIR / "studio.db"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    studio_pin: str = ""

    default_format: str = "9x16"  # Shorts-only vertical 9:16 (720x1280)
    default_voice: str = "en-US-AndrewNeural"
    default_privacy: str = "unlisted"  # "unlisted", "private", "public"
    default_fps: int = 24
    default_theme: str = "slate_amber"

    elevenlabs_api_key: str = ""
    elevenlabs_voice_id: str = "JBFqnCBsd6RMkjVDRZzb"  # George (warm narrator)

    host: str = "0.0.0.0"
    port: int = 8000

    connectivity_check_interval: int = 15
    worker_poll_interval: int = 10
    auto_generate_when_online: bool = True
    auto_upload_approved_when_online: bool = True

    youtube_client_secret_path: str = "data/secrets/client_secret.json"
    youtube_token_path: str = "data/secrets/youtube_token.json"
    youtube_category_id: str = "27"  # Education

    def resolved_client_secret_path(self) -> Path:
        p = Path(self.youtube_client_secret_path)
        return p if p.is_absolute() else (BASE_DIR / p)

    def resolved_token_path(self) -> Path:
        p = Path(self.youtube_token_path)
        return p if p.is_absolute() else (BASE_DIR / p)


settings = Settings()

VOICE_OPTIONS = [
    {"id": "en-US-AndrewNeural", "label": "Andrew (US, warm & authentic narrator)"},
    {"id": "en-US-AvaNeural", "label": "Ava (US, expressive & friendly)"},
    {"id": "en-US-BrianNeural", "label": "Brian (US, calm conversational)"},
    {"id": "en-US-EmmaNeural", "label": "Emma (US, clear & cheerful explainer)"},
    {"id": "en-US-ChristopherNeural", "label": "Christopher (US, documentary authority)"},
    {"id": "en-US-AriaNeural", "label": "Aria (US, confident presenter)"},
    {"id": "en-GB-OliverNeural", "label": "Oliver (UK, warm & clear)"},
    {"id": "en-GB-HollieNeural", "label": "Hollie (UK, friendly explainer)"},
    {"id": "en-IN-NeerjaExpressiveNeural", "label": "Neerja Expressive (India, lively English)"},
    {"id": "en-IN-PrabhatNeural", "label": "Prabhat (India, clear English)"},
    {"id": "gemini:Charon", "label": "Gemini Charon (Studio AI, requires Gemini key)"},
    {"id": "gemini:Kore", "label": "Gemini Kore (Studio AI, requires Gemini key)"},
    {"id": "elevenlabs:default", "label": "ElevenLabs (Ultra-real, requires ElevenLabs key)"},
]

VISUAL_THEMES = {
    "slate_amber": {
        "label": "Slate & Amber",
        "bg": "#11161D",
        "surface": "#1A222C",
        "border": "#2C3948",
        "ink": "#F3F5F7",
        "muted": "#A3B1C2",
        "accent": "#E8A23A",
        "accent2": "#4FA8A0",
        "accent3": "#D96B52",
        "caption_bg": "#0B0F14",
    },
    "paper_ink": {
        "label": "Editorial Paper",
        "bg": "#F7F3EB",
        "surface": "#FFFFFF",
        "border": "#DDD5C7",
        "ink": "#1C1A17",
        "muted": "#5E584E",
        "accent": "#C24E2C",
        "accent2": "#25635F",
        "accent3": "#3E5F8A",
        "caption_bg": "#1C1A17",
    },
    "chalk_teal": {
        "label": "Studio Chalkboard",
        "bg": "#13211E",
        "surface": "#1B2E2A",
        "border": "#2F4C46",
        "ink": "#F1F5F2",
        "muted": "#A6BEB7",
        "accent": "#E2B15B",
        "accent2": "#66C2A5",
        "accent3": "#E07A5F",
        "caption_bg": "#0D1715",
    },
}

VIDEO_TEMPLATES = [
    {
        "id": "roblox_explainer",
        "label": "Roblox-Style Concept Explainer",
        "description": "Original blocky obby avatars, studded physics ramps, and sandbox sims explaining real-world concepts",
    },
    {
        "id": "cutaway_explainer",
        "label": "Curiosity Cutaway",
        "description": "What-if curiosity hook, 3D-shaded cross-sections, slow-mo stress snaps, twist payoff",
    },
    {
        "id": "anime_breakdown",
        "label": "Anime Explained",
        "description": "Power systems, move mechanics, energy cycles, strategy flowcharts, real physics behind anime",
    },
    {
        "id": "science_of_fails",
        "label": "Science of Stupid",
        "description": "Physics behind everyday fails: forces, trajectory arcs, momentum, wrong vs right split",
    },
    {
        "id": "explainer",
        "label": "General Concept Explainer",
        "description": "Balanced mix of diagrams, charts, steps, and summary",
    },
]


def ensure_directories() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    SECRETS_DIR.mkdir(parents=True, exist_ok=True)
    (VIDEOS_DIR / ".gitkeep").touch(exist_ok=True)
    (SECRETS_DIR / ".gitkeep").touch(exist_ok=True)


def get_lan_ip() -> str:
    """Return the machine's primary LAN IPv4 address for phone access."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(0.5)
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        try:
            hostname = socket.gethostname()
            for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
                ip = info[4][0]
                if not ip.startswith("127."):
                    return ip
        except OSError:
            pass
    return "127.0.0.1"
