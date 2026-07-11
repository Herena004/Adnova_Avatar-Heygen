"""
ADNOVA Brand Persona Avatar Generator — Streamlit frontend

Flow: Upload Brand JSON → Persona → Agent preview → HeyGen → Result / History
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path

import streamlit as st

from api_client import (
    PIPELINES,
    ApiError,
    DEFAULT_BACKEND,
    delete_history,
    generate,
    health,
    history_image_url,
    list_history,
    preview_avatar_spec,
)
from styles import first_accent, inject_css

SAMPLE_PATH = Path(__file__).parent / "sample_brand.json"

st.set_page_config(
    page_title="ADNOVA Brand Persona Avatar",
    page_icon="◈",
    layout="wide",
    initial_sidebar_state="expanded",
)

AGENT_STEPS = [
    "JSON Filter (no competitor/ads)",
    "Data Validation",
    "Persona Enrichment",
    "Brand Matching",
    "Geography",
    "Background / Scene",
    "Body Language",
    "Camera",
    "HeyGen Prompt",
    "HeyGen Avatar API",
]


def init_state():
    defaults = {
        "screen": "upload",
        "brand_data": None,
        "persona_index": 0,
        "pipeline": "avatar_board",
        "result": None,
        "history_entry": None,
        "avatar_preview": None,
        "backend_url": os.getenv("BACKEND_URL", DEFAULT_BACKEND),
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def go(screen: str):
    st.session_state.screen = screen


def brand_name(data: dict | None) -> str:
    if not data:
        return "ADNOVA"
    return (data.get("brandIdentity") or {}).get("brandName", "Brand")


def validate_brand(data: dict) -> str | None:
    if not isinstance(data, dict):
        return "JSON root must be an object"
    bi = data.get("brandIdentity")
    if not isinstance(bi, dict) or not bi.get("brandName"):
        return "Missing brandIdentity.brandName"
    if not (data.get("idealClientProfiles") or []):
        return "Missing idealClientProfiles (needed for avatar generation)"
    return None


def sidebar():
    accent = first_accent(st.session_state.brand_data)
    st.sidebar.markdown("### ADNOVA")
    st.sidebar.caption("Brand Persona Avatar Generator")
    st.session_state.backend_url = st.sidebar.text_input(
        "Backend URL", value=st.session_state.backend_url
    )
    try:
        h = health(st.session_state.backend_url)
        ok = h.get("api_key_configured")
        st.sidebar.success("Backend online") if h.get("status") == "ok" else st.sidebar.warning("Backend issue")
        st.sidebar.markdown(
            f"**HeyGen key:** {'configured' if ok else 'missing'}  \n"
            f"**Accent:** `{accent}`"
        )
    except Exception as e:
        st.sidebar.error(f"Backend unreachable\n\n{e}")

    st.sidebar.divider()
    nav = [
        ("upload", "1 · Upload JSON"),
        ("personas", "2 · Personas"),
        ("studio", "3 · Generate"),
        ("history", "History"),
    ]
    for key, label in nav:
        disabled = key in ("personas", "studio") and not st.session_state.brand_data
        if st.sidebar.button(label, use_container_width=True, disabled=disabled, key=f"nav_{key}"):
            go(key)
            st.rerun()


def screen_upload():
    accent = first_accent(st.session_state.brand_data)
    st.markdown(inject_css(accent), unsafe_allow_html=True)
    st.markdown('<p class="hero-brand">ADNOVA</p>', unsafe_allow_html=True)
    st.markdown(
        '<p class="hero-sub">Upload Brand Research JSON. Multi-agent Creative Director builds a '
        "HeyGen-ready talking avatar of your ideal customer.</p>",
        unsafe_allow_html=True,
    )

    col1, col2 = st.columns([2, 1], gap="large")
    with col1:
        uploaded = st.file_uploader(
            "Brand research JSON",
            type=["json"],
            help="Must include brandIdentity and idealClientProfiles",
        )
        if uploaded:
            try:
                data = json.loads(uploaded.read().decode("utf-8"))
                err = validate_brand(data)
                if err:
                    st.error(err)
                else:
                    st.session_state.brand_data = data
                    st.session_state.persona_index = 0
                    st.session_state.result = None
                    st.session_state.avatar_preview = None
                    go("personas")
                    st.rerun()
            except json.JSONDecodeError as e:
                st.error(f"Invalid JSON: {e}")

    with col2:
        st.markdown("##### Quick start")
        if st.button("Load sample (Allbirds)", use_container_width=True, type="primary"):
            data = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
            st.session_state.brand_data = data
            st.session_state.persona_index = 0
            st.session_state.avatar_preview = None
            go("personas")
            st.rerun()
        if st.button("Open history", use_container_width=True):
            go("history")
            st.rerun()

        st.markdown("##### Pipeline")
        for step in AGENT_STEPS:
            st.markdown(f"- {step}")


def screen_personas():
    data = st.session_state.brand_data
    if not data:
        go("upload")
        st.rerun()
        return

    bi = data.get("brandIdentity") or {}
    accent = first_accent(data)
    st.markdown(inject_css(accent), unsafe_allow_html=True)
    st.markdown(f'<p class="hero-brand">{brand_name(data)}</p>', unsafe_allow_html=True)
    st.markdown(
        f'<p class="hero-sub">{bi.get("industry", "")} · {bi.get("visualStyle", "")} · '
        f'{bi.get("geography", {}).get("country", "")}</p>',
        unsafe_allow_html=True,
    )

    m1, m2, m3 = st.columns(3)
    m1.metric("Primary product", (bi.get("productInfo") or {}).get("primary") or "—")
    m2.metric("Tone", bi.get("tone") or "—")
    colors = bi.get("brandColors") or []
    m3.metric("Brand colors", str(len(colors)))

    personas = data.get("idealClientProfiles") or []
    st.subheader("Ideal client profiles")
    st.caption("Select the persona the avatar should represent.")

    cols = st.columns(min(3, max(1, len(personas))))
    for i, p in enumerate(personas):
        with cols[i % len(cols)]:
            selected = st.session_state.persona_index == i
            border = accent if selected else "#ffffff22"
            st.markdown(
                f'<div class="persona-chip" style="border-color:{border}">'
                f'<strong>{p.get("name", "Persona")}</strong> '
                f'<span class="status-pill">{p.get("avatarLabel", "")}</span><br/>'
                f'{p.get("age", "")} · {p.get("gender", "")} · {p.get("incomeLevel", "")}<br/>'
                f'<span style="color:#a8a296">{p.get("summary", "")}</span></div>',
                unsafe_allow_html=True,
            )
            if st.button(
                "Selected" if selected else "Select",
                key=f"pick_{i}",
                use_container_width=True,
                type="primary" if selected else "secondary",
            ):
                st.session_state.persona_index = i
                st.session_state.avatar_preview = None
                st.rerun()

    st.divider()
    c1, c2 = st.columns(2)
    with c1:
        if st.button("Continue to generate →", use_container_width=True, type="primary"):
            go("studio")
            st.rerun()
    with c2:
        if st.button("← Back to upload", use_container_width=True):
            go("upload")
            st.rerun()


def screen_studio():
    data = st.session_state.brand_data
    if not data:
        go("upload")
        st.rerun()
        return

    personas = data.get("idealClientProfiles") or []
    if not personas:
        st.error("No personas in JSON.")
        return

    idx = min(st.session_state.persona_index, len(personas) - 1)
    st.session_state.persona_index = idx
    p = personas[idx]
    accent = first_accent(data)
    st.markdown(inject_css(accent), unsafe_allow_html=True)

    st.markdown('<p class="hero-brand">Generate avatar</p>', unsafe_allow_html=True)
    st.markdown(
        f'<p class="hero-sub">Persona: <strong>{p.get("name")}</strong> · '
        f'{brand_name(data)}</p>',
        unsafe_allow_html=True,
    )

    left, right = st.columns([1.2, 1], gap="large")

    with left:
        st.markdown("##### Agent pipeline")
        for step in AGENT_STEPS:
            st.markdown(f'<div class="pipeline-card"><p>{step}</p></div>', unsafe_allow_html=True)

        if st.button("Preview avatar spec (no HeyGen)", use_container_width=True):
            try:
                with st.spinner("Running filtered persona pipeline…"):
                    preview = preview_avatar_spec(
                        st.session_state.backend_url, data, idx
                    )
                st.session_state.avatar_preview = preview
                st.rerun()
            except ApiError as e:
                st.error(str(e))

        if st.button(
            "Generate with HeyGen",
            use_container_width=True,
            type="primary",
        ):
            st.session_state.pipeline = "avatar_board"
            go("loading")
            st.rerun()

        st.divider()
        st.markdown("##### Other assets")
        o1, o2, o3 = st.columns(3)
        for col, key in zip(
            [o1, o2, o3],
            ["product_poster", "advertisement", "brand_assets"],
        ):
            with col:
                meta = PIPELINES[key]
                if st.button(meta["label"], key=f"other_{key}", use_container_width=True):
                    st.session_state.pipeline = key
                    go("loading")
                    st.rerun()

    with right:
        preview = st.session_state.avatar_preview
        if preview:
            vp = preview.get("validatedPersona") or {}
            ap = preview.get("avatarProfile") or preview.get("avatarSpec") or {}
            persona = (vp.get("persona") or {}) if isinstance(vp, dict) else {}
            st.markdown("##### Validated persona")
            st.markdown(
                f"**{persona.get('name') or ap.get('avatarName')}** · "
                f"{persona.get('age') or ap.get('age')} · "
                f"{persona.get('gender') or ap.get('gender')}  \n"
                f"{persona.get('nationality') or ap.get('nationality')} · "
                f"{persona.get('skinTone') or ap.get('skinTone')}  \n"
                f"Background: {ap.get('background', '—')}"
            )
            with st.expander("validatedPersona", expanded=False):
                st.json(vp)
            with st.expander("avatarProfile", expanded=False):
                st.json(ap)
            st.caption("HeyGen prompt (no competitor/ad data)")
            st.code(
                preview.get("heygenPrompt")
                or preview.get("prompt")
                or (ap.get("heygenPrompt") if isinstance(ap, dict) else "")
                or "",
                language=None,
            )
        else:
            st.info(
                "Run **Preview avatar spec** to inspect the filtered Creative Director "
                "output before calling HeyGen. Competitor ads are never used."
            )


def screen_loading():
    data = st.session_state.brand_data
    pipeline = st.session_state.pipeline or "avatar_board"
    if not data:
        go("upload")
        st.rerun()
        return

    accent = first_accent(data)
    st.markdown(inject_css(accent), unsafe_allow_html=True)
    label = PIPELINES.get(pipeline, {}).get("label", pipeline)

    if pipeline == "avatar_board":
        steps_html = "".join(f"<li>{s}</li>" for s in AGENT_STEPS)
        st.markdown(
            f'<div class="glass-load"><h2>Generating {label}</h2>'
            f"<ol style='text-align:left;display:inline-block'>{steps_html}</ol></div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<div class="glass-load"><h2>Generating {label}</h2>'
            f"<p>Prompt builder → HeyGen → download</p></div>",
            unsafe_allow_html=True,
        )

    with st.spinner(f"Working… HeyGen can take several minutes"):
        try:
            result = generate(
                st.session_state.backend_url,
                pipeline,
                data,
                st.session_state.persona_index,
            )
            st.session_state.result = result
            if result.get("avatarProfile") or result.get("avatarSpec"):
                st.session_state.avatar_preview = {
                    "avatarProfile": result.get("avatarProfile"),
                    "validatedPersona": result.get("validatedPersona"),
                    "heygenPrompt": result.get("heygenPrompt") or result.get("prompt"),
                    "prompt": result.get("prompt"),
                    "avatarSpec": result.get("avatarSpec"),
                }
            go("result")
            st.rerun()
        except ApiError as e:
            st.error(f"Generation failed: {e}")
            if st.button("Back"):
                go("studio")
                st.rerun()
        except Exception as e:
            st.error(f"Unexpected error: {e}")
            if st.button("Back"):
                go("studio")
                st.rerun()


def screen_result():
    result = st.session_state.result
    if not result:
        go("studio")
        st.rerun()
        return

    data = st.session_state.brand_data or result.get("brandData")
    accent = first_accent(data)
    st.markdown(inject_css(accent), unsafe_allow_html=True)

    asset_type = result.get("assetType", "")
    label = PIPELINES.get(asset_type, {}).get("label", asset_type)
    st.markdown(f'<p class="hero-brand">{label}</p>', unsafe_allow_html=True)
    st.caption(
        f"{brand_name(data)} · History `{result.get('historyId')}` · "
        f"Look `{result.get('heygenLookId')}`"
    )

    img_col, meta_col = st.columns([1.3, 1], gap="large")
    img_b64 = result.get("image", "")

    with img_col:
        if img_b64:
            raw = base64.b64decode(img_b64)
            st.image(raw, use_container_width=True)
            st.download_button(
                "Download PNG",
                data=raw,
                file_name=f"{result.get('historyId', 'avatar')}_{asset_type}.png",
                mime="image/png",
                type="primary",
                use_container_width=True,
            )

    with meta_col:
        spec = result.get("avatarSpec") or result.get("avatarProfile")
        vp = result.get("validatedPersona")
        if spec or vp:
            st.markdown("##### Ideal customer avatar")
            name = (spec or {}).get("avatarName") or ((vp or {}).get("persona") or {}).get("name")
            age = (spec or {}).get("age")
            gender = (spec or {}).get("gender")
            st.markdown(
                f"**{name}**  \n"
                f"{age} · {gender} · {(spec or {}).get('nationality', '')}  \n"
                f"{((spec or {}).get('clothing') or {}).get('top', '')}"
            )
            if vp:
                with st.expander("validatedPersona"):
                    st.json(vp)
            if result.get("avatarProfile"):
                with st.expander("avatarProfile"):
                    st.json(result["avatarProfile"])
            elif spec:
                with st.expander("Avatar spec JSON"):
                    st.json(spec)
        with st.expander("HeyGen prompt"):
            st.code(result.get("heygenPrompt") or result.get("prompt", ""), language=None)

        if st.button("Regenerate", use_container_width=True):
            go("loading")
            st.rerun()
        if st.button("Change persona", use_container_width=True):
            go("personas")
            st.rerun()
        if st.button("History", use_container_width=True):
            go("history")
            st.rerun()


def screen_history():
    accent = first_accent(st.session_state.brand_data)
    st.markdown(inject_css(accent), unsafe_allow_html=True)
    st.markdown('<p class="hero-brand">History</p>', unsafe_allow_html=True)

    try:
        items = list_history(st.session_state.backend_url)
    except Exception as e:
        st.error(f"Could not load history: {e}")
        return

    if not items:
        st.info("No generated assets yet.")
        return

    types = sorted({i.get("assetType", "unknown") for i in items})
    filt = st.multiselect("Filter by type", types, default=types)
    filtered = [i for i in items if i.get("assetType") in filt]

    for item in filtered:
        cols = st.columns([3, 1, 1, 1])
        with cols[0]:
            st.markdown(
                f"**{item.get('brandName')}** · "
                f"{PIPELINES.get(item.get('assetType'), {}).get('label', item.get('assetType'))}  \n"
                f"{item.get('personaName') or '—'} · `{item.get('id')}` · "
                f"{(item.get('createdAt') or '')[:19]}"
            )
        with cols[1]:
            if st.button("View", key=f"view_{item['id']}"):
                st.session_state.history_entry = item
                go("historyView")
                st.rerun()
        with cols[2]:
            st.link_button(
                "Image",
                history_image_url(st.session_state.backend_url, item["id"]),
            )
        with cols[3]:
            if st.button("Delete", key=f"del_{item['id']}"):
                try:
                    delete_history(st.session_state.backend_url, item["id"])
                    st.rerun()
                except ApiError as e:
                    st.error(str(e))


def screen_history_view():
    item = st.session_state.history_entry
    if not item:
        go("history")
        st.rerun()
        return

    accent = first_accent(item.get("brandData") or st.session_state.brand_data)
    st.markdown(inject_css(accent), unsafe_allow_html=True)
    label = PIPELINES.get(item.get("assetType"), {}).get("label", item.get("assetType"))
    st.markdown(
        f'<p class="hero-brand">{item.get("brandName")} — {label}</p>',
        unsafe_allow_html=True,
    )
    url = history_image_url(st.session_state.backend_url, item["id"])
    st.image(url, use_container_width=True)

    if item.get("avatarSpec"):
        with st.expander("Avatar spec", expanded=True):
            st.json(item["avatarSpec"])
    with st.expander("Prompt"):
        st.code(item.get("prompt", ""), language=None)

    if st.button("← Back to history"):
        go("history")
        st.rerun()


def main():
    init_state()
    sidebar()
    screen = st.session_state.screen
    routes = {
        "upload": screen_upload,
        "personas": screen_personas,
        "studio": screen_studio,
        "loading": screen_loading,
        "result": screen_result,
        "history": screen_history,
        "historyView": screen_history_view,
    }
    routes.get(screen, screen_upload)()


if __name__ == "__main__":
    main()
