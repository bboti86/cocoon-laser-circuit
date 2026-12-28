#!/usr/bin/env python3
"""Build dual-mode transparent heroes, high-contrast Light icons, and universal Pods (v1.5.0).

Reads base builds without modifying them:
  - build/laser-circuit-{oled,light}/smart_folders/
  - build/icon_variants/{hardware,logo}/{oled,light}/
  - build/pods/laser-circuit-{oled,light}/

Writes reproducible WebP outputs to build/dual_v150/:
  - build/dual_v150/pods/<pod>/{hero,icon,logo}.webp
  - build/dual_v150/sf_heroes/{oled,light}/<rel>/hero.webp
  - build/dual_v150/light_icons/base/<rel>/icon.webp
  - build/dual_v150/light_icons/{hardware,logo}/<pid>/icon.webp
"""

from __future__ import annotations

import argparse
import sys
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BUILD_ROOT = PROJECT_ROOT / "build"
DUAL_OUT = BUILD_ROOT / "dual_v150"
POD_IDS = ("settings", "silk", "flutter", "leaflet", "log", "picnic", "random")

# Sealed outline parameters for hollow/thin-frame Pod icons so interiors fill cleanly
SEALED_POD_PARAMS: dict[str, tuple[float, int, bool]] = {
    "flutter": (0.08, 17, True),
    "log": (0.10, 11, False),
    "picnic": (0.10, 13, False),
}

sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
from postprocess import _make_outer_frame_alpha  # noqa: E402


def _make_inner_window(blur_radius: float) -> np.ndarray:
    outer = _make_outer_frame_alpha(1920, 1080, blur_radius=blur_radius)
    win = np.clip(1.0 - outer, 0.0, 1.0)
    return np.where(win < 0.08, 0.0, win)


INNER_WIN_20 = _make_inner_window(20.0)
INNER_WIN_22 = _make_inner_window(22.0)

TB_FADE = np.ones((1080, 1), dtype=np.float32)
TB_FADE[:36, 0] = np.linspace(0.0, 1.0, 36, dtype=np.float32) ** 1.2
TB_FADE[-36:, 0] = np.linspace(1.0, 0.0, 36, dtype=np.float32) ** 1.2


def rgb_to_hsv(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    cmax = np.maximum(np.maximum(r, g), b)
    cmin = np.minimum(np.minimum(r, g), b)
    delta = cmax - cmin

    h = np.zeros_like(cmax)
    nz = delta > 1e-6
    mask_r = nz & (cmax == r)
    mask_g = nz & (cmax == g) & ~mask_r
    mask_b = nz & (cmax == b) & ~mask_r & ~mask_g
    h[mask_r] = ((g[mask_r] - b[mask_r]) / delta[mask_r]) % 6.0
    h[mask_g] = ((b[mask_g] - r[mask_g]) / delta[mask_g]) + 2.0
    h[mask_b] = ((r[mask_b] - g[mask_b]) / delta[mask_b]) + 4.0
    h /= 6.0
    s = np.where(cmax > 1e-6, delta / np.maximum(cmax, 1e-6), 0.0)
    return h, s, cmax


def hsv_to_rgb(h: np.ndarray, s: np.ndarray, v: np.ndarray) -> np.ndarray:
    c = v * s
    h6 = (h % 1.0) * 6.0
    x = c * (1.0 - np.abs((h6 % 2.0) - 1.0))
    m = v - c
    r = np.zeros_like(h)
    g = np.zeros_like(h)
    b = np.zeros_like(h)
    i = np.floor(h6).astype(np.int32)
    for k, (rv, gv, bv) in enumerate(((c, x, 0.0), (x, c, 0.0), (0.0, c, x), (0.0, x, c), (x, 0.0, c), (c, 0.0, x))):
        mk = (i == k) if k < 5 else (i >= 5)
        r[mk] = rv[mk] if isinstance(rv, np.ndarray) else rv
        g[mk] = gv[mk] if isinstance(gv, np.ndarray) else gv
        b[mk] = bv[mk] if isinstance(bv, np.ndarray) else bv
    return np.clip(np.dstack([r + m, g + m, b + m]), 0.0, 1.0)


def sample_light_hero_bg(rgb: np.ndarray, inner_win: np.ndarray) -> np.ndarray:
    """Sample clean alabaster background per hero from empty inner-octagon pixels."""
    _, hsv_s, hsv_v = rgb_to_hsv(rgb / 255.0)
    sel = (inner_win > 0.90) & (hsv_s < 0.08) & (hsv_v > 0.72)
    if sel.sum() >= 1000:
        bg = np.percentile(rgb[sel], 85, axis=0)
    else:
        bg = np.median(rgb[820:920, 800:1120], axis=(0, 1))
    return np.clip(bg, 200.0, 255.0).astype(np.float32)


def make_transparent_light_hero(
    src: Path,
    inner_win: np.ndarray,
    *,
    diff_div: float = 92.0,
    v_min: float = 0.50,
    v_max: float = 0.94,
    bottom_fade: bool = True,
) -> Image.Image:
    rgb = np.asarray(Image.open(src).convert("RGB"), dtype=np.float32)
    if rgb.shape != (1080, 1920, 3):
        raise ValueError(f"Expected 1920x1080 hero, got {rgb.shape}: {src}")
    bg = sample_light_hero_bg(rgb, inner_win)

    diff_max = np.max(np.clip(bg[None, None, :] - rgb, 0.0, 255.0), axis=2)
    diff_norm = np.linalg.norm(bg[None, None, :] - rgb, axis=2) * 0.65
    diff = np.maximum(diff_max, diff_norm)

    alpha = np.where(diff < 12.0, 0.0, np.clip((diff - 12.0) / diff_div, 0.0, 1.0) ** 0.80)
    fade = TB_FADE if bottom_fade else np.where(np.arange(1080)[:, None] < 36, TB_FADE, 1.0)
    alpha *= inner_win * fade
    alpha[alpha < 0.02] = 0.0

    a_safe = np.maximum(alpha[..., None], 1e-4)
    fg = np.clip((rgb - bg[None, None, :] * (1.0 - alpha[..., None])) / a_safe, 0.0, 255.0)

    hsv_h, hsv_s, hsv_v = rgb_to_hsv(fg / 255.0)
    colored = hsv_s > 0.15
    hsv_s = np.where(colored, np.clip(hsv_s * 1.25, 0.0, 1.0), hsv_s)
    hsv_v = np.where(colored, np.clip(0.28 + hsv_v * 0.72, v_min, v_max), np.clip(0.32 + hsv_v * 0.58, 0.38, 0.88))
    tuned_rgb = np.round(hsv_to_rgb(hsv_h, hsv_s, hsv_v) * 255.0).astype(np.uint8)

    alpha_u8 = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)
    alpha_u8[:2, :] = 0
    alpha_u8[-2:, :] = 0
    alpha_u8[:, :20] = 0
    alpha_u8[:, -20:] = 0
    tuned_rgb[alpha_u8 == 0] = 0

    corner_max = int(
        max(
            alpha_u8[:100, :200].max(),
            alpha_u8[:100, -200:].max(),
            alpha_u8[-100:, :200].max(),
            alpha_u8[-100:, -200:].max(),
        )
    )
    if corner_max != 0:
        raise AssertionError(f"Corner alpha leak ({corner_max}) in {src}")
    return Image.fromarray(np.dstack([tuned_rgb, alpha_u8]), mode="RGBA")


def make_transparent_oled_hero(src: Path, inner_win: np.ndarray) -> Image.Image:
    rgb = np.asarray(Image.open(src).convert("RGB"), dtype=np.float32)
    if rgb.shape != (1080, 1920, 3):
        raise ValueError(f"Expected 1920x1080 hero, got {rgb.shape}: {src}")

    max_c = rgb.max(axis=2)
    alpha = np.where(max_c < 14.0, 0.0, np.clip((max_c - 14.0) / 205.0, 0.0, 1.0) ** 0.72)
    alpha *= inner_win * TB_FADE
    alpha[alpha < 0.02] = 0.0

    tuned_rgb = np.round(np.clip(rgb / np.maximum(alpha[..., None], 1e-4), 0.0, 255.0)).astype(np.uint8)
    alpha_u8 = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)
    alpha_u8[:2, :] = 0
    alpha_u8[-2:, :] = 0
    alpha_u8[:, :20] = 0
    alpha_u8[:, -20:] = 0
    tuned_rgb[alpha_u8 == 0] = 0

    corner_max = int(
        max(
            alpha_u8[:100, :200].max(),
            alpha_u8[:100, -200:].max(),
            alpha_u8[-100:, :200].max(),
            alpha_u8[-100:, -200:].max(),
        )
    )
    if corner_max != 0:
        raise AssertionError(f"Corner alpha leak ({corner_max}) in {src}")
    return Image.fromarray(np.dstack([tuned_rgb, alpha_u8]), mode="RGBA")


def _fill_enclosed_interior(alpha: np.ndarray, wall_thresh: float = 0.14, dilate_size: int = 5) -> np.ndarray:
    """Return float32 mask (0..1) of pixels enclosed inside closed outlines."""
    h, w = alpha.shape
    wall_im = Image.fromarray((alpha > wall_thresh).astype(np.uint8) * 255, mode="L")
    blocked = np.asarray(wall_im.filter(ImageFilter.MaxFilter(dilate_size))) > 0

    visited = np.zeros((h, w), dtype=bool)
    q: deque[tuple[int, int]] = deque()
    for x in range(w):
        for y in (0, h - 1):
            if not blocked[y, x] and not visited[y, x]:
                visited[y, x] = True
                q.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if not blocked[y, x] and not visited[y, x]:
                visited[y, x] = True
                q.append((y, x))
    while q:
        cy, cx = q.popleft()
        if cy > 0 and not blocked[cy - 1, cx] and not visited[cy - 1, cx]:
            visited[cy - 1, cx] = True
            q.append((cy - 1, cx))
        if cy + 1 < h and not blocked[cy + 1, cx] and not visited[cy + 1, cx]:
            visited[cy + 1, cx] = True
            q.append((cy + 1, cx))
        if cx > 0 and not blocked[cy, cx - 1] and not visited[cy, cx - 1]:
            visited[cy, cx - 1] = True
            q.append((cy, cx - 1))
        if cx + 1 < w and not blocked[cy, cx + 1] and not visited[cy, cx + 1]:
            visited[cy, cx + 1] = True
            q.append((cy, cx + 1))

    enclosed = (~visited) & (~blocked)
    enc_im = (
        Image.fromarray(enclosed.astype(np.uint8) * 255, mode="L")
        .filter(ImageFilter.MaxFilter(3))
        .filter(ImageFilter.GaussianBlur(1.2))
    )
    return np.asarray(enc_im, dtype=np.float32) / 255.0


def _titanium_base(h: int, w: int) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r_norm = np.clip(np.hypot(xx - w * 0.5, yy - h * 0.5) / (w * 0.48), 0.0, 1.0)
    grad = np.clip(0.85 - 0.35 * (yy / h) + 0.15 * (1.0 - r_norm), 0.0, 1.0)
    return np.dstack([18.0 + 26.0 * grad, 28.0 + 38.0 * grad, 46.0 + 52.0 * grad])


def _align_oled_to_light(oled_im: Image.Image, light_im: Image.Image) -> tuple[Image.Image, int]:
    oa = np.asarray(oled_im)[:, :, 3]
    la = np.asarray(light_im)[:, :, 3]
    ob = Image.fromarray((oa > 20).astype(np.uint8) * 255).getbbox()
    lb = Image.fromarray((la > 20).astype(np.uint8) * 255).getbbox()
    if not ob or not lb:
        return oled_im, 0
    bdiff = max(abs(a - b) for a, b in zip(ob, lb))
    if bdiff <= 4:
        return oled_im, bdiff
    crop = oled_im.crop(ob).resize((lb[2] - lb[0], lb[3] - lb[1]), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", oled_im.size, (0, 0, 0, 0))
    canvas.paste(crop, (lb[0], lb[1]))
    return canvas, bdiff


def build_dual_icon(
    oled_path: Path,
    light_path: Path,
    *,
    seal_params: tuple[float, int, bool] | None = None,
    rim_filter: int = 7,
    rim_blend: float = 0.48,
    solid_thresh: float = 0.16,
    neon_boost: float = 1.14,
) -> Image.Image:
    oled_im = Image.open(oled_path).convert("RGBA")
    light_im = Image.open(light_path).convert("RGBA")
    l_arr = np.asarray(light_im, dtype=np.float32)
    l_alpha = l_arr[:, :, 3] / 255.0
    l_opaque = float((l_arr[:, :, 3] > 220).mean())
    oled_aligned, bdiff = _align_oled_to_light(oled_im, light_im)

    if seal_params is not None:
        wall_th, dil_sz, extra_close = seal_params
        tight_a = np.where(l_alpha < 0.06, 0.0, np.clip((l_alpha - 0.06) / 0.84, 0.0, 1.0))
        enclosed = _fill_enclosed_interior(tight_a, wall_thresh=wall_th, dilate_size=dil_sz)
        solid_sil = np.clip(np.maximum(np.where(tight_a > 0.12, 1.0, tight_a / 0.12 * 0.6), enclosed * 0.96), 0.0, 1.0)
        if extra_close:
            closed_im = (
                Image.fromarray((tight_a > 0.08).astype(np.uint8) * 255, mode="L")
                .filter(ImageFilter.MaxFilter(9))
                .filter(ImageFilter.MinFilter(9))
            )
            solid_sil = np.clip(np.maximum(solid_sil, (np.asarray(closed_im, dtype=np.float32) / 255.0) * 0.95), 0.0, 1.0)

        h, w = solid_sil.shape
        base_rgb = _titanium_base(h, w)
        o_arr = np.asarray(oled_aligned, dtype=np.float32)
        o_a = np.clip(o_arr[:, :, 3] / 255.0, 0.0, 1.0)
        o_rgb = np.clip(o_arr[:, :, :3] * 1.16, 0.0, 255.0)
        comp_rgb = base_rgb * (1.0 - o_a[..., None]) + o_rgb * o_a[..., None]

        alpha_l = Image.fromarray(np.clip(np.round(solid_sil * 255.0), 0, 255).astype(np.uint8), mode="L")
        eroded = np.asarray(alpha_l.filter(ImageFilter.MinFilter(7)), dtype=np.float32) / 255.0
        rim = np.clip((solid_sil - eroded) * 1.15, 0.0, 1.0)
        rim_rgb = np.array([72.0, 198.0, 245.0], dtype=np.float32)
        comp_rgb = comp_rgb * (1.0 - 0.50 * rim[..., None]) + rim_rgb[None, None, :] * (0.50 * rim[..., None])

        out_rgb = np.clip(np.round(comp_rgb), 0, 255).astype(np.uint8)
        out_a = np.clip(np.round(solid_sil * 255.0), 0, 255).astype(np.uint8)
        out_rgb[out_a == 0] = 0
        return Image.fromarray(np.dstack([out_rgb, out_a]), mode="RGBA")

    if l_opaque >= solid_thresh and bdiff > 14:
        tight_a = np.where(l_alpha < 0.08, 0.0, np.clip((l_alpha - 0.08) / 0.86, 0.0, 1.0))
        hsv_h, hsv_s, hsv_v = rgb_to_hsv(l_arr[:, :, :3] / 255.0)
        h, w = tight_a.shape
        metal = np.clip(_titanium_base(h, w) * np.clip(0.68 + 0.50 * hsv_v, 0.55, 1.18)[..., None], 10.0, 115.0)
        trace_rgb = hsv_to_rgb(hsv_h, np.clip(hsv_s * 1.38, 0.0, 1.0), np.clip(0.32 + hsv_v * 0.68, 0.62, 0.98)) * 255.0
        t_mix = np.clip((hsv_s - 0.14) / 0.22, 0.0, 1.0)[..., None]
        comp_rgb = metal * (1.0 - t_mix) + trace_rgb * t_mix

        alpha_l = Image.fromarray(np.clip(np.round(tight_a * 255.0), 0, 255).astype(np.uint8), mode="L")
        eroded = np.asarray(alpha_l.filter(ImageFilter.MinFilter(rim_filter)), dtype=np.float32) / 255.0
        rim = np.clip((tight_a - eroded) * 1.15, 0.0, 1.0)
        rim_rgb = np.array([64.0, 192.0, 245.0], dtype=np.float32)
        comp_rgb = comp_rgb * (1.0 - rim_blend * rim[..., None]) + rim_rgb[None, None, :] * (rim_blend * rim[..., None])

        out_rgb = np.clip(np.round(comp_rgb), 0, 255).astype(np.uint8)
        out_a = np.clip(np.round(tight_a * 255.0), 0, 255).astype(np.uint8)
        out_rgb[out_a == 0] = 0
        return Image.fromarray(np.dstack([out_rgb, out_a]), mode="RGBA")

    if l_opaque >= solid_thresh:
        tight_a = np.where(l_alpha < 0.08, 0.0, np.clip((l_alpha - 0.08) / 0.86, 0.0, 1.0))
        h, w = tight_a.shape
        base_rgb = _titanium_base(h, w)
        o_arr = np.asarray(oled_aligned, dtype=np.float32)
        o_a = o_arr[:, :, 3] / 255.0
        o_rgb = np.clip(o_arr[:, :, :3] * neon_boost, 0.0, 255.0)
        comp_rgb = base_rgb * (1.0 - o_a[..., None]) + o_rgb * o_a[..., None]

        alpha_l = Image.fromarray(np.clip(np.round(tight_a * 255.0), 0, 255).astype(np.uint8), mode="L")
        eroded = np.asarray(alpha_l.filter(ImageFilter.MinFilter(rim_filter)), dtype=np.float32) / 255.0
        rim = np.clip((tight_a - eroded) * 1.15, 0.0, 1.0)
        rim_rgb = np.array([64.0, 192.0, 245.0], dtype=np.float32)
        comp_rgb = comp_rgb * (1.0 - rim_blend * rim[..., None]) + rim_rgb[None, None, :] * (rim_blend * rim[..., None])

        out_rgb = np.clip(np.round(comp_rgb), 0, 255).astype(np.uint8)
        out_a = np.clip(np.round(tight_a * 255.0), 0, 255).astype(np.uint8)
        out_rgb[out_a == 0] = 0
        return Image.fromarray(np.dstack([out_rgb, out_a]), mode="RGBA")

    tight_a = np.where(l_alpha < 0.08, 0.0, np.clip((l_alpha - 0.08) / 0.55, 0.0, 1.0) ** 0.72)
    hsv_h, hsv_s, hsv_v = rgb_to_hsv(l_arr[:, :, :3] / 255.0)
    colored = hsv_s > 0.12
    hsv_s = np.where(colored, np.clip(hsv_s * 1.32, 0.0, 1.0), hsv_s)
    hsv_v = np.where(colored, np.clip(0.22 + hsv_v * 0.66, 0.45, 0.88), np.clip(hsv_v * 0.65, 0.18, 0.60))
    tuned_rgb = hsv_to_rgb(hsv_h, hsv_s, hsv_v) * 255.0

    core_l = Image.fromarray(np.clip(np.round(tight_a * 255.0), 0, 255).astype(np.uint8), mode="L")
    outline_l = np.asarray(core_l.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    outline_a = np.clip((outline_l - 0.10) / 0.68, 0.0, 1.0) * 0.82
    outline_rgb = np.zeros_like(tuned_rgb)
    outline_rgb[..., 0], outline_rgb[..., 1], outline_rgb[..., 2] = 15.0, 23.0, 42.0

    out_a = tight_a + outline_a * (1.0 - tight_a)
    out_rgb = np.where(
        out_a[..., None] > 1e-4,
        (tuned_rgb * tight_a[..., None] + outline_rgb * outline_a[..., None] * (1.0 - tight_a[..., None]))
        / np.maximum(out_a[..., None], 1e-4),
        0.0,
    )
    out_rgb_u8 = np.clip(np.round(out_rgb), 0, 255).astype(np.uint8)
    out_a_u8 = np.clip(np.round(out_a * 255.0), 0, 255).astype(np.uint8)
    out_rgb_u8[out_a_u8 == 0] = 0
    return Image.fromarray(np.dstack([out_rgb_u8, out_a_u8]), mode="RGBA")


def build_dual_logo(oled_logo_path: Path) -> Image.Image:
    arr = np.asarray(Image.open(oled_logo_path).convert("RGBA"), dtype=np.float32)
    a = arr[:, :, 3] / 255.0
    tight_a = np.where(a < 0.18, 0.0, np.clip((a - 0.18) / 0.52, 0.0, 1.0) ** 0.72)

    hsv_h, hsv_s, hsv_v = rgb_to_hsv(arr[:, :, :3] / 255.0)
    colored = hsv_s > 0.12
    hsv_s = np.where(colored, np.clip(hsv_s * 1.28, 0.0, 1.0), hsv_s)
    hsv_v = np.where(colored, np.clip(0.22 + hsv_v * 0.78, 0.62, 0.96), np.clip(hsv_v, 0.25, 0.85))
    tuned_rgb = hsv_to_rgb(hsv_h, hsv_s, hsv_v) * 255.0

    core_l = Image.fromarray(np.clip(np.round(tight_a * 255.0), 0, 255).astype(np.uint8), mode="L")
    outline_l = np.asarray(core_l.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    outline_a = np.clip((outline_l - 0.12) / 0.70, 0.0, 1.0) * 0.88
    outline_rgb = np.zeros_like(tuned_rgb)
    outline_rgb[..., 0], outline_rgb[..., 1], outline_rgb[..., 2] = 10.0, 18.0, 36.0

    out_a = tight_a + outline_a * (1.0 - tight_a)
    out_rgb = np.where(
        out_a[..., None] > 1e-4,
        (tuned_rgb * tight_a[..., None] + outline_rgb * outline_a[..., None] * (1.0 - tight_a[..., None]))
        / np.maximum(out_a[..., None], 1e-4),
        0.0,
    )
    out_rgb_u8 = np.clip(np.round(out_rgb), 0, 255).astype(np.uint8)
    out_a_u8 = np.clip(np.round(out_a * 255.0), 0, 255).astype(np.uint8)
    out_rgb_u8[out_a_u8 == 0] = 0
    return Image.fromarray(np.dstack([out_rgb_u8, out_a_u8]), mode="RGBA")


def build_pod(pod: str, out_root: Path) -> None:
    oled_dir = BUILD_ROOT / "pods" / "laser-circuit-oled" / pod
    light_dir = BUILD_ROOT / "pods" / "laser-circuit-light" / pod
    dst = out_root / "pods" / pod
    dst.mkdir(parents=True, exist_ok=True)
    hero = make_transparent_light_hero(
        light_dir / "hero.png",
        INNER_WIN_20,
        diff_div=95.0,
        v_min=0.55,
        v_max=0.96,
        bottom_fade=(pod != "settings"),
    )
    icon = build_dual_icon(
        oled_dir / "icon.png",
        light_dir / "icon.png",
        seal_params=SEALED_POD_PARAMS.get(pod),
        rim_filter=9,
        rim_blend=0.55,
        neon_boost=1.12,
    )
    logo = build_dual_logo(oled_dir / "logo.png")
    hero.save(dst / "hero.webp", "WEBP", quality=92, method=5)
    icon.save(dst / "icon.webp", "WEBP", quality=92, method=5)
    logo.save(dst / "logo.webp", "WEBP", quality=92, method=5)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DUAL_OUT, help="Output root (default: build/dual_v150)")
    parser.add_argument("--only-pod", default=None, choices=POD_IDS, help="Build only one Pod (for fast verification)")
    parser.add_argument("--dry-run", action="store_true", help="Print planned outputs without writing files")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()

    out_root = args.out_dir
    if args.only_pod:
        if args.dry_run:
            print(f"[dry-run] Would build pod '{args.only_pod}' -> {out_root / 'pods' / args.only_pod}")
            return 0
        build_pod(args.only_pod, out_root)
        print(f"[ok] Built dual pod '{args.only_pod}' -> {out_root / 'pods' / args.only_pod}")
        return 0

    sf_o = BUILD_ROOT / "laser-circuit-oled" / "smart_folders"
    sf_l = BUILD_ROOT / "laser-circuit-light" / "smart_folders"
    iv_root = BUILD_ROOT / "icon_variants"
    hero_rels = sorted(p.relative_to(sf_l) for p in list(sf_l.glob("*/hero.png")) + list((sf_l / "by_platform").glob("*/hero.png")))
    icon_tasks: list[tuple[Path, Path, Path]] = []
    for lp in sorted(list(sf_l.glob("*/icon.png")) + list((sf_l / "by_platform").glob("*/icon.png"))):
        rel = lp.relative_to(sf_l)
        icon_tasks.append((sf_o / rel, lp, out_root / "light_icons" / "base" / rel.parent / "icon.webp"))
    for style in ("hardware", "logo"):
        for lp in sorted((iv_root / style / "light").glob("*/icon.png")):
            pid = lp.parent.name
            icon_tasks.append((iv_root / style / "oled" / pid / "icon.png", lp, out_root / "light_icons" / style / pid / "icon.webp"))

    if args.dry_run:
        print(
            f"[dry-run] Would build {len(POD_IDS)} dual Pods, {len(icon_tasks)} Light icons, "
            f"and {len(hero_rels) * 2} transparent smart-folder heroes -> {out_root}"
        )
        return 0

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        list(ex.map(lambda p: build_pod(p, out_root), POD_IDS))
    print(f"[ok] Built {len(POD_IDS)} dual Pods")

    def _run_icon(item: tuple[Path, Path, Path]) -> None:
        op, lp, dst = item
        dst.parent.mkdir(parents=True, exist_ok=True)
        build_dual_icon(op, lp).save(dst, "WEBP", quality=92, method=5)

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        list(ex.map(_run_icon, icon_tasks))
    print(f"[ok] Built {len(icon_tasks)} high-contrast Light icons")

    def _run_hero(rel: Path) -> None:
        od = out_root / "sf_heroes" / "oled" / rel.parent / "hero.webp"
        ld = out_root / "sf_heroes" / "light" / rel.parent / "hero.webp"
        od.parent.mkdir(parents=True, exist_ok=True)
        ld.parent.mkdir(parents=True, exist_ok=True)
        make_transparent_oled_hero(sf_o / rel, INNER_WIN_22).save(od, "WEBP", quality=90, method=5)
        make_transparent_light_hero(sf_l / rel, INNER_WIN_22).save(ld, "WEBP", quality=90, method=5)

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        list(ex.map(_run_hero, hero_rels))
    print(f"[ok] Built {len(hero_rels) * 2} transparent smart-folder heroes -> {out_root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
