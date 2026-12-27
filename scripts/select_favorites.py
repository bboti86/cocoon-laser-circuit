#!/usr/bin/env python3
"""Switch the active Favorites Smart Folder artwork across both OLED & Light themes and repackage."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ALTS_ROOT = PROJECT_ROOT / "qa_captures" / "favorites_alternatives"
BUILD_ROOT = PROJECT_ROOT / "build"

CHOICES = (
    "default_star",
    "alt1_crown",
    "alt2_heart_core",
    "alt3_prismatic_diamond",
    "alt4_winged_shield",
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("choice", choices=CHOICES, help="Favorites alternative ID to activate")
    args = parser.parse_args()

    src_root = ALTS_ROOT / args.choice
    if not src_root.is_dir():
        print(f"ERROR: Favorites option directory missing: {src_root}", file=sys.stderr)
        return 2

    for variant in ("oled", "light"):
        src_dir = src_root / variant
        dst_dir = BUILD_ROOT / f"laser-circuit-{variant}" / "smart_folders" / "favorites"
        alias_dir = BUILD_ROOT / f"laser-circuit-{variant}" / "smart_folders" / "by_platform" / "favorites"
        dst_dir.mkdir(parents=True, exist_ok=True)
        alias_dir.mkdir(parents=True, exist_ok=True)
        for fn in ("hero.png", "icon.png", "logo.png"):
            src = src_dir / fn
            if not src.is_file():
                print(f"ERROR: Missing {src}", file=sys.stderr)
                return 2
            shutil.copy2(src, dst_dir / fn)
            shutil.copy2(src, alias_dir / fn)
        print(f"[ok] Activated {args.choice}/{variant} -> {dst_dir} (+ by_platform/favorites alias)")

    # Refresh preview.png for both variants using postprocess.render_theme_preview
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
    import postprocess

    for variant in ("oled", "light"):
        postprocess.render_theme_preview(BUILD_ROOT / f"laser-circuit-{variant}", variant)
    print("[ok] Updated preview.png for OLED and Light")

    # Rebuild QA HTML gallery & repackage dist zips
    py = sys.executable
    for script in ("build_qa_sheet.py", "package_themes.py"):
        subprocess.run([py, str(PROJECT_ROOT / "scripts" / script)], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
