#!/usr/bin/env python3
"""Draw a StackChan face set in the style of M5Stack's stock "default" skin.

The tracked ``avatar_images.cc`` is a black placeholder, so a fresh build has
no face. This script draws the 14 full-frame PNGs (320x240) that
``convert_avatars.py`` expects, reproducing the geometry of the stock
firmware's default skin (m5stack/StackChan, MIT,
``firmware/main/stackchan/avatar/skins/default/{eyes,mouth}.cpp``):

* eyes: 20 px dots at (+-70, -16) from the screen centre, with a background
  coloured "eyelid" that slides down by ``weight`` and tilts per emotion;
* mouth: a rounded box at (0, +26) that morphs from a 90x6 line (weight 0)
  to a 60x50 rounded box (weight 100);
* blush ("shy" decorator) at (+-108, +28).

Usage:
    python make_simple_face.py                 # writes to ~/.stackchan/avatar/
    python make_simple_face.py --out DIR --fg "#ffffff" --bg "#000000"
    python convert_avatars.py                  # then convert as usual

Part images follow the converter's full-frame rule: every eyes_* image is the
idle face with only the eyes changed, and every mouth_* image is the idle face
with only the mouth changed.
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field
from pathlib import Path

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover - import guard for a CLI tool
    sys.exit("Need Pillow: pip install Pillow")

W, H = 320, 240
CX, CY = W // 2, H // 2

# Stock default-skin constants (eyes.cpp / mouth.cpp).
EYE_POS = (-70, -16)  # left eye; right eye mirrors x
EYE_SIZE_LIMIT = (8, 32)  # size -100..100 maps to this diameter range
EYE_OFFSET = 16  # position -100..100 maps to -16..16 px
MOUTH_POS = (0, 26)
MOUTH_MIN = (90, 6, 0)  # w, h, radius at weight 0
MOUTH_MAX = (60, 50, 16)  # w, h, radius at weight 100
BLUSH_POS = (108, 28)
BLUSH_COLOUR = "#ff7f9f"


def map_range(v: float, a0: float, a1: float, b0: float, b1: float) -> float:
    """Linear map like the firmware's ``map_range``."""
    return b0 + (v - a0) * (b1 - b0) / (a1 - a0)


@dataclass
class Eyes:
    """Stock eye parameters: weight 0..100 (open), rotation in 0.1 deg."""

    weight: int = 100
    rotation: int = 0
    size: int = 0  # -100..100
    look: tuple[int, int] = (0, 0)  # gaze position, -100..100 each


@dataclass
class Mouth:
    """Mouth as stock weight 0..100, or an explicit (w, h, radius) box."""

    weight: int = 0
    box: tuple[int, int, int] | None = None
    look: tuple[int, int] = (0, 0)


@dataclass
class Face:
    eyes: Eyes = field(default_factory=Eyes)
    mouth: Mouth = field(default_factory=Mouth)
    blush: bool = False


def _draw_eye(im: Image.Image, eyes: Eyes, left: bool, fg: str, bg: str) -> None:
    box = EYE_SIZE_LIMIT[1]  # rotation container is 32x32
    d_eye = round(map_range(eyes.size, -100, 100, *EYE_SIZE_LIMIT))
    tile = Image.new("RGBA", (box * 2, box * 2), (0, 0, 0, 0))  # room to rotate
    t = ImageDraw.Draw(tile)
    c = box  # tile centre
    r = d_eye / 2
    t.ellipse((c - r, c - r, c + r, c + r), fill=fg)
    lid_dy = -map_range(eyes.weight, 0, 100, 0, d_eye)
    t.rectangle((c - r, c - r + lid_dy, c + r, c + r + lid_dy), fill=bg)
    angle = eyes.rotation / 10 if left else -eyes.rotation / 10
    tile = tile.rotate(-angle, resample=Image.BICUBIC, center=(c, c))  # LVGL: clockwise
    x = EYE_POS[0] if left else -EYE_POS[0]
    x += map_range(eyes.look[0], -100, 100, -EYE_OFFSET, EYE_OFFSET)
    y = EYE_POS[1] + map_range(eyes.look[1], -100, 100, -EYE_OFFSET, EYE_OFFSET)
    im.paste(tile, (round(CX + x - c), round(CY + y - c)), tile)


def _draw_mouth(d: ImageDraw.ImageDraw, mouth: Mouth, fg: str) -> None:
    if mouth.box:
        w, h, rad = mouth.box
    else:
        w = map_range(mouth.weight, 0, 100, MOUTH_MIN[0], MOUTH_MAX[0])
        h = map_range(mouth.weight, 0, 100, MOUTH_MIN[1], MOUTH_MAX[1])
        rad = map_range(mouth.weight, 0, 100, MOUTH_MIN[2], MOUTH_MAX[2])
    x = CX + MOUTH_POS[0] + map_range(mouth.look[0], -100, 100, -16, 16)
    y = CY + MOUTH_POS[1] + map_range(mouth.look[1], -100, 100, -16, 16)
    d.rounded_rectangle((x - w / 2, y - h / 2, x + w / 2, y + h / 2), radius=rad, fill=fg)


def render(face: Face, fg: str, bg: str) -> Image.Image:
    """Return one 320x240 RGB frame for ``face``."""
    im = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(im)
    if face.blush:
        bx, by = BLUSH_POS
        for sx in (-1, 1):
            x = CX + sx * bx
            d.ellipse((x - 22, CY + by - 9, x + 22, CY + by + 9), fill=BLUSH_COLOUR)
    _draw_eye(im, face.eyes, True, fg, bg)
    _draw_eye(im, face.eyes, False, fg, bg)
    _draw_mouth(d, face.mouth, fg)
    return im


# Emotion presets taken from DefaultEyes::setEmotion (weight, rotation).
NEUTRAL = Eyes(100, 0)
HAPPY = Eyes(72, 1550)
SAD = Eyes(70, -400)
DOUBT = Eyes(75, 0, look=(40, -50))

FACES: dict[str, Face] = {
    # expressions
    "idle": Face(NEUTRAL),
    "happy": Face(HAPPY, Mouth(25)),
    "thinking": Face(DOUBT, Mouth(0, look=(30, 0))),
    "sad": Face(SAD),
    "surprised": Face(Eyes(100, 0, size=60), Mouth(75)),
    "embarrassed": Face(HAPPY, blush=True),
    # eye parts (idle mouth)
    "eyes_open": Face(NEUTRAL),
    "eyes_half": Face(Eyes(50, 0)),
    "eyes_closed": Face(Eyes(8, 0)),
    # mouth parts (idle eyes)
    "mouth_closed": Face(NEUTRAL, Mouth(0)),
    "mouth_half": Face(NEUTRAL, Mouth(50)),
    "mouth_open": Face(NEUTRAL, Mouth(100)),
    "mouth_e": Face(NEUTRAL, Mouth(box=(84, 18, 8))),
    "mouth_u": Face(NEUTRAL, Mouth(box=(34, 40, 16))),
}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=Path.home() / ".stackchan" / "avatar")
    ap.add_argument("--fg", default="#ffffff", help="eye/mouth colour")
    ap.add_argument("--bg", default="#000000", help="background colour")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for name, face in FACES.items():
        render(face, args.fg, args.bg).save(args.out / f"{name}.png")
    print(f"wrote {len(FACES)} PNGs to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
