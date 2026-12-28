#!/usr/bin/env python3
"""Deterministic post-processing for laser-circuit-oled and laser-circuit-light."""

from __future__ import annotations

import argparse
import json
import math
import shutil
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROFILE_PATH = PROJECT_ROOT / "device_profile.json"
RAW_ROOT = PROJECT_ROOT / "raw_assets"
BUILD_ROOT = PROJECT_ROOT / "build"
SAMPLE_COVER = PROJECT_ROOT / "qa_captures" / "sample_game_cover.png"

BLACK_CRUSH_THRESHOLD = 8

INNER_OCTAGON_NORM: list[tuple[float, float]] = [
    (0.354, 0.000), (0.646, 0.000),
    (0.735, 0.165), (0.852, 0.242),
    (0.852, 0.768), (0.752, 0.880),
    (0.654, 1.000), (0.340, 1.000),
    (0.228, 0.880), (0.148, 0.768),
    (0.148, 0.242), (0.268, 0.165),
]


def _make_outer_frame_alpha(w: int, h: int, blur_radius: float) -> np.ndarray:
    """Return float32 mask in [0, 1]: 1.0 = locked outer PCB frame, 0.0 = center emblem window."""
    poly = [(int(round(px * w)), int(round(py * h))) for px, py in INNER_OCTAGON_NORM]
    inner_l = Image.new("L", (w, h), 0)
    ImageDraw.Draw(inner_l).polygon(poly, fill=255)
    soft_inner = inner_l.filter(ImageFilter.GaussianBlur(radius=blur_radius))
    return 1.0 - (np.asarray(soft_inner, dtype=np.float32) / 255.0)


def _extract_trace_anchors(clean_oled: np.ndarray, frame_alpha: np.ndarray, n_bins: int = 24) -> list[tuple[int, int]]:
    """Extract deterministic clockwise trace anchor points along real inner PCB traces."""
    h, w, _ = clean_oled.shape
    cx, cy = w * 0.5, h * 0.5
    max_c = clean_oled.max(axis=2)

    ys, xs = np.where((max_c > 95) & (frame_alpha > 0.75))
    # Clear top Android status bar text corners and very top strip
    corner_clear = ~(((xs < 340) | (xs > w - 340)) & (ys < 78))
    top_clear = ys >= 48
    bot_clear = ys <= h - 36
    side_clear = (xs >= 36) & (xs <= w - 36)
    keep = corner_clear & top_clear & bot_clear & side_clear
    xs, ys = xs[keep], ys[keep]

    # Clockwise angle starting from top-left (-3*pi/4 -> bin 0)
    dx = xs.astype(np.float32) - cx
    dy = ys.astype(np.float32) - cy
    dist = np.hypot(dx, dy)
    ang = np.arctan2(dy, dx)  # [-pi, pi]
    cw = (ang - (-0.75 * math.pi)) % (2.0 * math.pi)
    bins = np.floor(cw / (2.0 * math.pi) * n_bins).astype(np.int32)
    lum = max_c[ys, xs].astype(np.float32)

    anchors: list[tuple[int, int]] = []
    for b in range(n_bins):
        sel = bins == b
        if not np.any(sel):
            continue
        b_dist = dist[sel]
        b_lum = lum[sel]
        b_xs = xs[sel]
        b_ys = ys[sel]
        # Prefer high-luminance trace pixels in the inner third of the circuit band
        d_lo = float(np.percentile(b_dist, 12))
        d_hi = float(np.percentile(b_dist, 42))
        inner_sel = (b_dist >= d_lo) & (b_dist <= d_hi) & (b_lum >= 120.0)
        if np.any(inner_sel):
            ix = b_xs[inner_sel]
            iy = b_ys[inner_sel]
            il = b_lum[inner_sel]
            best = int(np.argmax(il))
            anchors.append((int(ix[best]), int(iy[best])))
        else:
            best = int(np.argmax(b_lum))
            anchors.append((int(b_xs[best]), int(b_ys[best])))
    if len(anchors) < 12:
        raise RuntimeError(f"Too few PCB trace anchors extracted: {len(anchors)}")
    return anchors


def build_hero_frame_context(
    clean_oled_path: Path,
    clean_light_path: Path,
    target_w: int,
    target_h: int,
    top_corner_fade: bool,
) -> dict[str, object]:
    with Image.open(clean_oled_path) as im:
        oled_arr = np.asarray(center_crop_and_resize(im.convert("RGB"), target_w, target_h), dtype=np.uint8).copy()
    if top_corner_fade:
        oled_arr = apply_top_corner_fade(oled_arr, (0, 0, 0), strength=0.88)
    crush = (
        (oled_arr[:, :, 0] < BLACK_CRUSH_THRESHOLD)
        & (oled_arr[:, :, 1] < BLACK_CRUSH_THRESHOLD)
        & (oled_arr[:, :, 2] < BLACK_CRUSH_THRESHOLD)
    )
    oled_arr[crush] = 0

    with Image.open(clean_light_path) as im:
        light_arr = np.asarray(center_crop_and_resize(im.convert("RGB"), target_w, target_h), dtype=np.uint8).copy()
    if top_corner_fade:
        light_arr = apply_top_corner_fade(light_arr, (248, 249, 250), strength=0.85)

    frame_alpha_oled = _make_outer_frame_alpha(target_w, target_h, blur_radius=18.0)
    frame_alpha_light = _make_outer_frame_alpha(target_w, target_h, blur_radius=24.0)
    anchors = _extract_trace_anchors(oled_arr, frame_alpha_oled, n_bins=24)
    return {
        "clean_oled": oled_arr,
        "clean_light": light_arr,
        "frame_alpha_oled": frame_alpha_oled,
        "frame_alpha_light": frame_alpha_light,
        "anchors": anchors,
    }


def _add_glow_patch(
    acc: np.ndarray,
    ax: float,
    ay: float,
    radius: int,
    fn,
) -> None:
    h, w, _ = acc.shape
    x0 = max(0, int(math.floor(ax)) - radius)
    x1 = min(w, int(math.ceil(ax)) + radius + 1)
    y0 = max(0, int(math.floor(ay)) - radius)
    y1 = min(h, int(math.ceil(ay)) + radius + 1)
    if x0 >= x1 or y0 >= y1:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    dx = xx - float(ax)
    dy = yy - float(ay)
    acc[y0:y1, x0:x1] += fn(dx, dy)


def _blend_light_tint(out: np.ndarray, strength: np.ndarray, tint_rgb: np.ndarray) -> None:
    s = np.clip(strength, 0.0, 1.0)[..., None]
    out *= (1.0 - s)
    out += tint_rgb[None, None, :] * s


def render_living_laser_sparks(
    base_rgb: np.ndarray,
    variant: str,
    anchors: list[tuple[int, int]],
    step_idx: int,
) -> np.ndarray:
    """Add deterministic moving starburst sparks, 1 incoming cutting laser beam, and 6 pulse dots."""
    h, w, _ = base_rgb.shape
    n = len(anchors)
    spark_indices = [(step_idx + (k * n) // 4) % n for k in range(4)]
    dot_indices = [(step_idx + (k * n) // 6 + 2) % n for k in range(6)]
    primary_idx = spark_indices[0]
    px, py = anchors[primary_idx]

    # Compute incoming diagonal laser beam entry point from nearest outer edge toward primary spark
    cx, cy = w * 0.5, h * 0.5
    vx, vy = float(px) - cx, float(py) - cy
    vlen = max(1.0, math.hypot(vx, vy))
    # Rotate outward vector slightly for a dynamic ~34 deg cutting angle
    ang = math.atan2(vy, vx) + (0.28 if (step_idx % 2 == 0) else -0.28)
    ux, uy = math.cos(ang), math.sin(ang)
    ts = []
    if ux < -1e-4:
        ts.append((0.0 - px) / ux)
    elif ux > 1e-4:
        ts.append((w - 1.0 - px) / ux)
    if uy < -1e-4:
        ts.append((0.0 - py) / uy)
    elif uy > 1e-4:
        ts.append((h - 1.0 - py) / uy)
    t_edge = max(40.0, min(t for t in ts if t > 0.0)) if ts else 220.0
    ex, ey = px + ux * t_edge, py + uy * t_edge

    # Separate intensity buffers so Light mode stays crisp & chromatic instead of muddy
    core_w = np.zeros((h, w), dtype=np.float32)
    halo_o = np.zeros((h, w), dtype=np.float32)
    dot_c = np.zeros((h, w), dtype=np.float32)
    dot_m = np.zeros((h, w), dtype=np.float32)

    def _accumulate_scalar(buf: np.ndarray, ax: float, ay: float, rad: int, fn) -> None:
        x0 = max(0, int(math.floor(ax)) - rad)
        x1 = min(w, int(math.ceil(ax)) + rad + 1)
        y0 = max(0, int(math.floor(ay)) - rad)
        y1 = min(h, int(math.ceil(ay)) + rad + 1)
        if x0 >= x1 or y0 >= y1:
            return
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        buf[y0:y1, x0:x1] += fn(xx - float(ax), yy - float(ay))

    # 1. Incoming diagonal laser cutting beam onto primary spark
    bx0 = max(0, int(math.floor(min(px, ex))) - 24)
    bx1 = min(w, int(math.ceil(max(px, ex))) + 25)
    by0 = max(0, int(math.floor(min(py, ey))) - 24)
    by1 = min(h, int(math.ceil(max(py, ey))) + 25)
    if bx0 < bx1 and by0 < by1:
        yy, xx = np.mgrid[by0:by1, bx0:bx1].astype(np.float32)
        segx, segy = ex - px, ey - py
        seglen2 = max(1.0, segx * segx + segy * segy)
        proj = np.clip(((xx - px) * segx + (yy - py) * segy) / seglen2, 0.0, 1.0)
        dx = xx - (px + proj * segx)
        dy = yy - (py + proj * segy)
        d2 = dx * dx + dy * dy
        taper = 0.35 + 0.65 * (1.0 - proj) ** 0.7
        core_w[by0:by1, bx0:bx1] += np.exp(-d2 / (2.0 * 1.5 * 1.5)) * 0.95 * taper
        halo_o[by0:by1, bx0:bx1] += np.exp(-d2 / (2.0 * 6.0 * 6.0)) * 0.68 * taper

    # 2. Four active starburst laser-etching sparks
    for si, aidx in enumerate(spark_indices):
        sx, sy = anchors[aidx]
        strength = 1.12 if si == 0 else (0.90 if si % 2 == 1 else 0.78)
        rot = 0.27 * (step_idx + si * 2) + 0.19
        L_long = (64.0 if si == 0 else 48.0 + (si % 2) * 8.0)
        L_short = L_long * 0.50

        def _spark_halo(dx: np.ndarray, dy: np.ndarray, _s=strength, _rot=rot, _Ll=L_long, _Ls=L_short) -> np.ndarray:
            r2 = dx * dx + dy * dy
            out_h = np.exp(-r2 / (2.0 * 20.0 * 20.0)) * 0.78 * _s
            # 4 long diffraction spikes
            for k in range(2):
                th = _rot + k * (math.pi * 0.5)
                ct, st = math.cos(th), math.sin(th)
                u = dx * ct + dy * st
                v = -dx * st + dy * ct
                out_h += np.exp(-(v * v) / (2.0 * 1.15 * 1.15)) * np.exp(-np.abs(u) / (_Ll * 0.42)) * 0.72 * _s
            # 4 shorter 45-deg spikes
            for k in range(2):
                th = _rot + math.pi * 0.25 + k * (math.pi * 0.5)
                ct, st = math.cos(th), math.sin(th)
                u = dx * ct + dy * st
                v = -dx * st + dy * ct
                out_h += np.exp(-(v * v) / (2.0 * 1.05 * 1.05)) * np.exp(-np.abs(u) / (_Ls * 0.44)) * 0.50 * _s
            # 5-6 tiny deterministic hairline ember streaks flying outward
            n_emb = 6 if _s >= 1.0 else 5
            for k in range(n_emb):
                eth = _rot + 0.4 + k * (2.0 * math.pi / n_emb) + 0.17 * ((step_idx + k) % 3 - 1)
                ct, st = math.cos(eth), math.sin(eth)
                u = dx * ct + dy * st
                v = -dx * st + dy * ct
                off = 14.0 + ((k * 13 + step_idx * 7) % 18)
                elen = 11.0 + ((k * 5 + si * 3) % 9)
                eu = u - off
                mask = np.exp(-((eu * eu) / (2.0 * (elen * 0.55) ** 2))) * np.exp(-(v * v) / (2.0 * 0.75 * 0.75))
                out_h += mask * 0.85 * _s
            return out_h

        def _spark_core(dx: np.ndarray, dy: np.ndarray, _s=strength, _rot=rot, _Ll=L_long) -> np.ndarray:
            r2 = dx * dx + dy * dy
            out_c = np.exp(-r2 / (2.0 * 4.0 * 4.0)) * 1.05 * _s
            for k in range(2):
                th = _rot + k * (math.pi * 0.5)
                ct, st = math.cos(th), math.sin(th)
                u = dx * ct + dy * st
                v = -dx * st + dy * ct
                out_c += np.exp(-(v * v) / (2.0 * 0.85 * 0.85)) * np.exp(-np.abs(u) / (_Ll * 0.22)) * 0.55 * _s
            return out_c

        rad = int(math.ceil(L_long * 1.45)) + 16
        _accumulate_scalar(halo_o, sx, sy, rad, _spark_halo)
        _accumulate_scalar(core_w, sx, sy, rad, _spark_core)

    # 3. Six traveling laser pulse dots along traces (alternating cyan / magenta)
    for di, aidx in enumerate(dot_indices):
        dxp, dyp = anchors[aidx]
        target = dot_c if (di % 2 == 0) else dot_m
        _accumulate_scalar(
            target, dxp, dyp, 34,
            lambda dx, dy: np.exp(-(dx * dx + dy * dy) / (2.0 * 9.5 * 9.5)) * 0.82,
        )
        _accumulate_scalar(
            core_w, dxp, dyp, 12,
            lambda dx, dy: np.exp(-(dx * dx + dy * dy) / (2.0 * 2.4 * 2.4)) * 0.90,
        )

    base_f = base_rgb.astype(np.float32) / 255.0
    if variant == "oled":
        fx = np.zeros_like(base_f)
        fx += core_w[..., None] * np.array([1.0, 0.965, 0.867], dtype=np.float32)
        fx += halo_o[..., None] * np.array([1.0, 0.420, 0.0], dtype=np.float32)
        fx += dot_c[..., None] * np.array([0.0, 0.941, 1.0], dtype=np.float32)
        fx += dot_m[..., None] * np.array([1.0, 0.0, 0.667], dtype=np.float32)
        fx = np.clip(fx, 0.0, 1.0)
        out_f = 1.0 - (1.0 - base_f) * (1.0 - fx)
        out_u8 = np.clip(np.round(out_f * 255.0), 0, 255).astype(np.uint8)
        crush = (
            (out_u8[:, :, 0] < BLACK_CRUSH_THRESHOLD)
            & (out_u8[:, :, 1] < BLACK_CRUSH_THRESHOLD)
            & (out_u8[:, :, 2] < BLACK_CRUSH_THRESHOLD)
        )
        out_u8[crush] = 0
        return out_u8

    # Light mode: chromatic tint pass on alabaster white + luminous white-gold hot core spine
    out_f = base_f.copy()
    _blend_light_tint(out_f, halo_o * 0.82, np.array([0.918, 0.345, 0.047], dtype=np.float32))  # #EA580C
    _blend_light_tint(out_f, dot_c * 0.80, np.array([0.008, 0.518, 0.780], dtype=np.float32))   # #0284C7
    _blend_light_tint(out_f, dot_m * 0.78, np.array([0.882, 0.114, 0.455], dtype=np.float32))   # #E11D74
    core_a = np.clip(core_w * 0.92, 0.0, 1.0)[..., None]
    out_f = out_f * (1.0 - core_a) + np.array([1.0, 0.992, 0.961], dtype=np.float32)[None, None, :] * core_a
    return np.clip(np.round(out_f * 255.0), 0, 255).astype(np.uint8)


def process_hero_locked(
    raw_path: Path,
    out_path: Path,
    target_w: int,
    target_h: int,
    variant: str,
    frame_ctx: dict[str, object],
    step_idx: int,
) -> dict[str, object]:
    with Image.open(raw_path) as im:
        raw_arr = np.asarray(center_crop_and_resize(im.convert("RGB"), target_w, target_h), dtype=np.float32)

    clean_frame = frame_ctx[f"clean_{variant}"]
    frame_alpha = frame_ctx[f"frame_alpha_{variant}"]
    anchors = frame_ctx["anchors"]

    merged = raw_arr * (1.0 - frame_alpha[..., None]) + clean_frame.astype(np.float32) * frame_alpha[..., None]
    merged_u8 = np.clip(np.round(merged), 0, 255).astype(np.uint8)
    if variant == "oled":
        crush = (
            (merged_u8[:, :, 0] < BLACK_CRUSH_THRESHOLD)
            & (merged_u8[:, :, 1] < BLACK_CRUSH_THRESHOLD)
            & (merged_u8[:, :, 2] < BLACK_CRUSH_THRESHOLD)
        )
        merged_u8[crush] = 0

    final_u8 = render_living_laser_sparks(merged_u8, variant, anchors, step_idx)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(final_u8, mode="RGB").save(out_path, format="PNG", optimize=True)
    if variant == "oled":
        extra = {"pure_black_pct": round(float(np.mean(np.all(final_u8 == 0, axis=2)) * 100.0), 2)}
    else:
        extra = {"near_white_pct": round(float(np.mean(np.all(final_u8 >= 244, axis=2)) * 100.0), 2)}
    return {"size": [target_w, target_h], "step_idx": step_idx, **extra}

PLATFORM_BADGE_LABELS: dict[str, str] = {
    "snes": "SNES",
    "gba": "GBA",
    "gb": "GB",
    "gbc": "GBC",
    "nes": "NES",
    "fds": "FDS",
    "n64": "N64",
    "gc": "GC",
    "wii": "WII",
    "wiiu": "WII U",
    "switch": "NSW",
    "nds": "NDS",
    "3ds": "3DS",
    "n3ds": "3DS",
    "virtualboy": "VB",
    "psx": "PS1",
    "ps2": "PS2",
    "ps3": "PS3",
    "psp": "PSP",
    "psvita": "VITA",
    "genesis": "GEN",
    "megadrive": "GEN",
    "mastersystem": "SMS",
    "gamegear": "GG",
    "segacd": "SCD",
    "sega32x": "32X",
    "saturn": "SAT",
    "dreamcast": "DC",
    "mame": "ARC",
    "arcade": "ARC",
    "fbneo": "FBN",
    "neogeo": "NEO",
    "ngpc": "NGPC",
    "tg16": "TG16",
    "pcengine": "TG16",
    "tg-cd": "TGCD",
    "pcenginecd": "TGCD",
    "atari2600": "2600",
    "atari5200": "5200",
    "atari7800": "7800",
    "atarilynx": "LYNX",
    "wonderswancolor": "WSC",
    "dos": "DOS",
    "windows": "WIN",
    "amiga": "AMG",
    "iamiga": "AMG",
    "c64": "C64",
    "scummvm": "SCUM",
    "pico8": "PICO8",
    "ports": "PORT",
    "android": "AND",
    "android_app": "AND",
    "androidgames": "AND",
    "adobeflash": "FLSH",
    "flash": "FLSH",
    "xbox": "XBOX",
    "xcloud": "XBOX",
    "xbox360": "X360",
    "shortcut": "LINK",
    "shortcuts": "LINK",
}


def stamp_platform_badge(
    base_overlay: Image.Image,
    canonical_mask: Image.Image,
    label: str,
    variant: str,
) -> Image.Image:
    """Stamp a crisp 4x-supersampled chamfered Laser Circuit corner badge onto top-right of overlay."""
    size = 512
    scale = 4
    hi = size * scale

    # Top-right PCB chamfered tab coordinates (in 512px space)
    x0, y0, x1, y1 = 336, 20, 492, 108
    cut = 30
    poly = [
        (x0 * scale, y0 * scale),
        (x1 * scale, y0 * scale),
        (x1 * scale, y1 * scale),
        ((x0 + cut) * scale, y1 * scale),
        (x0 * scale, (y1 - cut) * scale),
    ]

    fill_rgba = (5, 10, 18, 232) if variant == "oled" else (248, 250, 252, 238)
    c1, c2 = ((0, 240, 255), (255, 0, 170)) if variant == "oled" else ((0, 153, 204), (225, 29, 116))
    node_col = (255, 170, 56, 255) if variant == "oled" else (234, 88, 12, 255)
    txt_col = (255, 255, 255, 255) if variant == "oled" else (15, 23, 42, 255)
    shd_col = (0, 0, 0, 195) if variant == "oled" else (255, 255, 255, 180)

    badge_hi = Image.new("RGBA", (hi, hi), (0, 0, 0, 0))
    draw = ImageDraw.Draw(badge_hi)
    draw.polygon(poly, fill=fill_rgba)

    # Gradient chamfer border stroke
    border_mask = Image.new("L", (hi, hi), 0)
    bdraw = ImageDraw.Draw(border_mask)
    bdraw.polygon(poly, outline=255, width=3 * scale)
    bw, bh = (x1 - x0 + 6) * scale, (y1 - y0 + 6) * scale
    grad_patch = make_gradient(bw, bh, c1, c2).convert("RGBA")
    grad_full = Image.new("RGBA", (hi, hi), (0, 0, 0, 0))
    grad_full.paste(grad_patch, ((x0 - 3) * scale, (y0 - 3) * scale))
    grad_full.putalpha(border_mask)
    badge_hi = Image.alpha_composite(badge_hi, grad_full)

    # Tiny glowing solder-pad nodes at chamfer vertices
    draw = ImageDraw.Draw(badge_hi)
    for vx, vy in ((x0 + cut, y1), (x0, y1 - cut)):
        r = int(4.2 * scale)
        cx, cy = vx * scale, vy * scale
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=node_col)

    # Auto-fitted bold label centered in the badge body (shifted slightly right/up to clear chamfer)
    font_px = (38 if len(label) <= 4 else 32) * scale
    font = ImageFont.load_default(size=font_px)
    max_tw = (x1 - x0 - 26) * scale
    while font_px > 20 * scale:
        tb = draw.textbbox((0, 0), label, font=font)
        if (tb[2] - tb[0]) <= max_tw:
            break
        font_px -= 2 * scale
        font = ImageFont.load_default(size=font_px)
    tb = draw.textbbox((0, 0), label, font=font)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    tx = int(((x0 + 10 + x1) / 2.0) * scale - tw / 2.0 - tb[0])
    ty = int(((y0 + y1 - 6) / 2.0) * scale - th / 2.0 - tb[1])
    draw.text((tx + 2 * scale, ty + 2 * scale), label, font=font, fill=shd_col)
    draw.text((tx, ty), label, font=font, fill=txt_col)

    badge = badge_hi.resize((size, size), Image.Resampling.LANCZOS)

    # Clip cleanly to rounded outer silhouette of canonical_mask (expanded ~4px to hug inner lip)
    mask_l = canonical_mask.convert("RGBA").split()[3]
    clip_l = mask_l.filter(ImageFilter.MaxFilter(9))
    b_arr = np.asarray(badge, dtype=np.uint8).copy()
    c_arr = np.asarray(clip_l, dtype=np.float32) / 255.0
    b_arr[:, :, 3] = np.clip(np.round(b_arr[:, :, 3].astype(np.float32) * c_arr), 0, 255).astype(np.uint8)
    badge = Image.fromarray(b_arr, mode="RGBA")

    return Image.alpha_composite(base_overlay.convert("RGBA"), badge)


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


def apply_top_corner_fade(arr: np.ndarray, target_rgb: tuple[int, int, int], strength: float = 0.85) -> np.ndarray:
    """Optional subtle top-left and top-right fade to keep Android status bar icons crisp."""
    h, w, _ = arr.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    rx, ry = w * 0.24, h * 0.10
    d_left = np.sqrt((xx / rx) ** 2 + (yy / ry) ** 2)
    d_right = np.sqrt(((w - 1 - xx) / rx) ** 2 + (yy / ry) ** 2)
    fade = np.clip(1.0 - np.minimum(d_left, d_right), 0.0, 1.0) ** 1.6 * strength
    target = np.array(target_rgb, dtype=np.float32)[None, None, :]
    out = arr.astype(np.float32) * (1.0 - fade[..., None]) + target * fade[..., None]
    return np.clip(np.round(out), 0, 255).astype(np.uint8)


def process_opaque(
    raw_path: Path,
    out_path: Path,
    target_w: int,
    target_h: int,
    variant: str,
    top_corner_fade: bool,
) -> dict[str, object]:
    with Image.open(raw_path) as im:
        resized = center_crop_and_resize(im.convert("RGB"), target_w, target_h)
    arr = np.asarray(resized, dtype=np.uint8).copy()

    if variant == "oled":
        if top_corner_fade:
            arr = apply_top_corner_fade(arr, (0, 0, 0), strength=0.88)
        crush = (
            (arr[:, :, 0] < BLACK_CRUSH_THRESHOLD)
            & (arr[:, :, 1] < BLACK_CRUSH_THRESHOLD)
            & (arr[:, :, 2] < BLACK_CRUSH_THRESHOLD)
        )
        arr[crush] = 0
        pure_black_pct = round(float(np.mean(np.all(arr == 0, axis=2)) * 100.0), 2)
        stat_extra: dict[str, object] = {"pure_black_pct": pure_black_pct}
    else:
        if top_corner_fade:
            arr = apply_top_corner_fade(arr, (248, 249, 250), strength=0.85)
        pure_white_pct = round(float(np.mean(np.all(arr >= 244, axis=2)) * 100.0), 2)
        stat_extra = {"near_white_pct": pure_white_pct}

    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr, mode="RGB").save(out_path, format="PNG", optimize=True)
    return {"size": [target_w, target_h], **stat_extra}


def make_rounded_rect_mask(size: int, inset: int, radius: int) -> Image.Image:
    scale = 4
    hi = size * scale
    mask = Image.new("L", (hi, hi), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [inset * scale, inset * scale, hi - 1 - inset * scale, hi - 1 - inset * scale],
        radius=radius * scale,
        fill=255,
    )
    return mask.resize((size, size), Image.Resampling.LANCZOS)


def detect_inner_frame_inset(arr: np.ndarray) -> int:
    lum = arr.max(axis=2).astype(np.float32)
    h, w = lum.shape
    bh = slice(int(h * 0.35), int(h * 0.65))
    bw = slice(int(w * 0.35), int(w * 0.65))
    profiles = [
        lum[bh, :96].mean(axis=0),
        lum[bh, -96:][:, ::-1].mean(axis=0),
        lum[:96, bw].mean(axis=1),
        lum[-96:, bw][::-1, :].mean(axis=1),
    ]
    insets: list[int] = []
    for prof in profiles:
        idx = np.where(prof[10:] > 42.0)[0]
        if idx.size > 0:
            insets.append(int(idx[-1] + 10))
    if not insets:
        return 32
    return max(24, min(52, int(round(float(np.median(insets))))))


def build_canonical_mask(oled_raw_overlay: Path) -> tuple[Image.Image, int]:
    size = 512
    with Image.open(oled_raw_overlay) as im:
        arr = np.asarray(center_crop_and_resize(im.convert("RGB"), size, size), dtype=np.float32)
    detected_inset = detect_inner_frame_inset(arr)
    mask_inset = max(16, detected_inset - 6)
    mask_l = make_rounded_rect_mask(size=size, inset=mask_inset, radius=56)
    mask_rgba = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    mask_rgba.putalpha(mask_l)
    m_arr = np.asarray(mask_rgba, dtype=np.uint8).copy()
    m_arr[m_arr[:, :, 3] == 0] = (0, 0, 0, 0)
    m_arr[m_arr[:, :, 3] > 0, :3] = 255
    return Image.fromarray(m_arr, mode="RGBA"), detected_inset


def matte_overlay(raw_path: Path, variant: str, detected_inset: int) -> tuple[Image.Image, dict[str, object]]:
    size = 512
    with Image.open(raw_path) as im:
        arr = np.asarray(center_crop_and_resize(im.convert("RGB"), size, size), dtype=np.float32)

    if variant == "oled":
        max_c = arr.max(axis=2)
        alpha = np.clip((max_c - 10.0) / 245.0, 0.0, 1.0) ** 0.72
        denom = np.maximum(alpha[..., None], 1e-4)
        rgb = np.clip(arr / denom, 0.0, 255.0)
        rgb[alpha <= 0.004] = 0.0
        alpha[alpha <= 0.004] = 0.0
    else:
        min_c = arr.min(axis=2)
        alpha = np.clip((248.0 - min_c) / 238.0, 0.0, 1.0) ** 0.72
        denom = np.maximum(alpha[..., None], 1e-4)
        rgb = np.clip(255.0 - (255.0 - arr) / denom, 0.0, 255.0)
        rgb[alpha <= 0.015] = 0.0
        alpha[alpha <= 0.015] = 0.0

    # Strict center transparency guarantee (>= center 70% box [77:435, 77:435] == 0)
    mask_inset = max(16, detected_inset - 6)
    clear_inset = min(72, max(detected_inset + 6, 48))
    clear_radius = max(24, 56 - (clear_inset - mask_inset))
    inner_clear_l = make_rounded_rect_mask(size=size, inset=clear_inset, radius=clear_radius)
    inner_clear_soft = inner_clear_l.filter(ImageFilter.GaussianBlur(radius=1.8))
    clear_arr = np.asarray(inner_clear_soft, dtype=np.float32) / 255.0
    clear_arr[77:435, 77:435] = 1.0

    alpha_u8 = np.clip(np.round(alpha * (1.0 - clear_arr) * 255.0), 0, 255).astype(np.uint8)
    alpha_u8[77:435, 77:435] = 0
    rgb_u8 = np.clip(np.round(rgb), 0, 255).astype(np.uint8)
    rgb_u8[alpha_u8 == 0] = 0

    rgba = np.dstack([rgb_u8, alpha_u8])
    max_center_alpha = int(rgba[77:435, 77:435, 3].max())
    if max_center_alpha != 0:
        raise AssertionError(f"{variant} overlay center 70% not clear: max_alpha={max_center_alpha}")
    return Image.fromarray(rgba, mode="RGBA"), {
        "center_70_max_alpha": max_center_alpha,
        "coverage_pct": round(float(np.mean(alpha_u8 > 20) * 100.0), 2),
    }


def flood_fill_white_bg(arr: np.ndarray) -> np.ndarray:
    """Return boolean mask of exterior near-white background connected to image borders."""
    h, w, _ = arr.shape
    min_c = arr.min(axis=2)
    sat = arr.max(axis=2) - min_c
    candidate = (min_c >= 232.0) & (sat <= 24.0)

    visited = np.zeros((h, w), dtype=bool)
    q: deque[tuple[int, int]] = deque()
    for x in range(w):
        if candidate[0, x] and not visited[0, x]:
            visited[0, x] = True
            q.append((0, x))
        if candidate[h - 1, x] and not visited[h - 1, x]:
            visited[h - 1, x] = True
            q.append((h - 1, x))
    for y in range(h):
        if candidate[y, 0] and not visited[y, 0]:
            visited[y, 0] = True
            q.append((y, 0))
        if candidate[y, w - 1] and not visited[y, w - 1]:
            visited[y, w - 1] = True
            q.append((y, w - 1))

    while q:
        cy, cx = q.popleft()
        if cy > 0 and candidate[cy - 1, cx] and not visited[cy - 1, cx]:
            visited[cy - 1, cx] = True
            q.append((cy - 1, cx))
        if cy + 1 < h and candidate[cy + 1, cx] and not visited[cy + 1, cx]:
            visited[cy + 1, cx] = True
            q.append((cy + 1, cx))
        if cx > 0 and candidate[cy, cx - 1] and not visited[cy, cx - 1]:
            visited[cy, cx - 1] = True
            q.append((cy, cx - 1))
        if cx + 1 < w and candidate[cy, cx + 1] and not visited[cy, cx + 1]:
            visited[cy, cx + 1] = True
            q.append((cy, cx + 1))
    return visited


def fit_and_center_rgba(rgba: Image.Image, out_w: int, out_h: int, pad_ratio: float, crop_alpha_threshold: int = 12) -> Image.Image:
    arr = np.asarray(rgba, dtype=np.uint8)
    alpha = arr[:, :, 3]
    ys, xs = np.where(alpha > crop_alpha_threshold)
    if ys.size > 0 and xs.size > 0:
        crop = rgba.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
    else:
        crop = rgba

    max_w = max(1, int(round(out_w * (1.0 - 2.0 * pad_ratio))))
    max_h = max(1, int(round(out_h * (1.0 - 2.0 * pad_ratio))))
    cw, ch = crop.size
    scale = min(max_w / max(1, cw), max_h / max(1, ch))
    new_w = max(1, int(round(cw * scale)))
    new_h = max(1, int(round(ch * scale)))
    resized = crop.resize((new_w, new_h), Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
    canvas.alpha_composite(resized, dest=((out_w - new_w) // 2, (out_h - new_h) // 2))
    return canvas


def process_transparent_asset(
    raw_path: Path,
    out_path: Path,
    variant: str,
    out_w: int,
    out_h: int,
    pad_ratio: float,
    crop_alpha_threshold: int = 12,
) -> dict[str, object]:
    with Image.open(raw_path) as im:
        rgb_img = im.convert("RGB")
        # Cap working size before white-BG flood-fill for fast crisp matting
        max_dim = 512 if out_w <= 512 else 768
        if variant == "light" and max(rgb_img.size) > max_dim:
            rgb_img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        elif max(rgb_img.size) > 1024:
            rgb_img.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
        arr = np.asarray(rgb_img, dtype=np.float32)

    if variant == "oled":
        max_c = arr.max(axis=2)
        alpha = np.clip((max_c - 10.0) / 245.0, 0.0, 1.0) ** 0.72
        denom = np.maximum(alpha[..., None], 1e-4)
        rgb = np.clip(arr / denom, 0.0, 255.0)
        rgb[alpha <= 0.012] = 0.0
        alpha[alpha <= 0.012] = 0.0
        alpha_u8 = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)
        rgb_u8 = np.clip(np.round(rgb), 0, 255).astype(np.uint8)
        rgb_u8[alpha_u8 == 0] = 0
    else:
        bg_mask = flood_fill_white_bg(arr)
        bg_img = Image.fromarray((bg_mask.astype(np.uint8) * 255), mode="L")
        # Dilate background mask slightly to catch anti-aliased white fringe
        near_bg = np.asarray(bg_img.filter(ImageFilter.MaxFilter(5)), dtype=np.uint8) > 127
        edge_band = near_bg & (~bg_mask)

        alpha = np.ones(arr.shape[:2], dtype=np.float32)
        alpha[bg_mask] = 0.0

        # Smooth white un-premultiplication only along the edge band (protects bright interior highlights)
        min_c = arr.min(axis=2)
        edge_alpha = np.clip((250.0 - min_c) / 220.0, 0.0, 1.0) ** 0.75
        alpha[edge_band] = edge_alpha[edge_band]

        denom = np.maximum(alpha[..., None], 1e-4)
        rgb = arr.copy()
        rgb[edge_band] = np.clip(255.0 - (255.0 - arr[edge_band]) / denom[edge_band], 0.0, 255.0)
        rgb[alpha <= 0.02] = 0.0
        alpha[alpha <= 0.02] = 0.0
        alpha_u8 = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)
        rgb_u8 = np.clip(np.round(rgb), 0, 255).astype(np.uint8)
        rgb_u8[alpha_u8 == 0] = 0

    rgba = Image.fromarray(np.dstack([rgb_u8, alpha_u8]), mode="RGBA")
    final = fit_and_center_rgba(rgba, out_w, out_h, pad_ratio=pad_ratio, crop_alpha_threshold=crop_alpha_threshold)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    final.save(out_path, format="PNG", optimize=True)

    f_alpha = np.asarray(final, dtype=np.uint8)[:, :, 3]
    return {
        "size": [out_w, out_h],
        "opaque_pct": round(float(np.mean(f_alpha > 20) * 100.0), 2),
    }


def make_gradient(w: int, h: int, c1: tuple[int, int, int], c2: tuple[int, int, int]) -> Image.Image:
    t = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :, None]
    a = np.array(c1, dtype=np.float32)[None, None, :]
    b = np.array(c2, dtype=np.float32)[None, None, :]
    arr = np.repeat(np.clip(a * (1.0 - t) + b * t, 0, 255).astype(np.uint8), h, axis=0)
    return Image.fromarray(arr, mode="RGB")


def paste_framed_card(canvas: Image.Image, img: Image.Image, x: int, y: int, w: int, h: int, variant: str) -> None:
    resized = img.convert("RGB").resize((w, h), Image.Resampling.LANCZOS).convert("RGBA")
    mask_hi = Image.new("L", (w * 2, h * 2), 0)
    ImageDraw.Draw(mask_hi).rounded_rectangle([0, 0, w * 2 - 1, h * 2 - 1], radius=36, fill=255)
    mask = mask_hi.resize((w, h), Image.Resampling.LANCZOS)
    resized.putalpha(mask)

    c1, c2 = ((0, 240, 255), (255, 0, 170)) if variant == "oled" else ((0, 153, 204), (225, 29, 116))
    glow = make_gradient(w + 24, h + 24, c1, c2).convert("RGBA")
    gm = Image.new("L", (w + 24, h + 24), 0)
    ImageDraw.Draw(gm).rounded_rectangle([10, 10, w + 14, h + 14], radius=22, outline=220, width=4)
    glow.putalpha(gm.filter(ImageFilter.GaussianBlur(radius=3 if variant == "oled" else 2)))
    canvas.alpha_composite(glow, dest=(x - 12, y - 12))
    canvas.alpha_composite(resized, dest=(x, y))


def render_theme_preview(build_dir: Path, variant: str) -> None:
    ext = Image.open(build_dir / "wallpapers" / "external.png").convert("RGBA")
    main_wp = Image.open(build_dir / "wallpapers" / "main.png").convert("RGB")
    fav_hero = Image.open(build_dir / "smart_folders" / "favorites" / "hero.png").convert("RGB")
    qa_dir = PROJECT_ROOT / "qa_captures"
    mask_p = qa_dir / "canonical_mask.png"
    ov_p = qa_dir / f"base_overlay_{variant}.png"
    if not mask_p.is_file():
        mask_p = build_dir / "icon_overlays" / "gba" / "mask.png"
    if not ov_p.is_file():
        ov_p = build_dir / "icon_overlays" / "gba" / "overlay.png"
    mask_l = Image.open(mask_p).convert("RGBA").split()[3]
    overlay = Image.open(ov_p).convert("RGBA")

    canvas = ext.copy()
    # Header title badge centered near top
    title = "LASER CIRCUIT OLED" if variant == "oled" else "LASER CIRCUIT LIGHT"
    sub = "DUAL-SCREEN THEME  |  1920x1080 + 1240x1080"
    fg = (255, 255, 255, 255) if variant == "oled" else (15, 23, 42, 255)
    sub_fg = (148, 163, 184, 255) if variant == "oled" else (71, 85, 105, 255)

    draw = ImageDraw.Draw(canvas)
    ft = ImageFont.load_default(size=44)
    fs = ImageFont.load_default(size=20)
    tb = draw.textbbox((0, 0), title, font=ft)
    draw.text(((1920 - (tb[2] - tb[0])) // 2, 130), title, font=ft, fill=fg)
    sb = draw.textbbox((0, 0), sub, font=fs)
    draw.text(((1920 - (sb[2] - sb[0])) // 2, 188), sub, font=fs, fill=sub_fg)

    c1, c2 = ((0, 240, 255), (255, 0, 170)) if variant == "oled" else ((0, 153, 204), (225, 29, 116))
    canvas.alpha_composite(make_gradient(420, 4, c1, c2).convert("RGBA"), dest=(750, 224))

    # Left: Favorites hero inset | Right: Bottom main screen inset
    paste_framed_card(canvas, fav_hero, 300, 275, 760, 428, variant)
    paste_framed_card(canvas, main_wp, 1120, 275, 492, 428, variant)

    # Bottom row: 4 iconic smart folder icons + framed sample cover tile
    icon_paths = [
        build_dir / "smart_folders" / "favorites" / "icon.png",
        build_dir / "smart_folders" / "by_platform" / "snes" / "icon.png",
        build_dir / "smart_folders" / "by_platform" / "ps2" / "icon.png",
        build_dir / "smart_folders" / "by_platform" / "3ds" / "icon.png",
    ]
    tile_sz = 152
    items: list[Image.Image] = []
    if SAMPLE_COVER.is_file():
        cov = center_crop_and_resize(Image.open(SAMPLE_COVER).convert("RGB"), 512, 512).convert("RGBA")
        cov.putalpha(mask_l)
        items.append(Image.alpha_composite(cov, overlay).resize((tile_sz, tile_sz), Image.Resampling.LANCZOS))
    for ip in icon_paths:
        if ip.is_file():
            items.append(Image.open(ip).convert("RGBA").resize((tile_sz, tile_sz), Image.Resampling.LANCZOS))

    gap = 42
    total_w = len(items) * tile_sz + max(0, len(items) - 1) * gap
    sx = (1920 - total_w) // 2
    for i, item in enumerate(items):
        canvas.alpha_composite(item, dest=(sx + i * (tile_sz + gap), 748))

    canvas.convert("RGB").save(build_dir / "preview.png", format="PNG", optimize=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top-corner-fade", action="store_true", help="Apply subtle top-corner vignette fade")
    parser.add_argument("--skip-existing-folders", action="store_true", help="Skip smart folder assets whose build PNG already exists")
    parser.add_argument("--overlays-only", action="store_true", help="Only regenerate icon_overlays (default + badged platform overlays)")
    parser.add_argument("--heroes-only", action="store_true", help="Only regenerate unified wallpapers/external.png, all hero.png files (+ aliases & Fav alts), and preview.png")
    parser.add_argument("--pods-only", action="store_true", help="Only post-process the 7 Cocoon Pod icons & heroes")
    parser.add_argument("--icon-variants-only", action="store_true", help="Only post-process raw_assets/icon_variants/{hardware,logo} icons to transparent 512x512 PNGs")
    parser.add_argument("--only-folder", action="append", default=[], help="Reprocess only matching smart folder path(s), reusing existing outputs elsewhere")
    args = parser.parse_args()

    if args.icon_variants_only:
        jobs: list[tuple[str, str, str, Path, Path]] = []
        for style in ("hardware", "logo"):
            for variant in ("oled", "light"):
                v_raw_root = RAW_ROOT / "icon_variants" / style / variant
                if not v_raw_root.is_dir():
                    continue
                for raw_p in sorted(v_raw_root.glob("*/icon.png")):
                    pid = raw_p.parent.name
                    out_p = BUILD_ROOT / "icon_variants" / style / variant / pid / "icon.png"
                    jobs.append((style, variant, pid, raw_p, out_p))
        if not jobs:
            print("No raw icon_variants found under raw_assets/icon_variants/")
            return 0

        def _proc_icon_var(job: tuple[str, str, str, Path, Path]) -> tuple[str, str, str, dict[str, object]]:
            style, variant, pid, raw_p, out_p = job
            meta = process_transparent_asset(raw_p, out_p, variant, 512, 512, pad_ratio=0.08, crop_alpha_threshold=32)
            return style, variant, pid, meta

        with ThreadPoolExecutor(max_workers=4) as pool:
            done_items = list(pool.map(_proc_icon_var, jobs))
        counts: dict[str, int] = {}
        for style, variant, pid, meta in done_items:
            key = f"{style}/{variant}"
            counts[key] = counts.get(key, 0) + 1
            print(f"[icon_var] {style}/{variant}/{pid}: size={meta['size']} opaque_pct={meta['opaque_pct']}%")
        print(f"[ok] Post-processed {len(done_items)} icon_variants ({json.dumps(counts, sort_keys=True)})")
        return 0

    profile = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    top_w, top_h = int(profile["top_display"]["width"]), int(profile["top_display"]["height"])
    bot_w, bot_h = int(profile["bottom_display"]["width"]), int(profile["bottom_display"]["height"])
    builtins = list(profile["builtin_folders"])
    platforms = list(profile["target_platforms"])
    aliases: dict[str, str] = dict(profile.get("platform_aliases", {}))
    builtin_aliases: dict[str, str] = dict(profile.get("builtin_aliases", {}))
    extra_ov_ids = ["android_app", "androidgames"]
    all_ov_ids = list(dict.fromkeys(platforms + list(aliases.keys()) + extra_ov_ids))

    # Build canonical locked PCB base frame context (used for external.png + all hero.png files)
    clean_oled_path = RAW_ROOT / "laser-circuit-oled" / "wallpapers" / "external_clean_frame.png"
    clean_light_path = RAW_ROOT / "laser-circuit-light" / "wallpapers" / "external_clean_frame.png"
    frame_ctx = (
        build_hero_frame_context(clean_oled_path, clean_light_path, top_w, top_h, args.top_corner_fade)
        if (clean_oled_path.is_file() and clean_light_path.is_file())
        else None
    )

    all_folders = [f"smart_folders/{fid}" for fid in builtins] + [
        f"smart_folders/by_platform/{pid}" for pid in platforms
    ]
    folder_step_map = {rel: i + 1 for i, rel in enumerate(all_folders)}

    # Canonical mathematical mask derived from OLED overlay (not needed for --heroes-only / --pods-only)
    if args.heroes_only or args.pods_only:
        if frame_ctx is None:
            raise FileNotFoundError(f"Missing clean frame anchors: {clean_oled_path} / {clean_light_path}")
        canonical_mask, detected_inset = None, 0
    else:
        oled_raw_ov = RAW_ROOT / "laser-circuit-oled" / "icon_overlays" / "default" / "overlay.png"
        canonical_mask, detected_inset = build_canonical_mask(oled_raw_ov)

    def _process_pods() -> list[str]:
        pod_ids = ("silk", "flutter", "leaflet", "log", "picnic", "settings", "random")
        done: list[str] = []
        base_step = len(all_folders) + 6
        for variant in ("oled", "light"):
            raw_pods = RAW_ROOT / f"laser-circuit-{variant}" / "pods"
            if not raw_pods.is_dir():
                continue
            out_pods = BUILD_ROOT / "pods" / f"laser-circuit-{variant}"
            for idx, pid in enumerate(pod_ids):
                r_hero = raw_pods / pid / "hero.png"
                r_icon = raw_pods / pid / "icon.png"
                r_logo = raw_pods / pid / "logo.png"
                if not (r_hero.is_file() or r_icon.is_file() or r_logo.is_file()):
                    continue
                dst = out_pods / pid
                dst.mkdir(parents=True, exist_ok=True)
                if r_hero.is_file():
                    if frame_ctx is not None:
                        process_hero_locked(r_hero, dst / "hero.png", top_w, top_h, variant, frame_ctx, step_idx=base_step + idx)
                    else:
                        process_opaque(r_hero, dst / "hero.png", top_w, top_h, variant, args.top_corner_fade)
                if r_icon.is_file():
                    process_transparent_asset(r_icon, dst / "icon.png", variant, 512, 512, pad_ratio=0.08)
                if r_logo.is_file():
                    process_transparent_asset(r_logo, dst / "logo.png", variant, 1024, 256, pad_ratio=0.10)
                done.append(f"{variant}/{pid}")
        print(f"[ok] Post-processed {len(done)} Cocoon Pod variant sets")
        return done

    if args.pods_only:
        _process_pods()
        return 0

    report: dict[str, object] = {
        "top_size": [top_w, top_h],
        "bottom_size": [bot_w, bot_h],
        "detected_overlay_inset_px": detected_inset,
        "top_corner_fade": args.top_corner_fade,
        "locked_hero_frame": frame_ctx is not None,
        "trace_anchors": len(frame_ctx["anchors"]) if frame_ctx else 0,
        "platform_aliases": aliases,
        "variants": {},
    }

    for variant in ("oled", "light"):
        raw_dir = RAW_ROOT / f"laser-circuit-{variant}"
        build_dir = BUILD_ROOT / f"laser-circuit-{variant}"
        v_stats: dict[str, object] = {"wallpapers": {}, "overlays": {}, "smart_folders": {}}

        # 1. Wallpapers
        if not args.overlays_only:
            if frame_ctx is not None:
                ext_u8 = render_living_laser_sparks(
                    frame_ctx[f"clean_{variant}"], variant, frame_ctx["anchors"], step_idx=0
                )
                ext_out = build_dir / "wallpapers" / "external.png"
                ext_out.parent.mkdir(parents=True, exist_ok=True)
                Image.fromarray(ext_u8, mode="RGB").save(ext_out, format="PNG", optimize=True)
                v_stats["wallpapers"]["external"] = {"size": [top_w, top_h], "step_idx": 0, "locked_frame": True}
            else:
                v_stats["wallpapers"]["external"] = process_opaque(
                    raw_dir / "wallpapers" / "external.png",
                    build_dir / "wallpapers" / "external.png",
                    top_w, top_h, variant, args.top_corner_fade,
                )
            if not args.heroes_only:
                v_stats["wallpapers"]["main"] = process_opaque(
                    raw_dir / "wallpapers" / "main.png",
                    build_dir / "wallpapers" / "main.png",
                    bot_w, bot_h, variant, args.top_corner_fade,
                )

        # 2. Overlays + canonical shared mask -> 60 badged platform/alias dirs (NO default/)
        #    + standalone modular Cocoon packs under build/audio_packs/icon_overlays/
        if not args.heroes_only:
            ov_rgba, ov_meta = matte_overlay(
                raw_dir / "icon_overlays" / "default" / "overlay.png", variant, detected_inset
            )
            qa_dir = PROJECT_ROOT / "qa_captures"
            qa_dir.mkdir(parents=True, exist_ok=True)
            ov_rgba.save(qa_dir / f"base_overlay_{variant}.png", format="PNG", optimize=True)
            if variant == "oled":
                canonical_mask.save(qa_dir / "canonical_mask.png", format="PNG", optimize=True)

            # Remove non-standard default/ folder so Cocoon applies per-platform corner badges
            stale_def_dir = build_dir / "icon_overlays" / "default"
            if stale_def_dir.is_dir():
                shutil.rmtree(stale_def_dir)

            pack_id = f"laser-circuit-{variant}-icon-overlays"
            pack_dir = BUILD_ROOT / "audio_packs" / "icon_overlays" / pack_id
            if pack_dir.is_dir():
                shutil.rmtree(pack_dir)
            pack_ov_root = pack_dir / "icon_overlays"
            pack_ov_root.mkdir(parents=True, exist_ok=True)

            file_count = 0
            for pid in all_ov_ids:
                p_ov_dir = build_dir / "icon_overlays" / pid
                p_ov_dir.mkdir(parents=True, exist_ok=True)
                badge_lbl = PLATFORM_BADGE_LABELS.get(pid, pid.upper()[:5])
                badged = stamp_platform_badge(ov_rgba, canonical_mask, badge_lbl, variant)
                badged.save(p_ov_dir / "overlay.png", format="PNG", optimize=True)
                canonical_mask.save(p_ov_dir / "mask.png", format="PNG", optimize=True)

                pk_p_dir = pack_ov_root / pid
                pk_p_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p_ov_dir / "overlay.png", pk_p_dir / "overlay.png")
                shutil.copy2(p_ov_dir / "mask.png", pk_p_dir / "mask.png")
                file_count += 2

            preview_src = qa_dir / "qa_collage_overlay_badges.png"
            if not preview_src.is_file():
                preview_src = build_dir / "preview.png"
            if preview_src.is_file():
                shutil.copy2(preview_src, pack_dir / "preview.png")

            label_v = "OLED" if variant == "oled" else "Light"
            pack_meta = {
                "id": pack_id,
                "name": f"Laser Circuit {label_v} - Icon Overlays",
                "author": "bboti86",
                "category": "icon_overlays",
                "version": "1.0",
                "description": f"{len(all_ov_ids)} per-platform chamfered Laser Circuit corner-badge icon overlays and canonical rounded mask.",
                "file_count": file_count,
                "settings": None,
            }
            (pack_dir / "metadata.json").write_text(json.dumps(pack_meta, indent=2) + "\n", encoding="utf-8")
            v_stats["overlays"] = {
                **ov_meta,
                "folders_populated": len(all_ov_ids),
                "badged_platforms": len(all_ov_ids),
                "modular_pack": str(pack_dir),
                "modular_file_count": file_count,
            }

        if args.overlays_only:
            report["variants"][f"laser-circuit-{variant}"] = v_stats
            print(f"[ok] Regenerated overlays only for laser-circuit-{variant}: {len(all_ov_ids)} badged platform overlays (no default/) + modular pack ({file_count} files)")
            continue

        # 3. Smart folders (builtin + all platforms) in parallel
        target_folders = [
            rel for rel in all_folders
            if not args.only_folder or any(sub in rel for sub in args.only_folder)
        ]

        def _proc_folder(rel: str) -> tuple[str, dict[str, object]]:
            f_stat: dict[str, object] = {}
            if not (args.skip_existing_folders and (build_dir / rel / "hero.png").is_file()):
                if frame_ctx is not None:
                    f_stat["hero"] = process_hero_locked(
                        raw_dir / rel / "hero.png",
                        build_dir / rel / "hero.png",
                        top_w, top_h, variant, frame_ctx, step_idx=folder_step_map[rel],
                    )
                else:
                    f_stat["hero"] = process_opaque(
                        raw_dir / rel / "hero.png",
                        build_dir / rel / "hero.png",
                        top_w, top_h, variant, args.top_corner_fade,
                    )
            if not args.heroes_only:
                if not (args.skip_existing_folders and (build_dir / rel / "icon.png").is_file()):
                    f_stat["icon"] = process_transparent_asset(
                        raw_dir / rel / "icon.png",
                        build_dir / rel / "icon.png",
                        variant, 512, 512, pad_ratio=0.08,
                    )
                if not (args.skip_existing_folders and (build_dir / rel / "logo.png").is_file()):
                    f_stat["logo"] = process_transparent_asset(
                        raw_dir / rel / "logo.png",
                        build_dir / rel / "logo.png",
                        variant, 1024, 256, pad_ratio=0.10,
                    )
            return rel, f_stat

        with ThreadPoolExecutor(max_workers=4) as pool:
            for rel, f_stat in pool.map(_proc_folder, target_folders):
                v_stats["smart_folders"][rel] = f_stat

        # Mirror platform aliases (e.g., n3ds -> 3ds, megadrive -> genesis, flash -> adobeflash, ...)
        mirror_files = ("hero.png",) if args.heroes_only else ("hero.png", "icon.png", "logo.png")
        for alias_id, src_id in aliases.items():
            src_dir = build_dir / "smart_folders" / "by_platform" / src_id
            dst_dir = build_dir / "smart_folders" / "by_platform" / alias_id
            if src_dir.is_dir():
                dst_dir.mkdir(parents=True, exist_ok=True)
                for fn in mirror_files:
                    shutil.copy2(src_dir / fn, dst_dir / fn)

        # Mirror builtin aliases (e.g., android_app, androidgames, lastplayed, recently_played, ...)
        for dst_rel, src_rel in builtin_aliases.items():
            src_dir = build_dir / src_rel
            dst_dir = build_dir / dst_rel
            if src_dir.is_dir():
                dst_dir.mkdir(parents=True, exist_ok=True)
                for fn in mirror_files:
                    shutil.copy2(src_dir / fn, dst_dir / fn)

        # 4. Theme picker composite preview.png
        render_theme_preview(build_dir, variant)
        v_stats["preview_size"] = [1920, 1080]
        report["variants"][f"laser-circuit-{variant}"] = v_stats
        mode_lbl = "heroes + external.png + preview.png" if args.heroes_only else f"{len(all_folders)} smart folders, {len(all_ov_ids)} overlay dirs, preview.png"
        print(f"[ok] Post-processed laser-circuit-{variant}: {mode_lbl} (+{len(aliases)} platform aliases, +{len(builtin_aliases)} builtin aliases)")

    # 5. Process Favorites alternatives (snapshot default_star once + all raw alt* folders)
    if args.overlays_only:
        print("[skip] --overlays-only: leaving smart folders & Favorites alternatives untouched")
        return 0
    qa_alts_root = PROJECT_ROOT / "qa_captures" / "favorites_alternatives"
    default_snap = qa_alts_root / "default_star"
    for variant in ("oled", "light"):
        src_fav = BUILD_ROOT / f"laser-circuit-{variant}" / "smart_folders" / "favorites"
        dst_fav = default_snap / variant
        if args.heroes_only and (src_fav / "hero.png").is_file():
            dst_fav.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_fav / "hero.png", dst_fav / "hero.png")
        elif not (dst_fav / "hero.png").is_file() and (src_fav / "hero.png").is_file():
            dst_fav.mkdir(parents=True, exist_ok=True)
            for fn in ("hero.png", "icon.png", "logo.png"):
                shutil.copy2(src_fav / fn, dst_fav / fn)

    raw_alts_root = RAW_ROOT / "favorites_alternatives"
    alt_names: list[str] = ["default_star"] if default_snap.is_dir() else []
    if raw_alts_root.is_dir():
        alt_jobs = []
        base_alt_step = len(all_folders) + 2
        for ai, alt_dir in enumerate(sorted(p for p in raw_alts_root.iterdir() if p.is_dir())):
            alt_names.append(alt_dir.name)
            for variant in ("oled", "light"):
                v_raw = alt_dir / variant
                v_out = qa_alts_root / alt_dir.name / variant
                if v_raw.is_dir():
                    alt_jobs.append((v_raw, v_out, variant, base_alt_step + ai))

        def _proc_alt(job: tuple[Path, Path, str, int]) -> str:
            v_raw, v_out, variant, a_step = job
            if (v_raw / "hero.png").is_file():
                if frame_ctx is not None:
                    process_hero_locked(v_raw / "hero.png", v_out / "hero.png", top_w, top_h, variant, frame_ctx, step_idx=a_step)
                else:
                    process_opaque(v_raw / "hero.png", v_out / "hero.png", top_w, top_h, variant, args.top_corner_fade)
            if not args.heroes_only:
                if (v_raw / "icon.png").is_file():
                    process_transparent_asset(v_raw / "icon.png", v_out / "icon.png", variant, 512, 512, pad_ratio=0.08)
                if (v_raw / "logo.png").is_file():
                    process_transparent_asset(v_raw / "logo.png", v_out / "logo.png", variant, 1024, 256, pad_ratio=0.10)
            return f"{v_out.parent.name}/{variant}"

        with ThreadPoolExecutor(max_workers=4) as pool:
            done_alts = list(pool.map(_proc_alt, alt_jobs))
        print(f"[ok] Post-processed {len(done_alts)} Favorites alternative variant sets")
    report["favorites_alternatives"] = alt_names
    report["pods"] = _process_pods()

    report_path = BUILD_ROOT / "validation_report.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"[ok] Wrote {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
