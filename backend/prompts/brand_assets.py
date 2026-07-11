"""Brand Assets / Logo prompt builder — Brand JSON → ≤1000-char HeyGen prompt."""

from . import clip, extract_brand_colors, extract_brand_fields


def build_brand_assets_prompt(brand_data: dict, persona_index: int = 0) -> str:
    brand = extract_brand_fields(brand_data)
    colors = extract_brand_colors(brand_data)

    prompt = (
        f"Premium brand identity asset for {brand['brand_name']}. "
        f"Industry: {brand['industry']}. Positioning: {brand['brand_positioning']}. "
        f"Create a polished logo lockup / brand mark presentation on a clean studio backdrop. "
        f"Typography mood: {brand['fonts']}. Visual style: {brand['visual_style']}. "
        f"Primary color {colors['primary']}, secondary {colors['secondary']}. "
        f"Minimal, timeless, Fortune-500 brand guidelines board aesthetic, "
        f"vector-like clarity, centered logo mark with subtle brand atmosphere, "
        f"no clutter, professional brand assets mockup."
    )
    return clip(prompt)
