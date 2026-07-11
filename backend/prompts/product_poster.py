"""Product Poster prompt builder — Brand JSON → ≤1000-char HeyGen prompt."""

from . import clip, extract_brand_colors, extract_brand_fields


def build_product_poster_prompt(brand_data: dict, persona_index: int = 0) -> str:
    brand = extract_brand_fields(brand_data)
    colors = extract_brand_colors(brand_data)

    prompt = (
        f"Premium ecommerce product poster for {brand['brand_name']}. "
        f"Hero product: {brand['primary_product']}. "
        f"Also feature: {brand['secondary_products']}. "
        f"Industry: {brand['industry']}. Value: {brand['value_proposition']}. "
        f"Visual style: {brand['visual_style']}. "
        f"Brand colors {colors['primary']} and {colors['secondary']}. "
        f"Clean lifestyle packshot, magazine-quality composition, soft shadows, "
        f"minimal typography space, Behance-level product advertising still, "
        f"no people unless needed for scale, photorealistic commercial photography."
    )
    return clip(prompt)
