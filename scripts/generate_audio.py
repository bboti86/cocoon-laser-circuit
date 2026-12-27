#!/usr/bin/env python3
"""Generate sci-fi industrial Lyria background music + 22 Cocoon UI SFX for OLED & Light."""

from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import sys
import wave
from pathlib import Path

import numpy as np
from google import genai
from google.genai import types

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_AUDIO = PROJECT_ROOT / "raw_assets" / "audio"
BUILD_ROOT = PROJECT_ROOT / "build"
PACKS_ROOT = BUILD_ROOT / "audio_packs"

SR = 44100

MUSIC_PROMPTS: dict[str, str] = {
    "oled": (
        "Create a 2-minute futuristic dark sci-fi industrial cyberpunk menu background music track "
        "for a high-tech retro gaming handheld. Deep hypnotic analog sub-bass pulse, precision "
        "laser-etched metallic industrial micro-percussion, cold steel resonant textures, atmospheric "
        "dark synth pads, and subtle clean cyan-like arpeggiated electronic motifs. Steady mid-tempo "
        "groove (~96 BPM), smooth ambient intro and gentle loop-friendly outro, spacious mix that "
        "stays cool and non-fatiguing behind menu navigation. Strictly instrumental only, zero vocals, "
        "zero singing, zero spoken words, no sudden jarring loud drops."
    ),
    "light": (
        "Create a 2-minute crisp futuristic cleanroom sci-fi industrial ambient background music track "
        "for a sleek white high-tech gaming handheld. Polished titanium and glass percussion ticks, "
        "luminous precision synth arpeggios, sleek industrial hydraulic micro-rhythms, clean airy "
        "futuristic pads, and subtle forward-moving electronic bassline. Steady mid-tempo (~100 BPM), "
        "refined uplifting sci-fi laboratory atmosphere, smooth loop-friendly structure, never harsh "
        "or fatiguing. Strictly instrumental only, zero vocals, zero singing, zero spoken words."
    ),
}

SFX_NAMES: tuple[str, ...] = (
    "navigate",
    "select",
    "back",
    "folder_open",
    "folder_close",
    "launch",
    "error",
    "notification",
    "discord_open",
    "discord_close",
    "screen_swap",
    "grid_zoom_in",
    "grid_zoom_out",
    "reorder_pickup",
    "reorder_place",
    "open_edit",
    "pop",
    "slider_increase",
    "slider_decrease",
    "saving",
    "saving_end",
    "retroachievements",
)


def load_dotenv_if_present(env_path: Path) -> None:
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def _extract_audio_bytes(interaction: object) -> tuple[bytes, str]:
    out_audio = getattr(interaction, "output_audio", None)
    if out_audio is not None and getattr(out_audio, "data", None):
        data = out_audio.data
        raw = data if isinstance(data, bytes) else base64.b64decode(data)
        return raw, getattr(out_audio, "mime_type", None) or "audio/mpeg"
    for step in getattr(interaction, "steps", None) or []:
        if getattr(step, "type", None) != "model_output":
            continue
        for blk in getattr(step, "content", None) or []:
            if getattr(blk, "type", None) == "audio" and getattr(blk, "data", None):
                data = blk.data
                raw = data if isinstance(data, bytes) else base64.b64decode(data)
                return raw, getattr(blk, "mime_type", None) or "audio/mpeg"
    raise RuntimeError(f"No audio block returned (status={getattr(interaction, 'status', None)})")


def generate_music_track(variant: str, models: list[str], force: bool) -> Path:
    RAW_AUDIO.mkdir(parents=True, exist_ok=True)
    out_mp3 = RAW_AUDIO / f"music_{variant}.mp3"
    meta_path = RAW_AUDIO / f"music_{variant}.meta.json"
    if out_mp3.is_file() and out_mp3.stat().st_size > 10_000 and not force:
        print(f"[skip] Music already cached: {out_mp3} ({out_mp3.stat().st_size} bytes)")
        return out_mp3

    if not os.environ.get("GEMINI_API_KEY"):
        raise RuntimeError("GEMINI_API_KEY is not set in environment or .env")

    prompt = MUSIC_PROMPTS[variant]
    client = genai.Client(http_options=types.HttpOptions(timeout=180_000))
    last_err: Exception | None = None
    for model in models:
        try:
            print(f"[music] Generating {variant} track via interactions.create ({model})...", flush=True)
            interaction = client.interactions.create(model=model, input=prompt)
            raw_bytes, mime = _extract_audio_bytes(interaction)
            api_path = "interactions.create"
        except Exception as inter_exc:
            print(f"[warn] interactions.create failed for {model}: {inter_exc}", file=sys.stderr, flush=True)
            try:
                print(f"[music] Trying models.generate_content ({model})...", flush=True)
                resp = client.models.generate_content(model=model, contents=prompt)
                raw_bytes = b""
                mime = "audio/mpeg"
                for cand in resp.candidates or []:
                    for part in (cand.content.parts if cand.content else None) or []:
                        inline = getattr(part, "inline_data", None)
                        if inline and getattr(inline, "data", None):
                            d = inline.data
                            raw_bytes = d if isinstance(d, bytes) else base64.b64decode(d)
                            mime = getattr(inline, "mime_type", None) or "audio/mpeg"
                            break
                if not raw_bytes:
                    raise RuntimeError("No audio inline_data returned by models.generate_content")
                api_path = "models.generate_content"
            except Exception as gc_exc:
                last_err = RuntimeError(f"{model}: interactions={inter_exc} | generate_content={gc_exc}")
                print(f"[warn] {last_err}", file=sys.stderr, flush=True)
                continue

        tmp = out_mp3.with_suffix(".tmp.mp3")
        tmp.write_bytes(raw_bytes)
        tmp.replace(out_mp3)
        meta_path.write_text(
            json.dumps(
                {
                    "variant": variant,
                    "model": model,
                    "api_path": api_path,
                    "mime_type": mime,
                    "size_bytes": len(raw_bytes),
                    "prompt": prompt,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"[ok] Saved {out_mp3} via {api_path} ({model}) | {len(raw_bytes)} bytes | mime={mime}", flush=True)
        return out_mp3

    assert last_err is not None
    raise last_err


# --- Pure-NumPy Industrial Sci-Fi DSP Synthesizer (44.1 kHz, 16-bit Stereo WAV) ---

def _n(dur: float) -> int:
    return max(1, int(round(SR * dur)))


def _t(dur: float) -> np.ndarray:
    return np.linspace(0.0, dur, _n(dur), endpoint=False, dtype=np.float64)


def _sweep(f0: float, f1: float, dur: float, exp_curve: bool = True) -> np.ndarray:
    t = _t(dur)
    if exp_curve and f0 > 0 and f1 > 0:
        ratio = f1 / f0
        k = np.log(ratio) / max(dur, 1e-6)
        phase = 2.0 * np.pi * f0 * (np.exp(k * t) - 1.0) / k if abs(k) > 1e-6 else 2.0 * np.pi * f0 * t
    else:
        phase = 2.0 * np.pi * (f0 * t + 0.5 * (f1 - f0) * (t ** 2) / max(dur, 1e-6))
    return np.sin(phase)


def _fm_metal(f_car: float, ratio: float, mod_idx: float, dur: float, decay: float = 12.0) -> np.ndarray:
    t = _t(dur)
    env = np.exp(-decay * t)
    mod = mod_idx * np.exp(-decay * 1.45 * t) * np.sin(2.0 * np.pi * f_car * ratio * t)
    return np.sin(2.0 * np.pi * f_car * t + mod) * env


def _band_noise(dur: float, lo_hz: float, hi_hz: float, rng: np.random.Generator) -> np.ndarray:
    n = max(1, int(round(SR * dur)))
    noise = rng.standard_normal(n)
    freqs = np.fft.rfftfreq(n, d=1.0 / SR)
    spec = np.fft.rfft(noise)
    mask = ((freqs >= lo_hz) & (freqs <= hi_hz)).astype(np.float64)
    # Soft cosine skirts for smooth non-ringing industrial burst
    spec *= mask
    return np.fft.irfft(spec, n=n)


def _env_ad(n: int, attack_ms: float = 2.0, decay: float = 10.0) -> np.ndarray:
    t = np.arange(n, dtype=np.float64) / SR
    atk = np.clip(t / max(attack_ms / 1000.0, 1e-5), 0.0, 1.0)
    return atk * np.exp(-decay * t)


def _mix_at(buf: np.ndarray, sig: np.ndarray, start_s: float, gain: float = 1.0, pan: float = 0.0) -> None:
    """Mix mono or stereo signal into stereo buffer (N, 2) at start_s with equal-power pan [-1, 1]."""
    i0 = max(0, int(round(start_s * SR)))
    if i0 >= buf.shape[0]:
        return
    if sig.ndim == 1:
        angle = (np.clip(pan, -1.0, 1.0) + 1.0) * (np.pi / 4.0)
        gl, gr = np.cos(angle) * gain, np.sin(angle) * gain
        seg = sig[: buf.shape[0] - i0]
        buf[i0 : i0 + seg.shape[0], 0] += seg * gl
        buf[i0 : i0 + seg.shape[0], 1] += seg * gr
    else:
        seg = sig[: buf.shape[0] - i0]
        buf[i0 : i0 + seg.shape[0]] += seg * gain


def _finalize_wav(buf: np.ndarray, out_path: Path, peak_db: float = -3.0) -> float:
    # Gentle analog soft-clip saturation for industrial grit without harshness
    x = np.tanh(buf * 1.15)
    # 2.5ms fade-in/out to eliminate clicks
    fade_n = min(x.shape[0] // 4, int(round(SR * 0.0025)))
    if fade_n > 1:
        ramp = np.linspace(0.0, 1.0, fade_n, dtype=np.float64)[:, None]
        x[:fade_n] *= ramp
        x[-fade_n:] *= ramp[::-1]
    peak = float(np.max(np.abs(x)))
    target_amp = 10.0 ** (peak_db / 20.0)
    if peak > 1e-8:
        x *= target_amp / peak
    pcm = np.clip(np.round(x * 32767.0), -32768, 32767).astype("<i2")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    return float(20.0 * np.log10(max(float(np.max(np.abs(pcm / 32767.0))), 1e-9)))


def synthesize_sfx_set(variant: str, out_dir: Path) -> dict[str, float]:
    # OLED: deeper sub-heavy dark industrial | Light: crisper titanium-glass harmonic shift
    pitch = 1.0 if variant == "oled" else 1.18
    sub_scale = 1.0 if variant == "oled" else 0.72
    rng = np.random.default_rng(1337 if variant == "oled" else 4242)
    peaks: dict[str, float] = {}

    def new_buf(dur: float) -> np.ndarray:
        return np.zeros((int(round(SR * dur)), 2), dtype=np.float64)

    # 1. navigate (55ms — crisp mechanical relay micro-tick + laser click)
    b = new_buf(0.055)
    _mix_at(b, _fm_metal(1180 * pitch, 2.71, 2.2, 0.045, 78.0), 0.0, 0.65, -0.08)
    _mix_at(b, _sweep(3200 * pitch, 680 * pitch, 0.018) * _env_ad(_n(0.018), 0.6, 120.0), 0.0, 0.45, 0.08)
    _mix_at(b, _band_noise(0.016, 2200, 7500, rng) * _env_ad(_n(0.016), 0.5, 160.0), 0.0, 0.28, 0.0)
    peaks["navigate"] = _finalize_wav(b, out_dir / "navigate.wav", -4.5)

    # 2. select (145ms — industrial lock-in punch + ascending dual-harmonic laser chime)
    b = new_buf(0.145)
    _mix_at(b, _sweep(185 * pitch, 58, 0.09) * _env_ad(_n(0.09), 1.0, 26.0), 0.0, 0.72 * sub_scale, 0.0)
    _mix_at(b, _fm_metal(560 * pitch, 1.498, 2.8, 0.12, 22.0), 0.0, 0.45, -0.18)
    _mix_at(b, _fm_metal(840 * pitch, 2.0, 1.9, 0.125, 19.0), 0.02, 0.48, 0.18)
    _mix_at(b, _band_noise(0.025, 1800, 8200, rng) * _env_ad(_n(0.025), 0.5, 95.0), 0.0, 0.24, 0.0)
    peaks["select"] = _finalize_wav(b, out_dir / "select.wav", -3.0)

    # 3. back (135ms — taut downward pneumatic/servo release chirp)
    b = new_buf(0.135)
    _mix_at(b, _sweep(960 * pitch, 240 * pitch, 0.105) * _env_ad(_n(0.105), 1.5, 22.0), 0.0, 0.58, -0.12)
    _mix_at(b, _fm_metal(390 * pitch, 1.73, 2.4, 0.095, 28.0), 0.015, 0.40, 0.14)
    _mix_at(b, _band_noise(0.045, 900, 4200, rng) * _env_ad(_n(0.045), 1.0, 52.0), 0.0, 0.22, 0.0)
    peaks["back"] = _finalize_wav(b, out_dir / "back.wav", -3.5)

    # 4. folder_open (260ms — metallic airlock unlatch + ascending resonant laser sweep)
    b = new_buf(0.26)
    _mix_at(b, _band_noise(0.09, 600, 3800, rng) * _env_ad(_n(0.09), 2.0, 26.0), 0.0, 0.34, -0.22)
    _mix_at(b, _sweep(140 * pitch, 48, 0.12) * _env_ad(_n(0.12), 1.0, 18.0), 0.0, 0.65 * sub_scale, 0.0)
    _mix_at(b, _fm_metal(440 * pitch, 1.5, 3.1, 0.18, 13.0), 0.035, 0.42, -0.20)
    _mix_at(b, _sweep(320 * pitch, 1280 * pitch, 0.19) * _env_ad(_n(0.19), 6.0, 12.0), 0.04, 0.34, 0.24)
    _mix_at(b, _fm_metal(1320 * pitch, 2.41, 1.4, 0.14, 18.0), 0.10, 0.26, 0.16)
    peaks["folder_open"] = _finalize_wav(b, out_dir / "folder_open.wav", -3.0)

    # 5. folder_close (220ms — heavy magnetic latch seal + descending sweep)
    b = new_buf(0.22)
    _mix_at(b, _sweep(980 * pitch, 220 * pitch, 0.14) * _env_ad(_n(0.14), 2.0, 16.0), 0.0, 0.38, -0.18)
    _mix_at(b, _band_noise(0.075, 450, 2800, rng) * _env_ad(_n(0.075), 1.5, 30.0), 0.02, 0.30, 0.18)
    _mix_at(b, _sweep(155 * pitch, 42, 0.13) * _env_ad(_n(0.13), 0.8, 19.0), 0.065, 0.78 * sub_scale, 0.0)
    _mix_at(b, _fm_metal(620 * pitch, 2.71, 2.6, 0.09, 28.0), 0.065, 0.42, 0.0)
    peaks["folder_close"] = _finalize_wav(b, out_dir / "folder_close.wav", -3.0)

    # 6. launch (540ms — laser capacitor charge sweep + sub-bass plasma ignition impact)
    b = new_buf(0.54)
    t_ch = _t(0.24)
    charge_env = (t_ch / 0.24) ** 1.7
    _mix_at(b, _sweep(140 * pitch, 2100 * pitch, 0.24) * charge_env, 0.0, 0.42, -0.25)
    _mix_at(b, _sweep(210 * pitch, 3150 * pitch, 0.24) * charge_env, 0.0, 0.30, 0.25)
    _mix_at(b, _band_noise(0.22, 800, 6500, rng) * (np.linspace(0, 1, _n(0.22)) ** 2.0), 0.02, 0.22, 0.0)
    # Ignition impact at 0.22s
    _mix_at(b, _sweep(210, 34, 0.30) * _env_ad(_n(0.30), 0.8, 8.5), 0.22, 0.98 * sub_scale, 0.0)
    _mix_at(b, _fm_metal(320 * pitch, 1.414, 4.2, 0.30, 9.0), 0.22, 0.52, -0.22)
    _mix_at(b, _fm_metal(640 * pitch, 2.0, 2.2, 0.28, 10.0), 0.225, 0.38, 0.22)
    _mix_at(b, _band_noise(0.20, 1200, 9500, rng) * _env_ad(_n(0.20), 1.0, 14.0), 0.22, 0.35, 0.0)
    peaks["launch"] = _finalize_wav(b, out_dir / "launch.wav", -2.8)

    # 7. error (230ms — harsh industrial dual-buzz dissonance + heavy metallic stop thud)
    b = new_buf(0.23)
    for off in (0.0, 0.105):
        t_e = _t(0.085)
        buzz = np.sign(np.sin(2.0 * np.pi * 158 * pitch * t_e)) * 0.45 + np.sign(np.sin(2.0 * np.pi * 224 * pitch * t_e)) * 0.40
        _mix_at(b, buzz * _env_ad(t_e.size, 1.2, 22.0), off, 0.38, -0.15 if off == 0 else 0.15)
        _mix_at(b, _fm_metal(195 * pitch, 1.414, 3.8, 0.09, 25.0), off, 0.45, 0.0)
    _mix_at(b, _sweep(120, 42, 0.12) * _env_ad(_n(0.12), 1.0, 20.0), 0.10, 0.58 * sub_scale, 0.0)
    peaks["error"] = _finalize_wav(b, out_dir / "error.wav", -3.2)

    # 8. notification (320ms — twin telemetry sonar pings with metallic shimmer)
    b = new_buf(0.32)
    _mix_at(b, _fm_metal(1046.5 * pitch, 2.0, 1.5, 0.18, 13.0), 0.0, 0.50, -0.25)
    _mix_at(b, _fm_metal(1568.0 * pitch, 2.71, 1.2, 0.24, 9.5), 0.075, 0.48, 0.25)
    peaks["notification"] = _finalize_wav(b, out_dir / "notification.wav", -3.5)

    # 9. discord_open (220ms — rising encrypted comms carrier chirp + micro-static)
    b = new_buf(0.22)
    _mix_at(b, _band_noise(0.035, 2500, 9000, rng) * _env_ad(_n(0.035), 0.5, 65.0), 0.0, 0.26, -0.2)
    _mix_at(b, _sweep(520 * pitch, 1480 * pitch, 0.12) * _env_ad(_n(0.12), 2.0, 16.0), 0.01, 0.44, 0.0)
    _mix_at(b, _fm_metal(1240 * pitch, 1.5, 1.8, 0.14, 15.0), 0.06, 0.36, 0.25)
    peaks["discord_open"] = _finalize_wav(b, out_dir / "discord_open.wav", -3.5)

    # 10. discord_close (190ms — descending comms downlink cut + relay clack)
    b = new_buf(0.19)
    _mix_at(b, _sweep(1320 * pitch, 420 * pitch, 0.11) * _env_ad(_n(0.11), 1.5, 18.0), 0.0, 0.42, 0.2)
    _mix_at(b, _fm_metal(520 * pitch, 2.71, 2.4, 0.07, 36.0), 0.085, 0.42, -0.15)
    _mix_at(b, _band_noise(0.028, 1800, 6800, rng) * _env_ad(_n(0.028), 0.5, 80.0), 0.09, 0.24, 0.0)
    peaks["discord_close"] = _finalize_wav(b, out_dir / "discord_close.wav", -3.5)

    # 11. screen_swap (240ms — stereo L->R high-velocity laser whoosh + magnetic snap)
    b = new_buf(0.24)
    n_sw = _n(0.20)
    pan_curve = np.linspace(-1.0, 1.0, n_sw)
    noise_sw = _band_noise(0.20, 700, 7800, rng) * np.sin(np.linspace(0, np.pi, n_sw)) ** 1.4
    ang = (pan_curve + 1.0) * (np.pi / 4.0)
    b[:n_sw, 0] += noise_sw * np.cos(ang) * 0.42
    b[:n_sw, 1] += noise_sw * np.sin(ang) * 0.42
    _mix_at(b, _sweep(480 * pitch, 1920 * pitch, 0.16) * np.sin(np.linspace(0, np.pi, _n(0.16))), 0.01, 0.34, 0.0)
    _mix_at(b, _fm_metal(980 * pitch, 2.1, 2.2, 0.065, 38.0), 0.16, 0.44, 0.35)
    peaks["screen_swap"] = _finalize_wav(b, out_dir / "screen_swap.wav", -3.2)

    # 12. grid_zoom_in (185ms — optical-servo ascending whirr + detent click)
    b = new_buf(0.185)
    _mix_at(b, _sweep(260 * pitch, 1120 * pitch, 0.13) * _env_ad(_n(0.13), 3.0, 16.0), 0.0, 0.42, -0.15)
    _mix_at(b, _fm_metal(1480 * pitch, 2.5, 2.0, 0.055, 48.0), 0.115, 0.45, 0.15)
    peaks["grid_zoom_in"] = _finalize_wav(b, out_dir / "grid_zoom_in.wav", -3.5)

    # 13. grid_zoom_out (185ms — optical-servo descending whirr + detent click)
    b = new_buf(0.185)
    _mix_at(b, _sweep(1080 * pitch, 260 * pitch, 0.13) * _env_ad(_n(0.13), 2.0, 16.0), 0.0, 0.42, 0.15)
    _mix_at(b, _fm_metal(740 * pitch, 2.5, 2.0, 0.055, 48.0), 0.115, 0.45, -0.15)
    peaks["grid_zoom_out"] = _finalize_wav(b, out_dir / "grid_zoom_out.wav", -3.5)

    # 14. reorder_pickup (135ms — electromagnetic grab-clamp snap + rising ping)
    b = new_buf(0.135)
    _mix_at(b, _sweep(280 * pitch, 720 * pitch, 0.09) * _env_ad(_n(0.09), 1.0, 22.0), 0.0, 0.46, 0.0)
    _mix_at(b, _fm_metal(1050 * pitch, 1.73, 2.8, 0.07, 36.0), 0.0, 0.48, -0.12)
    peaks["reorder_pickup"] = _finalize_wav(b, out_dir / "reorder_pickup.wav", -3.5)

    # 15. reorder_place (155ms — heavy industrial bolt-lock thud + sharp metal click)
    b = new_buf(0.155)
    _mix_at(b, _sweep(170, 44, 0.12) * _env_ad(_n(0.12), 0.8, 20.0), 0.0, 0.86 * sub_scale, 0.0)
    _mix_at(b, _fm_metal(880 * pitch, 2.71, 2.9, 0.075, 34.0), 0.0, 0.46, 0.12)
    _mix_at(b, _band_noise(0.024, 1500, 6200, rng) * _env_ad(_n(0.024), 0.5, 95.0), 0.0, 0.25, 0.0)
    peaks["reorder_place"] = _finalize_wav(b, out_dir / "reorder_place.wav", -3.0)

    # 16. open_edit (210ms — tool-rack unlock + triple diagnostic micro-beeps)
    b = new_buf(0.21)
    for i, f in enumerate((880, 1175, 1568)):
        _mix_at(b, _fm_metal(f * pitch, 1.5, 1.6, 0.06, 36.0), i * 0.05, 0.36, -0.2 + i * 0.2)
    _mix_at(b, _band_noise(0.04, 1400, 5600, rng) * _env_ad(_n(0.04), 1.0, 55.0), 0.0, 0.20, 0.0)
    peaks["open_edit"] = _finalize_wav(b, out_dir / "open_edit.wav", -3.5)

    # 17. pop (75ms — pressurized pneumatic-synth pop)
    b = new_buf(0.075)
    _mix_at(b, _sweep(240 * pitch, 820 * pitch, 0.045) * _env_ad(_n(0.045), 0.8, 52.0), 0.0, 0.65, 0.0)
    _mix_at(b, _band_noise(0.02, 2000, 7200, rng) * _env_ad(_n(0.02), 0.5, 130.0), 0.0, 0.22, 0.0)
    peaks["pop"] = _finalize_wav(b, out_dir / "pop.wav", -4.0)

    # 18. slider_increase (65ms — clean ascending stepped tick)
    b = new_buf(0.065)
    _mix_at(b, _fm_metal(1320 * pitch, 2.0, 1.8, 0.05, 55.0), 0.0, 0.52, 0.14)
    _mix_at(b, _sweep(900 * pitch, 1550 * pitch, 0.03) * _env_ad(_n(0.03), 0.8, 85.0), 0.0, 0.34, 0.0)
    peaks["slider_increase"] = _finalize_wav(b, out_dir / "slider_increase.wav", -4.5)

    # 19. slider_decrease (65ms — clean descending stepped tick)
    b = new_buf(0.065)
    _mix_at(b, _fm_metal(980 * pitch, 2.0, 1.8, 0.05, 55.0), 0.0, 0.52, -0.14)
    _mix_at(b, _sweep(1200 * pitch, 640 * pitch, 0.03) * _env_ad(_n(0.03), 0.8, 85.0), 0.0, 0.34, 0.0)
    peaks["slider_decrease"] = _finalize_wav(b, out_dir / "slider_decrease.wav", -4.5)

    # 20. saving (260ms — rapid data-write relay chatter / laser burn pulse)
    b = new_buf(0.26)
    for i in range(5):
        _mix_at(b, _fm_metal((1400 + i * 95) * pitch, 2.41, 2.1, 0.032, 95.0), i * 0.044, 0.36, -0.22 + (i % 2) * 0.44)
        _mix_at(b, _band_noise(0.015, 2400, 8000, rng) * _env_ad(_n(0.015), 0.4, 150.0), i * 0.044, 0.18, 0.0)
    peaks["saving"] = _finalize_wav(b, out_dir / "saving.wav", -4.0)

    # 21. saving_end (250ms — crisp metallic harmonic verification chime)
    b = new_buf(0.25)
    _mix_at(b, _fm_metal(784.0 * pitch, 2.0, 1.4, 0.18, 12.0), 0.0, 0.45, -0.18)
    _mix_at(b, _fm_metal(1174.7 * pitch, 2.0, 1.3, 0.21, 10.0), 0.045, 0.48, 0.18)
    peaks["saving_end"] = _finalize_wav(b, out_dir / "saving_end.wav", -3.2)

    # 22. retroachievements (700ms — epic sci-fi industrial victory arpeggio + chime tail)
    b = new_buf(0.70)
    _mix_at(b, _sweep(130, 48, 0.24) * _env_ad(_n(0.24), 1.5, 10.0), 0.0, 0.60 * sub_scale, 0.0)
    notes = (523.25, 659.25, 783.99, 1046.50, 1318.51)
    for i, f in enumerate(notes):
        dur_n = 0.42 if i == len(notes) - 1 else 0.22
        dec = 5.5 if i == len(notes) - 1 else 10.5
        _mix_at(b, _fm_metal(f * pitch, 2.0, 1.9, dur_n, dec), i * 0.068, 0.40, -0.35 + i * 0.175)
    _mix_at(b, _band_noise(0.18, 2200, 9600, rng) * _env_ad(_n(0.18), 4.0, 14.0), 0.27, 0.18, 0.0)
    peaks["retroachievements"] = _finalize_wav(b, out_dir / "retroachievements.wav", -2.8)

    return peaks


def build_modular_pack(variant: str, music_path: Path, sfx_dir: Path) -> None:
    label = "OLED" if variant == "oled" else "Light"
    preview_src = BUILD_ROOT / f"laser-circuit-{variant}" / "preview.png"

    # Sounds pack
    s_id = f"laser-circuit-{variant}-sounds"
    s_root = PACKS_ROOT / "sounds" / s_id
    (s_root / "sounds").mkdir(parents=True, exist_ok=True)
    for p in sorted(sfx_dir.glob("*.wav")):
        shutil.copy2(p, s_root / "sounds" / p.name)
    if preview_src.is_file():
        shutil.copy2(preview_src, s_root / "preview.png")
    (s_root / "metadata.json").write_text(
        json.dumps(
            {
                "id": s_id,
                "name": f"Laser Circuit {label} - Sounds",
                "author": "bboti86",
                "category": "sounds",
                "version": "1.0",
                "description": f"Sci-fi industrial laser UI sound effects for Laser Circuit {label}",
                "file_count": len(SFX_NAMES),
                "settings": None,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    # Music pack
    m_id = f"laser-circuit-{variant}-music"
    m_root = PACKS_ROOT / "music" / m_id
    (m_root / "music").mkdir(parents=True, exist_ok=True)
    shutil.copy2(music_path, m_root / "music" / "track.mp3")
    if preview_src.is_file():
        shutil.copy2(preview_src, m_root / "preview.png")
    (m_root / "metadata.json").write_text(
        json.dumps(
            {
                "id": m_id,
                "name": f"Laser Circuit {label} - Music",
                "author": "bboti86",
                "category": "music",
                "version": "1.0",
                "description": f"Sci-fi futuristic industrial menu background music generated via Google Lyria for Laser Circuit {label}",
                "file_count": 1,
                "settings": {
                    "music_mode": "PLAYLIST",
                    "music_playlist": "music/track.mp3",
                    "music_playback_mode": "IN ORDER",
                    "music_time_schedule": "",
                },
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", choices=["both", "oled", "light"], default="both")
    parser.add_argument("--model", default="lyria-4", help="Primary Lyria model ID")
    parser.add_argument("--fallback-model", default="lyria-3.5", help="Fallback Lyria model ID")
    parser.add_argument("--skip-music", action="store_true", help="Only regenerate synthesized SFX")
    parser.add_argument("--force", action="store_true", help="Regenerate cached Lyria music tracks")
    args = parser.parse_args()

    load_dotenv_if_present(PROJECT_ROOT / ".env")
    variants = ["oled", "light"] if args.variant == "both" else [args.variant]
    models = [args.model] if args.fallback_model == args.model else [args.model, args.fallback_model]

    summary: dict[str, object] = {}
    for v in variants:
        theme_dir = BUILD_ROOT / f"laser-circuit-{v}"
        music_dst = theme_dir / "music" / "track.mp3"
        sfx_dir = theme_dir / "sounds"

        if not args.skip_music:
            raw_mp3 = generate_music_track(v, models, force=args.force)
            music_dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(raw_mp3, music_dst)
        elif not music_dst.is_file():
            raise RuntimeError(f"Music missing for {v} and --skip-music set: {music_dst}")

        peaks = synthesize_sfx_set(v, sfx_dir)
        build_modular_pack(v, music_dst, sfx_dir)
        summary[f"laser-circuit-{v}"] = {
            "music_bytes": music_dst.stat().st_size,
            "sfx_count": len(peaks),
            "sfx_max_peak_dbfs": round(max(peaks.values()), 2),
        }
        print(f"[ok] Built audio for laser-circuit-{v}: music={music_dst.stat().st_size} bytes | {len(peaks)} WAV SFX (max peak {max(peaks.values()):.2f} dBFS)")

    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
