#!/usr/bin/env python3
"""Generate OLED icon overlay + mask, Favorites hero, sample cover art, and Game Showcase."""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import sys
from pathlib import Path

import numpy as np
from google import genai
from google.genai import types
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

PROJECT_ROOT = Path(__file__).resolve().parent.parent

WALLPAPER_BUILD = PROJECT_ROOT / "build" / "laser-circuit-oled" / "wallpapers" / "external.png"

RAW_OVERLAY = PROJECT_ROOT / "raw_assets" / "laser-circuit-oled" / "icon_overlays" / "default" / "overlay.png"
META_OVERLAY = RAW_OVERLAY.with_suffix(".meta.json")
BUILD_OVERLAY = PROJECT_ROOT / "build" / "laser-circuit-oled" / "icon_overlays" / "default" / "overlay.png"
BUILD_MASK = PROJECT_ROOT / "build" / "laser-circuit-oled" / "icon_overlays" / "default" / "mask.png"

RAW_FAV_HERO = PROJECT_ROOT / "raw_assets" / "laser-circuit-oled" / "smart_folders" / "favorites" / "hero.png"
META_FAV_HERO = RAW_FAV_HERO.with_suffix(".meta.json")
BUILD_FAV_HERO = PROJECT_ROOT / "build" / "laser-circuit-oled" / "smart_folders" / "favorites" / "hero.png"

SAMPLE_COVER = PROJECT_ROOT / "qa_captures" / "sample_game_cover.png"
GAME_SHOWCASE = PROJECT_ROOT / "qa_captures" / "game_showcase_oled.png"

TARGET_WIDTH = 1920
TARGET_HEIGHT = 1080
BLACK_CRUSH_THRESHOLD = 8

OVERLAY_PROMPT = (
    "Precision-engineered futuristic 1:1 square video game icon border frame strictly matching "
    "the exact laser-carved PCB circuit style, line sharpness, and neon palette of the reference "
    "image. Render ONLY a thin, crisp, symmetrical glowing rounded-square border hugging strictly "
    "the outer 8% edge of the canvas (rounded corners matching ~12% corner radius), built from "
    "razor-sharp 45-degree and 90-degree electric cyan (#00F0FF) and hot magenta (#FF00AA) "
    "micro-circuit traces, tiny glowing solder nodes, subtle ultraviolet (#6A00FF) accents, and "
    "small laser orange-gold (#FF6B00) spark highlights at two opposite corners. "
    "CRITICAL: The entire inner 84% square interior MUST be 100% pure solid pitch-black #000000, "
    "completely empty, zero haze, zero fog, zero glow bleed into the middle, zero gridlines, "
    "zero inner box, zero center emblem, zero text, zero letters, zero numbers, zero watermarks. "
    "Outer background outside the rounded corners must also be pure solid #000000."
)

FAV_HERO_PROMPT = (
    "Full-screen 16:9 OLED dark wallpaper hero banner for a retro gaming 'Favorites' smart folder, "
    "strictly matching the exact laser-carved PCB circuit aesthetic, razor-sharp 45-degree and "
    "90-degree trace geometry, and neon color palette of the reference image on a pure pitch-black "
    "#000000 background. Along the outer left, right, and bottom-corner perimeter, render matching "
    "precision electric cyan (#00F0FF) and hot magenta (#FF00AA) laser-etched circuit traces with "
    "tiny solder vias. In the upper-center focal zone, render a stunning, geometric, "
    "precision-engineered Laser-Carved Favorites Star Emblem: a sleek five-pointed crystalline "
    "circuitry star crest sculpted from glowing molten laser-gold (#FF6B00), electric cyan "
    "(#00F0FF), and hot magenta (#FF00AA) circuit pathways, with active high-energy laser beams "
    "etching its outer facets and crisp directional sparks. CRITICAL SAFE ZONES: Keep the very top "
    "6% status bar strip (especially the far top-left and far top-right corners) dark, quiet, and "
    "clean #000000. Keep the lower-center horizontal band (bottom 22%) calm pure #000000 so "
    "launcher title text and folder logos sit cleanly over it. "
    "NEGATIVE CONSTRAINTS: Zero text, zero letters, zero numbers, zero words, zero logos, zero "
    "buttons, zero UI mockups, zero game consoles, zero watermarks."
)

SAMPLE_COVER_PROMPT = (
    "Vibrant, richly illustrated 1:1 retro-modern fantasy action-RPG video game box cover art "
    "(completely original IP): a heroic armored explorer holding a glowing relic blade standing on "
    "a sunlit floating emerald cliff overlooking an ancient golden citadel, cascading waterfalls, "
    "and a sweeping cerulean sky filled with sunlit clouds and a glowing crystal airship. Rich "
    "saturated blues, emerald greens, warm sunlit golds, crisp painted anime-JRPG illustration "
    "style. Pure full-bleed artwork edge-to-edge. "
    "NEGATIVE CONSTRAINTS: NO text, NO title, NO letters, NO logos, NO ratings badges, NO "
    "borders, NO frames, NO console branding, NO watermarks."
)


def load_dotenv_if_present(env_path: Path) -> None:
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def extract_image_bytes(data: object) -> bytes:
    if isinstance(data, bytes):
        return data
    if isinstance(data, str):
        return base64.b64decode(data)
    raise TypeError(f"Unsupported image data type: {type(data)!r}")


def generate_image(
    client: genai.Client,
    model: str,
    prompt: str,
    aspect_ratio: str,
    image_size: str,
    ref_image_path: Path | None = None,
) -> tuple[bytes, str, str | None, str]:
    ref_bytes = ref_image_path.read_bytes() if ref_image_path else None
    try:
        if ref_bytes is not None:
            inter_input: object = [
                {"type": "text", "text": prompt},
                {
                    "type": "image",
                    "data": base64.b64encode(ref_bytes).decode("utf-8"),
                    "mime_type": "image/png",
                },
            ]
        else:
            inter_input = prompt

        interaction = client.interactions.create(
            model=model,
            input=inter_input,
            response_format={
                "type": "image",
                "aspect_ratio": aspect_ratio,
                "image_size": image_size,
            },
        )
        out_img = getattr(interaction, "output_image", None)
        if out_img is None or not getattr(out_img, "data", None):
            raise RuntimeError(
                f"No output_image returned (status={getattr(interaction, 'status', None)})"
            )
        return (
            extract_image_bytes(out_img.data),
            getattr(out_img, "mime_type", None) or "unknown",
            getattr(interaction, "id", None),
            "interactions.create",
        )
    except Exception as exc:
        print(f"[warn] interactions.create failed: {exc}", file=sys.stderr)
        print("[info] Falling back to models.generate_content...", file=sys.stderr)

    contents: object = prompt
    if ref_bytes is not None:
        contents = [
            types.Part.from_text(text=prompt),
            types.Part.from_bytes(data=ref_bytes, mime_type="image/png"),
        ]
    response = client.models.generate_content(
        model=model,
        contents=contents,
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE"],
            image_config=types.ImageConfig(
                aspect_ratio=aspect_ratio,
                image_size=image_size,
            ),
        ),
    )
    for cand in response.candidates or []:
        if not cand.content:
            continue
        for part in cand.content.parts or []:
            inline = getattr(part, "inline_data", None)
            if inline and getattr(inline, "data", None):
                return (
                    extract_image_bytes(inline.data),
                    getattr(inline, "mime_type", None) or "unknown",
                    None,
                    "models.generate_content",
                )
    raise RuntimeError("No image inline_data returned by models.generate_content")


def ensure_generated(
    client: genai.Client | None,
    model: str,
    out_path: Path,
    meta_path: Path | None,
    prompt: str,
    aspect_ratio: str,
    image_size: str,
    ref_image_path: Path | None,
    force: bool,
) -> None:
    if out_path.is_file() and not force:
        print(f"[skip] Already exists: {out_path}")
        return
    if client is None:
        raise RuntimeError(f"GEMINI_API_KEY required to generate missing asset: {out_path}")

    img_bytes, mime_type, interaction_id, api_path = generate_image(
        client=client,
        model=model,
        prompt=prompt,
        aspect_ratio=aspect_ratio,
        image_size=image_size,
        ref_image_path=ref_image_path,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(io.BytesIO(img_bytes)) as im:
        im.load()
        raw_size = list(im.size)
        im.save(out_path, format="PNG")

    if meta_path is not None:
        meta = {
            "model": model,
            "api_path": api_path,
            "interaction_id": interaction_id,
            "mime_type": mime_type,
            "raw_size": raw_size,
            "aspect_ratio": aspect_ratio,
            "image_size": image_size,
            "reference_image": str(ref_image_path) if ref_image_path else None,
            "prompt": prompt,
        }
        meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"[ok] Generated via {api_path} ({model}): {out_path} {raw_size} mime={mime_type}")


def center_crop_and_resize(img: Image.Image, target_w: int, target_h: int) -> Image.Image:
    src_w, src_h = img.size
    target_ratio = target_w / target_h
    src_ratio = src_w / src_h
    if src_ratio > target_ratio:
        new_w = round(src_h * target_ratio)
        left = (src_w - new_w) // 2
        img = img.crop((left, 0, left + new_w, src_h))
    elif src_ratio < target_ratio:
        new_h = round(src_w / target_ratio)
        top = (src_h - new_h) // 2
        img = img.crop((0, top, src_w, top + new_h))
    if img.size != (target_w, target_h):
        img = img.resize((target_w, target_h), Image.Resampling.LANCZOS)
    return img


def postprocess_oled_hero(raw_path: Path, build_path: Path) -> dict[str, object]:
    with Image.open(raw_path) as im:
        rgb = im.convert("RGB")
        raw_size = list(rgb.size)
        resized = center_crop_and_resize(rgb, TARGET_WIDTH, TARGET_HEIGHT)
    arr = np.asarray(resized, dtype=np.uint8).copy()
    mask_crush = (
        (arr[:, :, 0] < BLACK_CRUSH_THRESHOLD)
        & (arr[:, :, 1] < BLACK_CRUSH_THRESHOLD)
        & (arr[:, :, 2] < BLACK_CRUSH_THRESHOLD)
    )
    arr[mask_crush] = 0

    h, w, _ = arr.shape
    pure_black_all = float(np.mean(np.all(arr == 0, axis=2)) * 100.0)
    top_6_black = float(np.mean(np.all(arr[: int(h * 0.06), :] == 0, axis=2)) * 100.0)
    top_corners_black = float(
        np.mean(
            np.concatenate(
                [
                    np.all(arr[: int(h * 0.06), : int(w * 0.20)] == 0, axis=2).ravel(),
                    np.all(arr[: int(h * 0.06), int(w * 0.80) :] == 0, axis=2).ravel(),
                ]
            )
        )
        * 100.0
    )
    bottom_20_center_black = float(
        np.mean(np.all(arr[int(h * 0.80) :, int(w * 0.22) : int(w * 0.78)] == 0, axis=2)) * 100.0
    )

    build_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr, mode="RGB").save(build_path, format="PNG", optimize=True)
    return {
        "raw_size": raw_size,
        "final_size": [TARGET_WIDTH, TARGET_HEIGHT],
        "pure_black_pct": round(pure_black_all, 2),
        "top_6_black_pct": round(top_6_black, 2),
        "top_corners_black_pct": round(top_corners_black, 2),
        "bottom_20_center_black_pct": round(bottom_20_center_black, 2),
    }


def make_rounded_rect_mask(size: int, inset: int, radius: int, invert: bool = False) -> Image.Image:
    """Create a 4x supersampled anti-aliased rounded-rectangle L-mode mask."""
    scale = 4
    hi_size = size * scale
    hi_inset = inset * scale
    hi_radius = radius * scale
    bg = 255 if invert else 0
    fg = 0 if invert else 255
    mask = Image.new("L", (hi_size, hi_size), bg)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle(
        [hi_inset, hi_inset, hi_size - 1 - hi_inset, hi_size - 1 - hi_inset],
        radius=hi_radius,
        fill=fg,
    )
    return mask.resize((size, size), Image.Resampling.LANCZOS)


def detect_inner_frame_inset(arr: np.ndarray) -> int:
    """Measure inner edge of the glowing border frame along center horizontal/vertical bands."""
    lum = arr.max(axis=2).astype(np.float32)
    h, w = lum.shape
    band_h = slice(int(h * 0.35), int(h * 0.65))
    band_w = slice(int(w * 0.35), int(w * 0.65))

    profiles = [
        lum[band_h, :96].mean(axis=0),            # left edge -> inward
        lum[band_h, -96:][:, ::-1].mean(axis=0),  # right edge -> inward
        lum[:96, band_w].mean(axis=1),            # top edge -> inward
        lum[-96:, band_w][::-1, :].mean(axis=1),  # bottom edge -> inward
    ]
    insets: list[int] = []
    for prof in profiles:
        bright_idx = np.where(prof[10:] > 42.0)[0]
        if bright_idx.size == 0:
            continue
        # Walk inward from last strong frame pixel to find inner falloff < 24
        last_strong = int(bright_idx[-1] + 10)
        insets.append(last_strong)

    if not insets:
        return 34
    measured = int(round(float(np.median(insets))))
    return max(24, min(52, measured))


def process_overlay_and_mask(raw_path: Path, build_overlay: Path, build_mask: Path) -> dict[str, object]:
    size = 512
    with Image.open(raw_path) as im:
        rgb = center_crop_and_resize(im.convert("RGB"), size, size)
    arr = np.asarray(rgb, dtype=np.float32)
    detected_inset = detect_inner_frame_inset(arr)

    # Mathematical mask.png (pure white squircle/rounded-rect tucked slightly under frame)
    mask_inset = max(16, detected_inset - 6)
    mask_radius = 56
    mask_l = make_rounded_rect_mask(size=size, inset=mask_inset, radius=mask_radius, invert=False)
    mask_rgba = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    mask_rgba.putalpha(mask_l)
    # Keep RGB strictly white wherever alpha > 0, and (0,0,0,0) where transparent
    m_arr = np.asarray(mask_rgba, dtype=np.uint8).copy()
    m_arr[m_arr[:, :, 3] == 0] = (0, 0, 0, 0)
    m_arr[m_arr[:, :, 3] > 0, :3] = 255
    build_mask.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(m_arr, mode="RGBA").save(build_mask, format="PNG", optimize=True)

    # Un-premultiplied luminance/max-channel alpha matting for OLED neon glow on #000000
    max_c = arr.max(axis=2)
    alpha = np.clip((max_c - 10.0) / 245.0, 0.0, 1.0) ** 0.72
    denom = np.maximum(alpha[..., None], 1e-4)
    unmult_rgb = np.clip(arr / denom, 0.0, 255.0)
    unmult_rgb[alpha <= 0.004] = 0.0
    alpha[alpha <= 0.004] = 0.0

    # Strict center transparency punch-out (>= center 70% guaranteed alpha == 0)
    clear_inset = max(detected_inset + 6, 48)
    clear_inset = min(clear_inset, 72)  # guarantees at least [72:440] (~72%) is clear
    clear_radius = max(24, mask_radius - (clear_inset - mask_inset))
    inner_clear_l = make_rounded_rect_mask(size=size, inset=clear_inset, radius=clear_radius, invert=False)
    inner_clear_soft = inner_clear_l.filter(ImageFilter.GaussianBlur(radius=1.8))
    # Guarantee hard zero inside the core 70% box [77:435, 77:435]
    clear_arr = np.asarray(inner_clear_soft, dtype=np.float32) / 255.0
    clear_arr[77:435, 77:435] = 1.0

    alpha_final = alpha * (1.0 - clear_arr)
    alpha_u8 = np.clip(np.round(alpha_final * 255.0), 0, 255).astype(np.uint8)
    # Double-lock center 70%
    alpha_u8[77:435, 77:435] = 0
    rgb_u8 = np.clip(np.round(unmult_rgb), 0, 255).astype(np.uint8)
    rgb_u8[alpha_u8 == 0] = 0

    rgba = np.dstack([rgb_u8, alpha_u8])
    max_center_alpha = int(rgba[77:435, 77:435, 3].max())
    if max_center_alpha != 0:
        raise AssertionError(f"Overlay center 70% not fully transparent: max_alpha={max_center_alpha}")

    build_overlay.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgba, mode="RGBA").save(build_overlay, format="PNG", optimize=True)

    edge_opaque_pct = float(np.mean(rgba[:, :, 3] > 20) * 100.0)
    return {
        "detected_inset_px": detected_inset,
        "mask_inset_px": mask_inset,
        "clear_inset_px": clear_inset,
        "center_70_max_alpha": max_center_alpha,
        "visible_frame_coverage_pct": round(edge_opaque_pct, 2),
    }


def make_horizontal_gradient(w: int, h: int, c1: tuple[int, int, int], c2: tuple[int, int, int]) -> Image.Image:
    t = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :, None]
    a = np.array(c1, dtype=np.float32)[None, None, :]
    b = np.array(c2, dtype=np.float32)[None, None, :]
    grad = np.clip(a * (1.0 - t) + b * t, 0, 255).astype(np.uint8)
    grad = np.repeat(grad, h, axis=0)
    return Image.fromarray(grad, mode="RGB")


def frame_game_cover(cover_rgb: Image.Image, mask_l: Image.Image, overlay_rgba: Image.Image, out_size: int) -> Image.Image:
    art = center_crop_and_resize(cover_rgb.convert("RGB"), 512, 512).convert("RGBA")
    art.putalpha(mask_l)
    composited = Image.alpha_composite(art, overlay_rgba)
    if out_size != 512:
        composited = composited.resize((out_size, out_size), Image.Resampling.LANCZOS)
    return composited


def make_neighbor_cover(base_cover: Image.Image, variant: int) -> Image.Image:
    """Create visually distinct dimmed neighboring covers from the original sample artwork."""
    w, h = base_cover.size
    if variant == 0:
        crop = base_cover.crop((int(w * 0.0), int(h * 0.05), int(w * 0.72), int(h * 0.77)))
        arr = np.asarray(crop.convert("RGB"), dtype=np.float32)
        arr[:, :, 0] *= 1.18
        arr[:, :, 1] *= 0.65
        arr[:, :, 2] *= 0.85
    elif variant == 1:
        crop = base_cover.crop((int(w * 0.25), int(h * 0.22), int(w * 0.98), int(h * 0.95)))
        arr = np.asarray(crop.convert("RGB"), dtype=np.float32)
        arr[:, :, 0] *= 0.60
        arr[:, :, 1] *= 1.15
        arr[:, :, 2] *= 0.92
    elif variant == 2:
        crop = base_cover.crop((int(w * 0.14), int(h * 0.0), int(w * 0.88), int(h * 0.74)))
        arr = np.asarray(crop.convert("RGB"), dtype=np.float32)
        arr[:, :, 0] *= 0.88
        arr[:, :, 1] *= 0.68
        arr[:, :, 2] *= 1.24
    else:
        crop = base_cover.crop((int(w * 0.28), int(h * 0.08), int(w * 1.0), int(h * 0.80)))
        arr = np.asarray(crop.convert("RGB"), dtype=np.float32)
        arr[:, :, 0] *= 1.22
        arr[:, :, 1] *= 0.94
        arr[:, :, 2] *= 0.58
    out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
    out = ImageEnhance.Brightness(out).enhance(0.68)
    out = ImageEnhance.Color(out).enhance(0.88)
    return out


def paste_neon_glow_behind(
    canvas: Image.Image,
    x: int,
    y: int,
    size: int,
    pad: int,
    radius: int,
    blur: int,
    alpha_strength: int,
) -> None:
    box_w = size + pad * 2
    box_h = size + pad * 2
    grad = make_horizontal_gradient(box_w, box_h, (0, 240, 255), (255, 0, 170)).convert("RGBA")
    mask = make_rounded_rect_mask(box_w, inset=pad - 6, radius=radius + 6, invert=False)
    # Soft outer ring only
    mask_arr = np.asarray(mask, dtype=np.float32) * (alpha_strength / 255.0)
    ring_mask = Image.fromarray(np.clip(mask_arr, 0, 255).astype(np.uint8), mode="L")
    ring_mask = ring_mask.filter(ImageFilter.GaussianBlur(radius=blur))
    grad.putalpha(ring_mask)
    canvas.alpha_composite(grad, dest=(x - pad, y - pad))


def render_game_showcase(
    wallpaper_path: Path,
    cover_path: Path,
    mask_path: Path,
    overlay_path: Path,
    out_path: Path,
) -> None:
    canvas = Image.open(wallpaper_path).convert("RGBA")
    cover = Image.open(cover_path).convert("RGB")
    mask_l = Image.open(mask_path).convert("RGBA").split()[3]
    overlay_rgba = Image.open(overlay_path).convert("RGBA")

    # 1. Simulated Android status bar (12:45 left, 120Hz / Wi-Fi / 92% right)
    # Slight translucent scrim test is intentionally omitted so we can inspect raw wallpaper legibility!
    font_status = ImageFont.load_default(size=24)
    draw = ImageDraw.Draw(canvas)
    draw.text((36, 16), "12:45", font=font_status, fill=(245, 248, 255, 235))
    status_right = "120Hz   Wi-Fi   92%"
    sr_bbox = draw.textbbox((0, 0), status_right, font=font_status)
    sr_w = sr_bbox[2] - sr_bbox[0]
    draw.text((TARGET_WIDTH - 36 - sr_w, 16), status_right, font=font_status, fill=(245, 248, 255, 235))

    # 2. Focused Game Tile (left-center)
    hero_size = 430
    hero_x, hero_y = 330, 220
    paste_neon_glow_behind(canvas, hero_x, hero_y, hero_size, pad=54, radius=48, blur=24, alpha_strength=175)
    hero_tile = frame_game_cover(cover, mask_l, overlay_rgba, hero_size)
    canvas.alpha_composite(hero_tile, dest=(hero_x, hero_y))

    # 3. Game Info Panel (right-center, clean glass card inside pure #000000 safe zone)
    px0, py0, px1, py1 = 815, 250, 1590, 620
    panel_w, panel_h = px1 - px0, py1 - py0
    panel = Image.new("RGBA", (panel_w, panel_h), (0, 0, 0, 0))
    p_draw = ImageDraw.Draw(panel)
    p_draw.rounded_rectangle([0, 0, panel_w - 1, panel_h - 1], radius=24, fill=(8, 12, 18, 195))

    # Subtle 1px gradient border
    border_grad = make_horizontal_gradient(panel_w, panel_h, (0, 240, 255), (255, 0, 170)).convert("RGBA")
    b_mask = Image.new("L", (panel_w, panel_h), 0)
    b_draw = ImageDraw.Draw(b_mask)
    b_draw.rounded_rectangle([1, 1, panel_w - 2, panel_h - 2], radius=24, outline=135, width=2)
    border_grad.putalpha(b_mask)
    panel = Image.alpha_composite(panel, border_grad)

    pd = ImageDraw.Draw(panel)
    font_badge = ImageFont.load_default(size=19)
    font_title = ImageFont.load_default(size=48)
    font_meta = ImageFont.load_default(size=23)
    font_desc = ImageFont.load_default(size=21)
    font_btn = ImageFont.load_default(size=23)

    # Platform badge pill
    pd.rounded_rectangle([40, 36, 134, 72], radius=18, fill=(0, 240, 255, 36), outline=(0, 240, 255, 230), width=2)
    pd.text((62, 43), "SNES", font=font_badge, fill=(0, 240, 255, 255))

    # Favorite chip with vector star icon (no missing Unicode glyphs)
    pd.rounded_rectangle([150, 36, 294, 72], radius=18, fill=(255, 107, 0, 34), outline=(255, 107, 0, 215), width=2)
    import math
    scx, scy = 172, 54
    star_pts = []
    for i in range(10):
        ang = math.radians(-90 + i * 36)
        r = 8.5 if i % 2 == 0 else 3.8
        star_pts.append((scx + r * math.cos(ang), scy + r * math.sin(ang)))
    pd.polygon(star_pts, fill=(255, 190, 92, 255))
    pd.text((188, 43), "FAVORITE", font=font_badge, fill=(255, 190, 92, 255))

    # Title + thin cyan-magenta underline accent
    pd.text((40, 94), "AETHERIA CHRONICLES", font=font_title, fill=(255, 255, 255, 255))
    accent_bar = make_horizontal_gradient(420, 4, (0, 240, 255), (255, 0, 170)).convert("RGBA")
    panel.alpha_composite(accent_bar, dest=(40, 158))

    # Metadata & description (ASCII separators to avoid missing glyphs in default font)
    pd.text((40, 180), "1995  |  Action RPG  |  12h 40m played", font=font_meta, fill=(148, 163, 184, 255))
    pd.text(
        (40, 224),
        "Ascend the floating spires and restore the shattered starlight",
        font=font_desc,
        fill=(203, 213, 225, 255),
    )
    pd.text(
        (40, 252),
        "core in this 16-bit fantasy adventure.",
        font=font_desc,
        fill=(203, 213, 225, 255),
    )

    # Launch Game gradient CTA pill with vector play triangle
    btn_x, btn_y, btn_w, btn_h = 40, 294, 258, 52
    btn_grad = make_horizontal_gradient(btn_w, btn_h, (0, 240, 255), (255, 0, 170)).convert("RGBA")
    pill_hi = Image.new("L", (btn_w * 4, btn_h * 4), 0)
    ImageDraw.Draw(pill_hi).rounded_rectangle([0, 0, btn_w * 4 - 1, btn_h * 4 - 1], radius=26 * 4, fill=255)
    btn_mask = pill_hi.resize((btn_w, btn_h), Image.Resampling.LANCZOS)
    btn_grad.putalpha(btn_mask)
    panel.alpha_composite(btn_grad, dest=(btn_x, btn_y))
    pd = ImageDraw.Draw(panel)
    pd.polygon(
        [(btn_x + 42, btn_y + 18), (btn_x + 42, btn_y + 34), (btn_x + 56, btn_y + 26)],
        fill=(6, 10, 16, 255),
    )
    pd.text((btn_x + 68, btn_y + 13), "LAUNCH GAME", font=font_btn, fill=(6, 10, 16, 255))

    # Secondary subtle action label
    pd.text((btn_x + 286, btn_y + 14), "B  Back   |   Y  Options", font=font_desc, fill=(148, 163, 184, 215))

    canvas.alpha_composite(panel, dest=(px0, py0))

    # 4. Bottom Game Carousel Strip (5 framed tiles using REAL mask + overlay)
    tile_size = 156
    gap = 38
    total_w = tile_size * 5 + gap * 4
    start_x = (TARGET_WIDTH - total_w) // 2
    row_y = 776

    # Subtle strip label
    font_strip = ImageFont.load_default(size=18)
    strip_label = "LIBRARY  |  FAVORITES  (5 OF 24)"
    draw = ImageDraw.Draw(canvas)
    draw.text((start_x, row_y - 34), strip_label, font=font_strip, fill=(148, 163, 184, 210))

    tiles_src = [
        make_neighbor_cover(cover, 0),
        make_neighbor_cover(cover, 1),
        cover,  # active center tile
        make_neighbor_cover(cover, 2),
        make_neighbor_cover(cover, 3),
    ]
    for idx, src in enumerate(tiles_src):
        tx = start_x + idx * (tile_size + gap)
        ty = row_y - (10 if idx == 2 else 0)
        cur_size = tile_size + (16 if idx == 2 else 0)
        tx_adj = tx - (8 if idx == 2 else 0)
        if idx == 2:
            paste_neon_glow_behind(canvas, tx_adj, ty, cur_size, pad=26, radius=20, blur=14, alpha_strength=200)
        tile_img = frame_game_cover(src, mask_l, overlay_rgba, cur_size)
        if idx != 2:
            # Slightly soften unfocused tiles
            r, g, b, a = tile_img.split()
            a = a.point(lambda v: int(v * 0.85))
            tile_img = Image.merge("RGBA", (r, g, b, a))
        canvas.alpha_composite(tile_img, dest=(tx_adj, ty))

    # Active indicator bar beneath center tile
    ind_w, ind_h = 84, 4
    ind_x = start_x + 2 * (tile_size + gap) + (tile_size - ind_w) // 2
    ind_bar = make_horizontal_gradient(ind_w, ind_h, (0, 240, 255), (255, 0, 170)).convert("RGBA")
    canvas.alpha_composite(ind_bar, dest=(ind_x, row_y + tile_size + 20))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_path, format="PNG", optimize=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="gemini-nano-banana-3", help="Gemini image model ID")
    parser.add_argument("--force", action="store_true", help="Regenerate all raw assets even if present")
    parser.add_argument("--force-overlay", action="store_true", help="Regenerate only overlay.png")
    parser.add_argument("--force-hero", action="store_true", help="Regenerate only favorites/hero.png")
    parser.add_argument("--force-cover", action="store_true", help="Regenerate only sample_game_cover.png")
    args = parser.parse_args()

    load_dotenv_if_present(PROJECT_ROOT / ".env")
    if not WALLPAPER_BUILD.is_file():
        print(f"ERROR: Base OLED wallpaper missing: {WALLPAPER_BUILD}", file=sys.stderr)
        return 2

    client = genai.Client() if os.environ.get("GEMINI_API_KEY") else None

    # 1. Generate raw assets via Nano Banana 3 (style-locked to external.png where relevant)
    ensure_generated(
        client=client,
        model=args.model,
        out_path=RAW_OVERLAY,
        meta_path=META_OVERLAY,
        prompt=OVERLAY_PROMPT,
        aspect_ratio="1:1",
        image_size="1K",
        ref_image_path=WALLPAPER_BUILD,
        force=args.force or args.force_overlay,
    )
    ensure_generated(
        client=client,
        model=args.model,
        out_path=RAW_FAV_HERO,
        meta_path=META_FAV_HERO,
        prompt=FAV_HERO_PROMPT,
        aspect_ratio="16:9",
        image_size="2K",
        ref_image_path=WALLPAPER_BUILD,
        force=args.force or args.force_hero,
    )
    ensure_generated(
        client=client,
        model=args.model,
        out_path=SAMPLE_COVER,
        meta_path=None,
        prompt=SAMPLE_COVER_PROMPT,
        aspect_ratio="1:1",
        image_size="1K",
        ref_image_path=None,
        force=args.force or args.force_cover,
    )

    # 2. Post-process real Favorites hero & real overlay + mask
    hero_stats = postprocess_oled_hero(RAW_FAV_HERO, BUILD_FAV_HERO)
    overlay_stats = process_overlay_and_mask(RAW_OVERLAY, BUILD_OVERLAY, BUILD_MASK)

    # 3. Composite Game Display Showcase using REAL wallpaper, REAL mask, REAL overlay
    render_game_showcase(
        wallpaper_path=WALLPAPER_BUILD,
        cover_path=SAMPLE_COVER,
        mask_path=BUILD_MASK,
        overlay_path=BUILD_OVERLAY,
        out_path=GAME_SHOWCASE,
    )

    print("[ok] Favorites hero:", BUILD_FAV_HERO)
    print(json.dumps(hero_stats, indent=2))
    print("[ok] Overlay & mask:", BUILD_OVERLAY, BUILD_MASK)
    print(json.dumps(overlay_stats, indent=2))
    print("[ok] Game showcase:", GAME_SHOWCASE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
