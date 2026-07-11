"""Avatar Board — redesigned multi-stage pipeline (plan.txt)."""

from agents import run_avatar_pipeline


def build_avatar_board_prompt(brand_data: dict, persona_index: int = 0) -> str:
    result = run_avatar_pipeline(brand_data, persona_index)
    return result["heygenPrompt"]


def build_avatar_spec(brand_data: dict, persona_index: int = 0) -> dict:
    """Returns full Stage-10 payload (includes avatarSpec alias)."""
    return run_avatar_pipeline(brand_data, persona_index)
