#!/usr/bin/env python3
"""Generate one flagship OLED Black Laser Circuit top wallpaper style preview."""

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
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_OUT = PROJECT_ROOT / "raw_assets" / "laser-circuit-oled" / "wallpapers" / "external.png"
META_OUT = PROJECT_ROOT / "raw_assets" / "laser-circuit-oled" / "wallpapers" / "external.meta.json"
BUILD_OUT = PROJECT_ROOT / "build" / "laser-circuit-oled" / "wallpapers" / "external.png"

TARGET_WIDTH = 1920
TARGET_HEIGHT = 1080
BLACK_CRUSH_THRESHOLD = 8

PROMPT = (
    "Ultra-crisp 16:9 dark OLED wallpaper background designed for a high-end retro gaming "
    "handheld launcher interface. Pure pitch-black #000000 substrate throughout. "
    "Precision-engineered PCB and microelectronic circuit pathways actively being carved by "
    "high-energy lasers: razor-sharp geometric 45-degree and 90-degree traces, fine parallel "
    "bus lines, glowing solder pads, copper vias, and crisp micro-chip corner nodes. "
    "Color palette strictly locked to pure #000000 black background, electric cyan (#00F0FF) "
    "primary circuit bus traces, hot magenta (#FF00AA) secondary parallel traces, bright laser "
    "orange-gold (#FF6B00) active laser-carving spark points and focal intersections, and subtle "
    "ultraviolet (#6A00FF) accents with controlled optical specular bloom. "
    "CRITICAL COMPOSITION AND UI SAFE ZONE: Concentrate all dense glowing circuit geometry, "
    "corner brackets, and laser-carving nodes strictly along the outer 18% perimeter frame and "
    "four corners. Keep the entire central 64% horizontal and vertical area completely calm, "
    "open, uncluttered pure #000000 black so game box art and launcher cards remain ultra-readable. "
    "Keep the very top 6% edge dark and quiet so an Android status bar clock and battery icons "
    "remain unobstructed. High-resolution vector-sharp digital hardware aesthetic, zero grain, "
    "zero fog or haze in the center. "
    "NEGATIVE CONSTRAINTS: No text, no letters, no numbers, no logos, no words, no watermarks, "
    "no UI overlays, no buttons, no icons, no game consoles, no controllers, no characters."
)


def load_dotenv_if_present(env_path: Path) -> None:
    """Load simple KEY=VALUE lines from .env without overriding existing env vars."""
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


def generate_via_interactions(client: genai.Client, model: str) -> tuple[bytes, str, str | None]:
    interaction = client.interactions.create(
        model=model,
        input=PROMPT,
        response_format={
            "type": "image",
            "aspect_ratio": "16:9",
            "image_size": "2K",
        },
    )
    out_img = getattr(interaction, "output_image", None)
    if out_img is None or not getattr(out_img, "data", None):
        raise RuntimeError(f"No output_image returned by interactions.create (status={getattr(interaction, 'status', None)})")
    img_bytes = extract_image_bytes(out_img.data)
    mime_type = getattr(out_img, "mime_type", None) or "unknown"
    interaction_id = getattr(interaction, "id", None)
    return img_bytes, mime_type, interaction_id


def generate_via_generate_content(client: genai.Client, model: str) -> tuple[bytes, str, str | None]:
    response = client.models.generate_content(
        model=model,
        contents=PROMPT,
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE"],
            image_config=types.ImageConfig(
                aspect_ratio="16:9",
                image_size="2K",
            ),
        ),
    )
    for cand in response.candidates or []:
        if not cand.content:
            continue
        for part in cand.content.parts or []:
            inline = getattr(part, "inline_data", None)
            if inline and getattr(inline, "data", None):
                img_bytes = extract_image_bytes(inline.data)
                mime_type = getattr(inline, "mime_type", None) or "unknown"
                return img_bytes, mime_type, None
    raise RuntimeError("No image inline_data returned by models.generate_content")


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


def postprocess_oled(raw_path: Path, build_path: Path) -> dict[str, object]:
    with Image.open(raw_path) as im:
        rgb = im.convert("RGB")
        raw_size = rgb.size
        resized = center_crop_and_resize(rgb, TARGET_WIDTH, TARGET_HEIGHT)
    arr = np.asarray(resized, dtype=np.uint8).copy()
    mask_crush = (
        (arr[:, :, 0] < BLACK_CRUSH_THRESHOLD)
        & (arr[:, :, 1] < BLACK_CRUSH_THRESHOLD)
        & (arr[:, :, 2] < BLACK_CRUSH_THRESHOLD)
    )
    arr[mask_crush] = 0
    pure_black_all = float(np.mean(np.all(arr == 0, axis=2)) * 100.0)

    # Central 60% UI safe zone
    h, w, _ = arr.shape
    y0, y1 = int(h * 0.20), int(h * 0.80)
    x0, x1 = int(w * 0.20), int(w * 0.80)
    center_black = float(np.mean(np.all(arr[y0:y1, x0:x1] == 0, axis=2)) * 100.0)

    # Top 6% status bar strip
    top_strip_black = float(np.mean(np.all(arr[: int(h * 0.06), :] == 0, axis=2)) * 100.0)

    build_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr, mode="RGB").save(build_path, format="PNG", optimize=True)

    return {
        "raw_size": list(raw_size),
        "final_size": [TARGET_WIDTH, TARGET_HEIGHT],
        "pure_black_pct": round(pure_black_all, 2),
        "center_60_black_pct": round(center_black, 2),
        "top_6_black_pct": round(top_strip_black, 2),
        "crushed_pixels_pct": round(float(np.mean(mask_crush) * 100.0), 2),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="gemini-nano-banana-3", help="Gemini image model ID")
    parser.add_argument("--force", action="store_true", help="Regenerate even if raw image exists")
    args = parser.parse_args()

    load_dotenv_if_present(PROJECT_ROOT / ".env")

    if RAW_OUT.is_file() and not args.force:
        print(f"[skip] Raw image already exists: {RAW_OUT} (pass --force to regenerate)")
    else:
        if not os.environ.get("GEMINI_API_KEY"):
            print("ERROR: GEMINI_API_KEY is not set in environment or .env", file=sys.stderr)
            return 2

        client = genai.Client()
        api_path = "interactions.create"
        interaction_id: str | None = None
        try:
            img_bytes, mime_type, interaction_id = generate_via_interactions(client, args.model)
        except Exception as exc:
            err_msg = str(exc)
            print(f"[warn] interactions.create failed for {args.model}: {err_msg}", file=sys.stderr)
            print("[info] Falling back to models.generate_content...", file=sys.stderr)
            api_path = "models.generate_content"
            img_bytes, mime_type, interaction_id = generate_via_generate_content(client, args.model)

        RAW_OUT.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(io.BytesIO(img_bytes)) as im:
            im.load()
            raw_size = list(im.size)
            im.save(RAW_OUT, format="PNG")

        meta = {
            "model": args.model,
            "api_path": api_path,
            "interaction_id": interaction_id,
            "mime_type": mime_type,
            "raw_size": raw_size,
            "prompt": PROMPT,
        }
        META_OUT.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        print(f"[ok] Saved raw preview via {api_path} ({args.model}): {RAW_OUT} {raw_size} mime={mime_type}")

    stats = postprocess_oled(RAW_OUT, BUILD_OUT)
    print(f"[ok] Saved post-processed OLED preview: {BUILD_OUT}")
    print(json.dumps(stats, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
