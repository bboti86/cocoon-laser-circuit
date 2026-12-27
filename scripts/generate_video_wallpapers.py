#!/usr/bin/env python3
"""Render seamless 30 FPS H.264 animated Laser Circuit wallpapers for OLED and Light variants."""

from __future__ import annotations

import json
import math
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROFILE_PATH = PROJECT_ROOT / "device_profile.json"
RAW_ROOT = PROJECT_ROOT / "raw_assets"
BUILD_ROOT = PROJECT_ROOT / "build"

FPS = 30
DURATION_S = 8.0
N_FRAMES = int(round(FPS * DURATION_S))  # 240 frames -> exact periodic loop
BLACK_CRUSH_THRESHOLD = 8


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


def load_clean_frame(path: Path, w: int, h: int, variant: str) -> np.ndarray:
    with Image.open(path) as im:
        arr = np.asarray(center_crop_and_resize(im.convert("RGB"), w, h), dtype=np.uint8).copy()
    if variant == "oled":
        crush = (
            (arr[:, :, 0] < BLACK_CRUSH_THRESHOLD)
            & (arr[:, :, 1] < BLACK_CRUSH_THRESHOLD)
            & (arr[:, :, 2] < BLACK_CRUSH_THRESHOLD)
        )
        arr[crush] = 0
    return arr


def extract_trace_anchors(clean_oled: np.ndarray, is_external: bool, n_bins: int = 48) -> list[tuple[float, float]]:
    """Extract 48 clockwise anchor points directly on real bright inner PCB traces."""
    h, w, _ = clean_oled.shape
    cx, cy = w * 0.5, h * 0.5
    max_c = clean_oled.max(axis=2)

    ys, xs = np.where(max_c > 90)
    side_clear = (xs >= 28) & (xs <= w - 28)
    top_clear = ys >= 32
    bot_clear = ys <= h - 28
    if is_external:
        corner_clear = ~(((xs < 340) | (xs > w - 340)) & (ys < 76))
    else:
        corner_clear = ~(((xs < 220) | (xs > w - 220)) & (ys < 56))
    keep = side_clear & top_clear & bot_clear & corner_clear
    xs, ys = xs[keep], ys[keep]

    dx = xs.astype(np.float32) - cx
    dy = ys.astype(np.float32) - cy
    dist = np.hypot(dx, dy)
    ang = np.arctan2(dy, dx)
    cw = (ang - (-0.75 * math.pi)) % (2.0 * math.pi)
    bins = np.floor(cw / (2.0 * math.pi) * n_bins).astype(np.int32)
    lum = max_c[ys, xs].astype(np.float32)

    raw_anchors: list[tuple[float, float] | None] = []
    for b in range(n_bins):
        sel = bins == b
        if not np.any(sel):
            raw_anchors.append(None)
            continue
        b_dist = dist[sel]
        b_lum = lum[sel]
        b_xs = xs[sel]
        b_ys = ys[sel]
        d_lo = float(np.percentile(b_dist, 12))
        d_hi = float(np.percentile(b_dist, 46))
        inner = (b_dist >= d_lo) & (b_dist <= d_hi) & (b_lum >= 115.0)
        if np.any(inner):
            ix, iy, il = b_xs[inner], b_ys[inner], b_lum[inner]
            best = int(np.argmax(il))
            raw_anchors.append((float(ix[best]), float(iy[best])))
        else:
            best = int(np.argmax(b_lum))
            raw_anchors.append((float(b_xs[best]), float(b_ys[best])))

    # Fill any rare empty bin via linear interpolation between nearest filled neighbors
    filled = [i for i, a in enumerate(raw_anchors) if a is not None]
    if len(filled) < 16:
        raise RuntimeError(f"Too few PCB trace anchors extracted: {len(filled)}")
    anchors: list[tuple[float, float]] = []
    for i in range(n_bins):
        if raw_anchors[i] is not None:
            anchors.append(raw_anchors[i])  # type: ignore[arg-type]
        else:
            prev_i = max((j for j in filled if j < i), default=filled[-1])
            next_i = min((j for j in filled if j > i), default=filled[0])
            dp = (i - prev_i) % n_bins
            dn = (next_i - i) % n_bins
            frac = dp / max(1, dp + dn)
            p0 = raw_anchors[prev_i]  # type: ignore[index]
            p1 = raw_anchors[next_i]  # type: ignore[index]
            anchors.append((p0[0] * (1.0 - frac) + p1[0] * frac, p0[1] * (1.0 - frac) + p1[1] * frac))
    return anchors


def interp_anchor(anchors: list[tuple[float, float]], pos: float) -> tuple[float, float]:
    n = len(anchors)
    p = pos % n
    i0 = int(math.floor(p)) % n
    i1 = (i0 + 1) % n
    f = p - math.floor(p)
    a0, a1 = anchors[i0], anchors[i1]
    return (a0[0] * (1.0 - f) + a1[0] * f, a0[1] * (1.0 - f) + a1[1] * f)


def smoothstep(edge0: float, edge1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - edge0) / max(1e-6, edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def edge_entry_point(px: float, py: float, w: int, h: int, angle_offset: float) -> tuple[float, float]:
    cx, cy = w * 0.5, h * 0.5
    ang = math.atan2(py - cy, px - cx) + angle_offset
    ux, uy = math.cos(ang), math.sin(ang)
    ts: list[float] = []
    if ux < -1e-4:
        ts.append((0.0 - px) / ux)
    elif ux > 1e-4:
        ts.append((w - 1.0 - px) / ux)
    if uy < -1e-4:
        ts.append((0.0 - py) / uy)
    elif uy > 1e-4:
        ts.append((h - 1.0 - py) / uy)
    t_edge = max(50.0, min(t for t in ts if t > 0.0)) if ts else 240.0
    return (px + ux * t_edge, py + uy * t_edge)


def add_scalar_patch(buf: np.ndarray, ax: float, ay: float, rad: int, fn) -> None:
    h, w = buf.shape
    x0 = max(0, int(math.floor(ax)) - rad)
    x1 = min(w, int(math.ceil(ax)) + rad + 1)
    y0 = max(0, int(math.floor(ay)) - rad)
    y1 = min(h, int(math.ceil(ay)) + rad + 1)
    if x0 >= x1 or y0 >= y1:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    buf[y0:y1, x0:x1] += fn(xx - float(ax), yy - float(ay))


def add_beam(
    core_w: np.ndarray,
    halo_o: np.ndarray,
    px: float,
    py: float,
    ex: float,
    ey: float,
    intensity: float,
    reveal_frac: float,
) -> None:
    """Draw incoming laser cutting beam from (ex, ey) toward (px, py) with lock-on progress reveal_frac."""
    if intensity <= 1e-3 or reveal_frac <= 1e-3:
        return
    h, w = core_w.shape
    # Active beam tip travels from screen edge (ex, ey) to cut site (px, py)
    tx = ex + (px - ex) * reveal_frac
    ty = ey + (py - ey) * reveal_frac
    x0 = max(0, int(math.floor(min(tx, ex))) - 22)
    x1 = min(w, int(math.ceil(max(tx, ex))) + 23)
    y0 = max(0, int(math.floor(min(ty, ey))) - 22)
    y1 = min(h, int(math.ceil(max(ty, ey))) + 23)
    if x0 >= x1 or y0 >= y1:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    segx, segy = ex - tx, ey - ty
    seglen2 = max(1.0, segx * segx + segy * segy)
    proj = np.clip(((xx - tx) * segx + (yy - ty) * segy) / seglen2, 0.0, 1.0)
    dx = xx - (tx + proj * segx)
    dy = yy - (ty + proj * segy)
    d2 = dx * dx + dy * dy
    taper = (0.35 + 0.65 * (1.0 - proj) ** 0.72) * intensity
    core_w[y0:y1, x0:x1] += np.exp(-d2 / (2.0 * 1.45 * 1.45)) * 0.96 * taper
    halo_o[y0:y1, x0:x1] += np.exp(-d2 / (2.0 * 5.8 * 5.8)) * 0.72 * taper


def add_starburst_spark(
    core_w: np.ndarray,
    halo_o: np.ndarray,
    sx: float,
    sy: float,
    strength: float,
    rot: float,
    l_long: float,
    ember_phase: float | None,
    seed: int,
) -> None:
    if strength <= 1e-3:
        return
    l_short = l_long * 0.48
    rad = int(math.ceil(l_long * 1.45)) + 26

    def _halo(dx: np.ndarray, dy: np.ndarray) -> np.ndarray:
        r2 = dx * dx + dy * dy
        out_h = np.exp(-r2 / (2.0 * 19.0 * 19.0)) * 0.76 * strength
        for k in range(2):
            th = rot + k * (math.pi * 0.5)
            ct, st = math.cos(th), math.sin(th)
            u = dx * ct + dy * st
            v = -dx * st + dy * ct
            out_h += np.exp(-(v * v) / (2.0 * 1.15 * 1.15)) * np.exp(-np.abs(u) / (l_long * 0.42)) * 0.72 * strength
        for k in range(2):
            th = rot + math.pi * 0.25 + k * (math.pi * 0.5)
            ct, st = math.cos(th), math.sin(th)
            u = dx * ct + dy * st
            v = -dx * st + dy * ct
            out_h += np.exp(-(v * v) / (2.0 * 1.0 * 1.0)) * np.exp(-np.abs(u) / (l_short * 0.44)) * 0.48 * strength
        if ember_phase is not None:
            # 6 ballistic flying micro-ember streaks radiating outward and fading cleanly
            for k in range(6):
                local_t = (ember_phase * 2.0 + k * 0.167) % 1.0
                fade = math.sin(local_t * math.pi) ** 0.75 * (1.0 - 0.35 * local_t)
                eth = seed * 0.73 + k * (2.0 * math.pi / 6.0) + 0.19 * math.sin(seed + k * 2.3)
                ct, st = math.cos(eth), math.sin(eth)
                u = dx * ct + dy * st
                v = -dx * st + dy * ct
                dist_out = 8.0 + local_t * (54.0 + (k % 3) * 14.0)
                elen = 9.0 + 7.0 * (1.0 - local_t)
                eu = u - dist_out
                out_h += np.exp(-((eu * eu) / (2.0 * (elen * 0.52) ** 2))) * np.exp(-(v * v) / (2.0 * 0.72 * 0.72)) * 0.92 * fade * strength
        return out_h

    def _core(dx: np.ndarray, dy: np.ndarray) -> np.ndarray:
        r2 = dx * dx + dy * dy
        out_c = np.exp(-r2 / (2.0 * 3.8 * 3.8)) * 1.08 * strength
        for k in range(2):
            th = rot + k * (math.pi * 0.5)
            ct, st = math.cos(th), math.sin(th)
            u = dx * ct + dy * st
            v = -dx * st + dy * ct
            out_c += np.exp(-(v * v) / (2.0 * 0.85 * 0.85)) * np.exp(-np.abs(u) / (l_long * 0.22)) * 0.52 * strength
        return out_c

    add_scalar_patch(halo_o, sx, sy, rad, _halo)
    add_scalar_patch(core_w, sx, sy, rad, _core)


def render_video_job(
    name: str,
    clean_oled_path: Path,
    clean_light_path: Path,
    out_mp4: Path,
    w: int,
    h: int,
    variant: str,
    is_external: bool,
) -> tuple[str, int, float]:
    t0 = time.monotonic()
    clean_oled = load_clean_frame(clean_oled_path, w, h, "oled")
    base_u8 = clean_oled if variant == "oled" else load_clean_frame(clean_light_path, w, h, "light")
    base_f = base_u8.astype(np.float32) / 255.0

    # Trace mask & angle field strictly from clean_oled so ONLY real PCB traces pulse
    trace_mask = np.clip((clean_oled.max(axis=2).astype(np.float32) - 24.0) / 145.0, 0.0, 1.0)
    trace_ys, trace_xs = np.where(trace_mask > 0.02)
    cx, cy = w * 0.5, h * 0.5
    trace_theta = np.arctan2(trace_ys.astype(np.float32) - cy, trace_xs.astype(np.float32) - cx)
    base_trace_f = base_f[trace_ys, trace_xs]
    tmask_1d = trace_mask[trace_ys, trace_xs]

    # Exact integer harmonics for 100% seamless loop
    anchors = extract_trace_anchors(clean_oled, is_external=is_external, n_bins=48)
    n_anchors = len(anchors)
    cut_sites = [anchors[int(round(i * n_anchors / 8.0)) % n_anchors] for i in range(8)]
    cut_entries = [
        edge_entry_point(sx, sy, w, h, 0.28 if (i % 2 == 0) else -0.28)
        for i, (sx, sy) in enumerate(cut_sites)
    ]

    # Color palettes (OLED neon vs Light ceramic high-contrast)
    if variant == "oled":
        c_cyan = np.array([0.0, 0.941, 1.0], dtype=np.float32)
        c_mag = np.array([1.0, 0.0, 0.667], dtype=np.float32)
        c_orange = np.array([1.0, 0.420, 0.0], dtype=np.float32)
        c_core = np.array([1.0, 0.965, 0.867], dtype=np.float32)
    else:
        c_cyan = np.array([0.008, 0.518, 0.780], dtype=np.float32)   # #0284C7
        c_mag = np.array([0.882, 0.114, 0.455], dtype=np.float32)    # #E11D74
        c_orange = np.array([0.918, 0.345, 0.047], dtype=np.float32) # #EA580C
        c_core = np.array([1.0, 0.992, 0.961], dtype=np.float32)     # #FFFDF5

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    tmp_mp4 = out_mp4.with_suffix(".tmp.mp4")
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [
        ffmpeg_exe,
        "-y",
        "-loglevel", "error",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{w}x{h}",
        "-r", str(FPS),
        "-i", "-",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-colorspace", "bt709",
        "-color_primaries", "bt709",
        "-color_trc", "bt709",
        "-color_range", "tv",
        "-profile:v", "high",
        "-level", "4.1",
        "-crf", "17",
        "-preset", "medium",
        "-movflags", "+faststart",
        "-an",
        str(tmp_mp4),
    ]

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    try:
        for fi in range(N_FRAMES):
            t = fi / float(N_FRAMES)  # [0, 1) exact periodic cycle

            # Layer 1: Precomputed trace-masked current waves (updates ONLY lit PCB pixels!)
            w_cyan = ((0.5 + 0.5 * np.cos(2.0 * trace_theta - 2.0 * math.pi * 2.0 * t)) ** 4) * tmask_1d
            w_mag = ((0.5 + 0.5 * np.cos(trace_theta + 2.0 * math.pi * 1.0 * t)) ** 4) * tmask_1d
            frame_f = base_f.copy()
            if variant == "oled":
                boost = (w_cyan[:, None] * (0.48 * c_cyan)) + (w_mag[:, None] * (0.42 * c_mag))
                boost = np.clip(boost, 0.0, 1.0)
                frame_f[trace_ys, trace_xs] = 1.0 - (1.0 - base_trace_f) * (1.0 - boost)
            else:
                tr_out = base_trace_f.copy()
                s_c = np.clip(w_cyan * 0.36, 0.0, 1.0)[:, None]
                tr_out = tr_out * (1.0 - s_c) + c_cyan[None, :] * s_c
                s_m = np.clip(w_mag * 0.30, 0.0, 1.0)[:, None]
                tr_out = tr_out * (1.0 - s_m) + c_mag[None, :] * s_m
                frame_f[trace_ys, trace_xs] = tr_out

            # Layer 2-3 scalar FX buffers
            core_w = np.zeros((h, w), dtype=np.float32)
            halo_o = np.zeros((h, w), dtype=np.float32)
            dot_c = np.zeros((h, w), dtype=np.float32)
            dot_m = np.zeros((h, w), dtype=np.float32)

            # Layer 2: 8 traveling laser pulse dots with 3-sample comet tails
            for k in range(8):
                base_pos = t * n_anchors + k * (n_anchors / 8.0)
                target = dot_c if (k % 2 == 0) else dot_m
                for ti, tail_off in enumerate((0.0, -0.45, -0.95, -1.45)):
                    wt = (1.0, 0.52, 0.28, 0.13)[ti]
                    dxp, dyp = interp_anchor(anchors, base_pos + tail_off)
                    sig = 9.0 if ti == 0 else (7.0 - ti * 1.1)
                    add_scalar_patch(
                        target, dxp, dyp, int(math.ceil(sig * 3.1)),
                        lambda dx, dy, _s=sig, _w=wt: np.exp(-(dx * dx + dy * dy) / (2.0 * _s * _s)) * 0.84 * _w,
                    )
                    if ti == 0:
                        add_scalar_patch(
                            core_w, dxp, dyp, 12,
                            lambda dx, dy: np.exp(-(dx * dx + dy * dy) / (2.0 * 2.3 * 2.3)) * 0.92,
                        )

            # Layer 3: 2 opposite-side active laser-cutting beams + starburst sparks + flying embers
            for beam_i, (site_off, phase_off) in enumerate(((0, 0.0), (4, 0.5))):
                phase = (t * 8.0 + phase_off) % 8.0
                site_idx = (int(math.floor(phase)) + site_off) % 8
                u = phase - math.floor(phase)  # [0, 1)
                sx, sy = cut_sites[site_idx]
                ex, ey = cut_entries[site_idx]
                crackle = 0.82 + 0.18 * math.sin(2.0 * math.pi * (t * 24.0 + beam_i * 0.37)) * math.cos(2.0 * math.pi * (t * 16.0 + site_idx * 0.19))

                if u < 0.12:
                    rev = smoothstep(0.0, 0.12, u)
                    b_int = 0.95 * rev
                    s_int = 0.65 * rev * crackle
                    emb = u / 0.76
                elif u < 0.76:
                    rev = 1.0
                    b_int = 1.08 * crackle
                    s_int = 1.12 * crackle
                    emb = u / 0.76
                else:
                    cool = 1.0 - smoothstep(0.76, 1.0, u)
                    rev = 1.0
                    b_int = 0.85 * max(0.0, 1.0 - (u - 0.76) / 0.08)
                    s_int = 0.72 * (cool ** 1.25)
                    emb = None

                add_beam(core_w, halo_o, sx, sy, ex, ey, b_int, rev)
                rot = 0.25 * math.pi * (t * 4.0) + site_idx * 0.41 + beam_i * 0.63
                add_starburst_spark(
                    core_w, halo_o, sx, sy,
                    strength=s_int,
                    rot=rot,
                    l_long=62.0 if beam_i == 0 else 54.0,
                    ember_phase=emb,
                    seed=site_idx * 11 + beam_i * 3,
                )

            # Layer 3b: 2 simmering secondary node sparks orbiting gently opposite the beams
            for si in range(2):
                pos = (t * n_anchors * 0.5 + si * (n_anchors * 0.5) + n_anchors * 0.25) % n_anchors
                # Snap pulse gently as it passes each anchor
                sx, sy = interp_anchor(anchors, pos)
                flick = 0.52 + 0.26 * (0.5 + 0.5 * math.sin(2.0 * math.pi * (t * 10.0 + si * 0.45)))
                add_starburst_spark(
                    core_w, halo_o, sx, sy,
                    strength=flick,
                    rot=2.0 * math.pi * (t * 1.0) + si * 0.8,
                    l_long=34.0,
                    ember_phase=None,
                    seed=50 + si,
                )

            # Composite FX onto frame (only touch nonzero FX bounding pixels for speed)
            if variant == "oled":
                fx = (
                    core_w[..., None] * c_core
                    + halo_o[..., None] * c_orange
                    + dot_c[..., None] * c_cyan
                    + dot_m[..., None] * c_mag
                )
                np.clip(fx, 0.0, 1.0, out=fx)
                out_f = 1.0 - (1.0 - frame_f) * (1.0 - fx)
                out_u8 = np.clip(np.round(out_f * 255.0), 0, 255).astype(np.uint8)
                crush = (
                    (out_u8[:, :, 0] < BLACK_CRUSH_THRESHOLD)
                    & (out_u8[:, :, 1] < BLACK_CRUSH_THRESHOLD)
                    & (out_u8[:, :, 2] < BLACK_CRUSH_THRESHOLD)
                )
                out_u8[crush] = 0
            else:
                out_f = frame_f
                s_h = np.clip(halo_o * 0.82, 0.0, 1.0)[..., None]
                out_f = out_f * (1.0 - s_h) + c_orange[None, None, :] * s_h
                s_c = np.clip(dot_c * 0.80, 0.0, 1.0)[..., None]
                out_f = out_f * (1.0 - s_c) + c_cyan[None, None, :] * s_c
                s_m = np.clip(dot_m * 0.78, 0.0, 1.0)[..., None]
                out_f = out_f * (1.0 - s_m) + c_mag[None, None, :] * s_m
                s_w = np.clip(core_w * 0.92, 0.0, 1.0)[..., None]
                out_f = out_f * (1.0 - s_w) + c_core[None, None, :] * s_w
                out_u8 = np.clip(np.round(out_f * 255.0), 0, 255).astype(np.uint8)

            proc.stdin.write(out_u8.tobytes())
        proc.stdin.close()
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg failed ({rc}) for {out_mp4}")
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
        if tmp_mp4.exists():
            tmp_mp4.unlink()
        raise

    tmp_mp4.replace(out_mp4)
    return name, out_mp4.stat().st_size, time.monotonic() - t0


def main() -> int:
    profile = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    top_w, top_h = int(profile["top_display"]["width"]), int(profile["top_display"]["height"])
    bot_w, bot_h = int(profile["bottom_display"]["width"]), int(profile["bottom_display"]["height"])

    ext_oled = RAW_ROOT / "laser-circuit-oled" / "wallpapers" / "external_clean_frame.png"
    ext_light = RAW_ROOT / "laser-circuit-light" / "wallpapers" / "external_clean_frame.png"
    main_oled = RAW_ROOT / "laser-circuit-oled" / "wallpapers" / "main_clean_frame.png"
    main_light = RAW_ROOT / "laser-circuit-light" / "wallpapers" / "main_clean_frame.png"

    for p in (ext_oled, ext_light, main_oled, main_light):
        if not p.is_file():
            print(f"ERROR: missing clean frame {p}", file=sys.stderr)
            return 2

    jobs = [
        ("oled/external.mp4", ext_oled, ext_light, BUILD_ROOT / "laser-circuit-oled" / "wallpapers" / "external.mp4", top_w, top_h, "oled", True),
        ("oled/main.mp4", main_oled, main_light, BUILD_ROOT / "laser-circuit-oled" / "wallpapers" / "main.mp4", bot_w, bot_h, "oled", False),
        ("light/external.mp4", ext_oled, ext_light, BUILD_ROOT / "laser-circuit-light" / "wallpapers" / "external.mp4", top_w, top_h, "light", True),
        ("light/main.mp4", main_oled, main_light, BUILD_ROOT / "laser-circuit-light" / "wallpapers" / "main.mp4", bot_w, bot_h, "light", False),
    ]
    todo = [j for j in jobs if not (j[3].is_file() and j[3].stat().st_size >= 100_000)]
    for j in jobs:
        if j not in todo:
            print(f"[skip] {j[0]} already rendered ({j[3].stat().st_size / (1024 * 1024):.2f} MiB)", flush=True)
    if not todo:
        print("[done] All 4 animated Laser Circuit wallpapers already present.")
        return 0

    print(f"[start] Rendering {len(todo)} seamless MP4 loops ({N_FRAMES} frames @ {FPS} FPS = {DURATION_S:.1f}s) with workers=2", flush=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = [pool.submit(render_video_job, *j) for j in todo]
        for f in futs:
            name, sz, dt = f.result()
            print(f"[ok] {name} | size={sz / (1024 * 1024):.2f} MiB | elapsed={dt:.1f}s", flush=True)
    print("[done] All 4 animated Laser Circuit wallpapers rendered.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
