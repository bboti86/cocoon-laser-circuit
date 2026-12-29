#!/usr/bin/env python3
"""Build Scenario C (Silk Pod modular + Standalone All-in-One/Static-Lite + Extras) Full-WebP release bundles."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import shutil
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BUILD_ROOT = PROJECT_ROOT / "build"
QA_DIR = PROJECT_ROOT / "qa_captures"
DIST_RELEASE_ROOT = PROJECT_ROOT / "dist" / "release"

sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
import build_theme_json as btj  # noqa: E402

POD_IDS = ("silk", "flutter", "leaflet", "log", "picnic", "settings", "random")
ALT_FAV_IDS = ("default_star", "alt2_heart_core", "alt3_prismatic_diamond", "alt4_winged_shield")
SFX_NAMES = (
    "navigate", "select", "back", "folder_open", "folder_close", "launch", "error",
    "notification", "discord_open", "discord_close", "screen_swap", "grid_zoom_in",
    "grid_zoom_out", "reorder_pickup", "reorder_place", "open_edit", "pop",
    "slider_increase", "slider_decrease", "saving", "saving_end", "retroachievements",
)


def convert_to_webp(src: Path, dst: Path, quality: int, method: int = 5, clean: bool = False) -> None:
    if not clean and dst.is_file() and dst.stat().st_mtime >= src.stat().st_mtime:
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        im.save(dst, format="WEBP", quality=quality, method=method)


def zip_dir(src_dir: Path, out_zip: Path, require_root_file: str) -> tuple[int, int]:
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    if out_zip.exists():
        out_zip.unlink()
    count = 0
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(src_dir.rglob("*")):
            if p.is_file():
                zf.write(p, arcname=p.relative_to(src_dir).as_posix())
                count += 1
    with zipfile.ZipFile(out_zip, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise RuntimeError(f"Corrupt entry in {out_zip}: {bad}")
        names = zf.namelist()
        if require_root_file not in names:
            raise RuntimeError(f"{require_root_file} missing at root of {out_zip}")
        if any(n.startswith("icon_overlays/default/") for n in names):
            raise RuntimeError(f"Forbidden icon_overlays/default/ found in {out_zip}")
    return count, out_zip.stat().st_size


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def make_theme_json(
    variant: str,
    author: str,
    version: str,
    animated: bool,
    asset_refs: list[dict[str, str]] | None,
    include_audio: bool = True,
) -> dict:
    base = copy.deepcopy(btj.OLED_CONFIG if variant == "oled" else btj.LIGHT_CONFIG)
    base["author"] = author
    base["version"] = version
    if animated:
        base["wallpaper_external"] = "external.mp4"
        base["wallpaper_main"] = "main.mp4"
    else:
        base["wallpaper_external"] = "external.webp"
        base["wallpaper_main"] = "main.webp"
        if include_audio:
            base["description"] = base["description"].replace(
                "with seamless 30 FPS animated laser wallpapers, ", "with static WebP laser wallpapers, "
            )
    if not include_audio:
        for audio_key in (
            "music_mode",
            "music_playlist",
            "music_playback_mode",
            "sfx_volume",
            "music_volume",
            "jingle_volume",
        ):
            base.pop(audio_key, None)
        base["description"] = (
            "Pure OLED Black (#000000) laser-carved electric circuit theme with static WebP dual-screen wallpapers."
            if variant == "oled"
            else "Crisp Alabaster Light laser-etched iridescent circuit theme with static WebP dual-screen wallpapers."
        )
    if asset_refs is None:
        base.pop("asset_refs", None)
    else:
        base["asset_refs"] = asset_refs
    return base


def apply_icon_variant(
    sf_root: Path,
    variant_webp_dir: Path,
    aliases: dict[str, str],
    builtin_aliases: dict[str, str],
) -> int:
    """Override platform icon.webp files in sf_root and mirror matching aliases."""
    overridden: set[str] = set()
    replaced = 0
    for src_webp in sorted(variant_webp_dir.glob("*/icon.webp")):
        pid = src_webp.parent.name
        dst = sf_root / "by_platform" / pid / "icon.webp"
        if dst.parent.is_dir():
            shutil.copy2(src_webp, dst)
            overridden.add(pid)
            replaced += 1
    for alias_id, src_id in aliases.items():
        if src_id in overridden:
            src_icon = sf_root / "by_platform" / src_id / "icon.webp"
            dst_icon = sf_root / "by_platform" / alias_id / "icon.webp"
            if src_icon.is_file() and dst_icon.parent.is_dir():
                shutil.copy2(src_icon, dst_icon)
                replaced += 1
    for dst_rel, src_rel in builtin_aliases.items():
        src_clean = src_rel.removeprefix("smart_folders/")
        dst_clean = dst_rel.removeprefix("smart_folders/")
        src_pid = src_clean.removeprefix("by_platform/") if src_clean.startswith("by_platform/") else None
        if src_pid and src_pid in overridden:
            src_icon = sf_root / src_clean / "icon.webp"
            dst_icon = sf_root / dst_clean / "icon.webp"
            if src_icon.is_file() and dst_icon.parent.is_dir():
                shutil.copy2(src_icon, dst_icon)
                replaced += 1
    return replaced


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--author", default="bboti86", help="Author handle for theme.json & metadata.json")
    parser.add_argument("--version", default="1.5.1", help="Release version string")
    parser.add_argument("--hero-quality", type=int, default=90, help="WebP quality for 1920x1080 hero images")
    parser.add_argument("--asset-quality", type=int, default=92, help="WebP quality for icons, logos, overlays, wallpapers")
    parser.add_argument(
        "--silk-ids",
        type=Path,
        default=None,
        help="Optional JSON mapping pack keys (e.g. laser-circuit-oled-smart-folders) to Silk-assigned IDs",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Clear WebP staging cache and re-encode every asset from scratch",
    )
    args = parser.parse_args()

    silk_id_map: dict[str, str] = {}
    if args.silk_ids is not None:
        silk_id_map = json.loads(args.silk_ids.read_text(encoding="utf-8"))

    profile = json.loads((PROJECT_ROOT / "device_profile.json").read_text(encoding="utf-8"))
    platform_aliases: dict[str, str] = dict(profile.get("platform_aliases", {}))
    builtin_aliases: dict[str, str] = dict(profile.get("builtin_aliases", {}))
    icon_var_root = BUILD_ROOT / "icon_variants"
    has_icon_variants = (icon_var_root / "hardware").is_dir() and (icon_var_root / "logo").is_dir()
    dual_root = BUILD_ROOT / "dual_v150"
    has_dual_v150 = (
        (dual_root / "sf_heroes" / "oled").is_dir()
        and (dual_root / "sf_heroes" / "light").is_dir()
        and (dual_root / "light_icons" / "base").is_dir()
    )
    if has_dual_v150:
        print(f"[info] Using dual_v150 prebuilt transparent heroes, Light icons & universal Pods from {dual_root}", flush=True)

    stage_root = BUILD_ROOT / "release_stage" / f"v{args.version}"
    if args.clean and stage_root.exists():
        shutil.rmtree(stage_root)
    for sub in ("silk", "standalone"):
        sd = stage_root / sub
        if sd.exists():
            shutil.rmtree(sd)
    out_root = DIST_RELEASE_ROOT / f"v{args.version}"
    if out_root.exists():
        shutil.rmtree(out_root)
    for sub in ("silk", "standalone", "extras"):
        (out_root / sub).mkdir(parents=True, exist_ok=True)

    # 1. Batch-convert all variant images to Full WebP in parallel (keeps original build/ PNGs intact!)
    conv_jobs: list[tuple[Path, Path, int]] = []
    variant_webp_roots: dict[str, Path] = {}
    for v in ("oled", "light"):
        src_v = BUILD_ROOT / f"laser-circuit-{v}"
        dst_v = stage_root / f"webp_{v}"
        variant_webp_roots[v] = dst_v
        dst_v.mkdir(parents=True, exist_ok=True)

        # Keep preview.png verbatim (expected exact filename in Cocoon/Silk)
        shutil.copy2(src_v / "preview.png", dst_v / "preview.png")

        # Wallpapers: .mp4 copied verbatim, .png -> .webp
        (dst_v / "wallpapers").mkdir(parents=True, exist_ok=True)
        for fn in ("external.mp4", "main.mp4"):
            shutil.copy2(src_v / "wallpapers" / fn, dst_v / "wallpapers" / fn)
        for fn in ("external.png", "main.png"):
            conv_jobs.append((src_v / "wallpapers" / fn, dst_v / "wallpapers" / fn.replace(".png", ".webp"), args.asset_quality))

        # Audio copied verbatim (reset dirs cleanly when reusing WebP cache)
        for adir in ("sounds", "music"):
            adst = dst_v / adir
            if adst.exists():
                shutil.rmtree(adst)
            shutil.copytree(src_v / adir, adst)

        # Icon overlays: overlay.png -> overlay.webp, keep tiny mask.png verbatim (no default/)
        for ov_dir in sorted((src_v / "icon_overlays").iterdir()):
            if not ov_dir.is_dir() or ov_dir.name == "default":
                continue
            dst_ov = dst_v / "icon_overlays" / ov_dir.name
            dst_ov.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ov_dir / "mask.png", dst_ov / "mask.png")
            conv_jobs.append((ov_dir / "overlay.png", dst_ov / "overlay.webp", args.asset_quality))

        # Smart folders: hero/icon/logo PNG -> WebP (reuse verified dual_v150 WebPs when present)
        for p in sorted((src_v / "smart_folders").rglob("*.png")):
            rel = p.relative_to(src_v)
            sf_rel_dir = p.relative_to(src_v / "smart_folders").parent
            dst_webp = dst_v / rel.with_suffix(".webp")
            if has_dual_v150 and p.name == "hero.png":
                dual_h = dual_root / "sf_heroes" / v / sf_rel_dir / "hero.webp"
                if dual_h.is_file():
                    dst_webp.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(dual_h, dst_webp)
                    continue
            if has_dual_v150 and v == "light" and p.name == "icon.png":
                dual_i = dual_root / "light_icons" / "base" / sf_rel_dir / "icon.webp"
                if dual_i.is_file():
                    dst_webp.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(dual_i, dst_webp)
                    continue
            q = args.hero_quality if p.name == "hero.png" else args.asset_quality
            conv_jobs.append((p, dst_webp, q))

        # Selectable icon variants (Hardware & Logo) -> WebP
        if has_icon_variants:
            for style in ("hardware", "logo"):
                iv_src = icon_var_root / style / v
                iv_dst = stage_root / f"icon_variants_{style}_{v}"
                if iv_src.is_dir():
                    for p in sorted(iv_src.glob("*/icon.png")):
                        dst_webp = iv_dst / p.parent.name / "icon.webp"
                        if has_dual_v150 and v == "light":
                            dual_vi = dual_root / "light_icons" / style / p.parent.name / "icon.webp"
                            if dual_vi.is_file():
                                dst_webp.parent.mkdir(parents=True, exist_ok=True)
                                shutil.copy2(dual_vi, dst_webp)
                                continue
                        conv_jobs.append((p, dst_webp, args.asset_quality))

    # Pods conversion
    pods_stage = stage_root / "extras_pods"
    for v in ("oled", "light"):
        src_pods = BUILD_ROOT / "pods" / f"laser-circuit-{v}"
        if not src_pods.is_dir():
            continue
        for pid in POD_IDS:
            pdir = src_pods / pid
            if not pdir.is_dir():
                continue
            if (pdir / "hero.png").is_file():
                conv_jobs.append((pdir / "hero.png", pods_stage / v / pid / "hero.webp", args.hero_quality))
            if (pdir / "icon.png").is_file():
                conv_jobs.append((pdir / "icon.png", pods_stage / v / pid / "icon.webp", args.asset_quality))
            if (pdir / "logo.png").is_file():
                conv_jobs.append((pdir / "logo.png", pods_stage / v / pid / "logo.webp", args.asset_quality))
    if has_dual_v150 and (dual_root / "pods").is_dir():
        dual_pods_dst = pods_stage / "dual"
        if dual_pods_dst.exists():
            shutil.rmtree(dual_pods_dst)
        shutil.copytree(dual_root / "pods", dual_pods_dst)

    # Favorites alternatives conversion
    favs_stage = stage_root / "extras_favorites"
    for alt_id in ALT_FAV_IDS:
        for v in ("oled", "light"):
            adir = QA_DIR / "favorites_alternatives" / alt_id / v
            if not adir.is_dir():
                continue
            for fn in ("hero.png", "icon.png", "logo.png"):
                if (adir / fn).is_file():
                    q = args.hero_quality if fn == "hero.png" else args.asset_quality
                    conv_jobs.append((adir / fn, favs_stage / alt_id / v / fn.replace(".png", ".webp"), q))

    print(f"[start] Converting {len(conv_jobs)} PNG assets to WebP (heroes q={args.hero_quality}, assets q={args.asset_quality}, clean={args.clean})", flush=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = [pool.submit(convert_to_webp, s, d, q, 5, args.clean) for s, d, q in conv_jobs]
        for f in futs:
            f.result()
    print("[ok] All WebP conversions completed.", flush=True)

    results: list[tuple[str, str, int, int]] = []

    def _record(group: str, out_zip: Path, req_root: str) -> None:
        cnt, sz = zip_dir(stage_src, out_zip, req_root)
        results.append((group, out_zip.relative_to(out_root).as_posix(), cnt, sz))
        print(f"[ok] {out_zip.relative_to(out_root)} | files={cnt} | size={sz / (1024 * 1024):.2f} MiB", flush=True)

    # 2. Build Scenario A (Silk Pod Modular: 5 ZIPs per variant = 10 ZIPs)
    for v in ("oled", "light"):
        label = "OLED" if v == "oled" else "Light"
        wroot = variant_webp_roots[v]
        refs: list[dict[str, str]] = []

        # 2a. Smart Folders pack(s) — Hardware & Logo variants when available
        if has_icon_variants:
            for style, style_label, style_desc in (
                (
                    "hardware",
                    "Hardware",
                    "physical consoles/cabinets/controllers (GameCube, Dreamcast, Saturn, PS1, Xbox, Xbox 360, Amiga 500, FBNeo candy-cab)",
                ),
                (
                    "logo",
                    "Logo",
                    "iconic brand symbols & laser-carved monogram crests across 35 platforms (Switch, N64, GBA, SNES, PS2, Atari, DOS, C64, etc.)",
                ),
            ):
                sf_key = f"laser-circuit-{v}-smart-folders-{style}"
                sf_id = silk_id_map.get(sf_key, sf_key)
                stage_src = stage_root / "silk" / sf_key
                shutil.copytree(wroot / "smart_folders", stage_src / "smart_folders")
                rep_cnt = apply_icon_variant(
                    stage_src / "smart_folders",
                    stage_root / f"icon_variants_{style}_{v}",
                    platform_aliases,
                    builtin_aliases,
                )
                print(f"[icon-var] {sf_key}: applied {rep_cnt} icon overrides (incl. aliases)", flush=True)
                sf_prev = QA_DIR / ("qa_collage_icons_hardware.png" if style == "hardware" else "qa_collage_icons_logo_1.png")
                shutil.copy2(sf_prev if sf_prev.is_file() else wroot / "preview.png", stage_src / "preview.png")
                sf_cnt = sum(1 for p in (stage_src / "smart_folders").rglob("*") if p.is_file())
                sf_desc_suffix = (
                    "with transparent RGBA heroes floating over live 30 FPS animated wallpapers, high-contrast dark-titanium & jewel Light grid icons, redesigned PS2/PS3/Unplayed/Shortcut, and Cyber Crown Favorites (Full WebP)."
                    if has_dual_v150
                    else "with pixel-locked PCB hero borders, orbiting laser sparks, redesigned PS2, and Cyber Crown Favorites (Full WebP)."
                )
                write_json(
                    stage_src / "metadata.json",
                    {
                        "id": sf_id,
                        "name": f"Laser Circuit {label} - Smart Folders ({style_label})",
                        "author": args.author,
                        "category": "smart_folders",
                        "version": args.version,
                        "description": f"74 Smart Folders ({style_label} Icon Edition: {style_desc}) {sf_desc_suffix}",
                        "file_count": sf_cnt,
                        "settings": None,
                    },
                )
                _record("silk", out_root / "silk" / f"{sf_key}.zip", "metadata.json")
                if style == "hardware":
                    refs.append({"id": sf_id, "name": f"Laser Circuit {label} - Smart Folders (Hardware)", "category": "smart_folders", "version": args.version})
        else:
            sf_key = f"laser-circuit-{v}-smart-folders"
            sf_id = silk_id_map.get(sf_key, sf_key)
            stage_src = stage_root / "silk" / sf_key
            shutil.copytree(wroot / "smart_folders", stage_src / "smart_folders")
            shutil.copy2(wroot / "preview.png", stage_src / "preview.png")
            sf_cnt = sum(1 for p in (stage_src / "smart_folders").rglob("*") if p.is_file())
            write_json(
                stage_src / "metadata.json",
                {
                    "id": sf_id,
                    "name": f"Laser Circuit {label} - Smart Folders",
                    "author": args.author,
                    "category": "smart_folders",
                    "version": args.version,
                    "description": f"74 Smart Folders (7 built-in + 49 platforms + 18 aliases) with pixel-locked PCB hero borders, orbiting laser sparks, redesigned PS2, and Cyber Crown Favorites (Full WebP).",
                    "file_count": sf_cnt,
                    "settings": None,
                },
            )
            _record("silk", out_root / "silk" / f"{sf_key}.zip", "metadata.json")
            refs.append({"id": sf_id, "name": f"Laser Circuit {label} - Smart Folders", "category": "smart_folders", "version": args.version})

        # 2b. Icon Overlays pack (60 badged platform dirs, overlay.webp + mask.png, NO default/)
        ov_key = f"laser-circuit-{v}-icon-overlays"
        ov_id = silk_id_map.get(ov_key, ov_key)
        stage_src = stage_root / "silk" / ov_key
        shutil.copytree(wroot / "icon_overlays", stage_src / "icon_overlays")
        ov_prev = QA_DIR / "qa_collage_overlay_badges.png"
        shutil.copy2(ov_prev if ov_prev.is_file() else wroot / "preview.png", stage_src / "preview.png")
        ov_cnt = sum(1 for p in (stage_src / "icon_overlays").rglob("*") if p.is_file())
        write_json(
            stage_src / "metadata.json",
            {
                "id": ov_id,
                "name": f"Laser Circuit {label} - Icon Overlays",
                "author": args.author,
                "category": "icon_overlays",
                "version": args.version,
                "description": "60 per-platform chamfered Laser Circuit corner-badge icon overlays (WebP) and canonical rounded mask.",
                "file_count": ov_cnt,
                "settings": None,
            },
        )
        _record("silk", out_root / "silk" / f"{ov_key}.zip", "metadata.json")
        refs.append({"id": ov_id, "name": f"Laser Circuit {label} - Icon Overlays", "category": "icon_overlays", "version": args.version})

        # 2c. Sounds pack (22 WAVs)
        snd_key = f"laser-circuit-{v}-sounds"
        snd_id = silk_id_map.get(snd_key, snd_key)
        stage_src = stage_root / "silk" / snd_key
        shutil.copytree(wroot / "sounds", stage_src / "sounds")
        shutil.copy2(wroot / "preview.png", stage_src / "preview.png")
        snd_cnt = sum(1 for p in (stage_src / "sounds").rglob("*") if p.is_file())
        write_json(
            stage_src / "metadata.json",
            {
                "id": snd_id,
                "name": f"Laser Circuit {label} - Sounds",
                "author": args.author,
                "category": "sounds",
                "version": "1.0",
                "description": f"22 custom sci-fi industrial UI sound effects (44.1 kHz 16-bit stereo WAV) tuned for Laser Circuit {label}.",
                "file_count": snd_cnt,
                "settings": None,
            },
        )
        _record("silk", out_root / "silk" / f"{snd_key}.zip", "metadata.json")
        refs.append({"id": snd_id, "name": f"Laser Circuit {label} - Sounds", "category": "sounds", "version": "1.0"})

        # 2d. Music pack (Lyria 4 MP3)
        mus_key = f"laser-circuit-{v}-music"
        mus_id = silk_id_map.get(mus_key, mus_key)
        stage_src = stage_root / "silk" / mus_key
        shutil.copytree(wroot / "music", stage_src / "music")
        shutil.copy2(wroot / "preview.png", stage_src / "preview.png")
        mus_cnt = sum(1 for p in (stage_src / "music").rglob("*") if p.is_file())
        write_json(
            stage_src / "metadata.json",
            {
                "id": mus_id,
                "name": f"Laser Circuit {label} - Music",
                "author": args.author,
                "category": "music",
                "version": "1.0",
                "description": f"Instrumental sci-fi industrial background music generated with Google Lyria 4 for Laser Circuit {label}.",
                "file_count": mus_cnt,
                "settings": {
                    "music_mode": "PLAYLIST",
                    "music_playlist": "music/track.mp3",
                    "music_playback_mode": "IN ORDER",
                    "music_time_schedule": "",
                },
            },
        )
        _record("silk", out_root / "silk" / f"{mus_key}.zip", "metadata.json")
        refs.append({"id": mus_id, "name": f"Laser Circuit {label} - Music", "category": "music", "version": "1.0"})

        # 2e. Core Theme pack (linking the 4 modular packs via asset_refs)
        th_key = f"laser-circuit-{v}-theme"
        stage_src = stage_root / "silk" / th_key
        stage_src.mkdir(parents=True, exist_ok=True)
        shutil.copy2(wroot / "preview.png", stage_src / "preview.png")
        shutil.copytree(wroot / "wallpapers", stage_src / "wallpapers")
        write_json(stage_src / "theme.json", make_theme_json(v, args.author, args.version, animated=True, asset_refs=refs))
        _record("silk", out_root / "silk" / f"{th_key}.zip", "theme.json")

        # 3. Build Scenario B (Standalone offline All-in-One + Static-Lite)
        if has_icon_variants:
            for style, style_label in (("hardware", "Hardware"), ("logo", "Logo")):
                aio_name = f"laser-circuit-{v}-v{args.version}-{style}-all-in-one"
                stage_src = stage_root / "standalone" / aio_name
                shutil.copytree(wroot, stage_src)
                apply_icon_variant(
                    stage_src / "smart_folders",
                    stage_root / f"icon_variants_{style}_{v}",
                    platform_aliases,
                    builtin_aliases,
                )
                tj = make_theme_json(v, args.author, args.version, animated=True, asset_refs=None)
                tj["name"] = f"{tj['name']} ({style_label} Icons)"
                write_json(stage_src / "theme.json", tj)
                _record("standalone", out_root / "standalone" / f"{aio_name}.zip", "theme.json")
        else:
            aio_name = f"laser-circuit-{v}-v{args.version}-all-in-one"
            stage_src = stage_root / "standalone" / aio_name
            shutil.copytree(wroot, stage_src)
            write_json(stage_src / "theme.json", make_theme_json(v, args.author, args.version, animated=True, asset_refs=None))
            _record("standalone", out_root / "standalone" / f"{aio_name}.zip", "theme.json")

        lite_name = f"laser-circuit-{v}-v{args.version}-static-lite"
        stage_src = stage_root / "standalone" / lite_name
        stage_src.mkdir(parents=True, exist_ok=True)
        shutil.copy2(wroot / "preview.png", stage_src / "preview.png")
        (stage_src / "wallpapers").mkdir(parents=True, exist_ok=True)
        shutil.copy2(wroot / "wallpapers" / "external.webp", stage_src / "wallpapers" / "external.webp")
        shutil.copy2(wroot / "wallpapers" / "main.webp", stage_src / "wallpapers" / "main.webp")
        write_json(
            stage_src / "theme.json",
            make_theme_json(v, args.author, args.version, animated=False, asset_refs=None, include_audio=False),
        )
        _record("standalone", out_root / "standalone" / f"{lite_name}.zip", "theme.json")

    # 4. Extras packs (Pods + Favorites alternatives + docs + SHA256SUMS)
    if pods_stage.is_dir():
        (pods_stage / "HOW_TO_APPLY_PODS.txt").write_text(
            "Laser Circuit Pod Icons & Heroes (Dual + OLED + Light, Full WebP)\n"
            "=================================================================\n"
            "Cocoon Shell stores Pod media in one shared folder across presets.\n"
            "RECOMMENDED: Use dual/ (Settings, Silk, Flutter, Leaflet, Log, Picnic, Random)!\n"
            "  - dual/<pod>/hero.webp: transparent 1920x1080 RGBA emblem that floats right\n"
            "    over your LIVE animated OLED or Light wallpaper (zero border jump).\n"
            "  - dual/<pod>/icon.webp: dark-titanium metallic icon with vivid neon core\n"
            "    that reads boldly on both #000000 OLED and #F8F9FA Light.\n"
            "  - dual/<pod>/logo.webp: crisp wordmark tuned for both dark & light screens.\n"
            "Mode-specific opaque sets are also included under oled/ and light/.\n\n"
            "How to apply:\n"
            "1. Copy dual/ (or oled/ / light/) to your device (e.g. /sdcard/Download/LaserCircuitPods/).\n"
            "2. Highlight any Pod on the Cocoon home screen and press Y / Edit.\n"
            "3. Set custom Icon -> <pod>/icon.webp, Hero -> <pod>/hero.webp, and Logo -> <pod>/logo.webp.\n",
            encoding="utf-8",
        )
        stage_src = pods_stage
        cnt, sz = zip_dir(stage_src, out_root / "extras" / "laser-circuit-pod-icons-and-heroes.zip", "HOW_TO_APPLY_PODS.txt")
        results.append(("extras", "extras/laser-circuit-pod-icons-and-heroes.zip", cnt, sz))
        print(f"[ok] extras/laser-circuit-pod-icons-and-heroes.zip | files={cnt} | size={sz / (1024 * 1024):.2f} MiB", flush=True)

    if favs_stage.is_dir():
        (favs_stage / "HOW_TO_SWAP_FAVORITES.txt").write_text(
            "Laser Circuit Alternate Favorites Sets (Full WebP)\n"
            "==================================================\n"
            "The default release uses alt1_crown (Cyber Crown).\n"
            "Included alternatives: default_star, alt2_heart_core, alt3_prismatic_diamond, alt4_winged_shield.\n"
            "Copy hero.webp, icon.webp, logo.webp into smart_folders/favorites/ (and smart_folders/by_platform/favorites/).\n",
            encoding="utf-8",
        )
        stage_src = favs_stage
        cnt, sz = zip_dir(stage_src, out_root / "extras" / "laser-circuit-favorites-alternatives.zip", "HOW_TO_SWAP_FAVORITES.txt")
        results.append(("extras", "extras/laser-circuit-favorites-alternatives.zip", cnt, sz))
        print(f"[ok] extras/laser-circuit-favorites-alternatives.zip | files={cnt} | size={sz / (1024 * 1024):.2f} MiB", flush=True)

    # Docs
    credits = f"""# Credits & Disclosure — Laser Circuit Cocoon Shell Theme v{args.version}

- **Author / Creator:** `{args.author}`
- **Target Frontend:** Cocoon Shell (`rip.moth.cocoonshell`), dual-screen optimized (tested on AYN Thor `1920×1080` + `1240×1080`)
- **Accent Colors:**
  - OLED Black: Electric Cyan `#00F0FF`, Hot Magenta `#FF00AA`, Laser Orange `#FF6B00`
  - Light White: Iridescent Cyan `#0099CC`, Coral Magenta `#E11D74`, Amber `#EA580C`

## Asset Provenance / AI Disclosure
- **Visual Artwork (wallpapers, clean base frames, smart folder icons/heroes/logos, overlay frames, Pod icons/heroes):** Generated with **Google Gemini Nano Banana 3** (`gemini-nano-banana-3`), then post-processed, black-crushed, matted, border-locked, badge-stamped, dual-mode tuned (transparent RGBA heroes, dark-titanium & jewel-tone Light icons), and WebP-encoded via custom Python scripts (Pillow / NumPy).
- **Animated Video Wallpapers (`external.mp4`, `main.mp4`):** Procedurally synthesized in Python over spark-free canonical frames and encoded with **FFmpeg (`libx264`, High@L4.1, `yuv420p` BT.709, 30 FPS)**.
- **Background Music (`music/track.mp3`):** 100% instrumental sci-fi industrial loops generated with **Google Lyria 4** (`lyria-4`).
- **UI Sound Effects (`sounds/*.wav`, 22 files):** Procedurally synthesized in Python (44.1 kHz 16-bit stereo WAV DSP).

## Trademarks
PlayStation, PS2, PSP, PS Vita, Nintendo, NES, SNES, Game Boy, GBA, NDS, 3DS, N64, GameCube, Wii, Wii U, Switch, Sega, Genesis, Dreamcast, Saturn, Xbox, Atari, Commodore, Amiga, Android, and all other console/system names referenced by folder IDs belong to their respective trademark holders. This theme is an unofficial fan-made customization pack with zero affiliation or endorsement.
"""
    (out_root / "extras" / "CREDITS.md").write_text(credits, encoding="utf-8")

    table_lines = ["| Group | File | Files | Size |", "|---|---|---:|---:|"]
    for grp, rel, cnt, sz in results:
        table_lines.append(f"| `{grp}` | `{rel}` | `{cnt}` | `{sz / (1024 * 1024):.2f} MiB` |")
    table_md = "\n".join(table_lines)

    notes = f"""# Release Notes — Laser Circuit OLED & Light v{args.version} (Full WebP)

Author: **`{args.author}`**

## Highlights
- **NEW (`v1.5.1`) — Full Cocoon `theme.json` Spec Compliance:** Converted all 3 `rgba(...)` shadow colors to `#AARRGGBB` hex (`#5900F0FF`, `#CCFFFFFF`, `#1F0F172A`), expanded `settings` to all 17 verified official keys (Glass material, animated corner cursor, dock shape, corner hints), added `website` & `credits` metadata, uppercase `OLED`/`LIGHT` `theme_mode`, and stripped missing audio keys from `static-lite` manifests.
- **NEW (`v1.5.0`) — Transparent Smart-Folder Heroes (All 74 OLED + 74 Light):** Outer static PCB borders are cleanly removed (`1920×1080` RGBA WebP, zero corner leak) so your **live 30 FPS animated top wallpaper** keeps moving seamlessly behind every smart-folder emblem and wordmark!
- **NEW (`v1.5.0`) — High-Contrast Dark-Titanium & Jewel Light Icons (All 117):** Light-mode grid icons are upgraded with bold dark-titanium metallic shells (solid hardware/consoles/controllers + self-transformed `atari2600`/`atarilynx` with zero ghosting) and crisp dark-outlined jewel tones (`scummvm`, `adobeflash`, `dreamcast`, thin Logo marks) so bottom-screen icons pop off `#F8F9FA` white.
- **NEW (`v1.5.0`) — Universal Dual-Mode Pods (`extras/` → `dual/`):** All 7 Pods (`settings`, `silk`, `flutter`, `leaflet`, `log`, `picnic`, `random`) now include a universal `dual/` set — transparent heroes + sealed dark-titanium icons + dual-contrast logos — perfect for switching between **`OLED`** and **`light`** Cocoon Presets without swapping shared Pod files!
- **Dual Mirrored Variants:** True `#000000` OLED Black & crisp Alabaster Light White.
- **Selectable Hardware & Logo Smart Folder Icon Editions:** Two consistent grid-icon editions per variant (keeping identical Heroes & wordmark Logos):
  - **Hardware Edition:** Physical consoles, computers, & arcade cabinets (`GameCube`, `Dreamcast`, `Saturn`, `PS1`, `Xbox`, `Xbox 360`, `Amiga 500`, `FBNeo` candy-cab) + classic controllers; zero mixed brand logos.
  - **Logo Edition:** Iconic brand symbols & razor-sharp monogram crests across 35 platforms (`Switch` Joy-Con snap mark, 3D `N64` N-cube, `SNES` 4-button diamond, `Game Gear` triad ovals, `WonderSwan` origami swan, `C=`, `C:\\>`, `GBA`, `PS2`, `PS3`, `PSP`, `VITA`, Atari Fuji crests, and more).
- **Full WebP Optimization:** Smart Folders (`hero.webp`, `icon.webp`, `logo.webp`), overlays (`overlay.webp` + tiny `mask.png`), and static wallpapers (`external.webp`, `main.webp`) verified live on AYN Thor. *(Note: RGBA transparent heroes carry an alpha stream, so smart-folder packs are ~`8.5–11.4 MB` larger than `v1.4.0`'s opaque heroes.)*
- **Seamless 30 FPS Animated Wallpapers:** Dual-screen H.264 loops (`external.mp4` + `main.mp4`, ~1.4–2.0 MiB each) with trace-masked current waves, 8 comet pulse dots, and 2 orbiting laser beams.
- **60 Chamfered Per-Platform Corner Badges:** Delivered cleanly as standalone modular packs (no shadowing `default/` folder).
- **Custom Sci-Fi Industrial Audio:** Google Lyria 4 instrumental BGM (with built-in `"settings"` playlist block in `metadata.json`) + all 22 official Cocoon UI SFX per variant.
- **Redesigned PS2, PS3, Unplayed, Shortcut & Cyber Crown Favorites:** DualShock 2 + horizontal PS2, DualShock 3 + curved-top PS3, Play-button standby ring Unplayed, launch-arrow Shortcut, `alt1_crown` Favorites active (4 alternates in `extras/`).

## Bundle Inventory
{table_md}

## Silk Pod Upload Guide (2-Step Linking)
1. Sign in at [cocoon-shell.com](https://cocoon-shell.com) and upload the modular packs per variant first:
   - `silk/laser-circuit-{{oled,light}}-smart-folders-hardware.zip`
   - `silk/laser-circuit-{{oled,light}}-smart-folders-logo.zip`
   - `silk/laser-circuit-{{oled,light}}-icon-overlays.zip`
   - `silk/laser-circuit-{{oled,light}}-sounds.zip`
   - `silk/laser-circuit-{{oled,light}}-music.zip`
2. Record the Silk-assigned IDs in a JSON file (`silk_ids.json`), then re-run:
   ```bash
   .venv/bin/python scripts/package_release.py --author {args.author} --version {args.version} --silk-ids silk_ids.json
   ```
3. Upload the freshly linked `silk/laser-circuit-{{oled,light}}-theme.zip` Core Themes last! (Defaults to the Hardware pack; switch freely between **Hardware** and **Logo** in **Settings → Personalization → Themes → Smart folder icons**.)

## Standalone Sideloading (`Import ZIP`)
Transfer `standalone/laser-circuit-oled-v{args.version}-hardware-all-in-one.zip` or `...-logo-all-in-one.zip` (or `light`, or `static-lite` for static `.webp` wallpapers) to your handheld and open **Cocoon Settings → Personalization → Theme → Import ZIP**.

## Applying Pod Icons
Unzip `extras/laser-circuit-pod-icons-and-heroes.zip` and follow `HOW_TO_APPLY_PODS.txt`.
"""
    (out_root / "extras" / "RELEASE_NOTES.md").write_text(notes, encoding="utf-8")

    # SHA256SUMS for every release zip
    sha_lines = []
    for _, rel, _, _ in results:
        zp = out_root / rel
        sha_lines.append(f"{sha256_file(zp)}  {rel}")
    (out_root / "extras" / "SHA256SUMS.txt").write_text("\n".join(sha_lines) + "\n", encoding="utf-8")

    print(f"[done] Built {len(results)} verified Full-WebP release ZIPs under {out_root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
