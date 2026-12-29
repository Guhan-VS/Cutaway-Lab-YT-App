"""End-to-end verification: API range streaming + Playwright desktop/mobile UI checks."""

from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "verify_shots"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    # Bypass any system HTTP proxy when probing localhost inside test script
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    urllib.request.install_opener(opener)

    log_path = OUT / "server.log"
    log_f = open(log_path, "w", encoding="utf-8")
    srv = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "8765"],
        cwd=str(ROOT),
        stdout=log_f,
        stderr=subprocess.STDOUT,
    )
    try:
        for _ in range(40):
            try:
                with urllib.request.urlopen("http://127.0.0.1:8765/api/health", timeout=2) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(0.25)
        else:
            log_f.close()
            err = log_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"Server did not start in time. log={err[-1200:]}")

        vids = json.loads(urllib.request.urlopen("http://127.0.0.1:8765/api/videos").read())["videos"]
        assert len(vids) >= 1, "Expected at least 1 generated sample video"
        vid_id = vids[0]["id"]

        # Range streaming check (mobile video scrubbing depends on HTTP 206)
        req = urllib.request.Request(
            f"http://127.0.0.1:8765/api/videos/{vid_id}/stream",
            headers={"Range": "bytes=0-1023"},
        )
        with urllib.request.urlopen(req, timeout=5) as r:
            assert r.status == 206, f"Expected 206, got {r.status}"
            assert len(r.read()) == 1024
        print("RANGE_STREAM_206_OK")

        # QR PNG check
        with urllib.request.urlopen("http://127.0.0.1:8765/api/qr", timeout=5) as r:
            assert r.status == 200 and r.headers.get("Content-Type", "").startswith("image/png")
        print("QR_PNG_OK")

        # Manifest check
        manifest = json.loads(urllib.request.urlopen("http://127.0.0.1:8765/manifest.json").read())
        assert manifest["display"] == "standalone"
        print("MANIFEST_OK")

        console_errors: list[str] = []
        page_errors: list[str] = []

        with sync_playwright() as p:
            browser = p.chromium.launch(
                executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                args=["--no-proxy-server"],
            )

            # Desktop checks
            ctx = browser.new_context(viewport={"width": 1366, "height": 860})
            page = ctx.new_page()
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            page.goto("http://127.0.0.1:8765/", wait_until="networkidle")
            page.wait_for_selector(".video-card")
            page.screenshot(path=str(OUT / "desktop_review.png"))

            # Open review modal & check storyboard (first card may be a 2-scene derived Short)
            page.click(".video-card")
            page.wait_for_selector("#review-modal[open]")
            page.wait_for_selector(".scene-card")
            assert page.locator(".scene-card").count() >= 2
            page.screenshot(path=str(OUT / "desktop_modal.png"))

            # Escape closes modal (R-26 / R-32)
            page.keyboard.press("Escape")
            page.wait_for_timeout(150)
            assert page.locator("#review-modal").get_attribute("open") is None

            # Navigate Queue, check empty submit validation
            page.click('.rail-nav button[data-view="queue"]')
            page.wait_for_selector("#topic-form")
            page.click("#queue-submit-btn")
            page.wait_for_selector("#topic-form-error:not([hidden])")
            page.screenshot(path=str(OUT / "desktop_queue.png"))

            # Navigate Activity
            page.click('.rail-nav button[data-view="activity"]')
            page.wait_for_selector("#events-list")

            # Navigate Settings
            page.click('.rail-nav button[data-view="settings"]')
            page.wait_for_selector("#mobile-qr-img")
            page.wait_for_timeout(200)
            page.screenshot(path=str(OUT / "desktop_settings.png"))

            # Light theme toggle + back to Review
            page.click("#theme-toggle-desktop")
            page.click('.rail-nav button[data-view="review"]')
            page.wait_for_timeout(200)
            page.screenshot(path=str(OUT / "desktop_review_light.png"))
            ctx.close()

            # Mobile checks (390x844)
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
            mpage = mctx.new_page()
            mpage.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            mpage.on("pageerror", lambda e: page_errors.append(str(e)))
            mpage.goto("http://127.0.0.1:8765/", wait_until="networkidle")
            mpage.wait_for_selector(".video-card")
            overflow = mpage.evaluate("document.documentElement.scrollWidth > window.innerWidth")
            assert not overflow, "Horizontal overflow on 390px mobile!"
            mpage.screenshot(path=str(OUT / "mobile_review.png"))

            mpage.click(".video-card")
            mpage.wait_for_selector("#review-modal[open]")
            mpage.wait_for_timeout(200)
            mpage.screenshot(path=str(OUT / "mobile_modal.png"))
            mctx.close()

            # Tablet width check (768x1024)
            tctx = browser.new_context(viewport={"width": 768, "height": 1024})
            tpage = tctx.new_page()
            tpage.goto("http://127.0.0.1:8765/", wait_until="networkidle")
            tpage.wait_for_selector(".video-card")
            toverflow = tpage.evaluate("document.documentElement.scrollWidth > window.innerWidth")
            assert not toverflow, "Horizontal overflow on 768px tablet!"
            tctx.close()

            browser.close()

        print("CONSOLE_ERRORS:", console_errors)
        print("PAGE_ERRORS:", page_errors)
        print("ALL_UI_CHECKS_PASSED")
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=5)
        except Exception:
            srv.kill()


if __name__ == "__main__":
    main()
