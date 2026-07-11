"""HTTP client for ADNOVA FastAPI backend."""

from __future__ import annotations

from typing import Any, Optional

import requests

DEFAULT_BACKEND = "http://localhost:8000"
GENERATE_TIMEOUT = 960  # HeyGen create + poll can exceed 10 minutes

PIPELINES = {
    "avatar_board": {
        "label": "Brand Persona Avatar",
        "path": "/api/generate/avatar-board",
        "needs_persona": True,
        "blurb": "Multi-agent Creative Director pipeline → HeyGen talking-avatar ready human.",
    },
    "product_poster": {
        "label": "Product Poster",
        "path": "/api/generate/product-poster",
        "needs_persona": False,
        "blurb": "Hero product poster from brand product and visual identity.",
    },
    "advertisement": {
        "label": "Advertisement",
        "path": "/api/generate/advertisement",
        "needs_persona": True,
        "blurb": "Campaign ad creative using hooks, CTA, and persona angles.",
    },
    "brand_assets": {
        "label": "Brand Assets",
        "path": "/api/generate/brand-assets",
        "needs_persona": False,
        "blurb": "Logo lockup / brand identity asset from colors and fonts.",
    },
}


class ApiError(Exception):
    def __init__(self, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.status_code = status_code


def health(base_url: str) -> dict:
    r = requests.get(f"{base_url.rstrip('/')}/api/health", timeout=10)
    r.raise_for_status()
    return r.json()


def generate(
    base_url: str,
    asset_type: str,
    brand_data: dict,
    persona_index: int = 0,
) -> dict[str, Any]:
    meta = PIPELINES.get(asset_type)
    if not meta:
        raise ApiError(f"Unknown pipeline: {asset_type}")
    url = f"{base_url.rstrip('/')}{meta['path']}"
    r = requests.post(
        url,
        json={"brandData": brand_data, "personaIndex": persona_index},
        timeout=GENERATE_TIMEOUT,
    )
    if r.status_code >= 400:
        detail = r.text
        try:
            detail = r.json().get("detail", detail)
        except Exception:
            pass
        raise ApiError(str(detail), r.status_code)
    return r.json()


def preview_avatar_spec(
    base_url: str, brand_data: dict, persona_index: int = 0
) -> dict[str, Any]:
    url = f"{base_url.rstrip('/')}/api/preview/avatar-spec"
    r = requests.post(
        url,
        json={"brandData": brand_data, "personaIndex": persona_index},
        timeout=60,
    )
    if r.status_code >= 400:
        detail = r.text
        try:
            detail = r.json().get("detail", detail)
        except Exception:
            pass
        raise ApiError(str(detail), r.status_code)
    return r.json()


def list_history(base_url: str) -> list[dict]:
    r = requests.get(f"{base_url.rstrip('/')}/api/history", timeout=30)
    r.raise_for_status()
    return r.json().get("items") or []


def history_image_url(base_url: str, entry_id: str) -> str:
    return f"{base_url.rstrip('/')}/api/history/{entry_id}/image"


def delete_history(base_url: str, entry_id: str) -> dict:
    r = requests.delete(f"{base_url.rstrip('/')}/api/history/{entry_id}", timeout=30)
    if r.status_code >= 400:
        raise ApiError(r.text, r.status_code)
    return r.json()
