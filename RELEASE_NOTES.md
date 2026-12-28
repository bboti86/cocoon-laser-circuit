# Release Notes — Laser Circuit OLED & Light v1.4.0 (Full WebP)

Author: **`bboti86`**

## Highlights
- **Dual Mirrored Variants:** True `#000000` OLED Black & crisp Alabaster Light White.
- **NEW — Selectable Hardware & Logo Smart Folder Icon Packs:** Two consistent grid-icon editions per variant (while keeping the same pixel-locked Heroes & wordmark Logos):
  - **Hardware Edition:** Physical consoles, computers, & arcade cabinets (`GameCube`, `Dreamcast`, `Saturn`, `PS1`, `Xbox`, `Xbox 360`, `Amiga 500`, `FBNeo` candy-cab) + classic controllers; zero mixed brand logos.
  - **Logo Edition:** Iconic brand symbols & razor-sharp monogram crests across 35 platforms (`Switch` Joy-Con snap mark, 3D `N64` N-cube, `SNES` 4-button diamond, `Game Gear` triad ovals, `WonderSwan` origami swan, `C=`, `C:\>`, `GBA`, `PS2`, `PS3`, `PSP`, `VITA`, Atari Fuji crests, and more).
- **Full WebP Optimization:** Smart Folders (`hero.webp`, `icon.webp`, `logo.webp`), overlays (`overlay.webp` + tiny `mask.png`), and static wallpapers (`external.webp`, `main.webp`) verified live on AYN Thor — **~75–85% smaller** with zero visible quality loss.
- **Seamless 30 FPS Animated Wallpapers:** Dual-screen H.264 loops (`external.mp4` + `main.mp4`, ~1.4–2.0 MiB each) with trace-masked current waves, 8 comet pulse dots, and 2 orbiting laser beams.
- **Pixel-Locked Hero Borders + Orbiting Sparks:** Every Smart Folder hero (56 unique + 18 aliases) and Pod hero shares the exact same outer PCB frame with moving sparks/beams.
- **60 Chamfered Per-Platform Corner Badges:** Delivered cleanly as standalone modular packs (no shadowing `default/` folder).
- **Custom Sci-Fi Industrial Audio:** Google Lyria 4 instrumental BGM (with built-in `"settings"` playlist block in `metadata.json`) + all 22 official Cocoon UI SFX per variant.
- **Redesigned PS2 & Cyber Crown Favorites:** DualShock 2 + horizontal PS2 monolith, `alt1_crown` active (4 alternates in `extras/`), plus 7 matching **Cocoon Pod icons, heroes & wordmark logos** in `extras/`.

## Bundle Inventory
| Group | File | Files | Size |
|---|---|---:|---:|
| `silk` | `silk/laser-circuit-oled-smart-folders-hardware.zip` | `224` | `29.10 MiB` |
| `silk` | `silk/laser-circuit-oled-smart-folders-logo.zip` | `224` | `29.69 MiB` |
| `silk` | `silk/laser-circuit-oled-icon-overlays.zip` | `122` | `4.37 MiB` |
| `silk` | `silk/laser-circuit-oled-sounds.zip` | `24` | `2.03 MiB` |
| `silk` | `silk/laser-circuit-oled-music.zip` | `3` | `4.03 MiB` |
| `silk` | `silk/laser-circuit-oled-theme.zip` | `6` | `5.06 MiB` |
| `standalone` | `standalone/laser-circuit-oled-v1.4.0-hardware-all-in-one.zip` | `371` | `40.63 MiB` |
| `standalone` | `standalone/laser-circuit-oled-v1.4.0-logo-all-in-one.zip` | `371` | `40.70 MiB` |
| `standalone` | `standalone/laser-circuit-oled-v1.4.0-static-lite.zip` | `4` | `1.58 MiB` |
| `silk` | `silk/laser-circuit-light-smart-folders-hardware.zip` | `224` | `23.93 MiB` |
| `silk` | `silk/laser-circuit-light-smart-folders-logo.zip` | `224` | `25.86 MiB` |
| `silk` | `silk/laser-circuit-light-icon-overlays.zip` | `122` | `4.45 MiB` |
| `silk` | `silk/laser-circuit-light-sounds.zip` | `24` | `2.88 MiB` |
| `silk` | `silk/laser-circuit-light-music.zip` | `3` | `4.95 MiB` |
| `silk` | `silk/laser-circuit-light-theme.zip` | `6` | `5.59 MiB` |
| `standalone` | `standalone/laser-circuit-light-v1.4.0-hardware-all-in-one.zip` | `371` | `36.14 MiB` |
| `standalone` | `standalone/laser-circuit-light-v1.4.0-logo-all-in-one.zip` | `371` | `37.55 MiB` |
| `standalone` | `standalone/laser-circuit-light-v1.4.0-static-lite.zip` | `4` | `2.45 MiB` |
| `extras` | `extras/laser-circuit-pod-icons-and-heroes.zip` | `43` | `4.95 MiB` |
| `extras` | `extras/laser-circuit-favorites-alternatives.zip` | `25` | `2.69 MiB` |

## Silk Pod Upload Guide (2-Step Linking)
1. Sign in at [cocoon-shell.com](https://cocoon-shell.com) and upload the modular packs per variant first:
   - `silk/laser-circuit-{oled,light}-smart-folders-hardware.zip`
   - `silk/laser-circuit-{oled,light}-smart-folders-logo.zip`
   - `silk/laser-circuit-{oled,light}-icon-overlays.zip`
   - `silk/laser-circuit-{oled,light}-sounds.zip`
   - `silk/laser-circuit-{oled,light}-music.zip`
2. Record the Silk-assigned IDs in a JSON file (`silk_ids.json`), then re-run:
   ```bash
   .venv/bin/python scripts/package_release.py --author bboti86 --version 1.4.0 --silk-ids silk_ids.json
   ```
3. Upload the freshly linked `silk/laser-circuit-{oled,light}-theme.zip` Core Themes last! (Defaults to the Hardware pack; switch freely between **Hardware** and **Logo** in **Settings → Personalization → Themes → Smart folder icons**.)

## Standalone Sideloading (`Import ZIP`)
Transfer `standalone/laser-circuit-oled-v1.4.0-hardware-all-in-one.zip` or `...-logo-all-in-one.zip` (or `light`, or `static-lite` for static `.webp` wallpapers) to your handheld and open **Cocoon Settings → Personalization → Theme → Import ZIP**.

## Applying Pod Icons
Unzip `extras/laser-circuit-pod-icons-and-heroes.zip` and follow `HOW_TO_APPLY_PODS.txt`.
