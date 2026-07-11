"""Shared helpers for extracting brand/persona fields and truncating HeyGen prompts."""

from __future__ import annotations

import re
from typing import Any


HEYGEN_PROMPT_MAX = 1000


def safe_join(items: Any, separator: str = ", ") -> str:
    if not items:
        return ""
    if isinstance(items, str):
        return items
    return separator.join(str(i) for i in items)


def clip(text: str, max_len: int = HEYGEN_PROMPT_MAX) -> str:
    text = " ".join(str(text).split())
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def extract_brand_fields(data: dict) -> dict:
    bi = data.get("brandIdentity", {})
    geo = bi.get("geography", {})
    product_info = bi.get("productInfo") or {}
    categories = bi.get("productCategories") or {}

    return {
        "brand_name": bi.get("brandName", "Unknown Brand"),
        "industry": bi.get("industry", "General"),
        "brand_positioning": bi.get("brandPositioningSummary", "Premium brand"),
        "primary_product": product_info.get("primary") or categories.get("primary") or "",
        "secondary_products": safe_join(
            product_info.get("secondary") or categories.get("secondary") or []
        )
        or "None",
        "value_proposition": bi.get("valueProposition", ""),
        "offer_summary": bi.get("offerSummary", ""),
        "communication_style": bi.get("communicationStyle", "Professional"),
        "tone": bi.get("tone", "Professional"),
        "voice": bi.get("voice", ""),
        "cta": bi.get("ctaPreference", "Learn More"),
        "brand_colors": safe_join(bi.get("brandColors", [])),
        "fonts": safe_join(bi.get("fonts", [])) or "Modern sans-serif",
        "visual_style": bi.get("visualStyle", "Modern and clean"),
        "country": geo.get("country", "Global"),
        "markets": safe_join(geo.get("primaryMarkets", [])),
    }


def extract_persona_fields(persona: dict) -> dict:
    return {
        "persona_name": persona.get("name", "Ideal Customer"),
        "avatar_label": persona.get("avatarLabel", "Primary"),
        "summary": persona.get("summary", ""),
        "age": str(persona.get("age", "25-45")),
        "gender": persona.get("gender", "All genders"),
        "income": persona.get("incomeLevel", "Middle"),
        "pain_points": safe_join(persona.get("painPoints", [])),
        "psychographics": safe_join(persona.get("psychographics", [])),
        "buying_motivations": safe_join(persona.get("buyingMotivations", [])),
        "platforms": safe_join(
            persona.get("platformPreference") or persona.get("preferredChannels") or []
        ),
        "product_fit": persona.get("productFit", ""),
        "recommended_ad_angles": safe_join(persona.get("recommendedAdAngles", [])),
        "recommended_voice_style": persona.get(
            "recommendedVoiceStyle", "Professional and engaging"
        ),
    }


def extract_creative_fields(data: dict) -> dict:
    cr = data.get("competitorResearch", {}).get("creativeIntelligence", {})
    return {
        "creative_summary": cr.get("creativeIntelligenceSummary")
        or cr.get("patternSummary")
        or "",
        "hook_styles": safe_join(cr.get("hookStyles", [])),
        "recommended_directions": safe_join(cr.get("recommendedAdDirections", [])),
    }


def extract_brand_colors(data: dict) -> dict:
    colors = data.get("brandIdentity", {}).get("brandColors", [])
    primary = "#333333"
    secondary = "#666666"

    for c in colors:
        c_lower = str(c).strip().lower()
        if c_lower in ("#ffffff", "#fff", "white") or "transparent" in c_lower:
            continue
        if c_lower.startswith("#") and len(c_lower) >= 4:
            if primary == "#333333":
                primary = str(c).strip()
            elif secondary == "#666666":
                secondary = str(c).strip()
                break
        elif c_lower.startswith("rgb"):
            nums = re.findall(r"\d+", c)
            if len(nums) >= 3:
                r, g, b = int(nums[0]), int(nums[1]), int(nums[2])
                if r > 240 and g > 240 and b > 240:
                    continue
                hex_color = f"#{r:02x}{g:02x}{b:02x}"
                if primary == "#333333":
                    primary = hex_color
                elif secondary == "#666666":
                    secondary = hex_color
                    break

    return {"primary": primary, "secondary": secondary}


def get_persona(data: dict, persona_index: int = 0) -> dict:
    personas = data.get("idealClientProfiles") or []
    if not personas:
        raise ValueError("No idealClientProfiles found in brand JSON")
    if persona_index < 0 or persona_index >= len(personas):
        persona_index = 0
    return extract_persona_fields(personas[persona_index])
