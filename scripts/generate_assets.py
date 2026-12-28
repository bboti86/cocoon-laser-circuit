#!/usr/bin/env python3
"""Batch-generate all OLED Black and multi-turn Light White Laser Circuit theme assets."""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from google import genai
from google.genai import types
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROFILE_PATH = PROJECT_ROOT / "device_profile.json"
STYLE_REF_PATH = PROJECT_ROOT / "build" / "laser-circuit-oled" / "wallpapers" / "external.png"

RAW_OLED = PROJECT_ROOT / "raw_assets" / "laser-circuit-oled"
RAW_LIGHT = PROJECT_ROOT / "raw_assets" / "laser-circuit-light"

BUILTIN_MOTIFS: dict[str, tuple[str, str]] = {
    "favorites": (
        "FAVORITES",
        "geometric five-pointed crystalline star crest sculpted from precision laser-carved circuitry",
    ),
    "recent": (
        "RECENT",
        "sleek circular chrono clock dial with segmented laser-etched time arcs and glowing hand pointers",
    ),
    "most_played": (
        "MOST PLAYED",
        "futuristic geometric champion trophy cup flanked by ascending vertical glowing telemetry bars",
    ),
    "unplayed": (
        "UNPLAYED",
        "iconic crisp futuristic right-pointing Play-Button triangle emblem suspended cleanly inside a sleek open segmented dashed circular standby ring (signifying an untouched game waiting to be played) accented by a sharp glowing molten-gold discovery sparkle star on the upper-right rim (pure Play triangle inside dashed standby ring ONLY, NO cube, NO box, NO text, NO numbers)",
    ),
    "newly_added": (
        "NEWLY ADDED",
        "precision orbital starburst plus-node emblem radiating four crisp circuit spark rays",
    ),
    "android_games": (
        "ANDROID GAMES",
        "sleek geometric cyber-gamepad controller fused with twin subtle droid antenna circuit accents",
    ),
    "emulators": (
        "EMULATORS",
        "high-density multi-core microchip processor die with radiating 45-degree retro console bus traces",
    ),
}

PLATFORM_MOTIFS: dict[str, tuple[str, str]] = {
    "snes": (
        "SNES",
        "classic rounded 16-bit console gamepad silhouette with a four-node diamond button cluster in glowing cyan, magenta, gold, and violet",
    ),
    "gba": (
        "GBA",
        "sleek wide horizontal handheld game console silhouette with recessed screen bezel and twin shoulder-trigger laser seams",
    ),
    "gb": (
        "GAME BOY",
        "iconic vertical classic handheld silhouette with square dot-matrix screen frame, cross D-pad, and diagonal speaker slots",
    ),
    "nds": (
        "NINTENDO DS",
        "sleek dual-screen hinged clamshell handheld silhouette with glowing stylus line along the lower edge",
    ),
    "3ds": (
        "NINTENDO 3DS",
        "layered dual-screen clamshell handheld with subtle stereoscopic triple-depth floating prism planes",
    ),
    "wiiu": (
        "WII U",
        "wide ergonomic touchscreen gamepad controller silhouette emitting crisp curved wireless signal arcs",
    ),
    "ps2": (
        "PS2",
        "unmistakable DualShock 2 twin-analog-stick gamepad controller in the foreground (sculpted dual handgrips, twin lower analog sticks, left cross D-pad, right four-button diamond of glowing triangle, circle, cross, and square, blank smooth shoulder triggers) paired cleanly in front of the iconic PlayStation 2 dual-tier stepped horizontal ribbed console monolith with clean flat top panel etched only with pure geometric PCB circuit traces, crisp horizontal disc tray seam, twin memory card slots, USB ports, and glowing cobalt-cyan power strip (NO embossed text, NO sideways logo, NO smudges or droplets)",
    ),
    "psp": (
        "PSP",
        "sleek pill-edged widescreen portable handheld silhouette accented by a glowing concentric optical disc ring",
    ),
    "psx": (
        "PSX",
        "precision retro optical CD-ROM disc encircled by sleek geometric triangle, circle, square, and cross laser nodes",
    ),
    "scummvm": (
        "SCUMMVM",
        "classic adventure quest compass rose combined with a retro geometric cursor arrow and ornate circuit key",
    ),
    "android": (
        "ANDROID",
        "minimalist geometric robot dome head with twin angled antennas and glowing circuit eyes",
    ),
    # Additional Nintendo
    "nes": (
        "NES",
        "iconic rectangular 8-bit console gamepad silhouette with cross D-pad and twin round A and B buttons etched in sharp circuit lines",
    ),
    "gbc": (
        "GAME BOY COLOR",
        "sleek vertical compact handheld silhouette with glowing screen bezel and subtle prismatic multi-color circuit spectrum accents",
    ),
    "n64": (
        "NINTENDO 64",
        "iconic three-pronged trident game controller silhouette paired with a glowing geometric 3D polyhedron cube wireframe",
    ),
    "gc": (
        "GAMECUBE",
        "iconic isometric floating cube emblem sculpted from interlocking ribbon-like laser-carved circuit pathways forming a sleek stylized G",
    ),
    "wii": (
        "WII",
        "sleek upright vertical minimalist console tower paired with a slender motion-wand silhouette emitting crisp curved sensor arcs",
    ),
    "switch": (
        "NINTENDO SWITCH",
        "sleek wide hybrid tablet console silhouette flanked by twin detachable controller rails glowing in electric cyan on the left and hot magenta on the right",
    ),
    "virtualboy": (
        "VIRTUAL BOY",
        "futuristic stereoscopic tripod visor headset silhouette emitting glowing crimson-magenta and electric cyan depth rings",
    ),
    "fds": (
        "FAMICOM DISK",
        "classic retro floppy diskette card silhouette featuring a glowing circular laser-etched magnetic read spindle and corner notch",
    ),
    # Additional Sony
    "ps3": (
        "PS3",
        "unmistakable DualShock 3 wireless twin-analog-stick gamepad controller in the foreground (sculpted rounded dual handgrips, twin lower analog sticks, left cross D-pad, right four-button diamond of glowing triangle, circle, cross, and square, small central circular home button node, blank smooth curved triggers) paired cleanly in front of the iconic PlayStation 3 curved-top horizontal console monolith with gently arched convex top housing etched cleanly with pure geometric PCB circuit traces, crisp recessed front slot-loading Blu-ray disc lip, chrome-accent front trim strip, and subtle glowing cobalt-cyan and hot-magenta touch power/eject indicators (NO embossed text, NO sideways logo, NO vertical standing slab)",
    ),
    "psvita": (
        "PS VITA",
        "sleek rounded-oval dual-analog-stick handheld silhouette accented by a glowing capacitive rear-touch diamond circuit grid",
    ),
    # Additional Sega
    "genesis": (
        "GENESIS",
        "iconic curved 16-bit console circular ring deck paired with a sleek boomerang six-button controller silhouette",
    ),
    "mastersystem": (
        "MASTER SYSTEM",
        "sharp angular geometric 8-bit grid-deck console silhouette accented by bold diagonal retro laser-circuit stripes",
    ),
    "gamegear": (
        "GAME GEAR",
        "curved chunky wide portable handheld silhouette with backlit landscape screen frame and twin diagonal action button nodes",
    ),
    "segacd": (
        "SEGA CD",
        "wide 16-bit console deck paired with an optical laser-read CD drive bay and glowing concentric spinning disc ring",
    ),
    "sega32x": (
        "SEGA 32X",
        "twin-wing domed expansion cartridge tower silhouette radiating crisp 32-bit parallel laser circuit bus lines",
    ),
    "saturn": (
        "SATURN",
        "ringed cosmic planet orb encircled by precision 45-degree laser-carved circuit orbital rings and sleek oval disc hatch geometry",
    ),
    "dreamcast": (
        "DREAMCAST",
        "iconic hypnotic spiral swirl energy vortex sculpted from glowing laser-orange and electric cyan concentric circuit traces",
    ),
    # Arcade / SNK / NEC
    "mame": (
        "ARCADE",
        "classic upright retro arcade cabinet silhouette with glowing marquee header, ball-top joystick, and six-button control deck",
    ),
    "fbneo": (
        "FINALBURN NEO",
        "blazing geometric arcade joystick rising from a sharp molten-gold and hot-magenta laser flame-circuit crest",
    ),
    "neogeo": (
        "NEO GEO",
        "sleek retro arcade fight-stick silhouette paired with twin interlocking golden-circuit geometric diamond chips",
    ),
    "ngpc": (
        "NEO GEO POCKET",
        "compact rounded portable handheld silhouette highlighting an iconic glowing circular microswitch thumbstick ring",
    ),
    "tg16": (
        "TURBOGRAFX-16",
        "sleek narrow retro card-slot console silhouette paired with an angled microchip HuCard sliding into glowing laser contacts",
    ),
    # Atari / Bandai / Computers / Indie
    "atari2600": (
        "ATARI 2600",
        "iconic classic single-button angled retro joystick silhouette accented by crisp horizontal louvered ridge circuit stripes",
    ),
    "atarilynx": (
        "ATARI LYNX",
        "wide angular ambidextrous retro handheld silhouette with chamfered outer corners and twin symmetric button clusters",
    ),
    "wonderswancolor": (
        "WONDERSWAN",
        "slim convertible landscape-and-portrait handheld silhouette showcasing dual-orientation diamond D-pad button clusters",
    ),
    "dos": (
        "DOS",
        "classic boxy retro CRT computer monitor silhouette displaying a bold glowing command-prompt chevron and underscore cursor carved in electric circuits",
    ),
    "windows": (
        "WINDOWS",
        "sleek geometric four-pane floating perspective window lattice forged from razor-sharp cyan and magenta laser circuits",
    ),
    "amiga": (
        "AMIGA",
        "iconic retro checkered bouncing sphere orb sculpted from glowing hot-magenta, laser-gold, and electric-cyan geometric circuit facets",
    ),
    "c64": (
        "COMMODORE 64",
        "classic wedge-shaped breadbin home computer keyboard silhouette streaked with crisp rainbow-neon laser trace stripes",
    ),
    "pico8": (
        "PICO-8",
        "bold, iconic geometric 8-bit pixel-stepped numeral '8' emblem (stylized blocky figure-8 fantasy-console icon) built from sharp interlocking neon laser-carved circuit blocks, micro-traces, and glowing solder nodes",
    ),
    "ports": (
        "PORTS",
        "futuristic bidirectional hyper-portal ring and docking conduit node linking interlocking cyan and magenta laser circuit pathways",
    ),
    # Missing platforms discovered from live AYN Thor inspection
    "atari5200": (
        "ATARI 5200",
        "iconic retro analog joystick controller featuring a tall sleek grip over a glowing 12-key numeric laser circuit keypad matrix",
    ),
    "atari7800": (
        "ATARI 7800",
        "sleek angular retro console deck paired with an iconic dual-button ProLine gamepad controller silhouette accented by metallic-silver and neon laser circuit stripes",
    ),
    "tg-cd": (
        "TURBOGRAFX-CD",
        "sleek retro optical CD-ROM expansion dock with a glowing concentric spinning laser disc ring fused to a classic compact gamepad silhouette",
    ),
    "adobeflash": (
        "ADOBE FLASH",
        "sleek italicized geometric lightning-bolt stylized 'f' emblem carved from glowing molten-orange (#FF6B00), hot-magenta (#FF00AA), and electric-cyan (#00F0FF) laser circuits",
    ),
    "xbox": (
        "XBOX",
        "bold geometric X-shaped monolithic cyber-core emblem intersecting glowing laser-etched circuit ribs with electric cyan (#00F0FF), emerald-cyan, and hot-magenta (#FF00AA) accents",
    ),
    "xbox360": (
        "XBOX 360",
        "sleek glowing concentric ring-of-light segmented circular power emblem split by a precision geometric X laser-circuit core",
    ),
    "shortcut": (
        "SHORTCUTS",
        "unmistakable universal app-shortcut symbol: a sleek chamfered rounded-square frame box with an open top-right corner and a bold, sweeping curved launch-shortcut arrow arching decisively up and outward toward the upper-right corner (the classic external-link shortcut arrow breaking cleanly out of a square app tile), sculpted from razor-sharp electric cyan (#00F0FF), hot magenta (#FF00AA), and laser-gold (#FF6B00) 45-degree PCB circuit traces (clean curved shortcut arrow exiting a square box ONLY, NO keyhole, NO vertical rocket, NO text)",
    ),
}

FAVORITES_ALTERNATIVES: dict[str, tuple[str, str, str]] = {
    "alt1_crown": (
        "FAVORITES",
        "majestic faceted royal cyber crown sculpted from molten laser-gold (#FF6B00), electric cyan (#00F0FF), and hot magenta (#FF00AA) circuit traces with active high-energy laser beams etching its sharp crown spires",
        "with tiny sharp geometric crown-point bevel notches integrated into the top of the letters",
    ),
    "alt2_heart_core": (
        "FAVORITES",
        "precision-faceted crystalline geometric reactor heart core radiating interlocking glowing micro-circuit arteries, solder nodes, and warm laser-gold pulse lines",
        "with crisp angular pulse-line circuit bevel cuts slicing horizontally through the bold letterforms",
    ),
    "alt3_prismatic_diamond": (
        "FAVORITES",
        "ultra-sleek multifaceted gemstone diamond actively carved by twin converging laser beams, emitting razor-sharp 45-degree cyan, magenta, and golden optical refraction rays",
        "with razor-sharp diamond-faceted prismatic bevel highlights on the letter edges",
    ),
    "alt4_winged_shield": (
        "FAVORITES",
        "futuristic hexagonal hall-of-fame arcade crest shield flanked by sharp geometric laser-etched circuit wings and a glowing molten-gold center star jewel",
        "styled as a bold championship esports emblem wordmark with sharp winged chamfered serifs",
    ),
}

POD_MOTIFS: dict[str, tuple[str, str]] = {
    "silk": (
        "SILK",
        "sleek luminous digital silk cocoon chrysalis entwined with geometric laser-carved thread spools and prism palette swatches",
    ),
    "flutter": (
        "FLUTTER",
        "sleek symmetrical geometric cyber-butterfly wings fused with a minimalist glowing handheld touchpad and keypad circuit core",
    ),
    "leaflet": (
        "LEAFLET",
        "crisp open holographic field-guide manual book accented by a geometric circuit leaf bookmark and sleek glowing laser stylus",
    ),
    "log": (
        "LOG",
        "precision futuristic chronometer dial combined with ascending glowing holographic activity bar-chart columns and circuit telemetry ticks",
    ),
    "picnic": (
        "PICNIC",
        "sleek chamfered holographic gallery photo frame showcasing faceted geometric cyber mountain peaks and a glowing circular camera aperture sun",
    ),
    "settings": (
        "SETTINGS",
        "precision-engineered futuristic hexagonal mechanical cogwheel gear housing a glowing laser-etched circuit core and micro-caliper accents",
    ),
    "random": (
        "RANDOM",
        "sleek isometric three-dimensional gaming die cube sculpted from razor-sharp neon circuit edges with glowing geometric pip dots",
    ),
}

HARDWARE_ICON_OVERRIDES: dict[str, tuple[str, str]] = {
    "gc": (
        "GAMECUBE",
        "iconic compact square Nintendo GameCube home console cube in crisp three-quarter isometric view with prominent circular top disc lid, rear carry handle bar, four front controller ports, and dual memory card slots",
    ),
    "dreamcast": (
        "DREAMCAST",
        "iconic compact slanted-top square Sega Dreamcast home console deck in clean three-quarter view with raised circular CD-ROM lid, twin side-edge power and open buttons, small front triangular LED accent, and four front controller ports",
    ),
    "saturn": (
        "SATURN",
        "iconic sleek wide Sega Saturn home console deck in crisp three-quarter view with prominent central circular CD-ROM hatch, twin slanted oval power and reset buttons, sculpted ribbed rear vents, and dual front controller ports",
    ),
    "psx": (
        "PSX",
        "iconic classic boxy PlayStation 1 original home console deck in clean three-quarter view with prominent central circular CD-ROM lid, flanking round power and lid-open buttons, rear ribbed vents, and twin front controller and memory card bays",
    ),
    "xbox": (
        "XBOX",
        "iconic chunky original Xbox home console monolith in crisp three-quarter view featuring its unmistakable deep beveled X-shaped top housing contour, central round jewel medallion, and four front controller ports",
    ),
    "xbox360": (
        "XBOX 360",
        "iconic sleek concave-waisted vertical Xbox 360 console tower in clean three-quarter view with a prominent glowing circular segmented power ring button, curved disc tray bezel, and dual front memory unit slots",
    ),
    "amiga": (
        "AMIGA",
        "iconic sleek wedge-shaped Amiga 500 home computer keyboard deck in clean three-quarter view with classic retro angled keycap rows, numeric keypad, side 3.5-inch floppy disk slot, and glowing power LED bars",
    ),
    "fbneo": (
        "FINALBURN NEO",
        "iconic compact Japanese candy-cab upright arcade cabinet in clean three-quarter view featuring a curved CRT screen frame, glowing top marquee header, and twin-player six-button ball-top joystick control deck",
    ),
}

LOGO_ICON_OVERRIDES: dict[str, tuple[str, str, str | None]] = {
    "snes": (
        "SNES",
        "iconic slanted four-button Super Famicom and SNES diamond emblem featuring four glowing circular gems in electric cyan, hot magenta, laser-gold, and ultraviolet set inside twin angled parallel pill-slot circuit bars",
        None,
    ),
    "nes": (
        "NES",
        "iconic chamfered retro-futuristic horizontal racing-pill emblem displaying ONLY the bold interlocking geometric circuit monogram 'NES' with razor-sharp 45-degree laser traces",
        "NES",
    ),
    "gba": (
        "GBA",
        "sleek horizontal aerodynamic bevelled wing-crest chevron displaying ONLY the bold futuristic interlocking circuit monogram 'GBA' etched in electric cyan, hot magenta, and laser-gold PCB traces",
        "GBA",
    ),
    "gb": (
        "GAME BOY",
        "clean tilted diagonal retro-futuristic pill badge displaying ONLY the bold italicized geometric circuit monogram 'GB' with subtle dot-matrix laser accents",
        "GB",
    ),
    "gbc": (
        "GAME BOY COLOR",
        "sleek prismatic split-spectrum angular emblem displaying ONLY the bold geometric circuit monogram 'GBC' accented by cyan, magenta, laser-gold, and ultraviolet prism traces",
        "GBC",
    ),
    "nds": (
        "NINTENDO DS",
        "iconic twin stacked floating dual-square display frame symbol paired cleanly with the bold geometric circuit monogram 'DS'",
        "DS",
    ),
    "3ds": (
        "NINTENDO 3DS",
        "iconic layered stereoscopic triple-depth floating prism crest displaying ONLY the bold futuristic circuit monogram '3DS'",
        "3DS",
    ),
    "n64": (
        "NINTENDO 64",
        "iconic bold three-dimensional isometric four-pillar architectural 'N' cube emblem with intersecting vertical columns and diagonal laser-carved circuit bridges in electric cyan, hot magenta, laser-gold, and ultraviolet (pure geometric 3D N cube ONLY, NO controller)",
        "N",
    ),
    "wii": (
        "WII",
        "sleek minimalist luminous cyber emblem displaying ONLY the smooth rounded-geometric circuit wordmark 'Wii' accented by twin subtle glowing wireless sensor dot nodes",
        "Wii",
    ),
    "wiiu": (
        "WII U",
        "iconic sleek rounded-frame circuit emblem displaying ONLY 'Wii U' with the bold 'U' housed cleanly inside a glowing chamfered capsule outline",
        "Wii U",
    ),
    "switch": (
        "NINTENDO SWITCH",
        "iconic symmetrical twin rounded-rectangle detachable controller-pair snap symbol (left solid-outline vertical half with upper circular joystick node, right mirror-inverted vertical half with lower circular joystick node, crisp narrow central vertical split gap) glowing in electric cyan on the left and hot magenta on the right with sharp 45-degree PCB circuit traces",
        None,
    ),
    "virtualboy": (
        "VIRTUAL BOY",
        "bold futuristic stereoscopic twin-V depth-prism circuit crest displaying ONLY the sharp geometric monogram 'VB' in hot magenta, molten laser-orange, and electric cyan",
        "VB",
    ),
    "fds": (
        "FAMICOM DISK",
        "iconic circular retro-futuristic magnetic disc ring crest displaying ONLY the crisp geometric circuit monogram 'FDS'",
        "FDS",
    ),
    "ps2": (
        "PS2",
        "iconic razor-sharp futuristic angular right-angle geometric monogram displaying ONLY 'PS2' built from sleek parallel electric-cyan and cobalt-magenta laser-carved circuit bars",
        "PS2",
    ),
    "ps3": (
        "PS3",
        "iconic sleek sweeping curved cyber monogram displaying ONLY 'PS3' sculpted from glowing electric cyan, ultraviolet, and hot magenta laser circuit lines",
        "PS3",
    ),
    "psp": (
        "PSP",
        "iconic ultra-wide sleek minimalist continuous-stroke futuristic monogram displaying ONLY 'PSP' etched in glowing cyan and magenta laser circuits",
        "PSP",
    ),
    "psvita": (
        "PS VITA",
        "sleek streamlined cyber-wing crest displaying ONLY the bold futuristic circuit monogram 'VITA' accented by subtle diamond touch-grid traces",
        "VITA",
    ),
    "genesis": (
        "GENESIS",
        "bold retro-futuristic horizontal double-line split-stripe cyber-ring crest displaying ONLY the iconic circuit monogram 'GEN'",
        "GEN",
    ),
    "mastersystem": (
        "MASTER SYSTEM",
        "sharp angular geometric 8-bit diagonal-stripe grid crest displaying ONLY the bold circuit monogram 'SMS'",
        "SMS",
    ),
    "gamegear": (
        "GAME GEAR",
        "iconic three-color overlapping tilted oval triad emblem (three crisp glowing intersecting tilted oval rings in electric cyan, hot magenta, and laser-gold sculpted from razor-sharp PCB circuit traces — pure 3-oval symbol ONLY, NO handheld)",
        None,
    ),
    "segacd": (
        "SEGA CD",
        "glowing concentric optical laser disc ring crest crossed by the crisp futuristic circuit monogram 'CD'",
        "CD",
    ),
    "sega32x": (
        "SEGA 32X",
        "bold aggressive high-voltage cyber-circuit emblem displaying ONLY '32X' with a glowing laser-spark X cross",
        "32X",
    ),
    "mame": (
        "ARCADE",
        "bold chamfered hexagonal retro-arcade championship crest displaying ONLY the crisp neon laser-circuit monogram 'MAME'",
        "MAME",
    ),
    "fbneo": (
        "FINALBURN NEO",
        "blazing molten-gold and hot-magenta cyber-phoenix flame shield crest displaying ONLY the crisp geometric monogram 'FBN' (pure flame emblem ONLY, NO joystick)",
        "FBN",
    ),
    "neogeo": (
        "NEO GEO",
        "iconic bold interlocking twin golden-cyan geometric diamond emblem displaying ONLY the crisp futuristic monogram 'NG'",
        "NG",
    ),
    "ngpc": (
        "NEO GEO POCKET",
        "sleek circular laser-circuit ring crest with twin interlocking diamond accents displaying ONLY the compact monogram 'NGP'",
        "NGP",
    ),
    "tg16": (
        "TURBOGRAFX-16",
        "sleek high-speed diagonal turbo-chevron circuit emblem displaying ONLY the crisp geometric monogram 'TG16'",
        "TG16",
    ),
    "tg-cd": (
        "TURBOGRAFX-CD",
        "sleek glowing concentric optical disc ring fused with a diagonal speed-chevron emblem displaying ONLY the crisp geometric monogram 'TGCD'",
        "TGCD",
    ),
    "atari2600": (
        "ATARI 2600",
        "iconic symmetrical three-pillar outward-sweeping Fuji-mountain laser circuit crest paired cleanly above the compact bold geometric numeral '2600'",
        "2600",
    ),
    "atari5200": (
        "ATARI 5200",
        "iconic symmetrical three-pillar outward-sweeping Fuji-mountain laser circuit crest paired cleanly above the compact bold geometric numeral '5200'",
        "5200",
    ),
    "atari7800": (
        "ATARI 7800",
        "iconic symmetrical three-pillar outward-sweeping Fuji-mountain laser circuit crest paired cleanly above the compact bold geometric numeral '7800'",
        "7800",
    ),
    "atarilynx": (
        "ATARI LYNX",
        "sleek angular cyber claw-slash speed crest displaying ONLY the crisp futuristic monogram 'LYNX'",
        "LYNX",
    ),
    "wonderswancolor": (
        "WONDERSWAN",
        "graceful minimalist origami-geometric cyber-swan crest silhouette sculpted from razor-sharp electric cyan, hot magenta, and laser-gold 45-degree PCB circuit traces (pure swan symbol ONLY, NO handheld)",
        None,
    ),
    "dos": (
        "DOS",
        "bold glowing retro command-prompt emblem displaying ONLY 'C:\\>' carved from razor-sharp electric cyan and molten laser-gold circuit traces (pure prompt emblem ONLY, NO monitor)",
        "C:\\>",
    ),
    "c64": (
        "COMMODORE 64",
        "iconic geometric Commodore open-ring 'C=' emblem with twin horizontal glowing cyan and hot-magenta circuit speed-flag bars (pure C= symbol ONLY, NO keyboard)",
        "C=",
    ),
}

LIGHT_SUBSTRATE_RULES = (
    "LIGHT WHITE EDITION COLOR INVERSION: Keep the EXACT circuit trace geometry, angles, layout, "
    "emblem shape, and composition identical to the input image. Transform the pure pitch-black "
    "#000000 background into a crisp, ultra-clean alabaster white (#F8F9FA to #FFFFFF) matte "
    "surface. Convert all glowing neon traces into razor-sharp, high-contrast laser-etched "
    "iridescent electric cyan (#0099CC), deep cobalt blue (#1D4ED8), vibrant coral-magenta "
    "(#E11D74), and crisp amber-orange (#EA580C) pathways with subtle delicate specular edge glow "
    "so they look etched into polished white ceramic PCB hardware. Keep the center safe zone "
    "clean bright alabaster white with zero muddiness, zero dark smudges, and zero text."
)

LIGHT_TRANSPARENT_RULES = (
    "LIGHT WHITE EDITION ON SOLID WHITE: Keep the EXACT object/frame/wordmark silhouette, line "
    "geometry, proportions, and layout identical to the input image. Replace ALL pure black "
    "#000000 background pixels AND ANY dark black/navy interior fill panels inside the object "
    "completely with crisp pure white #FFFFFF (zero shadows, zero vignette, zero dark solid fills, "
    "zero gradients on the background). Recolor the glowing neon elements and outlines into vivid, "
    "ultra-crisp, high-contrast laser-etched iridescent cyan (#0099CC), deep cobalt blue "
    "(#1D4ED8), vibrant coral-magenta (#E11D74), and amber-orange (#EA580C) so every detail "
    "stands out razor-sharp and luminous against pure white #FFFFFF."
)


@dataclass(frozen=True)
class AssetTask:
    key: str
    rel_path: str
    kind: str  # wallpaper_ext | wallpaper_main | overlay | hero | icon | logo
    aspect_ratio: str
    image_size: str
    oled_prompt: str
    light_prompt: str
    use_style_ref: bool
    fallback_aspect: str | None = None
    ref_override: str | None = None


_print_lock = threading.Lock()
_thread_local = threading.local()


def log(msg: str) -> None:
    with _print_lock:
        print(msg, flush=True)


def load_dotenv_if_present(env_path: Path) -> None:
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


def get_client() -> genai.Client:
    client = getattr(_thread_local, "client", None)
    if client is None:
        client = genai.Client(http_options=types.HttpOptions(timeout=90_000))
        _thread_local.client = client
    return client


def extract_image_bytes(data: object) -> bytes:
    if isinstance(data, bytes):
        return data
    if isinstance(data, str):
        return base64.b64decode(data)
    raise TypeError(f"Unsupported image data type: {type(data)!r}")


def _call_model_once(
    model: str,
    prompt: str,
    aspect_ratio: str,
    image_size: str,
    ref_bytes: bytes | None,
    ref_mime: str = "image/png",
) -> tuple[bytes, str, str | None, str]:
    client = get_client()
    try:
        if ref_bytes is not None:
            inter_input: object = [
                {"type": "text", "text": prompt},
                {
                    "type": "image",
                    "data": base64.b64encode(ref_bytes).decode("utf-8"),
                    "mime_type": ref_mime,
                },
            ]
        else:
            inter_input = prompt

        interaction = client.interactions.create(
            model=model,
            input=inter_input,
            response_format={
                "type": "image",
                "aspect_ratio": aspect_ratio,
                "image_size": image_size,
            },
        )
        out_img = getattr(interaction, "output_image", None)
        if out_img is None or not getattr(out_img, "data", None):
            raise RuntimeError(f"No output_image returned (status={getattr(interaction, 'status', None)})")
        return (
            extract_image_bytes(out_img.data),
            getattr(out_img, "mime_type", None) or "unknown",
            getattr(interaction, "id", None),
            "interactions.create",
        )
    except Exception as inter_exc:
        # Fallback cleanly to generate_content for models/ratios rejected by interactions.create
        contents: object = prompt
        if ref_bytes is not None:
            contents = [
                types.Part.from_text(text=prompt),
                types.Part.from_bytes(data=ref_bytes, mime_type=ref_mime),
            ]
        try:
            response = client.models.generate_content(
                model=model,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_modalities=["IMAGE"],
                    image_config=types.ImageConfig(
                        aspect_ratio=aspect_ratio,
                        image_size=image_size,
                    ),
                ),
            )
            for cand in response.candidates or []:
                if not cand.content:
                    continue
                for part in cand.content.parts or []:
                    inline = getattr(part, "inline_data", None)
                    if inline and getattr(inline, "data", None):
                        return (
                            extract_image_bytes(inline.data),
                            getattr(inline, "mime_type", None) or "unknown",
                            None,
                            "models.generate_content",
                        )
            raise RuntimeError("No image inline_data returned by models.generate_content")
        except Exception as gc_exc:
            raise RuntimeError(
                f"interactions={inter_exc} | generate_content={gc_exc}"
            ) from gc_exc


def call_with_retry(
    model: str,
    prompt: str,
    aspect_ratio: str,
    image_size: str,
    ref_bytes: bytes | None,
    fallback_aspect: str | None = None,
    max_attempts: int = 5,
) -> tuple[bytes, str, str | None, str, str]:
    used_aspect = aspect_ratio
    last_err: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            img_bytes, mime_type, inter_id, api_path = _call_model_once(
                model=model,
                prompt=prompt,
                aspect_ratio=used_aspect,
                image_size=image_size,
                ref_bytes=ref_bytes,
            )
            return img_bytes, mime_type, inter_id, api_path, used_aspect
        except Exception as exc:
            last_err = exc
            msg = str(exc).lower()
            if fallback_aspect and used_aspect != fallback_aspect and (
                "aspect" in msg or "invalid_argument" in msg or "not supported" in msg or "400" in msg
            ):
                log(f"[warn] Aspect ratio {used_aspect} rejected; switching to fallback {fallback_aspect}")
                used_aspect = fallback_aspect
                continue
            sleep_s = min(45.0, (2.0 ** attempt) + random.uniform(0.3, 1.8))
            if attempt < max_attempts:
                log(f"[retry {attempt}/{max_attempts - 1}] sleeping {sleep_s:.1f}s after error: {str(exc)[:180]}")
                time.sleep(sleep_s)
    assert last_err is not None
    raise last_err


def save_png_atomic(img_bytes: bytes, out_path: Path, meta_path: Path, meta: dict[str, object]) -> list[int]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_png = out_path.with_suffix(".tmp.png")
    with Image.open(io.BytesIO(img_bytes)) as im:
        im.load()
        raw_size = list(im.size)
        im.convert("RGB").save(tmp_png, format="PNG")
    tmp_png.replace(out_path)
    meta["raw_size"] = raw_size
    tmp_meta = meta_path.with_suffix(".tmp.json")
    tmp_meta.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    tmp_meta.replace(meta_path)
    return raw_size


def make_hero_prompt(label: str, motif: str) -> str:
    no_num = "" if ("numeral" in motif or "figure-8" in motif or "12-key" in motif) else "zero numbers, "
    no_let = "" if ("stylized 'f'" in motif or "X-shaped" in motif or "geometric X" in motif) else "zero letters, "
    return (
        f"Full-screen 16:9 OLED dark wallpaper hero banner for a retro gaming '{label}' smart folder, "
        "strictly matching the exact laser-carved PCB circuit aesthetic, razor-sharp 45-degree and "
        "90-degree trace geometry, and neon color palette of the reference image on a pure pitch-black "
        "#000000 background. Along the outer left, right, and bottom-corner perimeter, render matching "
        "precision electric cyan (#00F0FF) and hot magenta (#FF00AA) laser-etched circuit traces with "
        f"tiny solder vias. In the upper-center focal zone, render a stunning, geometric {motif}, "
        "sculpted from glowing molten laser-gold (#FF6B00), electric cyan (#00F0FF), and hot magenta "
        "(#FF00AA) circuit pathways with subtle ultraviolet (#6A00FF) accents and crisp active laser "
        "etching sparks. CRITICAL SAFE ZONES: Keep the very top 6% status bar strip (especially top-left "
        "and top-right corners) dark and clean #000000. Keep the lower-center band (bottom 22%) calm "
        "pure #000000 so launcher title text and logos sit cleanly over it. "
        f"NEGATIVE CONSTRAINTS: Zero text, {no_let}{no_num}zero words, zero logos, zero "
        "buttons, zero UI mockups, zero watermarks."
    )


def make_icon_prompt(label: str, motif: str) -> str:
    no_num = "" if ("numeral" in motif or "figure-8" in motif or "12-key" in motif) else "zero numbers, "
    no_let = "" if ("stylized 'f'" in motif or "X-shaped" in motif or "geometric X" in motif) else "zero letters, "
    return (
        f"Centered 1:1 square app emblem icon representing '{label}' for a high-tech retro gaming "
        "handheld launcher. Render a single bold, clean, symmetrical, precision-engineered "
        f"{motif}, strictly matching the laser-carved PCB circuit style, razor-sharp 45-degree and "
        "90-degree traces, and neon palette of the reference image (electric cyan #00F0FF, hot magenta "
        "#FF00AA, molten laser-gold #FF6B00 focal highlights, subtle ultraviolet #6A00FF accents). "
        "CRITICAL BACKGROUND: Place the emblem centered with generous 14% pure empty margin on ALL four "
        "sides on a 100% flat, pure solid pitch-black #000000 background (no outer frame box, no "
        "ground shadow, no fog, no circular badge backdrop). "
        f"NEGATIVE CONSTRAINTS: Zero text, {no_let}zero words, {no_num}zero watermarks."
    )


def make_logo_icon_prompt(label: str, motif: str, allow_glyphs: str | None = None) -> str:
    if allow_glyphs is None:
        constraints = "NEGATIVE CONSTRAINTS: Zero text, zero letters, zero words, zero numbers, zero watermarks."
    else:
        constraints = (
            f"SPELLING & NEGATIVE CONSTRAINTS: Display ONLY the exact iconic monogram '{allow_glyphs}' "
            "spelled PERFECTLY with zero typos, zero extra letters or numbers, zero taglines, zero "
            "console hardware, and zero watermarks."
        )
    return (
        f"Centered 1:1 square app emblem icon representing '{label}' for a high-tech retro gaming "
        "handheld launcher. Render a single bold, clean, symmetrical, precision-engineered "
        f"{motif}, strictly matching the laser-carved PCB circuit style, razor-sharp 45-degree and "
        "90-degree traces, and neon palette of the reference image (electric cyan #00F0FF, hot magenta "
        "#FF00AA, molten laser-gold #FF6B00 focal highlights, subtle ultraviolet #6A00FF accents). "
        "CRITICAL BACKGROUND: Place the emblem centered with generous 14% pure empty margin on ALL four "
        "sides on a 100% flat, pure solid pitch-black #000000 background (no outer frame box, no "
        "ground shadow, no fog, no circular badge backdrop). "
        f"{constraints}"
    )


def make_logo_prompt(wordmark: str, extra_style: str = "") -> str:
    style_bit = f" {extra_style.strip()}" if extra_style else ""
    return (
        f"Ultra-crisp wide horizontal futuristic wordmark logo displaying ONLY the exact text "
        f"'{wordmark}' in bold, clean, geometric wide sans-serif display typography{style_bit}. Spell "
        f"'{wordmark}' PERFECTLY with zero typos or extra characters. Style the letterforms with "
        "precision laser-carved electric circuit bevel cuts, razor-sharp electric cyan (#00F0FF) to "
        "hot magenta (#FF00AA) gradient fill/edge glow, and tiny subtle laser orange-gold (#FF6B00) "
        "spark accents on one or two sharp corners, strictly matching the neon hardware aesthetic of "
        "the reference image. Centered horizontally with generous empty margin on all sides on a 100% "
        "flat, solid pure pitch-black #000000 background. No box border, no background grid, no icons, "
        "no taglines, no extra symbols, no watermarks."
    )


def build_task_list(builtin_folders: list[str], platforms: list[str]) -> list[AssetTask]:
    tasks: list[AssetTask] = [
        AssetTask(
            key="wallpapers/external",
            rel_path="wallpapers/external.png",
            kind="wallpaper_ext",
            aspect_ratio="16:9",
            image_size="2K",
            oled_prompt="(cached anchor)",
            light_prompt=LIGHT_SUBSTRATE_RULES,
            use_style_ref=False,
        ),
        AssetTask(
            key="wallpapers/external_clean_frame",
            rel_path="wallpapers/external_clean_frame.png",
            kind="wallpaper_ext",
            aspect_ratio="16:9",
            image_size="2K",
            oled_prompt=(
                "EXACT PIXEL-ALIGNED CLEAN PCB FRAME EDIT OF THE INPUT IMAGE: Keep EVERY single "
                "electric cyan (#00F0FF), hot magenta (#FF00AA), cobalt blue, and ultraviolet "
                "circuit trace, solder pad, via, and corner bus line in the EXACT SAME pixel "
                "positions, widths, and geometry as the input image. Remove ONLY the orange-gold "
                "starburst sparks, fiery flare rays, bright orange spark blooms, and the two "
                "diagonal orange laser beams, cleanly restoring the crisp continuous cyan/magenta "
                "PCB traces underneath where each spark was. Keep the entire central octagonal "
                "safe zone 100% pure pitch-black #000000. Zero sparks, zero beams, zero text, "
                "zero emblems, zero logos."
            ),
            light_prompt=LIGHT_SUBSTRATE_RULES + " Keep ZERO orange starburst sparks and ZERO diagonal laser beams; only crisp clean PCB circuit traces on alabaster white.",
            use_style_ref=True,
        ),
        AssetTask(
            key="wallpapers/main",
            rel_path="wallpapers/main.png",
            kind="wallpaper_main",
            aspect_ratio="5:4",
            image_size="2K",
            oled_prompt=(
                "Ultra-crisp near-square 5:4 dark OLED wallpaper background designed for the LOWER "
                "secondary control screen of a dual-screen retro gaming handheld, strictly matching "
                "the exact laser-carved PCB circuit aesthetic, razor-sharp 45-degree and 90-degree "
                "traces, neon cyan (#00F0FF), hot magenta (#FF00AA), ultraviolet (#6A00FF), and "
                "laser orange-gold (#FF6B00) sparks of the reference top-screen image on a pure "
                "pitch-black #000000 background. CONTINUITY: Align primary cyan/magenta bus lines "
                "flowing gently upward toward the top-left and top-right corners to visually continue "
                "from the top screen across the hinge, while keeping the top-center edge dark. "
                "Concentrate dense circuit geometry strictly along the outer 16% perimeter and four "
                "corners; keep the ENTIRE central 68% completely calm pure #000000 black for game "
                "grids and controls. Zero text, zero letters, zero numbers, zero UI, zero watermarks."
            ),
            light_prompt=LIGHT_SUBSTRATE_RULES,
            use_style_ref=True,
        ),
        AssetTask(
            key="wallpapers/main_clean_frame",
            rel_path="wallpapers/main_clean_frame.png",
            kind="wallpaper_main",
            aspect_ratio="5:4",
            image_size="2K",
            oled_prompt=(
                "EXACT PIXEL-ALIGNED CLEAN PCB FRAME EDIT OF THE INPUT IMAGE: Keep EVERY single "
                "electric cyan (#00F0FF), hot magenta (#FF00AA), cobalt blue, and ultraviolet "
                "circuit trace, solder pad, via, and corner bus line in the EXACT SAME pixel "
                "positions, widths, and 5:4 geometry as the input image. Remove ONLY the orange-gold "
                "starburst sparks, fiery flare rays, bright orange spark blooms, and all diagonal "
                "orange laser beams, cleanly restoring the crisp continuous cyan/magenta PCB traces "
                "underneath where each spark was. Keep the entire central safe zone 100% pure "
                "pitch-black #000000. Zero sparks, zero beams, zero text, zero emblems, zero logos."
            ),
            light_prompt=LIGHT_SUBSTRATE_RULES + " Keep ZERO orange starburst sparks and ZERO diagonal laser beams; only crisp clean PCB circuit traces on alabaster white.",
            use_style_ref=True,
            ref_override="wallpapers/main.png",
        ),
        AssetTask(
            key="icon_overlays/default/overlay",
            rel_path="icon_overlays/default/overlay.png",
            kind="overlay",
            aspect_ratio="1:1",
            image_size="1K",
            oled_prompt="(cached anchor)",
            light_prompt=(
                LIGHT_TRANSPARENT_RULES
                + " CRITICAL: The entire inner 84% square interior AND the outer corners outside "
                "the rounded border MUST remain 100% flat pure solid #FFFFFF white with zero haze, "
                "zero gridlines, zero shadow, and zero center emblem."
            ),
            use_style_ref=True,
        ),
    ]

    for fid in builtin_folders:
        wordmark, motif = BUILTIN_MOTIFS.get(fid, (fid.replace("_", " ").upper(), f"sleek geometric emblem for {fid}"))
        base = f"smart_folders/{fid}"
        tasks.append(
            AssetTask(
                key=f"{base}/hero",
                rel_path=f"{base}/hero.png",
                kind="hero",
                aspect_ratio="16:9",
                image_size="2K",
                oled_prompt=make_hero_prompt(wordmark, motif),
                light_prompt=LIGHT_SUBSTRATE_RULES,
                use_style_ref=True,
            )
        )
        tasks.append(
            AssetTask(
                key=f"{base}/icon",
                rel_path=f"{base}/icon.png",
                kind="icon",
                aspect_ratio="1:1",
                image_size="1K",
                oled_prompt=make_icon_prompt(wordmark, motif),
                light_prompt=LIGHT_TRANSPARENT_RULES,
                use_style_ref=True,
            )
        )
        tasks.append(
            AssetTask(
                key=f"{base}/logo",
                rel_path=f"{base}/logo.png",
                kind="logo",
                aspect_ratio="4:1",
                image_size="1K",
                oled_prompt=make_logo_prompt(wordmark),
                light_prompt=LIGHT_TRANSPARENT_RULES + f" Keep the exact spelling '{wordmark}'.",
                use_style_ref=True,
                fallback_aspect="16:9",
            )
        )

    hardware_hero_platforms = {"gc", "saturn", "dreamcast", "amiga", "xbox", "xbox360"}
    for pid in platforms:
        wordmark, motif = PLATFORM_MOTIFS.get(pid, (pid.upper(), f"classic retro console silhouette for {pid}"))
        hero_motif = HARDWARE_ICON_OVERRIDES[pid][1] if pid in hardware_hero_platforms else motif
        base = f"smart_folders/by_platform/{pid}"
        tasks.append(
            AssetTask(
                key=f"{base}/hero",
                rel_path=f"{base}/hero.png",
                kind="hero",
                aspect_ratio="16:9",
                image_size="2K",
                oled_prompt=make_hero_prompt(wordmark, hero_motif),
                light_prompt=LIGHT_SUBSTRATE_RULES,
                use_style_ref=True,
            )
        )
        tasks.append(
            AssetTask(
                key=f"{base}/icon",
                rel_path=f"{base}/icon.png",
                kind="icon",
                aspect_ratio="1:1",
                image_size="1K",
                oled_prompt=make_icon_prompt(wordmark, motif),
                light_prompt=LIGHT_TRANSPARENT_RULES,
                use_style_ref=True,
            )
        )
        tasks.append(
            AssetTask(
                key=f"{base}/logo",
                rel_path=f"{base}/logo.png",
                kind="logo",
                aspect_ratio="4:1",
                image_size="1K",
                oled_prompt=make_logo_prompt(wordmark),
                light_prompt=LIGHT_TRANSPARENT_RULES + f" Keep the exact spelling '{wordmark}'.",
                use_style_ref=True,
                fallback_aspect="16:9",
            )
        )
    for alt_id, (wordmark, motif, logo_style) in FAVORITES_ALTERNATIVES.items():
        base = f"favorites_alternatives/{alt_id}"
        tasks.append(
            AssetTask(
                key=f"{base}/hero",
                rel_path=f"{base}/hero.png",
                kind="fav_alt",
                aspect_ratio="16:9",
                image_size="2K",
                oled_prompt=make_hero_prompt(f"FAVORITES ({alt_id})", motif),
                light_prompt=LIGHT_SUBSTRATE_RULES,
                use_style_ref=True,
            )
        )
        tasks.append(
            AssetTask(
                key=f"{base}/icon",
                rel_path=f"{base}/icon.png",
                kind="fav_alt",
                aspect_ratio="1:1",
                image_size="1K",
                oled_prompt=make_icon_prompt(f"FAVORITES ({alt_id})", motif),
                light_prompt=LIGHT_TRANSPARENT_RULES,
                use_style_ref=True,
            )
        )
        tasks.append(
            AssetTask(
                key=f"{base}/logo",
                rel_path=f"{base}/logo.png",
                kind="fav_alt",
                aspect_ratio="4:1",
                image_size="1K",
                oled_prompt=make_logo_prompt(wordmark, logo_style),
                light_prompt=LIGHT_TRANSPARENT_RULES + f" Keep the exact spelling '{wordmark}'.",
                use_style_ref=True,
                fallback_aspect="16:9",
            )
        )
    for pid, (wordmark, motif) in POD_MOTIFS.items():
        base = f"pods/{pid}"
        tasks.append(
            AssetTask(
                key=f"{base}/hero",
                rel_path=f"{base}/hero.png",
                kind="pod",
                aspect_ratio="16:9",
                image_size="2K",
                oled_prompt=make_hero_prompt(wordmark, motif),
                light_prompt=LIGHT_SUBSTRATE_RULES,
                use_style_ref=True,
            )
        )
        tasks.append(
            AssetTask(
                key=f"{base}/icon",
                rel_path=f"{base}/icon.png",
                kind="pod",
                aspect_ratio="1:1",
                image_size="1K",
                oled_prompt=make_icon_prompt(wordmark, motif),
                light_prompt=LIGHT_TRANSPARENT_RULES,
                use_style_ref=True,
            )
        )
        tasks.append(
            AssetTask(
                key=f"{base}/logo",
                rel_path=f"{base}/logo.png",
                kind="pod",
                aspect_ratio="4:1",
                image_size="1K",
                oled_prompt=make_logo_prompt(wordmark),
                light_prompt=LIGHT_TRANSPARENT_RULES + f" Keep the exact spelling '{wordmark}'.",
                use_style_ref=True,
                fallback_aspect="16:9",
            )
        )
    for pid, (wordmark, motif) in HARDWARE_ICON_OVERRIDES.items():
        tasks.append(
            AssetTask(
                key=f"icon_variants/hardware/{pid}",
                rel_path=f"icon_variants/hardware/{pid}/icon.png",
                kind="icon_hardware",
                aspect_ratio="1:1",
                image_size="1K",
                oled_prompt=make_icon_prompt(wordmark, motif),
                light_prompt=LIGHT_TRANSPARENT_RULES,
                use_style_ref=True,
            )
        )
    for pid, (wordmark, motif, allow_glyphs) in LOGO_ICON_OVERRIDES.items():
        light_extra = f" Keep the exact monogram '{allow_glyphs}' crisp and unchanged." if allow_glyphs is not None else ""
        tasks.append(
            AssetTask(
                key=f"icon_variants/logo/{pid}",
                rel_path=f"icon_variants/logo/{pid}/icon.png",
                kind="icon_logo",
                aspect_ratio="1:1",
                image_size="1K",
                oled_prompt=make_logo_icon_prompt(wordmark, motif, allow_glyphs),
                light_prompt=LIGHT_TRANSPARENT_RULES + light_extra,
                use_style_ref=True,
            )
        )
    return tasks


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="gemini-nano-banana-3", help="Gemini image model ID")
    parser.add_argument("--workers", type=int, default=6, help="Parallel worker count")
    parser.add_argument("--stage", choices=["all", "stage1", "folders", "fav_alts", "pods", "icon_variants"], default="all")
    parser.add_argument("--icon-style", choices=["both", "hardware", "logo"], default="both", help="Filter icon_variants stage by style")
    parser.add_argument("--variant", choices=["both", "oled", "light"], default="both")
    parser.add_argument("--only", action="append", default=[], help="Generate only matching task key substring(s)")
    parser.add_argument("--force", action="store_true", help="Regenerate even if raw PNG exists")
    args = parser.parse_args()

    load_dotenv_if_present(PROJECT_ROOT / ".env")
    profile = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    builtin_folders = list(profile["builtin_folders"])
    platforms = list(profile["target_platforms"])

    if not STYLE_REF_PATH.is_file():
        print(f"ERROR: Style anchor missing: {STYLE_REF_PATH}", file=sys.stderr)
        return 2
    style_ref_bytes = STYLE_REF_PATH.read_bytes()

    tasks = build_task_list(builtin_folders, platforms)
    if args.stage == "stage1":
        tasks = [t for t in tasks if t.kind in ("wallpaper_ext", "wallpaper_main", "overlay")]
    elif args.stage == "folders":
        tasks = [t for t in tasks if t.kind in ("hero", "icon", "logo")]
    elif args.stage == "fav_alts":
        tasks = [t for t in tasks if t.kind == "fav_alt"]
    elif args.stage == "pods":
        tasks = [t for t in tasks if t.kind == "pod"]
    elif args.stage == "icon_variants":
        if args.icon_style == "hardware":
            tasks = [t for t in tasks if t.kind == "icon_hardware"]
        elif args.icon_style == "logo":
            tasks = [t for t in tasks if t.kind == "icon_logo"]
        else:
            tasks = [t for t in tasks if t.kind in ("icon_hardware", "icon_logo")]
    if args.only:
        tasks = [t for t in tasks if any(sub in t.key for sub in args.only)]

    if not tasks:
        print("No tasks matched filters.")
        return 0

    def _task_paths(task: AssetTask) -> tuple[Path, Path]:
        if task.kind == "fav_alt":
            _, alt_id, fname = task.rel_path.split("/")
            op = PROJECT_ROOT / "raw_assets" / "favorites_alternatives" / alt_id / "oled" / fname
            lp = PROJECT_ROOT / "raw_assets" / "favorites_alternatives" / alt_id / "light" / fname
            return op, lp
        if task.kind in ("icon_hardware", "icon_logo"):
            _, style, pid, fname = task.rel_path.split("/")
            op = PROJECT_ROOT / "raw_assets" / "icon_variants" / style / "oled" / pid / fname
            lp = PROJECT_ROOT / "raw_assets" / "icon_variants" / style / "light" / pid / fname
            return op, lp
        return RAW_OLED / task.rel_path, RAW_LIGHT / task.rel_path

    need_api = False
    for t in tasks:
        op, lp = _task_paths(t)
        if args.variant in ("both", "oled") and (args.force or not op.is_file()):
            need_api = True
        if args.variant in ("both", "light") and (args.force or not lp.is_file()):
            need_api = True
    if need_api and not os.environ.get("GEMINI_API_KEY"):
        print("ERROR: GEMINI_API_KEY is not set in environment or .env", file=sys.stderr)
        return 2

    total = len(tasks)
    log(f"[start] {total} asset pairs | model={args.model} | workers={args.workers} | variant={args.variant} | force={args.force}")
    completed = 0
    errors: list[tuple[str, str]] = []
    count_lock = threading.Lock()
    stats = {"oled_gen": 0, "oled_skip": 0, "light_gen": 0, "light_skip": 0}

    def run_pair(task: AssetTask) -> None:
        nonlocal completed
        oled_path, light_path = _task_paths(task)
        oled_meta = oled_path.with_suffix(".meta.json")
        light_meta = light_path.with_suffix(".meta.json")

        # 1. OLED
        if args.variant in ("both", "oled") or not oled_path.is_file():
            if oled_path.is_file() and not args.force:
                with count_lock:
                    stats["oled_skip"] += 1
            else:
                if task.oled_prompt == "(cached anchor)":
                    raise RuntimeError(f"Anchor asset missing on disk: {oled_path}")
                img_bytes, mime, inter_id, api_path, used_ar = call_with_retry(
                    model=args.model,
                    prompt=task.oled_prompt,
                    aspect_ratio=task.aspect_ratio,
                    image_size=task.image_size,
                    ref_bytes=(RAW_OLED / task.ref_override).read_bytes() if task.ref_override else (style_ref_bytes if task.use_style_ref else None),
                    fallback_aspect=task.fallback_aspect,
                )
                sz = save_png_atomic(
                    img_bytes,
                    oled_path,
                    oled_meta,
                    {
                        "model": args.model,
                        "variant": "oled",
                        "api_path": api_path,
                        "interaction_id": inter_id,
                        "mime_type": mime,
                        "aspect_ratio": used_ar,
                        "image_size": task.image_size,
                    },
                )
                with count_lock:
                    stats["oled_gen"] += 1
                log(f"[oled+] {task.key} {sz} ({used_ar}, {api_path})")

        # 2. Light twin (reference-edited directly from OLED raw PNG for geometry lock)
        if args.variant in ("both", "light"):
            if light_path.is_file() and not args.force:
                with count_lock:
                    stats["light_skip"] += 1
            else:
                oled_bytes = oled_path.read_bytes()
                img_bytes, mime, inter_id, api_path, used_ar = call_with_retry(
                    model=args.model,
                    prompt=task.light_prompt,
                    aspect_ratio=task.aspect_ratio,
                    image_size=task.image_size,
                    ref_bytes=oled_bytes,
                    fallback_aspect=task.fallback_aspect,
                )
                sz = save_png_atomic(
                    img_bytes,
                    light_path,
                    light_meta,
                    {
                        "model": args.model,
                        "variant": "light",
                        "api_path": api_path,
                        "interaction_id": inter_id,
                        "mime_type": mime,
                        "aspect_ratio": used_ar,
                        "image_size": task.image_size,
                        "derived_from": str(oled_path),
                    },
                )
                with count_lock:
                    stats["light_gen"] += 1
                log(f"[light+] {task.key} {sz} ({used_ar}, {api_path})")

        with count_lock:
            completed += 1
            if completed % 6 == 0 or completed == total:
                log(f"[progress] {completed}/{total} asset pairs finished (oled+{stats['oled_gen']} skip {stats['oled_skip']} | light+{stats['light_gen']} skip {stats['light_skip']})")

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        future_map = {pool.submit(run_pair, t): t for t in tasks}
        for fut in as_completed(future_map):
            t = future_map[fut]
            try:
                fut.result()
            except Exception as exc:
                errors.append((t.key, str(exc)))
                log(f"[FAIL] {t.key}: {exc}")

    log(f"[done] stats={json.dumps(stats)} errors={len(errors)}")
    if errors:
        for k, msg in errors:
            log(f"  - {k}: {msg[:240]}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
