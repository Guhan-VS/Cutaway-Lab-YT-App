"""Internet connectivity detector for offline-safe, online-triggered automation."""

from __future__ import annotations

import socket
import threading
import time
from datetime import datetime, timezone
from typing import Any

import httpx


class ConnectivityMonitor:
    """Tracks whether the host has working internet access."""

    def __init__(self, check_interval: int = 15) -> None:
        self.check_interval = max(5, check_interval)
        self._lock = threading.RLock()
        self._online: bool = False
        self._last_checked: str | None = None
        self._last_online_at: str | None = None
        self._latency_ms: int | None = None
        self._probe_method: str = "uninitialized"

    def check_now(self) -> bool:
        start = time.monotonic()
        online = False
        method = "none"

        # Fast HTTPS reachability check (Google generate_204 or Cloudflare)
        for url in (
            "https://www.gstatic.com/generate_204",
            "https://cp.cloudflare.com/generate_204",
        ):
            try:
                with httpx.Client(timeout=3.5, follow_redirects=False) as client:
                    resp = client.get(url)
                    if resp.status_code in (200, 204, 301, 302):
                        online = True
                        method = "https"
                        break
            except Exception:
                continue

        # Secondary TCP fallback in case corporate proxy blocks generate_204
        if not online:
            for host, port in (("1.1.1.1", 443), ("8.8.8.8", 53)):
                try:
                    with socket.create_connection((host, port), timeout=2.5):
                        online = True
                        method = "tcp"
                        break
                except OSError:
                    continue

        elapsed_ms = int((time.monotonic() - start) * 1000)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")

        with self._lock:
            self._online = online
            self._last_checked = now
            self._latency_ms = elapsed_ms if online else None
            self._probe_method = method
            if online:
                self._last_online_at = now

        return online

    @property
    def is_online(self) -> bool:
        with self._lock:
            return self._online

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "online": self._online,
                "last_checked": self._last_checked,
                "last_online_at": self._last_online_at,
                "latency_ms": self._latency_ms,
                "method": self._probe_method,
            }


monitor = ConnectivityMonitor()
