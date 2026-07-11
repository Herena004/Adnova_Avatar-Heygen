"""
ADNOVA Brand Persona Avatar Generator — FastAPI Backend

Primary pipeline (plan.txt):
  Brand JSON → multi-agent persona system → HeyGen prompt → HeyGen Avatar API

Also keeps product / ad / brand-asset prompt pipelines.
"""

from __future__ import annotations

import base64
import json
import os
import traceback
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from heygen_client import HeyGenClient, HeyGenError
from prompts.advertisement import build_advertisement_prompt
from prompts.avatar_board import build_avatar_board_prompt, build_avatar_spec
from prompts.brand_assets import build_brand_assets_prompt
from prompts.product_poster import build_product_poster_prompt

_BACKEND_DIR = Path(__file__).parent
_ROOT_DIR = _BACKEND_DIR.parent
load_dotenv(_BACKEND_DIR / ".env")
load_dotenv(_ROOT_DIR / ".env")

app = FastAPI(title="ADNOVA Brand Persona Avatar Generator")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

HEYGEN_API_KEY = os.getenv("HEYGEN_API_KEY", "").strip()
GENERATED_DIR = _BACKEND_DIR / "generated"
GENERATED_DIR.mkdir(exist_ok=True)

ASSET_BUILDERS: dict[str, Callable[..., str]] = {
    "avatar_board": build_avatar_board_prompt,
    "product_poster": build_product_poster_prompt,
    "advertisement": build_advertisement_prompt,
    "brand_assets": build_brand_assets_prompt,
}

ASSET_LABELS = {
    "avatar_board": "Brand Persona Avatar",
    "product_poster": "Product Poster",
    "advertisement": "Advertisement",
    "brand_assets": "Brand Assets",
}


class GenerateRequest(BaseModel):
    brandData: dict
    personaIndex: int = 0


def _brand_name(brand_data: dict) -> str:
    return (brand_data.get("brandIdentity") or {}).get("brandName", "Brand")


def _run_pipeline(
    asset_type: str, brand_data: dict, persona_index: int = 0
) -> dict[str, Any]:
    if not HEYGEN_API_KEY:
        raise HTTPException(
            status_code=500,
            detail="HEYGEN_API_KEY not configured. Set it in backend/.env",
        )

    builder = ASSET_BUILDERS.get(asset_type)
    if not builder:
        raise HTTPException(status_code=400, detail=f"Unknown asset type: {asset_type}")

    avatar_payload = None
    avatar_spec = None
    try:
        if asset_type == "avatar_board":
            avatar_payload = build_avatar_spec(brand_data, persona_index)
            prompt = avatar_payload["heygenPrompt"]
            avatar_spec = avatar_payload.get("avatarSpec")
        else:
            prompt = builder(brand_data, persona_index)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    brand = _brand_name(brand_data)
    label = ASSET_LABELS[asset_type]
    avatar_name = (avatar_spec or {}).get("avatarName") or label
    name = f"{brand} — {avatar_name}"

    try:
        client = HeyGenClient(HEYGEN_API_KEY)
        image_bytes, look_id = client.generate_image_from_prompt(name=name, prompt=prompt)
    except HeyGenError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Generation failed: {e}") from e

    entry_id = uuid.uuid4().hex[:12]
    filename = f"{entry_id}_{asset_type}.png"
    (GENERATED_DIR / filename).write_bytes(image_bytes)

    bi = brand_data.get("brandIdentity") or {}
    personas = brand_data.get("idealClientProfiles") or []
    persona = personas[persona_index] if persona_index < len(personas) else {}

    meta = {
        "id": entry_id,
        "assetType": asset_type,
        "brandName": bi.get("brandName", "Unknown"),
        "industry": bi.get("industry", ""),
        "personaName": persona.get("name", ""),
        "personaIndex": persona_index,
        "mimeType": "image/png",
        "fileName": filename,
        "sizeBytes": len(image_bytes),
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "prompt": prompt,
        "heygenLookId": look_id,
        "avatarSpec": avatar_spec,
        "avatarProfile": (avatar_payload or {}).get("avatarProfile"),
        "validatedPersona": (avatar_payload or {}).get("validatedPersona"),
        "brandData": brand_data,
    }
    (GENERATED_DIR / f"{entry_id}.json").write_text(
        json.dumps(meta, indent=2), encoding="utf-8"
    )

    return {
        "image": base64.b64encode(image_bytes).decode("utf-8"),
        "assetType": asset_type,
        "historyId": entry_id,
        "prompt": prompt,
        "heygenPrompt": prompt,
        "heygenLookId": look_id,
        "avatarSpec": avatar_spec,
        "avatarProfile": (avatar_payload or {}).get("avatarProfile"),
        "validatedPersona": (avatar_payload or {}).get("validatedPersona"),
        "brandData": brand_data,
        "personaIndex": persona_index,
    }


@app.post("/api/preview/avatar-spec")
async def preview_avatar_spec(req: GenerateRequest):
    """Run filtered pipeline only — return Stage-10 JSON without calling HeyGen."""
    try:
        payload = build_avatar_spec(req.brandData, req.personaIndex)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return {
        "avatarProfile": payload.get("avatarProfile"),
        "validatedPersona": payload.get("validatedPersona"),
        "prompt": payload.get("prompt"),
        "heygenPrompt": payload.get("heygenPrompt"),
        "avatarSpec": payload.get("avatarSpec"),
        "personaIndex": req.personaIndex,
    }


@app.post("/api/generate/avatar-board")
async def generate_avatar_board(req: GenerateRequest):
    return _run_pipeline("avatar_board", req.brandData, req.personaIndex)


@app.post("/api/generate/product-poster")
async def generate_product_poster(req: GenerateRequest):
    return _run_pipeline("product_poster", req.brandData, req.personaIndex)


@app.post("/api/generate/advertisement")
async def generate_advertisement(req: GenerateRequest):
    return _run_pipeline("advertisement", req.brandData, req.personaIndex)


@app.post("/api/generate/brand-assets")
async def generate_brand_assets(req: GenerateRequest):
    return _run_pipeline("brand_assets", req.brandData, req.personaIndex)


@app.get("/api/history")
async def list_history():
    items = []
    for meta_file in GENERATED_DIR.glob("*.json"):
        try:
            items.append(json.loads(meta_file.read_text(encoding="utf-8")))
        except Exception:
            continue
    items.sort(key=lambda x: x.get("createdAt", ""), reverse=True)
    return {"items": items}


@app.get("/api/history/{entry_id}/image")
async def get_history_image(entry_id: str, type: Optional[str] = None):
    meta_path = GENERATED_DIR / f"{entry_id}.json"
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            fname = meta.get("fileName")
            if fname:
                path = GENERATED_DIR / fname
                if path.exists():
                    return FileResponse(path, media_type="image/png", filename=fname)
        except Exception:
            pass

    for pattern in [
        f"{entry_id}_{type}.png" if type else None,
        f"{entry_id}_avatar_board.png",
        f"{entry_id}_avatar.png",
        f"{entry_id}.png",
    ]:
        if not pattern:
            continue
        path = GENERATED_DIR / pattern
        if path.exists():
            return FileResponse(path, media_type="image/png", filename=path.name)

    raise HTTPException(status_code=404, detail="Image not found")


@app.delete("/api/history/{entry_id}")
async def delete_history_entry(entry_id: str):
    meta_path = GENERATED_DIR / f"{entry_id}.json"
    if not meta_path.exists():
        raise HTTPException(status_code=404, detail="Entry not found")

    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        fname = meta.get("fileName")
        if fname:
            img = GENERATED_DIR / fname
            if img.exists():
                img.unlink()
    except Exception:
        pass

    for path in GENERATED_DIR.glob(f"{entry_id}*"):
        if path.is_file():
            path.unlink()

    return {"status": "deleted", "id": entry_id}


@app.get("/api/health")
async def health_check():
    return {
        "status": "ok",
        "api_key_configured": bool(HEYGEN_API_KEY),
        "pipelines": list(ASSET_BUILDERS.keys()),
        "avatarPipeline": [
            "json_filter",
            "data_validation",
            "persona_enrichment",
            "brand_matching",
            "geography",
            "background",
            "body_language",
            "camera",
            "heygen_prompt",
            "heygen_avatar_api",
        ],
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
