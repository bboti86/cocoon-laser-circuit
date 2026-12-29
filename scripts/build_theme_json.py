#!/usr/bin/env python3
"""Generate laser-circuit-oled and laser-circuit-light theme.json matching Cocoon Shell schema."""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BUILD_ROOT = PROJECT_ROOT / "build"

OLED_CONFIG = {
    "name": "Laser Circuit OLED",
    "author": "bboti86",
    "version": "1.5.1",
    "description": "Pure OLED Black (#000000) laser-carved electric circuit theme with seamless 30 FPS animated laser wallpapers, custom Lyria sci-fi industrial music & 22 industrial UI sound effects.",
    "credits": "Artwork generated with Google Gemini Nano Banana 3; music with Google Lyria 4; post-processed, matted, border-locked, animated & SFX-synthesized in Python by bboti86.",
    "website": "https://github.com/bboti86/cocoon-laser-circuit",
    "theme_mode": "OLED",
    "wallpaper_external": "external.mp4",
    "wallpaper_main": "main.mp4",
    "music_mode": "PLAYLIST",
    "music_playlist": "music/track.mp3",
    "music_playback_mode": "IN ORDER",
    "sfx_volume": 0.8,
    "music_volume": 0.45,
    "color_scheme": {
        "background_gradient_start": "#000000",
        "background_gradient_end": "#020408",
        "card_gradient_start": "#070B12",
        "card_gradient_end": "#03050A",
        "text_primary": "#F8FAFC",
        "text_secondary": "#94A3B8",
        "icon_tint": "#F8FAFC",
        "tile_background": "#050911",
        "tile_border": "#00F0FF",
        "toggle_off_gradient_start": "#1E293B",
        "toggle_off_gradient_end": "#0F172A",
        "toggle_thumb_gradient_start": "#00F0FF",
        "toggle_thumb_gradient_end": "#FF00AA",
        "drop_shadow": "#000000",
        "inner_shadow_light": "#5900F0FF",
        "inner_shadow_dark": "#000000",
        "success": "#00F0FF",
        "warning": "#FF6B00",
        "divider": "#162235",
        "accent_gradient_start": "#00F0FF",
        "accent_gradient_end": "#FF00AA",
        "accent_glow": "#6600F0FF",
        "selection_gradient_start": "#00F0FF",
        "selection_gradient_end": "#FF00AA",
    },
    "settings": {
        "icon_roundness": 0.065,
        "icon_scale": 1.0,
        "hover_scale": 1.0,
        "hero_display_style": "FULLSCREEN",
        "hero_logo_scale": 0.55,
        "hero_folder_logo_scale": 0.55,
        "hero_gradient_style": "NONE",
        "icon_style": "ACCENT",
        "surface_material": "GLASS",
        "glass_blur": 7.0,
        "glass_rim_strength": 0.05,
        "cursor_style": "ALTERNATIVE_ANIMATED",
        "highlight_thickness": 0.5,
        "dock_icon_shape": "ROUNDED_SQUARE",
        "hide_dock_background": False,
        "dock_on_top": False,
        "corner_hints": True,
    },
    "asset_refs": [
        {
            "id": "laser-circuit-oled-sounds",
            "name": "Laser Circuit OLED - Sounds",
            "category": "sounds",
            "version": "1.0",
        },
        {
            "id": "laser-circuit-oled-music",
            "name": "Laser Circuit OLED - Music",
            "category": "music",
            "version": "1.0",
        },
        {
            "id": "laser-circuit-oled-icon-overlays",
            "name": "Laser Circuit OLED - Icon Overlays",
            "category": "icon_overlays",
            "version": "1.0",
        },
    ],
}

LIGHT_CONFIG = {
    "name": "Laser Circuit Light",
    "author": "bboti86",
    "version": "1.5.1",
    "description": "Crisp Alabaster Light laser-etched iridescent circuit theme with seamless 30 FPS animated laser wallpapers, custom Lyria sci-fi industrial music & 22 industrial UI sound effects.",
    "credits": "Artwork generated with Google Gemini Nano Banana 3; music with Google Lyria 4; post-processed, matted, border-locked, animated & SFX-synthesized in Python by bboti86.",
    "website": "https://github.com/bboti86/cocoon-laser-circuit",
    "theme_mode": "LIGHT",
    "wallpaper_external": "external.mp4",
    "wallpaper_main": "main.mp4",
    "music_mode": "PLAYLIST",
    "music_playlist": "music/track.mp3",
    "music_playback_mode": "IN ORDER",
    "sfx_volume": 0.8,
    "music_volume": 0.45,
    "color_scheme": {
        "background_gradient_start": "#FFFFFF",
        "background_gradient_end": "#F4F7FB",
        "card_gradient_start": "#FFFFFF",
        "card_gradient_end": "#EDF2F7",
        "text_primary": "#0F172A",
        "text_secondary": "#475569",
        "icon_tint": "#0F172A",
        "tile_background": "#FFFFFF",
        "tile_border": "#0099CC",
        "toggle_off_gradient_start": "#CBD5E1",
        "toggle_off_gradient_end": "#E2E8F0",
        "toggle_thumb_gradient_start": "#0099CC",
        "toggle_thumb_gradient_end": "#E11D74",
        "drop_shadow": "#94A3B8",
        "inner_shadow_light": "#CCFFFFFF",
        "inner_shadow_dark": "#1F0F172A",
        "success": "#0099CC",
        "warning": "#EA580C",
        "divider": "#CBD5E1",
        "accent_gradient_start": "#0099CC",
        "accent_gradient_end": "#E11D74",
        "accent_glow": "#440099CC",
        "selection_gradient_start": "#0099CC",
        "selection_gradient_end": "#E11D74",
    },
    "settings": {
        "icon_roundness": 0.065,
        "icon_scale": 1.0,
        "hover_scale": 1.0,
        "hero_display_style": "FULLSCREEN",
        "hero_logo_scale": 0.55,
        "hero_folder_logo_scale": 0.55,
        "hero_gradient_style": "NONE",
        "icon_style": "ACCENT",
        "surface_material": "GLASS",
        "glass_blur": 7.0,
        "glass_rim_strength": 0.05,
        "cursor_style": "ALTERNATIVE_ANIMATED",
        "highlight_thickness": 0.5,
        "dock_icon_shape": "ROUNDED_SQUARE",
        "hide_dock_background": False,
        "dock_on_top": False,
        "corner_hints": True,
    },
    "asset_refs": [
        {
            "id": "laser-circuit-light-sounds",
            "name": "Laser Circuit Light - Sounds",
            "category": "sounds",
            "version": "1.0",
        },
        {
            "id": "laser-circuit-light-music",
            "name": "Laser Circuit Light - Music",
            "category": "music",
            "version": "1.0",
        },
        {
            "id": "laser-circuit-light-icon-overlays",
            "name": "Laser Circuit Light - Icon Overlays",
            "category": "icon_overlays",
            "version": "1.0",
        },
    ],
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--baseline",
        type=Path,
        default=PROJECT_ROOT / "baseline_theme" / "theme.json",
        help="Optional pulled cocoonix baseline theme.json (kept for reference; Laser Circuit ships its own audio packs)",
    )
    parser.add_argument(
        "--static-wallpapers",
        action="store_true",
        help="Rollback switch: point wallpaper_external/wallpaper_main back to static .png files instead of .mp4 loops",
    )
    parser.add_argument(
        "--author",
        default="bboti86",
        help="Author handle written into theme.json",
    )
    parser.add_argument(
        "--standalone",
        action="store_true",
        help="Omit asset_refs so theme.json is 100%% self-contained for offline Import ZIP",
    )
    args = parser.parse_args()
    if args.baseline.is_file():
        print(f"[info] Using custom Laser Circuit audio packs instead of {args.baseline} audio refs")

    for folder, cfg_template in (
        ("laser-circuit-oled", OLED_CONFIG),
        ("laser-circuit-light", LIGHT_CONFIG),
    ):
        cfg = copy.deepcopy(cfg_template)
        cfg["author"] = args.author
        if args.static_wallpapers:
            cfg["wallpaper_external"] = "external.png"
            cfg["wallpaper_main"] = "main.png"
        if args.standalone:
            cfg.pop("asset_refs", None)
        out_path = BUILD_ROOT / folder / "theme.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
        print(f"[ok] Wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
