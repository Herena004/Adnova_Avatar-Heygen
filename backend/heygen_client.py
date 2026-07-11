"""HeyGen API client — prompt-to-avatar create, poll, download preview image.

Uses long read timeouts + retries: HeyGen avatar creation is slow and often
exceeds short (30s) HTTP read limits on constrained networks.
"""

from __future__ import annotations

import time
from typing import Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

HEYGEN_BASE = "https://api.heygen.com"
POLL_INTERVAL_SEC = 8
DEFAULT_TIMEOUT_SEC = 900  # overall wait for look completion

# Per-request timeouts (connect, read) — read must be high for create
CREATE_TIMEOUT = (30, 300)   # connect 30s, read 5 min
POLL_TIMEOUT = (20, 90)      # each status poll
DOWNLOAD_TIMEOUT = (20, 180)


class HeyGenError(Exception):
    """Raised when HeyGen API calls fail."""


def _session_with_retries() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=4,
        connect=4,
        read=4,
        backoff_factor=2,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET", "POST"]),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


class HeyGenClient:
    def __init__(self, api_key: str, timeout_sec: int = DEFAULT_TIMEOUT_SEC):
        if not api_key:
            raise HeyGenError("HEYGEN_API_KEY is not configured")
        self.api_key = api_key
        self.timeout_sec = timeout_sec
        self._headers = {
            "X-Api-Key": api_key,
            "x-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _request(
        self,
        method: str,
        url: str,
        *,
        timeout: tuple,
        json_body: Optional[dict] = None,
        stream: bool = False,
    ) -> requests.Response:
        last_err: Optional[Exception] = None
        # Extra manual retries for timeouts (urllib3 Retry does not always
        # retry read timeouts the way we need on slow HeyGen responses).
        for attempt in range(1, 5):
            try:
                with _session_with_retries() as session:
                    resp = session.request(
                        method,
                        url,
                        headers=self._headers,
                        json=json_body,
                        timeout=timeout,
                        stream=stream,
                    )
                return resp
            except requests.exceptions.Timeout as e:
                last_err = e
                wait = min(2 ** attempt, 20)
                print(f"[HeyGen] timeout on {method} {url} (attempt {attempt}/4), retry in {wait}s")
                time.sleep(wait)
            except requests.exceptions.ConnectionError as e:
                last_err = e
                wait = min(2 ** attempt, 20)
                print(f"[HeyGen] connection error (attempt {attempt}/4), retry in {wait}s: {e}")
                time.sleep(wait)
            except requests.exceptions.RequestException as e:
                raise HeyGenError(f"HeyGen API error: Network error contacting HeyGen API: {e}") from e

        raise HeyGenError(
            f"HeyGen API error: Network error contacting HeyGen API: {last_err}"
        )

    def create_prompt_avatar(self, name: str, prompt: str) -> dict:
        """POST /v3/avatars type=prompt. Returns avatar_item dict."""
        payload = {
            "type": "prompt",
            "name": name[:120],
            "prompt": prompt[:1000],
        }
        print("[HeyGen] Creating prompt avatar…")
        resp = self._request(
            "POST",
            f"{HEYGEN_BASE}/v3/avatars",
            timeout=CREATE_TIMEOUT,
            json_body=payload,
        )
        if resp.status_code >= 400:
            raise HeyGenError(
                f"Create avatar failed ({resp.status_code}): {resp.text[:500]}"
            )
        data = resp.json().get("data") or {}
        item = data.get("avatar_item") or {}
        if not item.get("id"):
            raise HeyGenError(f"No avatar_item.id in response: {resp.text[:500]}")
        print(f"[HeyGen] Created look id={item['id']}")
        return item

    def get_look(self, look_id: str) -> dict:
        resp = self._request(
            "GET",
            f"{HEYGEN_BASE}/v3/avatars/looks/{look_id}",
            timeout=POLL_TIMEOUT,
        )
        if resp.status_code >= 400:
            raise HeyGenError(
                f"Get look failed ({resp.status_code}): {resp.text[:500]}"
            )
        return resp.json().get("data") or {}

    def wait_for_look(
        self, look_id: str, timeout_sec: Optional[int] = None
    ) -> dict:
        """Poll until status is completed or failed."""
        deadline = time.time() + (timeout_sec or self.timeout_sec)
        last: dict = {}
        while time.time() < deadline:
            try:
                last = self.get_look(look_id)
            except HeyGenError as e:
                # Transient poll failures — keep waiting until overall deadline
                print(f"[HeyGen] poll error (will retry): {e}")
                time.sleep(POLL_INTERVAL_SEC)
                continue

            status = (last.get("status") or "").lower()
            preview = last.get("preview_image_url")
            print(f"[HeyGen] look {look_id} status={status or 'unknown'} preview={'yes' if preview else 'no'}")

            if status == "failed":
                raise HeyGenError(f"HeyGen look {look_id} failed: {last}")
            if preview and status in ("", "completed"):
                return last
            if preview and status not in ("processing", "pending_consent"):
                return last
            time.sleep(POLL_INTERVAL_SEC)

        raise HeyGenError(
            f"Timed out waiting for look {look_id} after {timeout_sec or self.timeout_sec}s. "
            f"Last status: {last.get('status')}"
        )

    def download_image(self, url: str) -> bytes:
        last_err: Optional[Exception] = None
        for attempt in range(1, 5):
            try:
                with _session_with_retries() as session:
                    resp = session.get(
                        url,
                        timeout=DOWNLOAD_TIMEOUT,
                        headers={"Accept": "image/*,*/*"},
                    )
                if resp.status_code >= 400:
                    raise HeyGenError(
                        f"Download preview failed ({resp.status_code}): {url}"
                    )
                return resp.content
            except requests.exceptions.RequestException as e:
                last_err = e
                wait = min(2 ** attempt, 20)
                print(f"[HeyGen] download timeout/error (attempt {attempt}/4), retry in {wait}s")
                time.sleep(wait)
        raise HeyGenError(
            f"HeyGen API error: Network error contacting HeyGen API: {last_err}"
        )

    def generate_image_from_prompt(self, name: str, prompt: str) -> tuple[bytes, str]:
        """Full pipeline: create → poll → download. Returns (png_bytes, look_id)."""
        item = self.create_prompt_avatar(name=name, prompt=prompt)
        look_id = item["id"]
        # If create response already has a preview, skip long poll
        preview = item.get("preview_image_url")
        if preview and (item.get("status") or "").lower() in ("", "completed"):
            return self.download_image(preview), look_id

        look = self.wait_for_look(look_id)
        url = look.get("preview_image_url")
        if not url:
            raise HeyGenError(f"Look {look_id} completed without preview_image_url")
        return self.download_image(url), look_id
