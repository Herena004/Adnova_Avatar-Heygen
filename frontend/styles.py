"""CSS helpers and brand accent extraction for Streamlit."""

from __future__ import annotations

import re


def first_accent(brand_data: dict | None) -> str:
    if not brand_data:
        return "#C45C26"
    colors = (brand_data.get("brandIdentity") or {}).get("brandColors") or []
    for c in colors:
        c_str = str(c).strip()
        lower = c_str.lower()
        if lower in ("#ffffff", "#fff", "white") or "transparent" in lower:
            continue
        if lower.startswith("#") and len(lower) >= 4:
            return c_str
        if lower.startswith("rgb"):
            nums = re.findall(r"\d+", c_str)
            if len(nums) >= 3:
                r, g, b = int(nums[0]), int(nums[1]), int(nums[2])
                if r > 240 and g > 240 and b > 240:
                    continue
                return f"#{r:02x}{g:02x}{b:02x}"
    return "#C45C26"


def inject_css(accent: str) -> str:
    return f"""
    <style>
      @import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,500;9..144,700&family=DM+Sans:wght@400;500;600&display=swap');

      .stApp {{
        background:
          radial-gradient(1100px 520px at 8% -8%, {accent}28, transparent 55%),
          radial-gradient(800px 420px at 100% 0%, #1a2332 0%, transparent 48%),
          linear-gradient(165deg, #0e1218 0%, #161c26 45%, #0f141c 100%);
        color: #e8e4dc;
        font-family: 'DM Sans', sans-serif;
      }}
      h1, h2, h3, .brand-title {{
        font-family: 'Fraunces', Georgia, serif !important;
        letter-spacing: -0.02em;
      }}
      .hero-brand {{
        font-family: 'Fraunces', Georgia, serif;
        font-size: clamp(2rem, 4vw, 2.75rem);
        font-weight: 700;
        margin: 0 0 0.35rem 0;
        color: #f4efe6;
      }}
      .hero-sub {{
        color: #a8a296;
        font-size: 1.05rem;
        margin-bottom: 1.5rem;
        line-height: 1.45;
      }}
      .pipeline-card {{
        border: 1px solid {accent}40;
        border-left: 3px solid {accent};
        background: rgba(255,255,255,0.035);
        padding: 0.65rem 0.9rem;
        border-radius: 4px;
        margin-bottom: 0.4rem;
      }}
      .pipeline-card p {{
        margin: 0;
        color: #d8d2c6;
        font-size: 0.92rem;
      }}
      .persona-chip {{
        border: 1px solid {accent}66;
        background: rgba(255,255,255,0.03);
        padding: 0.95rem 1rem;
        border-radius: 4px;
        margin-bottom: 0.65rem;
        min-height: 7.5rem;
      }}
      .status-pill {{
        display: inline-block;
        padding: 0.15rem 0.55rem;
        border-radius: 999px;
        background: {accent}33;
        border: 1px solid {accent};
        color: #f4efe6;
        font-size: 0.75rem;
        font-weight: 600;
      }}
      div[data-testid="stButton"] > button[kind="primary"] {{
        border: 1px solid {accent};
        background: {accent};
        color: #0e1218;
        font-weight: 600;
      }}
      .glass-load {{
        border: 1px solid rgba(255,255,255,0.12);
        background: rgba(20,26,34,0.72);
        backdrop-filter: blur(10px);
        padding: 2rem;
        border-radius: 8px;
        text-align: center;
      }}
      .glass-load h2 {{
        font-family: 'Fraunces', Georgia, serif;
        color: #f4efe6;
      }}
      section[data-testid="stSidebar"] {{
        background: #0c1016;
        border-right: 1px solid #ffffff12;
      }}
    </style>
    """
