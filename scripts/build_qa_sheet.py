#!/usr/bin/env python3
"""Generate interactive HTML QA gallery (with Cocoon usage guide) and compact PNG collages."""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROFILE_PATH = PROJECT_ROOT / "device_profile.json"
BUILD_ROOT = PROJECT_ROOT / "build"
QA_DIR = PROJECT_ROOT / "qa_captures"
SAMPLE_COVER = QA_DIR / "sample_game_cover.png"

FOLDER_LABELS: dict[str, str] = {
    "favorites": "Favorites",
    "recent": "Recent",
    "most_played": "Most Played",
    "unplayed": "Unplayed",
    "newly_added": "Newly Added",
    "android_games": "Android Games",
    "emulators": "Emulators",
    "snes": "SNES (Super Nintendo)",
    "gba": "GBA (Game Boy Advance)",
    "gb": "Game Boy",
    "nds": "Nintendo DS",
    "3ds": "Nintendo 3DS",
    "wiiu": "Wii U",
    "ps2": "PlayStation 2",
    "psp": "PSP (PlayStation Portable)",
    "psx": "PSX (PlayStation 1)",
    "scummvm": "ScummVM",
    "android": "Android",
    "nes": "NES (Nintendo Entertainment System)",
    "gbc": "Game Boy Color",
    "n64": "Nintendo 64",
    "gc": "GameCube",
    "wii": "Nintendo Wii",
    "switch": "Nintendo Switch",
    "virtualboy": "Virtual Boy",
    "fds": "Famicom Disk System",
    "ps3": "PlayStation 3",
    "psvita": "PS Vita",
    "genesis": "Sega Genesis / Mega Drive",
    "mastersystem": "Sega Master System",
    "gamegear": "Sega Game Gear",
    "segacd": "Sega CD",
    "sega32x": "Sega 32X",
    "saturn": "Sega Saturn",
    "dreamcast": "Sega Dreamcast",
    "mame": "Arcade (MAME)",
    "fbneo": "Arcade (FinalBurn Neo)",
    "neogeo": "Neo Geo",
    "ngpc": "Neo Geo Pocket Color",
    "tg16": "TurboGrafx-16 / PC Engine",
    "atari2600": "Atari 2600",
    "atarilynx": "Atari Lynx",
    "wonderswancolor": "WonderSwan Color",
    "dos": "DOS",
    "windows": "Windows",
    "amiga": "Amiga",
    "c64": "Commodore 64",
    "pico8": "PICO-8",
    "ports": "Ports",
    "atari5200": "Atari 5200",
    "atari7800": "Atari 7800",
    "tg-cd": "TurboGrafx-CD",
    "adobeflash": "Adobe Flash",
    "xbox": "Microsoft Xbox",
    "xbox360": "Xbox 360",
    "shortcut": "Shortcuts",
    "n3ds": "Nintendo 3DS (n3ds alias)",
    "megadrive": "Sega Mega Drive (genesis alias)",
    "pcengine": "PC Engine (tg16 alias)",
    "pcenginecd": "PC Engine CD (tg-cd alias)",
    "flash": "Flash (adobeflash alias)",
    "arcade": "Arcade (mame alias)",
    "xcloud": "Xbox Cloud (xbox alias)",
    "shortcuts": "Shortcuts (shortcut alias)",
    "iamiga": "Amiga (amiga alias)",
}

FAV_ALT_META: list[tuple[str, str, str]] = [
    ("alt1_crown", "Active: Cyber Crown", "Current active default — faceted royal crown sculpted in gold, cyan & magenta circuitry"),
    ("default_star", "Alt 0: Star Crest", "Original laser-carved five-pointed circuit star crest"),
    ("alt2_heart_core", "Alt 2: Laser Reactor Heart", "Crystalline geometric heart core with micro-circuit pulse arteries"),
    ("alt3_prismatic_diamond", "Alt 3: Prismatic Laser Diamond", "Multifaceted gemstone diamond carved by converging laser beams"),
    ("alt4_winged_shield", "Alt 4: Hall of Fame Winged Shield", "Hexagonal arcade crest shield flanked by laser-etched circuit wings"),
]

POD_IDS: tuple[str, ...] = ("silk", "flutter", "leaflet", "log", "picnic", "settings", "random")
POD_LABELS: dict[str, tuple[str, str]] = {
    "silk": ("Silk Pod", "Theme & asset store cocoon"),
    "flutter": ("Flutter Pod", "Quick companion / keypad hub"),
    "leaflet": ("Leaflet Pod", "Guides, manual & notes"),
    "log": ("Log Pod", "Playtime & session activity log"),
    "picnic": ("Picnic Pod", "Screenshots & media gallery"),
    "settings": ("Settings Pod", "Cocoon Shell system settings"),
    "random": ("Random Pod", "Random game launcher tile"),
}

ASSET_GUIDE: list[dict[str, str]] = [
    {
        "path": "theme.json",
        "screen": "Global Config",
        "size": "JSON",
        "when": "Loaded first when selecting the theme. Sets theme_mode (OLED or LIGHT), wallpaper pointers, cyan/magenta accent & selection gradients, glow color, and card/background surfaces.",
    },
    {
        "path": "preview.png",
        "screen": "Theme Picker",
        "size": "1920x1080 RGB",
        "when": "Shown as the thumbnail card inside Cocoon's Theme Picker so you can preview Laser Circuit OLED vs Light before applying it.",
    },
    {
        "path": "wallpapers/external.png",
        "screen": "Top 6.0\" Screen (120Hz)",
        "size": "1920x1080 RGB",
        "when": "Default full-screen backdrop on the upper AMOLED screen when browsing games or outside a themed Smart Folder.",
    },
    {
        "path": "wallpapers/main.png",
        "screen": "Bottom 3.92\" Screen (60Hz)",
        "size": "1240x1080 RGB",
        "when": "Full-screen backdrop on the lower AMOLED touch screen behind the game icon grid, Smart Folder shelf, and launcher controls.",
    },
    {
        "path": "icon_overlays/{default,<platform>}/mask.png",
        "screen": "Both Screens (Game Tiles)",
        "size": "512x512 RGBA",
        "when": "Applied underneath each game's box art as a clipping stencil: pure white keeps cover art visible; transparent corners clip it cleanly into a rounded square.",
    },
    {
        "path": "icon_overlays/{default,<platform>}/overlay.png",
        "screen": "Both Screens (Game Tiles)",
        "size": "512x512 RGBA",
        "when": "Drawn directly ON TOP of the masked game cover art to add the glowing laser-circuit border frame. Center 70% is verified alpha=0 so artwork is never obscured.",
    },
    {
        "path": "smart_folders/**/icon.png",
        "screen": "Bottom Screen Grid",
        "size": "512x512 RGBA",
        "when": "Transparent folder emblem displayed on the bottom screen's Smart Folders shelf/grid to represent each category or console.",
    },
    {
        "path": "smart_folders/**/hero.png",
        "screen": "Top Screen Full-Screen",
        "size": "1920x1080 RGB",
        "when": "Replaces external.png on the top display whenever you highlight or enter that specific Smart Folder (Favorites, SNES, PS2, etc.).",
    },
    {
        "path": "smart_folders/**/logo.png",
        "screen": "Top Screen Title Overlay",
        "size": "1024x256 RGBA",
        "when": "Transparent stylized wordmark layered cleanly over hero.png (in the calm lower-center band) as the active folder or system title.",
    },
]


def make_checker(
    w: int,
    h: int,
    sq: int = 12,
    c1: tuple[int, int, int] = (46, 52, 64),
    c2: tuple[int, int, int] = (62, 70, 86),
) -> Image.Image:
    im = Image.new("RGBA", (w, h), (*c1, 255))
    d = ImageDraw.Draw(im)
    for y in range(0, h, sq):
        for x in range(0, w, sq):
            if ((x // sq) + (y // sq)) % 2 == 1:
                d.rectangle([x, y, x + sq - 1, y + sq - 1], fill=(*c2, 255))
    return im


def fit_on_box(path: Path, box_w: int, box_h: int, bg: tuple[int, int, int] | str) -> Image.Image:
    if bg == "checker":
        base = make_checker(box_w, box_h)
    else:
        base = Image.new("RGBA", (box_w, box_h), (*bg, 255))
    if not path.is_file():
        return base.convert("RGB")
    im = Image.open(path).convert("RGBA")
    im.thumbnail((box_w - 8, box_h - 8), Image.Resampling.LANCZOS)
    base.alpha_composite(im, dest=((box_w - im.width) // 2, (box_h - im.height) // 2))
    return base.convert("RGB")


def composite_overlay_sample(build_dir: Path, size: int = 512, platform: str = "default") -> Image.Image:
    variant = "oled" if "oled" in build_dir.name else "light"
    if platform == "default":
        mask_p = QA_DIR / "canonical_mask.png"
        ov_p = QA_DIR / f"base_overlay_{variant}.png"
        if not mask_p.is_file():
            mask_p = build_dir / "icon_overlays" / "gba" / "mask.png"
        if not ov_p.is_file():
            ov_p = build_dir / "icon_overlays" / "gba" / "overlay.png"
    else:
        mask_p = build_dir / "icon_overlays" / platform / "mask.png"
        ov_p = build_dir / "icon_overlays" / platform / "overlay.png"
    mask_l = Image.open(mask_p).convert("RGBA").split()[3]
    ov = Image.open(ov_p).convert("RGBA")
    bg = (0, 0, 0, 255) if "oled" in build_dir.name else (248, 249, 250, 255)
    base = Image.new("RGBA", (512, 512), bg)
    if SAMPLE_COVER.is_file():
        cov = Image.open(SAMPLE_COVER).convert("RGB").resize((512, 512), Image.Resampling.LANCZOS).convert("RGBA")
        cov.putalpha(mask_l)
        base.alpha_composite(cov)
    base.alpha_composite(ov)
    if size != 512:
        return base.resize((size, size), Image.Resampling.LANCZOS).convert("RGB")
    return base.convert("RGB")


def build_overlay_previews() -> None:
    QA_DIR.mkdir(parents=True, exist_ok=True)
    for variant in ("oled", "light"):
        out = QA_DIR / f"overlay_preview_{variant}.png"
        composite_overlay_sample(BUILD_ROOT / f"laser-circuit-{variant}", size=512).save(
            out, format="PNG", optimize=True
        )


def build_collages(builtins: list[str], platforms: list[str]) -> None:
    oled = BUILD_ROOT / "laser-circuit-oled"
    light = BUILD_ROOT / "laser-circuit-light"
    f_hdr = ImageFont.load_default(size=24)
    f_lbl = ImageFont.load_default(size=18)

    # Collage 1: Wallpapers + Previews + Overlays
    c1 = Image.new("RGB", (1800, 1460), (14, 17, 23))
    d1 = ImageDraw.Draw(c1)
    d1.text((32, 20), "LASER CIRCUIT QA  |  OLED BLACK (LEFT)  vs  LIGHT WHITE (RIGHT)", font=f_hdr, fill=(241, 245, 249))

    rows = [
        ("THEME PREVIEW (1920x1080)", oled / "preview.png", light / "preview.png", 560, 315),
        ("TOP WALLPAPER: external.png (1920x1080)", oled / "wallpapers/external.png", light / "wallpapers/external.png", 560, 315),
        ("BOTTOM WALLPAPER: main.png (1240x1080)", oled / "wallpapers/main.png", light / "wallpapers/main.png", 362, 315),
    ]
    y = 70
    for label, p_o, p_l, bw, bh in rows:
        d1.text((32, y), label, font=f_lbl, fill=(148, 163, 184))
        c1.paste(fit_on_box(p_o, bw, bh, (0, 0, 0)), (32, y + 28))
        c1.paste(fit_on_box(p_l, bw, bh, (248, 249, 250)), (920, y + 28))
        y += bh + 56

    d1.text((32, y), "ICON OVERLAY + MASK + COMPOSITE ON COVER ART (512x512 RGBA)", font=f_lbl, fill=(148, 163, 184))
    o_ov_p = QA_DIR / "base_overlay_oled.png" if (QA_DIR / "base_overlay_oled.png").is_file() else oled / "icon_overlays/gba/overlay.png"
    m_p = QA_DIR / "canonical_mask.png" if (QA_DIR / "canonical_mask.png").is_file() else oled / "icon_overlays/gba/mask.png"
    l_ov_p = QA_DIR / "base_overlay_light.png" if (QA_DIR / "base_overlay_light.png").is_file() else light / "icon_overlays/gba/overlay.png"
    c1.paste(fit_on_box(o_ov_p, 230, 230, "checker"), (32, y + 28))
    c1.paste(composite_overlay_sample(oled, 230), (284, y + 28))
    c1.paste(fit_on_box(m_p, 230, 230, "checker"), (536, y + 28))
    c1.paste(fit_on_box(l_ov_p, 230, 230, "checker"), (920, y + 28))
    c1.paste(composite_overlay_sample(light, 230), (1172, y + 28))
    c1.save(QA_DIR / "qa_collage_wallpapers_overlays.png", format="PNG", optimize=True)

    # Collage 2: Original 18 smart folders (7 builtin + first 11 platforms)
    def render_folder_collage(out_name: str, title: str, items: list[tuple[str, str]]) -> None:
        if not items:
            return
        row_h = 112
        img = Image.new("RGB", (1960, 72 + len(items) * row_h), (14, 17, 23))
        dr = ImageDraw.Draw(img)
        dr.text((24, 20), title, font=f_hdr, fill=(241, 245, 249))
        yy = 64
        for name, base_rel in items:
            dr.text((24, yy + 40), name.upper(), font=f_lbl, fill=(226, 232, 240))
            if base_rel.startswith("FAVALT:"):
                aid = base_rel.split(":", 1)[1]
                p_o = QA_DIR / "favorites_alternatives" / aid / "oled"
                p_l = QA_DIR / "favorites_alternatives" / aid / "light"
            else:
                p_o = oled / base_rel
                p_l = light / base_rel
            img.paste(fit_on_box(p_o / "hero.png", 176, 99, (0, 0, 0)), (200, yy + 6))
            img.paste(fit_on_box(p_o / "icon.png", 99, 99, (8, 12, 18)), (386, yy + 6))
            img.paste(fit_on_box(p_o / "logo.png", 390, 99, (8, 12, 18)), (495, yy + 6))
            img.paste(fit_on_box(p_l / "hero.png", 176, 99, (248, 249, 250)), (1040, yy + 6))
            img.paste(fit_on_box(p_l / "icon.png", 99, 99, (245, 247, 250)), (1226, yy + 6))
            img.paste(fit_on_box(p_l / "logo.png", 390, 99, (245, 247, 250)), (1335, yy + 6))
            yy += row_h
        img.save(QA_DIR / out_name, format="PNG", optimize=True)

    orig_18 = [(fid, f"smart_folders/{fid}") for fid in builtins] + [
        (pid, f"smart_folders/by_platform/{pid}") for pid in platforms[:11]
    ]
    render_folder_collage(
        "qa_collage_smart_folders.png",
        "CORE 18 SMART FOLDERS  |  OLED (hero / icon / logo)  vs  LIGHT (hero / icon / logo)",
        orig_18,
    )

    new_plats = [(pid, f"smart_folders/by_platform/{pid}") for pid in platforms[11:]]
    if new_plats:
        mid = (len(new_plats) + 1) // 2
        render_folder_collage(
            "qa_collage_new_platforms_1.png",
            f"NEW PLATFORMS PART 1 ({len(new_plats[:mid])})  |  OLED vs LIGHT",
            new_plats[:mid],
        )
        render_folder_collage(
            "qa_collage_new_platforms_2.png",
            f"NEW PLATFORMS PART 2 ({len(new_plats[mid:])})  |  OLED vs LIGHT",
            new_plats[mid:],
        )

    fav_alt_items = [(aid, f"FAVALT:{aid}") for aid, _, _ in FAV_ALT_META if (QA_DIR / "favorites_alternatives" / aid).is_dir()]
    if fav_alt_items:
        render_folder_collage(
            "qa_collage_favorites_alts.png",
            "FAVORITES FOLDER ALTERNATIVES (5 OPTIONS)  |  OLED vs LIGHT",
            fav_alt_items,
        )

    thor_missing = [(pid, f"smart_folders/by_platform/{pid}") for pid in platforms[42:]]
    if thor_missing:
        render_folder_collage(
            "qa_collage_thor_missing.png",
            f"NEW THOR PLATFORMS ({len(thor_missing)})  |  OLED vs LIGHT",
            thor_missing,
        )

    sample_plats = [
        p for p in ("gba", "snes", "n64", "ps2", "3ds", "switch", "dreamcast", "xbox", "mame", "pico8", "adobeflash", "atari2600")
        if (oled / "icon_overlays" / p / "overlay.png").is_file()
    ]
    if sample_plats:
        cols, tsz, gap = 6, 220, 20
        cb = Image.new("RGB", (40 + cols * (tsz + gap), 1180), (14, 17, 23))
        db = ImageDraw.Draw(cb)
        db.text((28, 18), "PER-PLATFORM TOP-RIGHT SYSTEM BADGE OVERLAYS  |  OLED (TOP) vs LIGHT (BOTTOM)", font=f_hdr, fill=(241, 245, 249))
        for vdir, y0, vname in ((oled, 66, "OLED"), (light, 620, "LIGHT")):
            db.text((28, y0), f"{vname} BADGED OVERLAYS", font=f_lbl, fill=(148, 163, 184))
            for i, pid in enumerate(sample_plats):
                r, c = divmod(i, cols)
                px = 28 + c * (tsz + gap)
                py = y0 + 28 + r * (tsz + 36)
                cb.paste(composite_overlay_sample(vdir, tsz, pid), (px, py))
                db.text((px + 6, py + tsz + 6), pid.upper(), font=f_lbl, fill=(203, 213, 225))
        cb.save(QA_DIR / "qa_collage_overlay_badges.png", format="PNG", optimize=True)


def img_tag(
    src: str,
    alt: str,
    path_label: str,
    dims: str,
    usage: str,
    extra_cls: str = "",
    alpha: bool = False,
    extra_attrs: str = "",
) -> str:
    cls = f"zoomable {extra_cls}".strip()
    alpha_attr = ' data-alpha="1"' if alpha else ""
    extra = f" {extra_attrs}" if extra_attrs else ""
    return (
        f'<img class="{html.escape(cls)}" src="{html.escape(src)}" alt="{html.escape(alt)}" '
        f'loading="lazy"{alpha_attr}{extra} '
        f'data-path="{html.escape(path_label)}" '
        f'data-dims="{html.escape(dims)}" '
        f'data-usage="{html.escape(usage)}">'
    )


def build_html(builtins: list[str], platforms: list[str]) -> None:
    report_path = BUILD_ROOT / "validation_report.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else {}
    top_sz = report.get("top_size", [1920, 1080])
    bot_sz = report.get("bottom_size", [1240, 1080])
    top_dim = f"{top_sz[0]}x{top_sz[1]}"
    bot_dim = f"{bot_sz[0]}x{bot_sz[1]}"

    oled_v = report.get("variants", {}).get("laser-circuit-oled", {})
    light_v = report.get("variants", {}).get("laser-circuit-light", {})
    oled_wp = oled_v.get("wallpapers", {})
    light_wp = light_v.get("wallpapers", {})
    oled_ov = oled_v.get("overlays", {})
    light_ov = light_v.get("overlays", {})

    device_shots = sorted(
        p.name for p in QA_DIR.glob("*.png") if ("_top.png" in p.name or "_bottom.png" in p.name)
    )

    nav_links = [
        ("#how-it-works", "How It Works"),
    ]
    if (QA_DIR / "game_showcase_oled.png").is_file():
        nav_links.append(("#showcase", "Showcase"))
    profile_data = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    alias_map: dict[str, str] = dict(profile_data.get("platform_aliases", {}))
    alias_ids = [a for a in alias_map if a not in platforms]
    all_plat_ids = platforms + alias_ids

    iv_root = BUILD_ROOT / "icon_variants"
    has_iv = (iv_root / "hardware").is_dir() and (iv_root / "logo").is_dir()
    pods_present = [
        pid for pid in POD_IDS if (BUILD_ROOT / "pods" / "laser-circuit-oled" / pid / "hero.png").is_file()
    ]

    nav_links = []
    if has_iv:
        nav_links.append(("#icon-variants", f"Icon Variants ({len(platforms)})"))
    nav_links.append(("#how-it-works", "How It Works"))
    if (QA_DIR / "game_showcase_oled.png").is_file():
        nav_links.append(("#showcase", "Showcase"))
    if pods_present:
        nav_links.append(("#pods", f"Pods ({len(pods_present)})"))
    alts_present = [
        (aid, label, desc)
        for aid, label, desc in FAV_ALT_META
        if (QA_DIR / "favorites_alternatives" / aid / "oled" / "hero.png").is_file()
    ]
    if alts_present:
        nav_links.append(("#favorites-alts", f"Favorites Alts ({len(alts_present)})"))
    nav_links.extend([
        ("#wallpapers", "Previews & Wallpapers"),
        ("#overlays", "Game Overlays & Mask"),
        ("#audio", "Audio & SFX"),
        ("#builtins", f"Built-in Folders ({len(builtins)})"),
        ("#platforms", f"Platform Folders ({len(all_plat_ids)})"),
    ])
    if device_shots:
        nav_links.append(("#device", "Live Thor Captures"))
    nav_html = "".join(f'<a href="{href}">{html.escape(lbl)}</a>' for href, lbl in nav_links)

    # Helper to resolve Hardware / Logo / Original icon sources (following platform aliases)
    def _resolve_icon_sources(pid: str, variant: str) -> tuple[str, str, str, bool, bool]:
        canon = alias_map.get(pid, pid)
        orig_rel = f"smart_folders/by_platform/{pid}/icon.png"
        orig_src = f"../build/laser-circuit-{variant}/{orig_rel}"
        hw_p = iv_root / "hardware" / variant / canon / "icon.png"
        lg_p = iv_root / "logo" / variant / canon / "icon.png"
        hw_exists = hw_p.is_file()
        lg_exists = lg_p.is_file()
        hw_src = f"../build/icon_variants/hardware/{variant}/{canon}/icon.png" if hw_exists else orig_src
        lg_src = f"../build/icon_variants/logo/{variant}/{canon}/icon.png" if lg_exists else orig_src
        return hw_src, lg_src, orig_src, hw_exists, lg_exists

    # Section 0: Hardware vs. Logo Folder Icons — All 49 Platforms at a Glance
    sec_icon_variants = ""
    if has_iv:
        iv_cards = []
        hw_count = 0
        logo_count = 0
        shared_count = 0
        for pid in platforms:
            nice = FOLDER_LABELS.get(pid, pid.replace("_", " ").title())
            hw_o, lg_o, _, has_hw, has_lg = _resolve_icon_sources(pid, "oled")
            hw_l, lg_l, _, _, _ = _resolve_icon_sources(pid, "light")
            if has_hw:
                hw_count += 1
            if has_lg:
                logo_count += 1
            if not has_hw and not has_lg:
                shared_count += 1
            if has_hw and has_lg:
                kind_badge = '<span class="iv-badge badge-both">New HW + Logo</span>'
                kind = "both-new"
            elif has_hw:
                kind_badge = '<span class="iv-badge badge-hw">New HW</span>'
                kind = "new-hw"
            elif has_lg:
                kind_badge = '<span class="iv-badge badge-logo">New Logo</span>'
                kind = "new-logo"
            else:
                kind_badge = '<span class="iv-badge badge-shared">Shared</span>'
                kind = "shared"
            search_key = f"{pid} {nice}".lower()
            iv_cards.append(
                f'<article class="iv-card" data-kind="{kind}" '
                f'data-has-hw="{"1" if has_hw else "0"}" '
                f'data-has-logo="{"1" if has_lg else "0"}" '
                f'data-search="{html.escape(search_key)}">'
                f'<div class="iv-head"><div><strong>{html.escape(nice)}</strong> <code>{html.escape(pid)}</code></div>{kind_badge}</div>'
                f'<div class="iv-grid">'
                f'<div class="iv-cell variant-oled oled-surface"><span class="iv-lbl">OLED HW</span><div class="alpha-box iv-box">'
                + img_tag(hw_o, f"{nice} OLED Hardware icon", f"{pid} OLED Hardware icon", "512x512 RGBA", f"Hardware Edition icon for {nice} (OLED).", alpha=True)
                + '</div></div>'
                f'<div class="iv-cell variant-oled oled-surface"><span class="iv-lbl">OLED Logo</span><div class="alpha-box iv-box">'
                + img_tag(lg_o, f"{nice} OLED Logo icon", f"{pid} OLED Logo icon", "512x512 RGBA", f"Logo Edition icon for {nice} (OLED).", alpha=True)
                + '</div></div>'
                f'<div class="iv-cell variant-light light-surface"><span class="iv-lbl">Light HW</span><div class="alpha-box iv-box">'
                + img_tag(hw_l, f"{nice} Light Hardware icon", f"{pid} Light Hardware icon", "512x512 RGBA", f"Hardware Edition icon for {nice} (Light).", alpha=True)
                + '</div></div>'
                f'<div class="iv-cell variant-light light-surface"><span class="iv-lbl">Light Logo</span><div class="alpha-box iv-box">'
                + img_tag(lg_l, f"{nice} Light Logo icon", f"{pid} Light Logo icon", "512x512 RGBA", f"Logo Edition icon for {nice} (Light).", alpha=True)
                + '</div></div>'
                f'</div></article>'
            )
        sec_icon_variants = (
            '<section id="icon-variants">'
            f'<h2>Hardware vs. Logo Folder Icons &mdash; All {len(platforms)} Platforms at a Glance</h2>'
            '<p class="lead">Compare the two selectable <strong>v1.4.0</strong> Smart Folder icon editions side-by-side '
            'in both OLED and Light. Click any icon to zoom in, or use the toolbar&rsquo;s <strong>Icon Pack</strong> '
            'toggle to preview them inside the full Platform Folders list below.</p>'
            '<div class="filter-bar" role="group" aria-label="Filter icon variants">'
            f'<button type="button" data-iv-filter="all" aria-pressed="true">All ({len(platforms)})</button>'
            f'<button type="button" data-iv-filter="hw" aria-pressed="false">New Hardware ({hw_count})</button>'
            f'<button type="button" data-iv-filter="logo" aria-pressed="false">New Logo ({logo_count})</button>'
            f'<button type="button" data-iv-filter="shared" aria-pressed="false">Shared Emblems ({shared_count})</button>'
            '</div>'
            f'<div class="iv-cards">{"".join(iv_cards)}</div>'
            '</section>'
        )

    # Section 1: Where & When Cocoon uses each asset
    guide_cards = "".join(
        f'<article class="guide-card">'
        f'<div class="guide-head"><code>{html.escape(item["path"])}</code>'
        f'<span class="pill">{html.escape(item["screen"])}</span></div>'
        f'<div class="guide-size">{html.escape(item["size"])}</div>'
        f'<p>{html.escape(item["when"])}</p>'
        f'</article>'
        for item in ASSET_GUIDE
    )
    sec_guide = (
        '<section id="how-it-works">'
        '<h2>Where &amp; When Cocoon Shell Uses Each Asset</h2>'
        '<p class="lead">Every file in <code>laser-circuit-oled.zip</code> and <code>laser-circuit-light.zip</code> '
        'maps to a specific display surface or UI state on the dual-screen AYN Thor.</p>'
        f'<div class="guide-grid">{guide_cards}</div>'
        '</section>'
    )

    # Section 2: Game Display Showcase
    sec_showcase = ""
    if (QA_DIR / "game_showcase_oled.png").is_file():
        sec_showcase = (
            '<section id="showcase">'
            '<h2>Full-Screen Game Display Showcase (Simulated Composite)</h2>'
            '<p class="lead">Shows how <code>wallpapers/external.png</code>, <code>icon_overlays/default/mask.png</code>, '
            '<code>icon_overlays/default/overlay.png</code>, and cyan-to-magenta selection accents layer together when viewing '
            'a game inside Cocoon Shell. Click the image to zoom in and inspect status-bar corners and tile framing.</p>'
            '<figure class="showcase-card oled-surface">'
            + img_tag(
                "game_showcase_oled.png",
                "Simulated Cocoon Shell Game Showcase on AYN Thor top screen",
                "qa_captures/game_showcase_oled.png",
                f"{top_dim} RGB (Simulated Composite)",
                "Mockup demonstrating wallpapers/external.png + mathematical mask.png + generated overlay.png over sample game art, plus selection glow and simulated Android status bar.",
            )
            + '<figcaption>Layers used: <strong>Background</strong> (<code>wallpapers/external.png</code>) &rarr; '
            '<strong>Box Art</strong> clipped by <code>mask.png</code> &rarr; <strong>Frame</strong> (<code>overlay.png</code>) &rarr; '
            '<strong>UI Glow</strong> (<code>color_scheme</code> cyan/magenta gradients).</figcaption>'
            '</figure></section>'
        )

    # Section 3: Theme Picker Previews & Dual Wallpapers
    def wp_row(title: str, rel: str, when: str, dims: str, oled_stat: str, light_stat: str) -> str:
        return (
            f'<div class="pair-block">'
            f'<div class="pair-head"><h3>{html.escape(title)}</h3>'
            f'<span class="when-pill">{html.escape(when)}</span></div>'
            f'<div class="grid-2">'
            f'<figure class="card variant-oled oled-surface">'
            + img_tag(
                f"../build/laser-circuit-oled/{rel}",
                f"OLED {title}",
                f"laser-circuit-oled/{rel}",
                dims,
                when,
            )
            + f'<figcaption><span><strong>OLED</strong> &middot; <code>{html.escape(rel)}</code></span>'
            f'<span class="stat">{html.escape(oled_stat)}</span></figcaption>'
            f'</figure>'
            f'<figure class="card variant-light light-surface">'
            + img_tag(
                f"../build/laser-circuit-light/{rel}",
                f"Light {title}",
                f"laser-circuit-light/{rel}",
                dims,
                when,
            )
            + f'<figcaption><span><strong>Light</strong> &middot; <code>{html.escape(rel)}</code></span>'
            f'<span class="stat">{html.escape(light_stat)}</span></figcaption>'
            f'</figure></div></div>'
        )

    ext_o_stat = f'{top_dim} | {oled_wp.get("external", {}).get("pure_black_pct", "?")}% pure #000'
    ext_l_stat = f'{top_dim} | {light_wp.get("external", {}).get("near_white_pct", "?")}% near-white'
    main_o_stat = f'{bot_dim} | {oled_wp.get("main", {}).get("pure_black_pct", "?")}% pure #000'
    main_l_stat = f'{bot_dim} | {light_wp.get("main", {}).get("near_white_pct", "?")}% near-white'

    def vid_row(title: str, rel: str, when: str, dims: str) -> str:
        o_file = BUILD_ROOT / "laser-circuit-oled" / rel
        l_file = BUILD_ROOT / "laser-circuit-light" / rel
        if not (o_file.is_file() and l_file.is_file()):
            return ""
        o_mb = f"{o_file.stat().st_size / (1024 * 1024):.2f} MiB | 30 FPS H.264"
        l_mb = f"{l_file.stat().st_size / (1024 * 1024):.2f} MiB | 30 FPS H.264"
        return (
            f'<div class="pair-block">'
            f'<div class="pair-head"><h3>{html.escape(title)}</h3>'
            f'<span class="when-pill">{html.escape(when)}</span></div>'
            f'<div class="grid-2">'
            f'<figure class="card variant-oled oled-surface">'
            f'<video autoplay loop muted playsinline controls preload="metadata" style="width:100%;display:block;border-radius:6px" src="../build/laser-circuit-oled/{html.escape(rel)}"></video>'
            f'<figcaption><span><strong>OLED</strong> &middot; <code>{html.escape(rel)}</code></span>'
            f'<span class="stat">{html.escape(dims)} | {html.escape(o_mb)}</span></figcaption></figure>'
            f'<figure class="card variant-light light-surface">'
            f'<video autoplay loop muted playsinline controls preload="metadata" style="width:100%;display:block;border-radius:6px" src="../build/laser-circuit-light/{html.escape(rel)}"></video>'
            f'<figcaption><span><strong>Light</strong> &middot; <code>{html.escape(rel)}</code></span>'
            f'<span class="stat">{html.escape(dims)} | {html.escape(l_mb)}</span></figcaption></figure>'
            f'</div></div>'
        )

    sec_wallpapers = (
        '<section id="wallpapers">'
        '<h2>Theme Picker Previews &amp; Dual Wallpapers</h2>'
        + wp_row(
            "Theme Picker Preview",
            "preview.png",
            "Shown inside Cocoon's Theme Picker before applying",
            "1920x1080 RGB",
            "1920x1080 composite",
            "1920x1080 composite",
        )
        + vid_row(
            "Animated Top Screen Wallpaper (external.mp4)",
            "wallpapers/external.mp4",
            "Seamless 8.0s 30 FPS H.264 loop active on top display when no folder hero covers it",
            top_dim,
        )
        + vid_row(
            "Animated Bottom Screen Wallpaper (main.mp4)",
            "wallpapers/main.mp4",
            "Seamless 8.0s 30 FPS H.264 loop running behind grid & dock on bottom display",
            bot_dim,
        )
        + wp_row(
            "Top Screen Wallpaper (external.png)",
            "wallpapers/external.png",
            "Default backdrop on top 6.0\" 120Hz AMOLED screen (static fallback)",
            f"{top_dim} RGB",
            ext_o_stat,
            ext_l_stat,
        )
        + wp_row(
            "Bottom Screen Wallpaper (main.png)",
            "wallpapers/main.png",
            "Backdrop on bottom 3.92\" 60Hz screen behind grid & dock (static fallback)",
            f"{bot_dim} RGB",
            main_o_stat,
            main_l_stat,
        )
        + '</section>'
    )

    # Section 4: Game Tile Overlays & Mathematical Mask
    ov_usage = (
        "Drawn ON TOP of masked game box art across default and all 11 platform folders. "
        "Center 70% is mathematically guaranteed alpha=0 so artwork stays 100% unobstructed."
    )
    mask_usage = (
        "Shared 4x supersampled clipping stencil applied UNDER box art (white = visible art, "
        "transparent = rounded-corner cutout). Identical across both OLED and Light variants."
    )
    comp_usage = (
        "Live 2-layer preview: sample cover art clipped with mask.png, then overlaid with overlay.png."
    )
    sec_overlays = (
        '<section id="overlays">'
        '<h2>Game Tile Overlays &amp; Mathematical Mask (2-Layer Pipeline)</h2>'
        '<p class="lead">Cocoon renders every game tile in two steps: '
        '<strong>Layer 1</strong> clips the game cover art using <code>mask.png</code>; '
        '<strong>Layer 2</strong> draws <code>overlay.png</code> over the edges. '
        f'Both standalone modular packs include <strong>{oled_ov.get("badged_platforms", len(all_plat_ids))}</strong> '
        f'per-platform chamfered corner-badge overlays (no shadowing <code>default/</code> folder) with verified '
        f'center 70% max alpha = <code>{oled_ov.get("center_70_max_alpha", 0)}</code> / '
        f'<code>{light_ov.get("center_70_max_alpha", 0)}</code>.</p>'
        '<div class="overlay-grid">'
        '<figure class="card variant-oled">'
        '<div class="alpha-box">'
        + img_tag(
            "base_overlay_oled.png",
            "OLED icon overlay base frame",
            "qa_captures/base_overlay_oled.png",
            f"512x512 RGBA | coverage {oled_ov.get('coverage_pct', '?')}%",
            ov_usage,
            alpha=True,
        )
        + '</div><figcaption><strong>OLED overlay.png</strong><span class="stat">Transparent border frame</span></figcaption></figure>'
        '<figure class="card variant-oled oled-surface">'
        + img_tag(
            "overlay_preview_oled.png",
            "OLED overlay composite on sample game art",
            "qa_captures/overlay_preview_oled.png",
            "512x512 Composite",
            comp_usage,
        )
        + '<figcaption><strong>OLED Composite</strong><span class="stat">Cover x mask + overlay</span></figcaption></figure>'
        '<figure class="card">'
        '<div class="alpha-box">'
        + img_tag(
            "canonical_mask.png",
            "Shared mathematical mask.png",
            "qa_captures/canonical_mask.png (shared)",
            "512x512 RGBA | inset 26px, radius 56px",
            mask_usage,
            alpha=True,
        )
        + '</div><figcaption><strong>Shared mask.png</strong><span class="stat">White = visible box art</span></figcaption></figure>'
        '<figure class="card variant-light">'
        '<div class="alpha-box">'
        + img_tag(
            "base_overlay_light.png",
            "Light icon overlay base frame",
            "qa_captures/base_overlay_light.png",
            f"512x512 RGBA | coverage {light_ov.get('coverage_pct', '?')}%",
            ov_usage,
            alpha=True,
        )
        + '</div><figcaption><strong>Light overlay.png</strong><span class="stat">Transparent border frame</span></figcaption></figure>'
        '<figure class="card variant-light light-surface">'
        + img_tag(
            "overlay_preview_light.png",
            "Light overlay composite on sample game art",
            "qa_captures/overlay_preview_light.png",
            "512x512 Composite",
            comp_usage,
        )
        + '<figcaption><strong>Light Composite</strong><span class="stat">Cover x mask + overlay</span></figcaption></figure>'
        '</div>'
        + (
            '<div style="margin-top:16px">'
            '<div class="pair-head"><h3>Per-Platform Top-Right System Badges (12-Platform Sample)</h3>'
            '<span class="when-pill">Stamped onto all 60 platform/alias overlays; default stays badge-free</span></div>'
            '<figure class="card">'
            + img_tag(
                "qa_collage_overlay_badges.png",
                "Per-platform top-right badge overlays OLED vs Light",
                "qa_captures/qa_collage_overlay_badges.png",
                "12-platform OLED vs Light sample",
                "Shows how every platform's overlay.png adds a chamfered Laser Circuit top-right badge (GBA, SNES, N64, PS2, etc.) on top of the neon rounded border frame.",
            )
            + '</figure></div>'
            if (QA_DIR / "qa_collage_overlay_badges.png").is_file()
            else ""
        )
        + '</section>'
    )

    def render_folder_section(
        sec_id: str,
        heading: str,
        lead: str,
        entries: list[tuple[str, str]],
        enable_icon_switch: bool = False,
    ) -> str:
        cards = []
        for fid, rel in entries:
            nice = FOLDER_LABELS.get(fid, fid.replace("_", " ").title())
            hero_use = f"Full-screen top-display banner shown when highlighting or entering '{nice}', overriding wallpapers/external.png."
            icon_use = f"Transparent folder emblem shown on the bottom screen's Smart Folders grid/shelf for '{nice}'."
            logo_use = f"Transparent stylized wordmark layered over hero.png on the top screen for '{nice}'."
            search_attr = f' data-search="{html.escape((fid + " " + nice).lower())}"' if enable_icon_switch else ""

            if enable_icon_switch and has_iv:
                o_hw, o_lg, o_orig, _, _ = _resolve_icon_sources(fid, "oled")
                l_hw, l_lg, l_orig, _, _ = _resolve_icon_sources(fid, "light")
                o_icon_src = o_hw
                l_icon_src = l_hw
                o_icon_attrs = (
                    f'data-icon-switch="1" data-hw-src="{html.escape(o_hw)}" '
                    f'data-logo-src="{html.escape(o_lg)}" data-orig-src="{html.escape(o_orig)}"'
                )
                l_icon_attrs = (
                    f'data-icon-switch="1" data-hw-src="{html.escape(l_hw)}" '
                    f'data-logo-src="{html.escape(l_lg)}" data-orig-src="{html.escape(l_orig)}"'
                )
            else:
                o_icon_src = f"../build/laser-circuit-oled/{rel}/icon.png"
                l_icon_src = f"../build/laser-circuit-light/{rel}/icon.png"
                o_icon_attrs = ""
                l_icon_attrs = ""

            cards.append(
                f'<article class="folder-card"{search_attr}>'
                f'<div class="folder-head"><h3>{html.escape(nice)}</h3><code>{html.escape(rel)}/</code></div>'
                f'<div class="grid-2">'
                # OLED panel
                f'<div class="variant-panel variant-oled oled-surface">'
                f'<div class="asset-slot">'
                f'<span class="slot-lbl">OLED &middot; Top Screen Full-Screen Hero &mdash; {top_dim}</span>'
                + img_tag(f"../build/laser-circuit-oled/{rel}/hero.png", f"{nice} OLED hero", f"laser-circuit-oled/{rel}/hero.png", f"{top_dim} RGB", hero_use)
                + '</div>'
                f'<div class="sub-grid">'
                f'<div class="asset-slot">'
                f'<span class="slot-lbl">Bottom Grid Icon &mdash; 512x512</span>'
                f'<div class="alpha-box icon-box">'
                + img_tag(o_icon_src, f"{nice} OLED icon", f"laser-circuit-oled/{rel}/icon.png", "512x512 RGBA", icon_use, alpha=True, extra_attrs=o_icon_attrs)
                + '</div></div>'
                f'<div class="asset-slot">'
                f'<span class="slot-lbl">Top Title Wordmark &mdash; 1024x256</span>'
                f'<div class="alpha-box logo-box">'
                + img_tag(f"../build/laser-circuit-oled/{rel}/logo.png", f"{nice} OLED logo", f"laser-circuit-oled/{rel}/logo.png", "1024x256 RGBA", logo_use, alpha=True)
                + '</div></div></div></div>'
                # Light panel
                f'<div class="variant-panel variant-light light-surface">'
                f'<div class="asset-slot">'
                f'<span class="slot-lbl">Light &middot; Top Screen Full-Screen Hero &mdash; {top_dim}</span>'
                + img_tag(f"../build/laser-circuit-light/{rel}/hero.png", f"{nice} Light hero", f"laser-circuit-light/{rel}/hero.png", f"{top_dim} RGB", hero_use)
                + '</div>'
                f'<div class="sub-grid">'
                f'<div class="asset-slot">'
                f'<span class="slot-lbl">Bottom Grid Icon &mdash; 512x512</span>'
                f'<div class="alpha-box icon-box">'
                + img_tag(l_icon_src, f"{nice} Light icon", f"laser-circuit-light/{rel}/icon.png", "512x512 RGBA", icon_use, alpha=True, extra_attrs=l_icon_attrs)
                + '</div></div>'
                f'<div class="asset-slot">'
                f'<span class="slot-lbl">Top Title Wordmark &mdash; 1024x256</span>'
                f'<div class="alpha-box logo-box">'
                + img_tag(f"../build/laser-circuit-light/{rel}/logo.png", f"{nice} Light logo", f"laser-circuit-light/{rel}/logo.png", "1024x256 RGBA", logo_use, alpha=True)
                + '</div></div></div></div>'
                f'</div></article>'
            )
        return f'<section id="{sec_id}"><h2>{html.escape(heading)}</h2><p class="lead">{html.escape(lead)}</p>{"".join(cards)}</section>'

    # Cocoon Pods section
    sec_pods = ""
    if pods_present:
        pod_cards = []
        for pid in pods_present:
            nice, desc = POD_LABELS.get(pid, (pid.title(), "Cocoon Pod tile"))
            hero_use = f"Border-locked hero banner for {nice} ({top_dim})."
            icon_use = f"Transparent Pod icon for {nice} (512x512 RGBA)."
            logo_use = f"Name-only stylized wordmark logo for {nice} (1024x256 RGBA)."
            pod_cards.append(
                f'<article class="folder-card">'
                f'<div class="folder-head"><h3>{html.escape(nice)}</h3>'
                f'<span class="when-pill">{html.escape(desc)}</span>'
                f'<code>pods/*/{html.escape(pid)}/</code></div>'
                f'<div class="grid-2">'
                f'<div class="variant-panel variant-oled oled-surface">'
                f'<div class="asset-slot"><span class="slot-lbl">OLED &middot; Top Screen Hero &mdash; {top_dim}</span>'
                + img_tag(f"../build/pods/laser-circuit-oled/{pid}/hero.png", f"{nice} OLED hero", f"pods/oled/{pid}/hero.png", f"{top_dim} RGB", hero_use)
                + '</div><div class="sub-grid">'
                f'<div class="asset-slot"><span class="slot-lbl">Icon</span><div class="alpha-box icon-box">'
                + img_tag(f"../build/pods/laser-circuit-oled/{pid}/icon.png", f"{nice} OLED icon", f"pods/oled/{pid}/icon.png", "512x512 RGBA", icon_use, alpha=True)
                + '</div></div><div class="asset-slot"><span class="slot-lbl">Wordmark Logo</span><div class="alpha-box logo-box">'
                + img_tag(f"../build/pods/laser-circuit-oled/{pid}/logo.png", f"{nice} OLED logo", f"pods/oled/{pid}/logo.png", "1024x256 RGBA", logo_use, alpha=True)
                + '</div></div></div></div>'
                f'<div class="variant-panel variant-light light-surface">'
                f'<div class="asset-slot"><span class="slot-lbl">Light &middot; Top Screen Hero &mdash; {top_dim}</span>'
                + img_tag(f"../build/pods/laser-circuit-light/{pid}/hero.png", f"{nice} Light hero", f"pods/light/{pid}/hero.png", f"{top_dim} RGB", hero_use)
                + '</div><div class="sub-grid">'
                f'<div class="asset-slot"><span class="slot-lbl">Icon</span><div class="alpha-box icon-box">'
                + img_tag(f"../build/pods/laser-circuit-light/{pid}/icon.png", f"{nice} Light icon", f"pods/light/{pid}/icon.png", "512x512 RGBA", icon_use, alpha=True)
                + '</div></div><div class="asset-slot"><span class="slot-lbl">Wordmark Logo</span><div class="alpha-box logo-box">'
                + img_tag(f"../build/pods/laser-circuit-light/{pid}/logo.png", f"{nice} Light logo", f"pods/light/{pid}/logo.png", "1024x256 RGBA", logo_use, alpha=True)
                + '</div></div></div></div></div></article>'
            )
        sec_pods = (
            '<section id="pods">'
            f'<h2>Cocoon Pod Assets ({len(pods_present)} Pods)</h2>'
            '<p class="lead">Manual extras packaged in <code>extras/laser-circuit-pod-icons-and-heroes.zip</code> '
            'and staged on the Thor in <code>/sdcard/Download/LaserCircuitPods/</code>. Apply via <strong>Y / Edit</strong> on each Pod tile.</p>'
            + "".join(pod_cards)
            + '</section>'
        )

    sec_builtins = render_folder_section(
        "builtins",
        f"Built-in Smart Folders ({len(builtins)})",
        "Auto-grouped game collections provided by Cocoon Shell. Each includes a top-screen hero banner, bottom-screen folder icon, and transparent title logo.",
        [(fid, f"smart_folders/{fid}") for fid in builtins],
    )
    sec_fav_alts = ""
    if alts_present:
        alt_cards = []
        for aid, label, desc in alts_present:
            cmd = f".venv/bin/python scripts/select_favorites.py {aid}"
            hero_use = f"Favorites alternative '{label}' — full-screen top-display hero banner ({top_dim})."
            icon_use = f"Favorites alternative '{label}' — bottom grid folder emblem (512x512 RGBA)."
            logo_use = f"Favorites alternative '{label}' — top-display wordmark overlay (1024x256 RGBA)."
            alt_cards.append(
                f'<article class="folder-card">'
                f'<div class="folder-head"><h3>{html.escape(label)}</h3>'
                f'<span class="when-pill">{html.escape(desc)}</span>'
                f'<code>{html.escape(cmd)}</code></div>'
                f'<div class="grid-2">'
                f'<div class="variant-panel variant-oled oled-surface">'
                f'<div class="asset-slot"><span class="slot-lbl">OLED &middot; Top Screen Hero &mdash; {top_dim}</span>'
                + img_tag(f"favorites_alternatives/{aid}/oled/hero.png", f"{label} OLED hero", f"favorites_alternatives/{aid}/oled/hero.png", f"{top_dim} RGB", hero_use)
                + '</div><div class="sub-grid">'
                f'<div class="asset-slot"><span class="slot-lbl">Icon</span><div class="alpha-box icon-box">'
                + img_tag(f"favorites_alternatives/{aid}/oled/icon.png", f"{label} OLED icon", f"favorites_alternatives/{aid}/oled/icon.png", "512x512 RGBA", icon_use, alpha=True)
                + '</div></div><div class="asset-slot"><span class="slot-lbl">Logo</span><div class="alpha-box logo-box">'
                + img_tag(f"favorites_alternatives/{aid}/oled/logo.png", f"{label} OLED logo", f"favorites_alternatives/{aid}/oled/logo.png", "1024x256 RGBA", logo_use, alpha=True)
                + '</div></div></div></div>'
                f'<div class="variant-panel variant-light light-surface">'
                f'<div class="asset-slot"><span class="slot-lbl">Light &middot; Top Screen Hero &mdash; {top_dim}</span>'
                + img_tag(f"favorites_alternatives/{aid}/light/hero.png", f"{label} Light hero", f"favorites_alternatives/{aid}/light/hero.png", f"{top_dim} RGB", hero_use)
                + '</div><div class="sub-grid">'
                f'<div class="asset-slot"><span class="slot-lbl">Icon</span><div class="alpha-box icon-box">'
                + img_tag(f"favorites_alternatives/{aid}/light/icon.png", f"{label} Light icon", f"favorites_alternatives/{aid}/light/icon.png", "512x512 RGBA", icon_use, alpha=True)
                + '</div></div><div class="asset-slot"><span class="slot-lbl">Logo</span><div class="alpha-box logo-box">'
                + img_tag(f"favorites_alternatives/{aid}/light/logo.png", f"{label} Light logo", f"favorites_alternatives/{aid}/light/logo.png", "1024x256 RGBA", logo_use, alpha=True)
                + '</div></div></div></div></div></article>'
            )
        sec_fav_alts = (
            '<section id="favorites-alts">'
            f'<h2>Favorites Folder Alternatives ({len(alts_present)} Options)</h2>'
            '<p class="lead">Compare all Favorites designs side-by-side in OLED and Light. Run the command shown on any card to swap it into both themes, rebuild <code>preview.png</code>, and repackage both <code>.zip</code> bundles instantly.</p>'
            + "".join(alt_cards)
            + '</section>'
        )

    sec_platforms = render_folder_section(
        "platforms",
        f"Platform Smart Folders ({len(all_plat_ids)})",
        "Per-system folders mapped by official Cocoon platform ID under smart_folders/by_platform/{id}/. Use the Icon Pack toggle in the top toolbar to swap all platform grid icons live between Hardware, Logo, and Original v1.3.",
        [(pid, f"smart_folders/by_platform/{pid}") for pid in all_plat_ids],
        enable_icon_switch=True,
    )

    sfx_preview = ("navigate", "select", "back", "folder_open", "launch", "error", "screen_swap", "retroachievements")
    sec_audio = ""
    if (BUILD_ROOT / "laser-circuit-oled" / "music" / "track.mp3").is_file():
        sfx_rows = "".join(
            f'<div class="audio-row"><code>{html.escape(sn)}.wav</code>'
            f'<audio controls preload="none" src="../build/laser-circuit-oled/sounds/{sn}.wav"></audio>'
            f'<audio controls preload="none" src="../build/laser-circuit-light/sounds/{sn}.wav"></audio></div>'
            for sn in sfx_preview
            if (BUILD_ROOT / "laser-circuit-oled" / "sounds" / f"{sn}.wav").is_file()
        )
        sec_audio = (
            '<section id="audio">'
            '<h2>Sci-Fi Industrial Audio &amp; Sound Effects</h2>'
            '<p class="lead">Custom instrumental menu music generated with Google Lyria plus 22 industrial laser/machinery WAV SFX per variant (OLED deeper sub-heavy tuning, Light crisper titanium-glass harmonics).</p>'
            '<div class="grid-2">'
            '<div class="card variant-oled oled-surface"><h3>OLED Music (<code>music/track.mp3</code>)</h3>'
            '<audio controls preload="none" style="width:100%;margin-top:8px" src="../build/laser-circuit-oled/music/track.mp3"></audio></div>'
            '<div class="card variant-light light-surface"><h3>Light Music (<code>music/track.mp3</code>)</h3>'
            '<audio controls preload="none" style="width:100%;margin-top:8px" src="../build/laser-circuit-light/music/track.mp3"></audio></div>'
            '</div>'
            '<div class="audio-table"><div class="audio-row audio-hdr"><span>Effect</span><span>OLED</span><span>Light</span></div>'
            f'{sfx_rows}</div></section>'
        )

    sec_device = ""
    if device_shots:
        d_imgs = "".join(
            f'<figure class="card">'
            + img_tag(
                name,
                name,
                f"qa_captures/{name}",
                "Live Device Capture",
                "Real ADB screencap captured from the physical AYN Thor dual-screen display.",
            )
            + f'<figcaption><code>{html.escape(name)}</code></figcaption></figure>'
            for name in device_shots
        )
        sec_device = f'<section id="device"><h2>Live AYN Thor Screenshots</h2><div class="grid-2">{d_imgs}</div></section>'

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Laser Circuit — Interactive QA Gallery &amp; Asset Guide</title>
<style>
  :root {{
    --bg: #0a0e16;
    --surface: #121926;
    --surface-2: #182132;
    --fg: #e5e7eb;
    --muted: #94a3b8;
    --border: #243247;
    --cyan: #00f0ff;
    --magenta: #ff00aa;
    --alpha-bg: repeating-conic-gradient(#334155 0% 25%, #1e293b 0% 50%) 50% / 16px 16px;
  }}
  * {{ box-sizing: border-box; }}
  html {{ scroll-behavior: smooth; scroll-padding-top: 108px; }}
  body {{
    margin: 0;
    background: var(--bg);
    color: var(--fg);
    font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    line-height: 1.45;
  }}
  code {{
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 0.88em;
    background: rgba(148, 163, 184, 0.14);
    padding: 1px 5px;
    border-radius: 4px;
  }}
  .toolbar {{
    position: sticky;
    top: 0;
    z-index: 40;
    background: rgba(10, 14, 22, 0.92);
    backdrop-filter: blur(12px);
    border-bottom: 1px solid var(--border);
    padding: 10px 20px;
  }}
  .toolbar-top {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    max-width: 1520px;
    margin: 0 auto;
  }}
  .brand {{
    display: flex;
    align-items: center;
    gap: 10px;
  }}
  .brand-dot {{
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: linear-gradient(135deg, var(--cyan), var(--magenta));
    box-shadow: 0 0 10px var(--cyan);
  }}
  .brand h1 {{
    margin: 0;
    font-size: 16px;
    font-weight: 700;
    letter-spacing: 0.02em;
  }}
  .controls {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 12px;
  }}
  .btn-group {{
    display: inline-flex;
    align-items: center;
    gap: 2px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 2px;
  }}
  .group-lbl {{
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--muted);
    padding: 0 6px;
  }}
  .btn-group button {{
    border: 0;
    background: transparent;
    color: var(--muted);
    font-size: 12px;
    font-weight: 600;
    padding: 5px 9px;
    border-radius: 6px;
    cursor: pointer;
    transition: background 0.15s, color 0.15s;
  }}
  .btn-group button:hover {{ color: var(--fg); }}
  .btn-group button[aria-pressed="true"] {{
    background: linear-gradient(90deg, rgba(0,240,255,0.22), rgba(255,0,170,0.22));
    color: #fff;
    box-shadow: inset 0 0 0 1px rgba(0,240,255,0.45);
  }}
  .search-input {{
    background: var(--surface);
    color: var(--fg);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 5px 10px;
    font-size: 12px;
    width: 175px;
    outline: none;
  }}
  .search-input:focus {{ border-color: var(--cyan); }}
  .filter-bar {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin: 0 0 14px;
  }}
  .filter-bar button {{
    border: 1px solid var(--border);
    background: var(--surface);
    color: var(--muted);
    font-size: 12px;
    font-weight: 600;
    padding: 5px 12px;
    border-radius: 999px;
    cursor: pointer;
  }}
  .filter-bar button[aria-pressed="true"] {{
    background: linear-gradient(90deg, rgba(0,240,255,0.2), rgba(255,0,170,0.2));
    color: #fff;
    border-color: var(--cyan);
  }}
  .iv-cards {{
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(390px, 1fr));
    gap: 12px;
  }}
  .iv-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 10px;
  }}
  .iv-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    margin-bottom: 8px;
    font-size: 13px;
  }}
  .iv-head code {{ color: var(--muted); font-size: 11px; }}
  .iv-badge {{
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    padding: 2px 7px;
    border-radius: 999px;
    white-space: nowrap;
  }}
  .badge-hw {{ background: rgba(0, 240, 255, 0.14); color: #67e8f9; border: 1px solid rgba(0, 240, 255, 0.4); }}
  .badge-logo {{ background: rgba(255, 0, 170, 0.14); color: #f9a8d4; border: 1px solid rgba(255, 0, 170, 0.4); }}
  .badge-both {{ background: rgba(255, 107, 0, 0.16); color: #fdba74; border: 1px solid rgba(255, 107, 0, 0.45); }}
  .badge-shared {{ background: rgba(148, 163, 184, 0.14); color: #cbd5e1; border: 1px solid rgba(148, 163, 184, 0.35); }}
  .iv-grid {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 6px;
  }}
  body[data-view="oled"] .iv-grid,
  body[data-view="light"] .iv-grid {{ grid-template-columns: repeat(2, 1fr); }}
  .iv-cell {{
    border-radius: 8px;
    padding: 5px;
    border: 1px solid var(--border);
  }}
  .iv-lbl {{
    display: block;
    font-size: 10px;
    font-weight: 600;
    color: var(--muted);
    text-align: center;
    margin-bottom: 4px;
  }}
  .light-surface .iv-lbl {{ color: #475569; }}
  .iv-box {{ height: 76px; padding: 3px; }}
  .iv-box img {{ width: 100%; height: 100%; object-fit: contain; }}
  .is-hidden {{ display: none !important; }}
  nav.jump {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    max-width: 1520px;
    margin: 8px auto 0;
  }}
  nav.jump a {{
    font-size: 12px;
    color: var(--muted);
    text-decoration: none;
    padding: 3px 9px;
    border-radius: 999px;
    border: 1px solid var(--border);
    background: var(--surface);
  }}
  nav.jump a:hover {{
    color: #fff;
    border-color: var(--cyan);
  }}
  main {{
    max-width: 1520px;
    margin: 0 auto;
    padding: 22px 20px 60px;
  }}
  .meta-bar {{
    font-size: 13px;
    color: var(--muted);
    margin: 0 0 18px;
  }}
  section {{
    margin-bottom: 42px;
    content-visibility: auto;
    contain-intrinsic-size: auto 600px;
  }}
  h2 {{
    margin: 0 0 8px;
    font-size: 20px;
    padding-bottom: 8px;
    border-bottom: 1px solid var(--border);
  }}
  h3 {{ margin: 0; font-size: 15px; color: #f8fafc; }}
  .lead {{
    margin: 0 0 16px;
    color: var(--muted);
    font-size: 14px;
    max-width: 960px;
  }}
  .guide-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
    gap: 12px;
  }}
  .guide-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 13px 14px;
  }}
  .guide-head {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 6px;
    margin-bottom: 4px;
  }}
  .guide-head code {{
    color: var(--cyan);
    font-size: 12px;
    background: rgba(0, 240, 255, 0.08);
  }}
  .pill {{
    font-size: 11px;
    font-weight: 600;
    padding: 2px 7px;
    border-radius: 999px;
    background: rgba(255, 0, 170, 0.14);
    color: #f9a8d4;
    border: 1px solid rgba(255, 0, 170, 0.35);
    white-space: nowrap;
  }}
  .guide-size {{
    font-size: 11px;
    color: var(--muted);
    margin-bottom: 6px;
  }}
  .guide-card p {{ margin: 0; font-size: 13px; color: #cbd5e1; }}
  .showcase-card {{
    margin: 0;
    padding: 12px;
    border-radius: 12px;
    border: 1px solid var(--border);
  }}
  .showcase-card img {{
    width: 100%;
    height: auto;
    border-radius: 8px;
    display: block;
  }}
  .showcase-card figcaption {{
    margin-top: 10px;
    font-size: 13px;
    color: var(--muted);
  }}
  .pair-block {{ margin-bottom: 24px; }}
  .pair-head {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
    margin-bottom: 8px;
  }}
  .when-pill {{
    font-size: 12px;
    color: #cbd5e1;
    background: var(--surface-2);
    border: 1px solid var(--border);
    padding: 2px 9px;
    border-radius: 999px;
  }}
  .grid-2 {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 14px;
  }}
  body[data-view="oled"] .grid-2 {{ grid-template-columns: 1fr; }}
  body[data-view="light"] .grid-2 {{ grid-template-columns: 1fr; }}
  body[data-view="oled"] .variant-light {{ display: none !important; }}
  body[data-view="light"] .variant-oled {{ display: none !important; }}

  .card, .variant-panel {{
    margin: 0;
    padding: 11px;
    border-radius: 12px;
    border: 1px solid var(--border);
    background: var(--surface);
  }}
  .oled-surface {{ background: #000; color: #e5e7eb; }}
  .light-surface {{ background: #f8f9fa; color: #0f172a; border-color: #cbd5e1; }}
  .light-surface code {{ background: rgba(15, 23, 42, 0.08); color: #0f172a; }}
  .light-surface .stat, .light-surface .slot-lbl {{ color: #475569; }}

  .card img, .variant-panel img {{
    width: 100%;
    height: auto;
    display: block;
    border-radius: 6px;
  }}
  figcaption {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 6px;
    margin-top: 8px;
    font-size: 12px;
  }}
  .stat {{ font-size: 11px; color: var(--muted); }}
  .overlay-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 14px;
  }}
  .alpha-box {{
    border-radius: 8px;
    padding: 6px;
    background: var(--alpha-bg);
    border: 1px solid rgba(148, 163, 184, 0.25);
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  .alpha-box img {{ width: 100%; height: auto; object-fit: contain; }}
  body[data-alpha-bg="theme"] {{ --alpha-bg: repeating-conic-gradient(#334155 0% 25%, #1e293b 0% 50%) 50% / 16px 16px; }}
  body[data-alpha-bg="theme"] .oled-surface,
  body[data-alpha-bg="theme"] .variant-oled {{ --alpha-bg: #000000; }}
  body[data-alpha-bg="theme"] .light-surface,
  body[data-alpha-bg="theme"] .variant-light {{ --alpha-bg: #f8f9fa; }}
  body[data-alpha-bg="checker"] {{ --alpha-bg: repeating-conic-gradient(#334155 0% 25%, #1e293b 0% 50%) 50% / 16px 16px; }}
  body[data-alpha-bg="black"] {{ --alpha-bg: #000000; }}
  body[data-alpha-bg="white"] {{ --alpha-bg: #f8f9fa; }}
  body[data-alpha-bg="slate"] {{ --alpha-bg: #475569; }}

  .folder-card {{ margin-bottom: 24px; }}
  .folder-head {{
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 10px;
    margin-bottom: 8px;
  }}
  .folder-head code {{ color: var(--muted); }}
  .asset-slot {{ margin-bottom: 10px; }}
  .asset-slot:last-child {{ margin-bottom: 0; }}
  .slot-lbl {{
    display: block;
    font-size: 11px;
    color: var(--muted);
    margin-bottom: 5px;
    font-weight: 600;
  }}
  .sub-grid {{
    display: grid;
    grid-template-columns: 110px 1fr;
    gap: 10px;
    align-items: start;
  }}
  .icon-box {{ height: 98px; }}
  .icon-box img {{ width: 100%; height: 100%; object-fit: contain; }}
  .logo-box {{ height: 98px; }}
  .logo-box img {{ max-width: 100%; max-height: 100%; width: auto; height: auto; object-fit: contain; }}

  .zoomable {{ cursor: zoom-in; }}
  dialog#lightbox {{
    max-width: min(94vw, 1480px);
    max-height: 92vh;
    width: auto;
    padding: 0;
    border: 1px solid var(--border);
    border-radius: 14px;
    background: #0d131f;
    color: var(--fg);
    box-shadow: 0 24px 80px rgba(0, 0, 0, 0.72);
  }}
  dialog#lightbox::backdrop {{
    background: rgba(2, 6, 12, 0.84);
    backdrop-filter: blur(4px);
  }}
  .lb-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    padding: 12px 16px;
    border-bottom: 1px solid var(--border);
  }}
  .lb-title {{ font-size: 13px; }}
  .lb-dims {{ font-size: 12px; color: var(--muted); margin-left: 8px; }}
  #lb-close {{
    border: 1px solid var(--border);
    background: var(--surface-2);
    color: var(--fg);
    padding: 5px 12px;
    border-radius: 7px;
    cursor: pointer;
    font-weight: 600;
  }}
  #lb-close:hover {{ border-color: var(--cyan); }}
  .lb-stage {{
    padding: 14px;
    display: flex;
    align-items: center;
    justify-content: center;
    background: #05080f;
  }}
  .lb-stage.is-alpha {{ background: var(--alpha-bg); }}
  #lb-img {{
    max-width: min(90vw, 1420px);
    max-height: 70vh;
    object-fit: contain;
    display: block;
    border-radius: 6px;
  }}
  .lb-foot {{
    padding: 12px 16px;
    border-top: 1px solid var(--border);
    font-size: 13px;
    color: #cbd5e1;
  }}
  .audio-table {{
    margin-top: 14px;
    border: 1px solid var(--border);
    border-radius: 10px;
    background: var(--surface);
    overflow: hidden;
  }}
  .audio-row {{
    display: grid;
    grid-template-columns: 180px 1fr 1fr;
    gap: 12px;
    align-items: center;
    padding: 8px 12px;
    border-top: 1px solid var(--border);
  }}
  .audio-row audio {{ width: 100%; height: 32px; }}
  .audio-hdr {{
    border-top: 0;
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--muted);
    background: var(--surface-2);
  }}
  @media (max-width: 860px) {{
    .grid-2 {{ grid-template-columns: 1fr; }}
    .sub-grid {{ grid-template-columns: 88px 1fr; }}
    .icon-box, .logo-box {{ height: 80px; }}
  }}
</style>
</head>
<body data-view="both" data-alpha-bg="theme">
  <header class="toolbar">
    <div class="toolbar-top">
      <div class="brand">
        <span class="brand-dot" aria-hidden="true"></span>
        <h1>Laser Circuit &mdash; Visual QA Gallery &amp; Asset Guide</h1>
      </div>
      <div class="controls">
        <div class="btn-group" role="group" aria-label="Theme variant view">
          <span class="group-lbl">View</span>
          <button type="button" data-set-view="both" aria-pressed="true">Side-by-Side</button>
          <button type="button" data-set-view="oled" aria-pressed="false">OLED Only</button>
          <button type="button" data-set-view="light" aria-pressed="false">Light Only</button>
        </div>
        <div class="btn-group" role="group" aria-label="Folder icon edition">
          <span class="group-lbl">Icon Pack</span>
          <button type="button" data-set-pack="hw" aria-pressed="true">Hardware</button>
          <button type="button" data-set-pack="logo" aria-pressed="false">Logo</button>
          <button type="button" data-set-pack="orig" aria-pressed="false">Original v1.3</button>
        </div>
        <div class="btn-group" role="group" aria-label="Transparent PNG backdrop">
          <span class="group-lbl">Alpha BG</span>
          <button type="button" data-set-alpha="theme" aria-pressed="true">Match Theme</button>
          <button type="button" data-set-alpha="checker" aria-pressed="false">Checker</button>
          <button type="button" data-set-alpha="black" aria-pressed="false">#000</button>
          <button type="button" data-set-alpha="white" aria-pressed="false">#F8F9FA</button>
          <button type="button" data-set-alpha="slate" aria-pressed="false">Slate</button>
        </div>
        <input class="search-input" type="search" id="quick-filter" placeholder="Filter platforms..." aria-label="Filter platforms">
      </div>
    </div>
    <nav class="jump" aria-label="Section navigation">{nav_html}</nav>
  </header>

  <main>
    <p class="meta-bar">
      Top Screen: <strong>{top_dim}</strong> (6.0&quot; 120Hz AMOLED) &middot;
      Bottom Screen: <strong>{bot_dim}</strong> (3.92&quot; 60Hz AMOLED) &middot;
      Built-in Folders: <strong>{len(builtins)}</strong> &middot;
      Platforms: <strong>{len(platforms)}</strong> &middot;
      Overlay Center 70% Max Alpha: <strong>{oled_ov.get("center_70_max_alpha", 0)}</strong> (OLED) /
      <strong>{light_ov.get("center_70_max_alpha", 0)}</strong> (Light) &middot;
      <em>Click any image to zoom in.</em>
    </p>

    {sec_icon_variants}
    {sec_guide}
    {sec_showcase}
    {sec_pods}
    {sec_fav_alts}
    {sec_wallpapers}
    {sec_overlays}
    {sec_audio}
    {sec_builtins}
    {sec_platforms}
    {sec_device}
  </main>

  <dialog id="lightbox" aria-labelledby="lb-path">
    <div class="lb-head">
      <div class="lb-title"><code id="lb-path"></code><span class="lb-dims" id="lb-dims"></span></div>
      <button type="button" id="lb-close" autofocus>Close (Esc)</button>
    </div>
    <div class="lb-stage" id="lb-stage"><img id="lb-img" alt=""></div>
    <div class="lb-foot" id="lb-usage"></div>
  </dialog>

  <script>
    (() => {{
      const body = document.body;
      const viewBtns = document.querySelectorAll('[data-set-view]');
      const packBtns = document.querySelectorAll('[data-set-pack]');
      const alphaBtns = document.querySelectorAll('[data-set-alpha]');
      const ivFilterBtns = document.querySelectorAll('[data-iv-filter]');
      const searchInput = document.getElementById('quick-filter');
      const switchableIcons = document.querySelectorAll('img[data-icon-switch="1"]');
      const ivCards = document.querySelectorAll('.iv-card');
      const platCards = document.querySelectorAll('#platforms .folder-card');
      let currentIvFilter = 'all';

      viewBtns.forEach(btn => btn.addEventListener('click', () => {{
        const val = btn.dataset.setView;
        body.dataset.view = val;
        viewBtns.forEach(b => b.setAttribute('aria-pressed', String(b === btn)));
      }}));

      packBtns.forEach(btn => btn.addEventListener('click', () => {{
        const pack = btn.dataset.setPack;
        const key = pack === 'hw' ? 'hwSrc' : (pack === 'logo' ? 'logoSrc' : 'origSrc');
        switchableIcons.forEach(img => {{
          const next = img.dataset[key];
          if (next) img.src = next;
        }});
        packBtns.forEach(b => b.setAttribute('aria-pressed', String(b === btn)));
      }}));

      alphaBtns.forEach(btn => btn.addEventListener('click', () => {{
        const val = btn.dataset.setAlpha;
        body.dataset.alphaBg = val;
        alphaBtns.forEach(b => b.setAttribute('aria-pressed', String(b === btn)));
      }}));

      function applyFilters() {{
        const q = (searchInput ? searchInput.value : '').trim().toLowerCase();
        ivCards.forEach(card => {{
          const matchesKind =
            currentIvFilter === 'all' ||
            (currentIvFilter === 'hw' && card.dataset.hasHw === '1') ||
            (currentIvFilter === 'logo' && card.dataset.hasLogo === '1') ||
            (currentIvFilter === 'shared' && card.dataset.hasHw === '0' && card.dataset.hasLogo === '0');
          const matchesQuery = !q || (card.dataset.search || '').includes(q);
          card.classList.toggle('is-hidden', !(matchesKind && matchesQuery));
        }});
        platCards.forEach(card => {{
          const matchesQuery = !q || (card.dataset.search || '').includes(q);
          card.classList.toggle('is-hidden', !matchesQuery);
        }});
      }}

      ivFilterBtns.forEach(btn => btn.addEventListener('click', () => {{
        currentIvFilter = btn.dataset.ivFilter || 'all';
        ivFilterBtns.forEach(b => b.setAttribute('aria-pressed', String(b === btn)));
        applyFilters();
      }}));

      if (searchInput) searchInput.addEventListener('input', applyFilters);

      const dlg = document.getElementById('lightbox');
      const lbImg = document.getElementById('lb-img');
      const lbStage = document.getElementById('lb-stage');
      const lbPath = document.getElementById('lb-path');
      const lbDims = document.getElementById('lb-dims');
      const lbUsage = document.getElementById('lb-usage');
      const lbClose = document.getElementById('lb-close');

      document.addEventListener('click', e => {{
        const img = e.target.closest('img.zoomable');
        if (!img) return;
        lbImg.src = img.currentSrc || img.src;
        lbImg.alt = img.alt;
        lbPath.textContent = img.dataset.path || img.alt;
        lbDims.textContent = img.dataset.dims ? '(' + img.dataset.dims + ')' : '';
        lbUsage.textContent = img.dataset.usage || '';
        lbStage.classList.toggle('is-alpha', img.dataset.alpha === '1');
        lbStage.classList.toggle('oled-surface', Boolean(img.closest('.oled-surface, .variant-oled')));
        lbStage.classList.toggle('light-surface', Boolean(img.closest('.light-surface, .variant-light')));
        if (typeof dlg.showModal === 'function') dlg.showModal();
        else dlg.setAttribute('open', '');
      }});

      lbClose.addEventListener('click', () => dlg.close());
      dlg.addEventListener('click', e => {{
        if (e.target === dlg) dlg.close();
      }});
    }})();
  </script>
</body>
</html>
"""
    (QA_DIR / "index.html").write_text(page, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html-only", action="store_true", help="Only rebuild qa_captures/index.html without re-rendering PNG collages")
    args = parser.parse_args()

    profile = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    builtins = list(profile["builtin_folders"])
    platforms = list(profile["target_platforms"])
    QA_DIR.mkdir(parents=True, exist_ok=True)
    if not args.html_only:
        build_overlay_previews()
        build_collages(builtins, platforms)
    build_html(builtins, platforms)
    print(f"[ok] Wrote {QA_DIR / 'index.html'}")
    if not args.html_only:
        print(f"[ok] Wrote {QA_DIR / 'overlay_preview_oled.png'} and {QA_DIR / 'overlay_preview_light.png'}")
        print(f"[ok] Wrote {QA_DIR / 'qa_collage_wallpapers_overlays.png'}")
        print(f"[ok] Wrote {QA_DIR / 'qa_collage_smart_folders.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
