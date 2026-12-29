# Release Notes — Laser Circuit OLED & Light v1.5.1 (Full WebP)

Author: **`bboti86`**

## Highlights
- **NEW (`v1.5.1`) — Full Cocoon `theme.json` Spec Compliance:** Converted all 3 `rgba(...)` shadow colors to `#AARRGGBB` hex (`#5900F0FF`, `#CCFFFFFF`, `#1F0F172A`), expanded `settings` to all 17 verified official keys (Glass material, animated corner cursor, dock shape, corner hints), added `website` & `credits` metadata, uppercase `OLED`/`LIGHT` `theme_mode`, and stripped missing audio keys from `static-lite` manifests.
- **NEW (`v1.5.0`) — Transparent Smart-Folder Heroes (All 74 OLED + 74 Light):** Outer static PCB borders are cleanly removed (`1920×1080` RGBA WebP, zero corner leak) so your **live 30 FPS animated top wallpaper** keeps moving seamlessly behind every smart-folder emblem and wordmark!
- **NEW (`v1.5.0`) — High-Contrast Dark-Titanium & Jewel Light Icons (All 117):** Light-mode grid icons are upgraded with bold dark-titanium metallic shells (solid hardware/consoles/controllers + self-transformed `atari2600`/`atarilynx` with zero ghosting) and crisp dark-outlined jewel tones (`scummvm`, `adobeflash`, `dreamcast`, thin Logo marks) so bottom-screen icons pop off `#F8F9FA` white.
- **NEW (`v1.5.0`) — Universal Dual-Mode Pods (`extras/` → `dual/`):** All 7 Pods (`settings`, `silk`, `flutter`, `leaflet`, `log`, `picnic`, `random`) now include a universal `dual/` set — transparent heroes + sealed dark-titanium icons + dual-contrast logos — perfect for switching between **`OLED`** and **`light`** Cocoon Presets without swapping shared Pod files!
- **Dual Mirrored Variants:** True `#000000` OLED Black & crisp Alabaster Light White.
- **Selectable Hardware & Logo Smart Folder Icon Editions:** Two consistent grid-icon editions per variant (keeping identical Heroes & wordmark Logos):
  - **Hardware Edition:** Physical consoles, computers, & arcade cabinets (`GameCube`, `Dreamcast`, `Saturn`, `PS1`, `Xbox`, `Xbox 360`, `Amiga 500`, `FBNeo` candy-cab) + classic controllers; zero mixed brand logos.
  - **Logo Edition:** Iconic brand symbols & razor-sharp monogram crests across 35 platforms (`Switch` Joy-Con snap mark, 3D `N64` N-cube, `SNES` 4-button diamond, `Game Gear` triad ovals, `WonderSwan` origami swan, `C=`, `C:\>`, `GBA`, `PS2`, `PS3`, `PSP`, `VITA`, Atari Fuji crests, and more).
- **Full WebP Optimization:** Smart Folders (`hero.webp`, `icon.webp`, `logo.webp`), overlays (`overlay.webp` + tiny `mask.png`), and static wallpapers (`external.webp`, `main.webp`) verified live on AYN Thor. *(Note: RGBA transparent heroes carry an alpha stream, so smart-folder packs are ~`8.5–11.4 MB` larger than `v1.4.0`'s opaque heroes.)*
- **Seamless 30 FPS Animated Wallpapers:** Dual-screen H.264 loops (`external.mp4` + `main.mp4`, ~1.4–2.0 MiB each) with trace-masked current waves, 8 comet pulse dots, and 2 orbiting laser beams.
- **60 Chamfered Per-Platform Corner Badges:** Delivered cleanly as standalone modular packs (no shadowing `default/` folder).
- **Custom Sci-Fi Industrial Audio:** Google Lyria 4 instrumental BGM (with built-in `"settings"` playlist block in `metadata.json`) + all 22 official Cocoon UI SFX per variant.
- **Redesigned PS2, PS3, Unplayed, Shortcut & Cyber Crown Favorites:** DualShock 2 + horizontal PS2, DualShock 3 + curved-top PS3, Play-button standby ring Unplayed, launch-arrow Shortcut, `alt1_crown` Favorites active (4 alternates in `extras/`).

## Bundle Inventory
| Group | File | Files | Size |
|---|---|---:|---:|
| `silk` | `silk/laser-circuit-oled-smart-folders-hardware.zip` | `224` | `39.91 MiB` |
| `silk` | `silk/laser-circuit-oled-smart-folders-logo.zip` | `224` | `40.49 MiB` |
| `silk` | `silk/laser-circuit-oled-icon-overlays.zip` | `122` | `4.37 MiB` |
| `silk` | `silk/laser-circuit-oled-sounds.zip` | `24` | `2.03 MiB` |
| `silk` | `silk/laser-circuit-oled-music.zip` | `3` | `4.03 MiB` |
| `silk` | `silk/laser-circuit-oled-theme.zip` | `6` | `5.06 MiB` |
| `standalone` | `standalone/laser-circuit-oled-v1.5.1-hardware-all-in-one.zip` | `371` | `51.43 MiB` |
| `standalone` | `standalone/laser-circuit-oled-v1.5.1-logo-all-in-one.zip` | `371` | `51.50 MiB` |
| `standalone` | `standalone/laser-circuit-oled-v1.5.1-static-lite.zip` | `4` | `1.58 MiB` |
| `silk` | `silk/laser-circuit-light-smart-folders-hardware.zip` | `224` | `32.49 MiB` |
| `silk` | `silk/laser-circuit-light-smart-folders-logo.zip` | `224` | `33.87 MiB` |
| `silk` | `silk/laser-circuit-light-icon-overlays.zip` | `122` | `4.45 MiB` |
| `silk` | `silk/laser-circuit-light-sounds.zip` | `24` | `2.88 MiB` |
| `silk` | `silk/laser-circuit-light-music.zip` | `3` | `4.95 MiB` |
| `silk` | `silk/laser-circuit-light-theme.zip` | `6` | `5.59 MiB` |
| `standalone` | `standalone/laser-circuit-light-v1.5.1-hardware-all-in-one.zip` | `371` | `44.70 MiB` |
| `standalone` | `standalone/laser-circuit-light-v1.5.1-logo-all-in-one.zip` | `371` | `45.56 MiB` |
| `standalone` | `standalone/laser-circuit-light-v1.5.1-static-lite.zip` | `4` | `2.45 MiB` |
| `extras` | `extras/laser-circuit-pod-icons-and-heroes.zip` | `64` | `7.70 MiB` |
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
   .venv/bin/python scripts/package_release.py --author bboti86 --version 1.5.1 --silk-ids silk_ids.json
   ```
3. Upload the freshly linked `silk/laser-circuit-{oled,light}-theme.zip` Core Themes last! (Defaults to the Hardware pack; switch freely between **Hardware** and **Logo** in **Settings → Personalization → Themes → Smart folder icons**.)

## Standalone Sideloading (`Import ZIP`)
Transfer `standalone/laser-circuit-oled-v1.5.1-hardware-all-in-one.zip` or `...-logo-all-in-one.zip` (or `light`, or `static-lite` for static `.webp` wallpapers) to your handheld and open **Cocoon Settings → Personalization → Theme → Import ZIP**.

## Applying Pod Icons
Unzip `extras/laser-circuit-pod-icons-and-heroes.zip` and follow `HOW_TO_APPLY_PODS.txt`.
