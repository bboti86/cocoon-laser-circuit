#!/usr/bin/env python3
"""Generate crisp 1920x1080 RGB JPEG previews for Silk Pod (OLED & Light v1.5.1)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STAGE_V151 = PROJECT_ROOT / "build" / "release_stage" / "v1.5.1" / "silk"
DUAL_V150 = PROJECT_ROOT / "build" / "dual_v150"
QA_DIR = PROJECT_ROOT / "qa_captures"
DOCS_DIR = PROJECT_ROOT / "docs"
SAMPLE_COVER = QA_DIR / "sample_game_cover.png"

OUT_W, OUT_H = 1920, 1080


def make_gradient(w: int, h: int, c1: tuple[int, int, int], c2: tuple[int, int, int]) -> Image.Image:
    t = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :, None]
    a = np.array(c1, dtype=np.float32)[None, None, :]
    b = np.array(c2, dtype=np.float32)[None, None, :]
    arr = np.repeat(np.clip(a * (1.0 - t) + b * t, 0, 255).astype(np.uint8), h, axis=0)
    return Image.fromarray(arr, mode="RGB")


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


def rounded_mask(w: int, h: int, radius: int) -> Image.Image:
    scale = 2
    hi = Image.new("L", (w * scale, h * scale), 0)
    ImageDraw.Draw(hi).rounded_rectangle(
        [0, 0, w * scale - 1, h * scale - 1],
        radius=radius * scale,
        fill=255,
    )
    return hi.resize((w, h), Image.Resampling.LANCZOS)


def paste_framed_card(
    canvas: Image.Image,
    img: Image.Image,
    x: int,
    y: int,
    w: int,
    h: int,
    variant: str,
) -> None:
    resized = img.convert("RGB").resize((w, h), Image.Resampling.LANCZOS).convert("RGBA")
    resized.putalpha(rounded_mask(w, h, 20))

    c1, c2 = ((0, 240, 255), (255, 0, 170)) if variant == "oled" else ((0, 153, 204), (225, 29, 116))
    pad = 14
    glow = make_gradient(w + pad * 2, h + pad * 2, c1, c2).convert("RGBA")
    gm = Image.new("L", (w + pad * 2, h + pad * 2), 0)
    ImageDraw.Draw(gm).rounded_rectangle(
        [pad - 3, pad - 3, w + pad + 2, h + pad + 2],
        radius=22,
        outline=225 if variant == "oled" else 200,
        width=4,
    )
    glow.putalpha(gm.filter(ImageFilter.GaussianBlur(radius=4 if variant == "oled" else 2)))
    canvas.alpha_composite(glow, dest=(x - pad, y - pad))
    canvas.alpha_composite(resized, dest=(x, y))

    # Crisp thin inner border stroke
    border = make_gradient(w, h, c1, c2).convert("RGBA")
    bm = Image.new("L", (w, h), 0)
    ImageDraw.Draw(bm).rounded_rectangle([0, 0, w - 1, h - 1], radius=20, outline=210, width=2)
    border.putalpha(bm)
    canvas.alpha_composite(border, dest=(x, y))


def trim_alpha(img: Image.Image, min_alpha: int = 12) -> Image.Image:
    rgba = img.convert("RGBA")
    arr = np.asarray(rgba)
    ys, xs = np.where(arr[:, :, 3] > min_alpha)
    if ys.size == 0 or xs.size == 0:
        return rgba
    return rgba.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))


def draw_focus_brackets(
    canvas: Image.Image,
    cx: int,
    cy: int,
    box_size: int,
    variant: str,
) -> None:
    """Draw glowing cyan->magenta rounded L-corner focus brackets around a grid icon."""
    half = box_size // 2
    arm = int(box_size * 0.25)
    pad = 22
    bw = box_size + pad * 2
    bh = box_size + pad * 2
    x0, y0 = pad, pad
    x1, y1 = pad + box_size, pad + box_size
    r = 22
    lw = 10

    def draw_corners(draw_obj: ImageDraw.ImageDraw, stroke_w: int, val: int) -> None:
        # Top-left
        draw_obj.arc([x0, y0, x0 + r * 2, y0 + r * 2], 180, 270, fill=val, width=stroke_w)
        draw_obj.line([x0 + r, y0 + stroke_w // 2 - 1, x0 + arm, y0 + stroke_w // 2 - 1], fill=val, width=stroke_w)
        draw_obj.line([x0 + stroke_w // 2 - 1, y0 + r, x0 + stroke_w // 2 - 1, y0 + arm], fill=val, width=stroke_w)
        # Top-right
        draw_obj.arc([x1 - r * 2, y0, x1, y0 + r * 2], 270, 360, fill=val, width=stroke_w)
        draw_obj.line([x1 - arm, y0 + stroke_w // 2 - 1, x1 - r, y0 + stroke_w // 2 - 1], fill=val, width=stroke_w)
        draw_obj.line([x1 - stroke_w // 2 + 1, y0 + r, x1 - stroke_w // 2 + 1, y0 + arm], fill=val, width=stroke_w)
        # Bottom-left
        draw_obj.arc([x0, y1 - r * 2, x0 + r * 2, y1], 90, 180, fill=val, width=stroke_w)
        draw_obj.line([x0 + r, y1 - stroke_w // 2 + 1, x0 + arm, y1 - stroke_w // 2 + 1], fill=val, width=stroke_w)
        draw_obj.line([x0 + stroke_w // 2 - 1, y1 - arm, x0 + stroke_w // 2 - 1, y1 - r], fill=val, width=stroke_w)
        # Bottom-right
        draw_obj.arc([x1 - r * 2, y1 - r * 2, x1, y1], 0, 90, fill=val, width=stroke_w)
        draw_obj.line([x1 - arm, y1 - stroke_w // 2 + 1, x1 - r, y1 - stroke_w // 2 + 1], fill=val, width=stroke_w)
        draw_obj.line([x1 - stroke_w // 2 + 1, y1 - arm, x1 - stroke_w // 2 + 1, y1 - r], fill=val, width=stroke_w)

    c1, c2 = ((0, 240, 255), (255, 0, 170)) if variant == "oled" else ((0, 153, 204), (225, 29, 116))
    grad = make_gradient(bw, bh, c1, c2).convert("RGBA")

    # Soft glow pass
    glow_mask = Image.new("L", (bw, bh), 0)
    draw_corners(ImageDraw.Draw(glow_mask), lw + 8, 175 if variant == "oled" else 130)
    glow_mask = glow_mask.filter(ImageFilter.GaussianBlur(radius=9 if variant == "oled" else 5))
    glow_layer = grad.copy()
    glow_layer.putalpha(glow_mask)
    canvas.alpha_composite(glow_layer, dest=(cx - half - pad, cy - half - pad))

    # Crisp core stroke pass
    core_mask = Image.new("L", (bw, bh), 0)
    draw_corners(ImageDraw.Draw(core_mask), lw, 255)
    core_layer = grad.copy()
    core_layer.putalpha(core_mask)
    canvas.alpha_composite(core_layer, dest=(cx - half - pad, cy - half - pad))


def build_top_screen_mockup(ext_path: Path, sf_dir: Path, variant: str) -> Image.Image:
    """Compose 1920x1080 top-screen preview with transparent crown hero + wordmark + status pill."""
    top = Image.open(ext_path).convert("RGBA")
    hero_full = Image.open(sf_dir / "favorites" / "hero.webp").convert("RGBA")
    # Crop strictly to central crown zone to exclude faint outer-corner PCB remnants
    hero = trim_alpha(hero_full.crop((560, 100, 1360, 680)))
    logo = trim_alpha(Image.open(sf_dir / "favorites" / "logo.webp"))

    # Position crown prominently above the wordmark in center safe zone
    crown_h = 470
    crown_w = round(hero.width * (crown_h / hero.height))
    hero_resized = hero.resize((crown_w, crown_h), Image.Resampling.LANCZOS)
    top.alpha_composite(hero_resized, dest=((1920 - crown_w) // 2, 165))

    # Position crisp Favorites wordmark cleanly underneath crown (zero overlap)
    logo_w = 720
    logo_h = round(logo.height * (logo_w / logo.width))
    logo_resized = logo.resize((logo_w, logo_h), Image.Resampling.LANCZOS)
    top.alpha_composite(logo_resized, dest=((1920 - logo_w) // 2, 690))

    # Subtle top-right Cocoon status pill (matching Cocoon Glass styling)
    pill_w, pill_h = 260, 56
    px, py = 1920 - 52 - pill_w, 34
    pill_fill = (16, 20, 28, 175) if variant == "oled" else (255, 255, 255, 195)
    pill_border = (0, 240, 255, 130) if variant == "oled" else (15, 23, 42, 48)
    pill_text = (241, 245, 249, 240) if variant == "oled" else (15, 23, 42, 235)
    pill = Image.new("RGBA", (pill_w, pill_h), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pill)
    pd.rounded_rectangle([0, 0, pill_w - 1, pill_h - 1], radius=28, fill=pill_fill, outline=pill_border, width=2)
    f_status = ImageFont.load_default(size=24)
    st_text = "Wi-Fi   92%   9:41"
    bb = pd.textbbox((0, 0), st_text, font=f_status)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    pd.text(((pill_w - tw) // 2, (pill_h - th) // 2 - 2), st_text, font=f_status, fill=pill_text)
    top.alpha_composite(pill, dest=(px, py))

    return top.convert("RGB")


def build_bottom_screen_mockup(main_path: Path, sf_dir: Path, variant: str) -> Image.Image:
    """Compose 1240x1080 bottom-screen mockup with 3x3 icons, focus brackets, and glass dock."""
    bot = Image.open(main_path).convert("RGBA")

    # 3x3 grid centered inside main.png inner safe zone (avoiding outer PCB traces)
    grid_icons = [
        sf_dir / "favorites" / "icon.webp",
        sf_dir / "by_platform" / "gba" / "icon.webp",
        sf_dir / "by_platform" / "gc" / "icon.webp",
        sf_dir / "by_platform" / "snes" / "icon.webp",
        sf_dir / "by_platform" / "ps2" / "icon.webp",  # focused center
        sf_dir / "by_platform" / "3ds" / "icon.webp",
        sf_dir / "by_platform" / "n64" / "icon.webp",
        sf_dir / "by_platform" / "dreamcast" / "icon.webp",
        DUAL_V150 / "pods" / "settings" / "icon.webp",
    ]
    icon_sz = 192
    col_step = 266
    row_step = 236
    cx0 = 1240 // 2
    cy0 = 468

    # Focus brackets behind/around center icon (index 4: ps2)
    draw_focus_brackets(bot, cx0, cy0, icon_sz + 26, variant)

    for idx, ip in enumerate(grid_icons):
        r, c = divmod(idx, 3)
        cx = cx0 + (c - 1) * col_step
        cy = cy0 + (r - 1) * row_step
        sz = icon_sz + (12 if idx == 4 else 0)
        ic = Image.open(ip).convert("RGBA")
        ic.thumbnail((sz, sz), Image.Resampling.LANCZOS)
        bot.alpha_composite(ic, dest=(cx - ic.width // 2, cy - ic.height // 2))

    # Translucent Glass Cocoon dock pill along bottom edge
    dock_w, dock_h = 680, 96
    dx, dy = (1240 - dock_w) // 2, 886
    dock_fill = (16, 20, 28, 178) if variant == "oled" else (255, 255, 255, 200)
    dock_outline = (0, 240, 255, 115) if variant == "oled" else (15, 23, 42, 46)
    dock = Image.new("RGBA", (dock_w, dock_h), (0, 0, 0, 0))
    dd = ImageDraw.Draw(dock)
    dd.rounded_rectangle([0, 0, dock_w - 1, dock_h - 1], radius=48, fill=dock_fill, outline=dock_outline, width=2)

    # Stylized dock glyphs (Apps, Search, Library, Presets, Menu)
    dot_colors = (
        [(0, 240, 255, 235), (255, 0, 170, 235), (255, 255, 255, 210), (168, 85, 247, 230), (0, 240, 255, 235)]
        if variant == "oled"
        else [(0, 153, 204, 240), (225, 29, 116, 240), (30, 41, 59, 210), (109, 40, 217, 235), (0, 153, 204, 240)]
    )
    # Left 4-dot app switcher icon
    lx = 64
    for dr in (-11, 11):
        for dc in (-11, 11):
            dd.ellipse([lx + dc - 7, 48 + dr - 7, lx + dc + 7, 48 + dr + 7], fill=dot_colors[0])
    # Search circle + handle
    sx = 174
    dd.ellipse([sx - 18, 28, sx + 18, 64], outline=dot_colors[2], width=5)
    dd.line([sx + 12, 59, sx + 24, 71], fill=dot_colors[2], width=5)
    # Center glowing bar pill / pod dots
    for i, px in enumerate([278, 340, 402]):
        col = [dot_colors[0], dot_colors[1], dot_colors[3]][i]
        dd.rounded_rectangle([px - 22, 26, px + 22, 70], radius=12, fill=col)
    # Right double-ring theme/menu icon
    rx1, rx2 = 520, 616
    dd.ellipse([rx1 - 22, 26, rx1 + 22, 70], outline=dot_colors[1], width=5)
    dd.ellipse([rx1 - 8, 40, rx1 + 8, 56], fill=dot_colors[0])
    for off in (-14, 0, 14):
        dd.rounded_rectangle([rx2 - 20, 48 + off - 4, rx2 + 20, 48 + off + 4], radius=4, fill=dot_colors[4])

    bot.alpha_composite(dock, dest=(dx, dy))

    # Thin home-indicator bar beneath dock
    ind_w, ind_h = 210, 8
    ind_col = (241, 245, 249, 210) if variant == "oled" else (15, 23, 42, 165)
    ImageDraw.Draw(bot).rounded_rectangle(
        [(1240 - ind_w) // 2, 1004, (1240 + ind_w) // 2, 1004 + ind_h],
        radius=4,
        fill=ind_col,
    )
    return bot.convert("RGB")


def render_silk_preview(variant: str) -> Path:
    build_dir = PROJECT_ROOT / "build" / f"laser-circuit-{variant}"
    sf_dir = STAGE_V151 / f"laser-circuit-{variant}-smart-folders-hardware" / "smart_folders"

    canvas = Image.open(build_dir / "wallpapers" / "external.png").convert("RGBA")

    # Header title + subtitle + gradient rule
    title = "LASER CIRCUIT OLED" if variant == "oled" else "LASER CIRCUIT LIGHT"
    sub = "DUAL-SCREEN THEME  |  30 FPS ANIMATED  |  HARDWARE & LOGO EDITIONS"
    fg = (255, 255, 255, 255) if variant == "oled" else (15, 23, 42, 255)
    sub_fg = (148, 163, 184, 255) if variant == "oled" else (71, 85, 105, 255)

    draw = ImageDraw.Draw(canvas)
    ft = ImageFont.load_default(size=48)
    fs = ImageFont.load_default(size=20)
    tb = draw.textbbox((0, 0), title, font=ft)
    draw.text(((OUT_W - (tb[2] - tb[0])) // 2, 114), title, font=ft, fill=fg)
    sb = draw.textbbox((0, 0), sub, font=fs)
    draw.text(((OUT_W - (sb[2] - sb[0])) // 2, 178), sub, font=fs, fill=sub_fg)

    c1, c2 = ((0, 240, 255), (255, 0, 170)) if variant == "oled" else ((0, 153, 204), (225, 29, 116))
    canvas.alpha_composite(make_gradient(460, 4, c1, c2).convert("RGBA"), dest=((OUT_W - 460) // 2, 218))

    # Left: Top-screen mockup (760x428) | Right: Bottom-screen mockup (492x428)
    top_mock = build_top_screen_mockup(build_dir / "wallpapers" / "external.png", sf_dir, variant)
    bot_mock = build_bottom_screen_mockup(build_dir / "wallpapers" / "main.png", sf_dir, variant)
    paste_framed_card(canvas, top_mock, 295, 266, 760, 428, variant)
    paste_framed_card(canvas, bot_mock, 1128, 266, 492, 428, variant)

    # Bottom showcase strip: badged GBA sample cover + 4 v1.5.1 icons (152x152, gap 42)
    tile_sz = 152
    cov_src = center_crop_and_resize(Image.open(SAMPLE_COVER).convert("RGB"), 512, 512).convert("RGBA")
    mask_l = Image.open(build_dir / "icon_overlays" / "gba" / "mask.png").convert("RGBA").split()[3]
    overlay = Image.open(build_dir / "icon_overlays" / "gba" / "overlay.png").convert("RGBA")
    cov_src.putalpha(mask_l)
    badged_tile = Image.alpha_composite(cov_src, overlay).resize((tile_sz, tile_sz), Image.Resampling.LANCZOS)

    strip_items: list[Image.Image] = [badged_tile]
    for rel in (
        "favorites/icon.webp",
        "by_platform/snes/icon.webp",
        "by_platform/ps2/icon.webp",
        "by_platform/3ds/icon.webp",
    ):
        ic = Image.open(sf_dir / rel).convert("RGBA")
        ic.thumbnail((tile_sz, tile_sz), Image.Resampling.LANCZOS)
        tile = Image.new("RGBA", (tile_sz, tile_sz), (0, 0, 0, 0))
        tile.alpha_composite(ic, dest=((tile_sz - ic.width) // 2, (tile_sz - ic.height) // 2))
        strip_items.append(tile)

    gap = 42
    total_w = len(strip_items) * tile_sz + (len(strip_items) - 1) * gap
    sx = (OUT_W - total_w) // 2
    for i, item in enumerate(strip_items):
        canvas.alpha_composite(item, dest=(sx + i * (tile_sz + gap), 748))

    out_path = DOCS_DIR / f"preview_{variant}.jpg"
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(
        out_path,
        format="JPEG",
        quality=92,
        subsampling=0,
        optimize=True,
        progressive=True,
    )
    with Image.open(out_path) as check:
        size_kb = out_path.stat().st_size / 1024.0
        print(f"[ok] {out_path} -> {check.size[0]}x{check.size[1]} {check.mode} ({size_kb:.1f} KB)")
    return out_path


def main() -> int:
    for v in ("oled", "light"):
        render_silk_preview(v)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
