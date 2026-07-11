"""Advertisement prompt builder — Brand JSON → ≤1000-char HeyGen prompt."""

from . import (
    clip,
    extract_brand_colors,
    extract_brand_fields,
    extract_creative_fields,
    get_persona,
)


def build_advertisement_prompt(brand_data: dict, persona_index: int = 0) -> str:
    brand = extract_brand_fields(brand_data)
    colors = extract_brand_colors(brand_data)
    creative = extract_creative_fields(brand_data)

    persona_bit = ""
    try:
        persona = get_persona(brand_data, persona_index)
        persona_bit = (
            f"Target: {persona['persona_name']}, {persona['age']}, {persona['gender']}. "
            f"Angle: {persona['recommended_ad_angles'] or persona['buying_motivations'] or 'aspirational'}. "
        )
    except ValueError:
        persona_bit = ""

    hooks = creative["hook_styles"] or creative["recommended_directions"] or brand["tone"]

    prompt = (
        f"Scroll-stopping social advertisement creative for {brand['brand_name']}. "
        f"Product: {brand['primary_product']}. CTA: {brand['cta']}. "
        f"{persona_bit}"
        f"Hooks/style: {hooks}. Voice: {brand['voice'] or brand['communication_style']}. "
        f"Offer: {brand['offer_summary'] or brand['value_proposition']}. "
        f"Visual style: {brand['visual_style']}. Colors {colors['primary']}, {colors['secondary']}. "
        f"High-impact campaign still, bold composition, premium ad agency look, "
        f"photorealistic marketing visual for {brand['markets'] or brand['country']}."
    )
    return clip(prompt)
