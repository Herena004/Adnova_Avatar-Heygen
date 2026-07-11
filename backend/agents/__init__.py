"""
Avatar generation pipeline (plan.txt stages 1–10).

Brand Research JSON
  → Persona Extraction (filtered fields ONLY)
  → Data Validation
  → Persona Enrichment
  → Brand Matching / Geography / Scene / Body / Camera
  → HeyGen Prompt
  → { avatarProfile, validatedPersona, prompt, heygenPrompt }

STRICT: never read competitorResearch, topPerformingAds, creativeIntelligence,
adDiscovery, or any competitor/ad sections.
"""

from __future__ import annotations

import re
from typing import Any

from prompts import HEYGEN_PROMPT_MAX, clip


# ──────────────────────────────────────────────────────────────
# Stage 1 — JSON FILTER (allowed fields only)
# ──────────────────────────────────────────────────────────────

ALLOWED_BRAND_KEYS = (
    "brandName",
    "industry",
    "visualStyle",
    "communicationStyle",
    "tone",
    "voice",
    "brandColors",
    "geography",
    "targetAudience",
    "valueProposition",
    "messagingPillars",
    "productCategories",
    "keyProducts",
    "productInfo",
    "brandPositioningSummary",
)

# Explicitly blocked — never touch these paths
BLOCKED_TOP_LEVEL = (
    "competitorResearch",
    "topPerformingAds",
    "creativeIntelligence",
    "adDiscovery",
    "metaAds",
    "facebookAds",
    "instagramAds",
    "youtubeAds",
)


def _as_list(val: Any) -> list:
    if not val:
        return []
    if isinstance(val, list):
        return val
    if isinstance(val, str):
        return [val]
    return [str(val)]


def _join(items: Any, sep: str = ", ") -> str:
    lst = _as_list(items)
    return sep.join(str(x) for x in lst if x)


def extract_avatar_source(brand_data: dict, persona_index: int = 0) -> dict:
    """Stage 1: extract ONLY avatar-relevant fields. Strip competitor/ad noise."""
    bi_raw = brand_data.get("brandIdentity") or {}
    if not isinstance(bi_raw, dict):
        bi_raw = {}

    brand_identity = {k: bi_raw[k] for k in ALLOWED_BRAND_KEYS if k in bi_raw}

    personas = brand_data.get("idealClientProfiles") or []
    if not personas:
        raise ValueError("No idealClientProfiles found — required for avatar generation")
    if persona_index < 0 or persona_index >= len(personas):
        persona_index = 0

    persona_raw = personas[persona_index]
    if not isinstance(persona_raw, dict):
        raise ValueError("idealClientProfiles entry must be an object")

    # Persona: keep customer fields only — drop ad-angle / competitor-ish keys
    persona_keep = {
        "name",
        "avatarLabel",
        "summary",
        "age",
        "gender",
        "incomeLevel",
        "painPoints",
        "psychographics",
        "buyingMotivations",
        "platformPreference",
        "preferredChannels",
        "productFit",
        "profession",
        "occupation",
        "lifestyle",
        "recommendedAvatarStyle",
        "recommendedVoiceStyle",
        "resolvedAvatarProperties",
    }
    persona = {k: persona_raw[k] for k in persona_keep if k in persona_raw}

    # Top-level optional avatar hints (never from competitor blocks)
    extras = {}
    for key in ("recommendedAvatarStyle", "recommendedVoiceStyle", "resolvedAvatarProperties"):
        if key in brand_data and key not in BLOCKED_TOP_LEVEL:
            extras[key] = brand_data[key]

    return {
        "brandIdentity": brand_identity,
        "persona": persona,
        "personaIndex": persona_index,
        **extras,
    }


# ──────────────────────────────────────────────────────────────
# Stage 2 — DATA VALIDATION
# ──────────────────────────────────────────────────────────────

INDUSTRY_AGE = {
    "footwear": (25, 40),
    "fashion": (25, 40),
    "lifestyle": (25, 40),
    "apparel": (25, 40),
    "luxury": (30, 50),
    "fitness": (22, 38),
    "technology": (25, 45),
    "tech": (25, 45),
    "saas": (25, 45),
    "finance": (30, 55),
    "healthcare": (30, 50),
    "beauty": (25, 45),
    "skincare": (25, 45),
    "education": (25, 45),
    "retail": (25, 45),
}


def _industry_blob(industry: str) -> str:
    return str(industry or "").lower()


def _default_age_range(industry: str) -> tuple[int, int]:
    blob = _industry_blob(industry)
    for key, rng in INDUSTRY_AGE.items():
        if key in blob:
            return rng
    return (25, 40)


def _parse_age_numbers(age_field: Any) -> list[int]:
    return [int(n) for n in re.findall(r"\d+", str(age_field or ""))]


def validate_age(age_field: Any, industry: str) -> str:
    """Reject impossible ages (88-96, 0-10, 150, unknown) → industry-based mid age."""
    lo, hi = _default_age_range(industry)
    nums = _parse_age_numbers(age_field)
    text = str(age_field or "").strip().lower()

    if not nums or text in ("unknown", "n/a", "na", ""):
        return str((lo + hi) // 2)

    if len(nums) >= 2:
        a, b = nums[0], nums[1]
        # Impossible / child / extreme elderly ranges
        if a > 75 or b > 85 or b < 16 or a < 14 or (b - a) > 40:
            return str((lo + hi) // 2)
        mid = (a + b) // 2
        if mid < 18 or mid > 70:
            return str((lo + hi) // 2)
        return str(mid)

    age = nums[0]
    if age < 18 or age > 70:
        return str((lo + hi) // 2)
    return str(age)


def validate_gender(gender: Any) -> str:
    g = str(gender or "").strip().lower()
    if g in ("female", "woman", "f", "she/her") or "female" in g or "woman" in g:
        return "Female"
    if g in ("male", "man", "m", "he/him") or ("male" in g and "female" not in g):
        return "Male"
    # "All genders" / empty → default Female presenter (conservative)
    return "Female"


def validate_income(income: Any) -> str:
    text = str(income or "").strip()
    if not text or text.lower() in ("unknown", "n/a"):
        return "Middle"
    return text


def validate_country(geography: dict, markets: list) -> str:
    if isinstance(geography, dict):
        country = str(geography.get("country") or "").strip()
        if country and country.lower() not in ("global", "worldwide", "unknown", ""):
            return country
        pm = geography.get("primaryMarkets") or []
        if pm:
            return str(pm[0])
    if markets:
        return str(markets[0])
    return "United States"


# ──────────────────────────────────────────────────────────────
# Geography maps
# ──────────────────────────────────────────────────────────────

GEO_MAP = {
    "united kingdom": ("British", "British", "Natural Warm", "British"),
    "uk": ("British", "British", "Natural Warm", "British"),
    "united states": ("American", "American", "Natural Warm", "American"),
    "usa": ("American", "American", "Natural Warm", "American"),
    "us": ("American", "American", "Natural Warm", "American"),
    "india": ("Indian", "Indian / South Asian", "Medium Brown", "Indian"),
    "japan": ("Japanese", "Japanese / East Asian", "Fair to Light Warm", "Japanese"),
    "germany": ("German", "German / Central European", "Fair to Cool Beige", "German"),
    "france": ("French", "French / Western European", "Warm Fair to Olive", "French"),
    "italy": ("Italian", "Italian / Southern European", "Olive to Golden", "Italian"),
    "australia": ("Australian", "Australian", "Warm Fair to Golden", "Australian"),
    "brazil": ("Brazilian", "Brazilian / Latin American", "Golden to Medium Brown", "Brazilian"),
    "middle east": ("Middle Eastern", "Middle Eastern / Arab", "Olive to Medium Brown", "Middle Eastern"),
    "uae": ("Emirati / Gulf", "Middle Eastern / Arab", "Olive to Medium Brown", "Middle Eastern"),
    "saudi": ("Saudi", "Middle Eastern / Arab", "Olive to Medium Brown", "Middle Eastern"),
    "pakistan": ("Pakistani", "Pakistani / South Asian", "Medium Brown", "Pakistani"),
    "canada": ("Canadian", "Canadian", "Natural Warm", "Canadian"),
}


def resolve_geography(country: str, markets: list) -> dict:
    for blob in (country.lower(), " ".join(str(m).lower() for m in markets)):
        for key, (nat, eth, skin, desc) in GEO_MAP.items():
            if key in blob:
                return {
                    "nationality": nat,
                    "ethnicity": eth,
                    "skinTone": skin,
                    "descriptor": desc,
                }
        if re.search(r"\buk\b", blob):
            nat, eth, skin, desc = GEO_MAP["uk"]
            return {"nationality": nat, "ethnicity": eth, "skinTone": skin, "descriptor": desc}
        if re.search(r"\bus\b|\busa\b", blob):
            nat, eth, skin, desc = GEO_MAP["us"]
            return {"nationality": nat, "ethnicity": eth, "skinTone": skin, "descriptor": desc}
    return {
        "nationality": "International",
        "ethnicity": "Diverse urban professional",
        "skinTone": "Natural Warm",
        "descriptor": "international",
    }


# ──────────────────────────────────────────────────────────────
# Brand matching — wardrobe & colors
# ──────────────────────────────────────────────────────────────

# Map common brand hex-ish / named cues to wardrobe color words
COLOR_WORDS = {
    "#2b4c3f": "olive",
    "#e8dcc8": "cream",
    "#ffffff": "white",
    "#fff": "white",
    "#000000": "black",
    "#f5f5dc": "beige",
    "#808080": "gray",
    "#c0c0c0": "gray",
}


def brand_color_words(brand_colors: list) -> list[str]:
    words: list[str] = []
    for c in brand_colors or []:
        raw = str(c).strip()
        lower = raw.lower()
        if lower in ("#ffffff", "#fff", "white"):
            if "white" not in words:
                words.append("white")
            continue
        if "transparent" in lower:
            continue
        mapped = COLOR_WORDS.get(lower)
        if mapped and mapped not in words:
            words.append(mapped)
            continue
        # Soft inference from hex brightness/hue buckets
        if lower.startswith("#") and len(lower) >= 7:
            try:
                r = int(lower[1:3], 16)
                g = int(lower[3:5], 16)
                b = int(lower[5:7], 16)
            except ValueError:
                continue
            if r > 200 and g > 200 and b > 180:
                w = "cream"
            elif g > r and g > b and g < 120:
                w = "olive"
            elif abs(r - g) < 20 and abs(g - b) < 20:
                w = "gray" if r < 180 else "beige"
            elif r > 150 and g > 100 and b < 100:
                w = "beige"
            else:
                w = "natural neutral"
            if w not in words:
                words.append(w)
    if not words:
        words = ["white", "cream", "beige", "olive", "gray"]
    return words[:5]


def wardrobe_for_industry(industry: str, brand_name: str, color_words: list[str]) -> dict:
    blob = _industry_blob(industry)
    palette = ", ".join(color_words) if color_words else "natural neutrals"

    if any(k in blob for k in ("footwear", "shoe", "sneaker")):
        return {
            "top": f"minimalist {color_words[0] if color_words else 'off-white'} linen or cotton overshirt",
            "bottom": f"{color_words[1] if len(color_words) > 1 else 'beige'} chinos",
            "footwear": f"minimalist {brand_name} sneakers in {palette}",
            "accessories": "none",
            "note": "show brand footwear clearly",
        }
    if any(k in blob for k in ("fashion", "apparel", "clothing")):
        return {
            "top": f"modern {brand_name} piece in {palette}",
            "bottom": f"tailored bottoms in {palette}",
            "footwear": "clean contemporary shoes matching the outfit",
            "accessories": "minimal",
            "note": "wear products from the brand",
        }
    if any(k in blob for k in ("skincare", "beauty", "cosmetic")):
        return {
            "top": f"clean elevated casual top in {palette}",
            "bottom": "simple tailored trousers",
            "footwear": "tasteful minimal shoes",
            "accessories": "none",
            "note": "fresh natural skin, skincare-appropriate look",
        }
    if any(k in blob for k in ("finance", "bank", "invest")):
        return {
            "top": "structured business blazer in navy or charcoal",
            "bottom": "formal trousers",
            "footwear": "polished dress shoes",
            "accessories": "classic watch",
            "note": "formal professional",
        }
    if any(k in blob for k in ("saas", "software", "technology", "tech")):
        return {
            "top": f"business-casual shirt in {palette}",
            "bottom": "slim chinos",
            "footwear": "clean sneakers or loafers",
            "accessories": "simple watch",
            "note": "business casual",
        }
    if any(k in blob for k in ("fitness", "sport", "athletic")):
        return {
            "top": f"breathable athletic top in {palette}",
            "bottom": "performance joggers or leggings",
            "footwear": "athletic trainers",
            "accessories": "sport watch",
            "note": "athletic lifestyle",
        }
    if any(k in blob for k in ("luxury", "premium")):
        return {
            "top": f"elegant tailored blazer in {palette}",
            "bottom": "refined trousers",
            "footwear": "premium leather shoes",
            "accessories": "minimal gold jewelry",
            "note": "quiet luxury",
        }
    # eco / sustainable / default lifestyle
    return {
        "top": f"natural-fiber overshirt in {palette}",
        "bottom": f"relaxed trousers in {palette}",
        "footwear": "minimal sneakers",
        "accessories": "simple recycled-metal jewelry optional",
        "note": "eco-conscious everyday",
    }


def background_for_industry(industry: str, visual_style: str) -> str:
    blob = f"{industry} {visual_style}".lower()
    if any(k in blob for k in ("footwear", "shoe", "sneaker", "eco", "sustainable")):
        if "scandinavian" in blob or "minimal" in blob:
            return "bright eco-friendly modern apartment with indoor plants and natural wood textures"
        return "modern apartment, minimal lifestyle setting with soft daylight"
    if "fashion" in blob or "apparel" in blob:
        return "clean fashion boutique or minimal studio"
    if "health" in blob or "clinic" in blob or "medical" in blob:
        return "bright modern clinic interior"
    if any(k in blob for k in ("tech", "saas", "software")):
        return "modern workspace with soft daylight"
    if "finance" in blob or "corporate" in blob:
        return "refined corporate office interior"
    if "luxury" in blob:
        return "high-end interior with soft commercial lighting"
    if "fitness" in blob:
        return "bright modern gym with natural light"
    if "beauty" in blob or "skincare" in blob:
        return "minimal beauty studio with soft daylight"
    return "minimal studio lifestyle setting with soft daylight"


def hair_for(gender: str, geo: dict) -> tuple[str, str]:
    if gender == "Female":
        return "shoulder-length natural hair with soft layers", "natural tones"
    return "short neat modern haircut", "natural brown tones"


# ──────────────────────────────────────────────────────────────
# Stages 3–10 — enrichment → prompt
# ──────────────────────────────────────────────────────────────

def build_validated_persona(source: dict) -> dict:
    bi = source["brandIdentity"]
    persona = source["persona"]
    geo_raw = bi.get("geography") or {}
    markets = _as_list(geo_raw.get("primaryMarkets") if isinstance(geo_raw, dict) else [])

    industry = str(bi.get("industry") or "Lifestyle")
    brand_name = str(bi.get("brandName") or "Brand")
    country = validate_country(geo_raw if isinstance(geo_raw, dict) else {}, markets)
    age = validate_age(persona.get("age"), industry)
    gender = validate_gender(persona.get("gender"))
    income = validate_income(persona.get("incomeLevel"))
    geo = resolve_geography(country, markets)

    psych = _as_list(persona.get("psychographics"))
    personality = [str(p) for p in psych[:4]] if psych else ["Friendly", "Calm"]
    # Never pull influencer / creator vibes into personality
    blocked_words = ("influencer", "tiktok", "youtube", "unboxing", "creator", "vlogger")
    personality = [p for p in personality if not any(b in p.lower() for b in blocked_words)]
    if not personality:
        personality = ["Friendly", "Calm", "Trustworthy"]

    style = (
        source.get("recommendedAvatarStyle")
        or persona.get("recommendedAvatarStyle")
        or bi.get("visualStyle")
        or "Minimalist"
    )
    # Strip influencer language from style
    if any(b in str(style).lower() for b in blocked_words):
        style = bi.get("visualStyle") or "Minimalist"

    profession = (
        persona.get("profession")
        or persona.get("occupation")
        or "Urban Professional"
    )

    return {
        "brand": brand_name,
        "industry": industry,
        "country": country,
        "markets": markets or [country],
        "visualStyle": bi.get("visualStyle") or "Modern and clean",
        "communicationStyle": bi.get("communicationStyle") or "Professional",
        "tone": bi.get("tone") or "Friendly",
        "voice": bi.get("voice") or persona.get("recommendedVoiceStyle") or "Calm and trustworthy",
        "brandColors": _as_list(bi.get("brandColors")),
        "valueProposition": bi.get("valueProposition") or "",
        "persona": {
            "name": persona.get("name") or "Ideal Customer",
            "age": age,
            "gender": gender,
            "ethnicity": geo["ethnicity"],
            "nationality": geo["nationality"],
            "skinTone": geo["skinTone"],
            "descriptor": geo["descriptor"],
            "profession": profession,
            "income": income,
            "style": style,
            "personality": personality,
            "summary": persona.get("summary") or "",
            "productFit": persona.get("productFit") or "",
        },
    }


def build_avatar_profile(validated: dict) -> dict:
    p = validated["persona"]
    colors = brand_color_words(validated["brandColors"])
    wardrobe = wardrobe_for_industry(validated["industry"], validated["brand"], colors)
    background = background_for_industry(validated["industry"], validated["visualStyle"])
    hair_style, hair_color = hair_for(p["gender"], p)

    return {
        "brandName": validated["brand"],
        "avatarName": p["name"],
        "age": p["age"],
        "gender": p["gender"],
        "ethnicity": p["ethnicity"],
        "nationality": p["nationality"],
        "skinTone": p["skinTone"],
        "hairStyle": hair_style,
        "hairColor": hair_color,
        "eyeColor": "natural realistic",
        "bodyType": "average healthy",
        "clothing": {
            "top": wardrobe["top"],
            "bottom": wardrobe["bottom"],
            "footwear": wardrobe["footwear"],
            "accessories": wardrobe["accessories"],
        },
        "wardrobeNote": wardrobe["note"],
        "brandColorWords": colors,
        "background": background,
        "lighting": "soft daylight, commercial lifestyle lighting, no harsh shadows",
        "camera": {
            "orientation": "Vertical",
            "aspectRatio": "9:16",
            "shot": "Medium",
            "lens": "85mm",
        },
        "bodyLanguage": (
            "natural standing pose, looking at camera, relaxed shoulders, "
            "friendly smile, open hands, professional presenter"
        ),
        "presentationStyle": "Calm and trustworthy product demonstrator — ideal customer, not influencer",
        "voice": {
            "gender": p["gender"],
            "accent": p["nationality"],
            "style": validated["voice"],
            "emotion": validated["tone"],
            "speed": "natural conversational",
            "pitch": "natural mid range",
        },
        "forbidden": [
            "influencer pose",
            "selfie pose",
            "dancing",
            "holding phone",
            "unboxing",
            "TikTok creator",
            "YouTuber",
            "Instagram creator",
        ],
    }


def build_heygen_prompt(validated: dict, profile: dict) -> str:
    """Stage 9: ONE clean HeyGen prompt — ideal customer only."""
    p = validated["persona"]
    gender_word = "male" if p["gender"] == "Male" else "female"
    c = profile["clothing"]

    prompt = (
        f"Photorealistic {p['age']}-year-old {p['descriptor']} {gender_word} with {p['skinTone']} skin tone, "
        f"{profile['hairStyle']}, {profile['hairColor']} hair, "
        f"wearing {c['top']}, {c['bottom']}, and {c['footwear']}. "
        f"Standing inside {profile['background']}. "
        f"Looking directly into the camera with a friendly smile and relaxed posture. "
        f"Calm and trustworthy product demonstrator representing the ideal {validated['brand']} customer. "
        f"Soft daylight. Commercial lifestyle photography. Vertical 9:16. Medium shot. "
        f"Premium advertising quality. {validated['visualStyle']} aesthetic. "
        f"Believable real human. Not an influencer, not a content creator, not a selfie, not unboxing."
    )
    return clip(prompt, HEYGEN_PROMPT_MAX)


def run_avatar_pipeline(brand_data: dict, persona_index: int = 0) -> dict:
    """
    Full redesigned pipeline. Returns plan Stage 10 shape plus legacy keys
    for API compatibility (avatarSpec / heygenPrompt).
    """
    source = extract_avatar_source(brand_data, persona_index)
    validated = build_validated_persona(source)
    profile = build_avatar_profile(validated)
    heygen_prompt = build_heygen_prompt(validated, profile)

    result = {
        "avatarProfile": profile,
        "validatedPersona": validated,
        "prompt": heygen_prompt,
        "heygenPrompt": heygen_prompt,
        # Legacy alias used by existing API/UI
        "avatarSpec": {
            **{k: profile[k] for k in (
                "brandName", "avatarName", "age", "gender", "ethnicity",
                "nationality", "skinTone", "hairStyle", "hairColor", "eyeColor",
                "bodyType", "clothing", "background", "lighting", "camera",
                "presentationStyle", "voice",
            )},
            "bodyLanguage": profile["bodyLanguage"],
            "musicStyle": "",
            "avatarPrompt": heygen_prompt,
            "heygenPrompt": heygen_prompt,
        },
    }
    return result
