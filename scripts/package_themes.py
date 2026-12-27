#!/usr/bin/env python3
"""Validate both built themes and package installable Cocoon .zip bundles."""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROFILE_PATH = PROJECT_ROOT / "device_profile.json"
BUILD_ROOT = PROJECT_ROOT / "build"
DIST_ROOT = PROJECT_ROOT / "dist"


def validate_variant(variant_dir: Path, profile: dict) -> list[str]:
    errors: list[str] = []
    top_sz = (int(profile["top_display"]["width"]), int(profile["top_display"]["height"]))
    bot_sz = (int(profile["bottom_display"]["width"]), int(profile["bottom_display"]["height"]))
    builtins = list(profile["builtin_folders"])
    platforms = list(profile["target_platforms"])
    aliases = [a for a in profile.get("platform_aliases", {}) if a not in platforms]
    builtin_alias_paths = list(profile.get("builtin_aliases", {}).keys())
    all_platforms = platforms + aliases
    extra_ov_ids = ["android_app", "androidgames"]
    all_ov_ids = list(dict.fromkeys(all_platforms + extra_ov_ids))

    tj = variant_dir / "theme.json"
    if not tj.is_file():
        errors.append("missing theme.json")
    else:
        try:
            data = json.loads(tj.read_text(encoding="utf-8"))
            if "name" not in data:
                errors.append("theme.json missing 'name'")
        except Exception as exc:
            errors.append(f"invalid theme.json: {exc}")

    def check_img(
        rel: str,
        expected_size: tuple[int, int],
        expected_mode: str | None = None,
        check_ov_center: bool = False,
        check_ov_badged: bool = False,
    ) -> None:
        p = variant_dir / rel
        if not p.is_file():
            errors.append(f"missing {rel}")
            return
        with Image.open(p) as im:
            if im.size != expected_size:
                errors.append(f"{rel} size {im.size} != {expected_size}")
            if expected_mode and im.mode != expected_mode:
                errors.append(f"{rel} mode {im.mode} != {expected_mode}")
            if check_ov_center:
                arr = np.asarray(im.convert("RGBA"), dtype=np.uint8)
                mx = int(arr[77:435, 77:435, 3].max())
                if mx != 0:
                    errors.append(f"{rel} center 70% max alpha={mx} != 0")
            elif check_ov_badged:
                arr = np.asarray(im.convert("RGBA"), dtype=np.uint8)
                mx_c = int(arr[115:397, 115:397, 3].max())
                mx_bl = int(arr[256:435, 77:256, 3].max())
                if mx_c != 0:
                    errors.append(f"{rel} center 55% max alpha={mx_c} != 0")
                if mx_bl != 0:
                    errors.append(f"{rel} lower-left max alpha={mx_bl} != 0")

    check_img("preview.png", (1920, 1080))
    check_img("wallpapers/external.png", top_sz)
    check_img("wallpapers/main.png", bot_sz)
    for mp4_rel in ("wallpapers/external.mp4", "wallpapers/main.mp4"):
        mp4_p = variant_dir / mp4_rel
        if not mp4_p.is_file() or mp4_p.stat().st_size < 100_000:
            errors.append(f"missing or too small {mp4_rel}")

    for ov in all_ov_ids:
        check_img(f"icon_overlays/{ov}/mask.png", (512, 512), "RGBA")
        check_img(f"icon_overlays/{ov}/overlay.png", (512, 512), "RGBA", check_ov_badged=True)

    for fid in builtins:
        check_img(f"smart_folders/{fid}/hero.png", top_sz)
        check_img(f"smart_folders/{fid}/icon.png", (512, 512), "RGBA")
        check_img(f"smart_folders/{fid}/logo.png", (1024, 256), "RGBA")
    for pid in all_platforms:
        check_img(f"smart_folders/by_platform/{pid}/hero.png", top_sz)
        check_img(f"smart_folders/by_platform/{pid}/icon.png", (512, 512), "RGBA")
        check_img(f"smart_folders/by_platform/{pid}/logo.png", (1024, 256), "RGBA")
    for rel in builtin_alias_paths:
        check_img(f"{rel}/hero.png", top_sz)
        check_img(f"{rel}/icon.png", (512, 512), "RGBA")
        check_img(f"{rel}/logo.png", (1024, 256), "RGBA")

    # Audio checks (Lyria music + all 22 official Cocoon SFX)
    mp3 = variant_dir / "music" / "track.mp3"
    if not mp3.is_file() or mp3.stat().st_size < 10_000:
        errors.append("missing or empty music/track.mp3")
    expected_sfx = (
        "navigate", "select", "back", "folder_open", "folder_close", "launch", "error",
        "notification", "discord_open", "discord_close", "screen_swap", "grid_zoom_in",
        "grid_zoom_out", "reorder_pickup", "reorder_place", "open_edit", "pop",
        "slider_increase", "slider_decrease", "saving", "saving_end", "retroachievements",
    )
    for sn in expected_sfx:
        wav = variant_dir / "sounds" / f"{sn}.wav"
        if not wav.is_file() or wav.stat().st_size < 500:
            errors.append(f"missing or empty sounds/{sn}.wav")

    return errors


def pack_zip(variant_dir: Path, out_zip: Path) -> tuple[int, int]:
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(variant_dir.rglob("*")):
            if p.is_file():
                arcname = p.relative_to(variant_dir).as_posix()
                zf.write(p, arcname=arcname)
                count += 1
    # Integrity check
    with zipfile.ZipFile(out_zip, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise RuntimeError(f"Corrupt entry in {out_zip}: {bad}")
        if "theme.json" not in zf.namelist():
            raise RuntimeError(f"theme.json missing at root of {out_zip}")
    return count, out_zip.stat().st_size


def main() -> int:
    profile = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    all_ok = True
    for name in ("laser-circuit-oled", "laser-circuit-light"):
        v_dir = BUILD_ROOT / name
        errs = validate_variant(v_dir, profile)
        if errs:
            all_ok = False
            print(f"[FAIL] {name}: {len(errs)} validation errors:", file=sys.stderr)
            for e in errs:
                print(f"  - {e}", file=sys.stderr)
            continue
        out_zip = DIST_ROOT / f"{name}.zip"
        cnt, sz = pack_zip(v_dir, out_zip)
        print(f"[ok] {out_zip} | files={cnt} | size={sz / (1024 * 1024):.2f} MiB | root theme.json verified")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
