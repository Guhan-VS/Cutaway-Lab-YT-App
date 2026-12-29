# Cutaway-Lab-YT-App

Web review app (installable PWA) and automated **YouTube Shorts** studio for **Cutaway Lab** (`@cutaway_lab-yt`).

Generates vertical `9:16` Shorts (`720×1280`, under `60s`) with original 24fps **Roblox-style blocky sandbox** scenes, layered cutaway animations, physics-fail replays, mastered neural narration (`edge-tts` / optional Gemini & ElevenLabs), and a mobile-friendly web approval queue before publishing to YouTube.

## Project Layout

- `frontend/` — Installable mobile-first web app / PWA (`index.html`, `styles.css`, `app.js`, `manifest.json`, `sw.js`, `icons/`) ready for **Vercel** (Add to Home Screen on Android or iPhone).
- `backend/` — FastAPI server, SQLite WAL database, connectivity-aware worker, 24fps scene renderers (`roblox_scenes.py`, `cutaway_scenes.py`, `animated_scenes.py`, `figure_renderer.py`), mastered TTS engine, and YouTube Data API v3 uploader — ready for **Render** or **Railway**.
- `scripts/` — Windows startup, auto-start Scheduled Task, YouTube OAuth helper, channel kit builder, and optional Cloudflare Tunnel helper.
- `channel_kit/` — Channel branding assets (`profile`, `banner`, `watermark`, thumbnail reference, profile copy).
- `vercel.json`, `render.yaml`, `railway.toml`, `Procfile` — Ready-to-use cloud deploy configs.

## Deploy Backend (Render or Railway)

### Option A: Render
1. In Render Dashboard, click **New → Blueprint** (reads `render.yaml`) or **New → Web Service** pointing to `https://github.com/Guhan-VS/Cutaway-Lab-YT-App`.
2. Build command: `pip install -r requirements.txt`
3. Start command: `python -m uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
4. Health check path: `/api/health`
5. Set optional env vars (`GEMINI_API_KEY`, `ELEVENLABS_API_KEY`, `STUDIO_PIN`).

### Option B: Railway
1. In Railway Dashboard, click **New Project → Deploy from GitHub repo** and select `Cutaway-Lab-YT-App`.
2. Railway auto-detects `railway.toml` / `Procfile`.
3. Add a public domain under **Settings → Networking → Generate Domain**.
4. Set optional env vars (`GEMINI_API_KEY`, `ELEVENLABS_API_KEY`, `STUDIO_PIN`).

> Note: Free cloud tiers use ephemeral storage and limited CPU/RAM. For persistent video files/SQLite DB, attach a volume/disk (or keep heavy video rendering on your Windows PC and connect with `scripts/start_tunnel.ps1`).

## Deploy Mobile Web App (Vercel)

1. In Vercel, click **Add New → Project** and import `Cutaway-Lab-YT-App`.
2. Vercel auto-detects `vercel.json` (`outputDirectory: "frontend"`).
3. Click **Deploy**.
4. Open your Vercel URL (on desktop or mobile browser), go to **Settings → Studio Server URL**, and enter your Render/Railway HTTPS URL.

## Run Locally (Windows PowerShell)

```powershell
python -m pip install -r requirements.txt
Copy-Item .env.example .env   # optional: add GEMINI_API_KEY
.\scripts\start_studio.ps1
```

- Desktop: `http://localhost:8000`
- Always-on Windows login task: `.\scripts\install_autostart.ps1`
- Remote HTTPS tunnel (4G/5G): `.\scripts\start_tunnel.ps1`

## Security

Secrets and local artifacts are excluded via `.gitignore` (`.env`, `data/secrets/*.json`, `data/studio.db`, `data/videos/*`). Never commit OAuth tokens or API keys.
