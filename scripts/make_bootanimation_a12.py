#!/usr/bin/env python3
"""
Generates a sleek, lightweight 720x1600 30fps Android 12 Easter Egg inspired
bootanimation.zip (OLED black background, Material You cyan/pastel palette #C4EEF9):
  - part0 (intro, 60 frames / 2.0s): Scalloped Material You analog clock face draws in,
    hands sweep smoothly to 12:00, and burst into pastel Material You bubbles + "12" badge.
  - part1 (loop,  60 frames / 2.0s): Pastel Material You bubbles gently breathe and orbit
    around the clean "12" Material You badge on pitch-black #000000 until boot completes.

Note: Android bootanimation.zip MUST use ZIP_STORED (no compression).
"""

import argparse
import math
import os
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 720, 1600
FPS = 30
CX, CY = W // 2, H // 2

# Material You dark palette matching borag's current #c4eef9 cyan-pastel accent
BG = (0, 0, 0)
PRIMARY = (196, 238, 249)       # #C4EEF9
PRIMARY_DIM = (58, 102, 114)    # #3A6672
SURFACE = (24, 34, 38)          # #182226
BUBBLES_PALETTE = [
    (196, 238, 249),  # ice cyan
    (168, 218, 220),  # soft teal
    (189, 224, 254),  # sky blue
    (205, 180, 219),  # soft lavender
    (255, 200, 221),  # pastel pink
    (183, 228, 199),  # mint sage
    (253, 226, 176),  # warm sand
]


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def ease_in_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 4 * t * t * t if t < 0.5 else 1 - ((-2 * t + 2) ** 3) / 2


def lerp_color(c1, c2, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


def load_font(size: int):
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf",
    ):
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def draw_scalloped_circle(draw: ImageDraw.ImageDraw, cx, cy, base_r, amp, petals, fill, steps=180, rot=0.0):
    pts = []
    for i in range(steps):
        a = (2 * math.pi * i / steps) + rot
        r = base_r + amp * math.sin(petals * a)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    draw.polygon(pts, fill=fill)


def draw_hand(draw: ImageDraw.ImageDraw, cx, cy, angle_deg, length, width, color):
    # angle_deg: 0 = 12 o'clock, clockwise
    rad = math.radians(angle_deg - 90.0)
    x2 = cx + length * math.cos(rad)
    y2 = cy + length * math.sin(rad)
    draw.line([(cx, cy), (x2, y2)], fill=color, width=width)
    r = width / 2.0
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)
    draw.ellipse([x2 - r, y2 - r, x2 + r, y2 + r], fill=color)


# Deterministic ring of Material You Easter Egg bubbles
BUBBLE_SPECS = [
    # (angle_deg, dist, radius, color_idx, phase)
    (0,   245, 34, 0, 0.0),
    (32,  295, 22, 3, 0.6),
    (60,  240, 40, 1, 1.1),
    (95,  290, 26, 4, 1.7),
    (128, 250, 36, 5, 2.2),
    (160, 305, 20, 2, 2.8),
    (188, 245, 38, 6, 3.3),
    (220, 295, 24, 0, 3.9),
    (250, 240, 35, 3, 4.4),
    (285, 295, 28, 5, 5.0),
    (318, 250, 32, 2, 5.5),
    (18,  345, 14, 5, 1.3),
    (78,  345, 15, 6, 2.5),
    (142, 350, 14, 0, 3.7),
    (205, 345, 16, 4, 4.9),
    (268, 350, 14, 1, 0.8),
    (335, 345, 15, 3, 2.0),
]


def render_intro(out_dir: Path, font_big, font_sub):
    out_dir.mkdir(parents=True, exist_ok=True)
    n_frames = 60
    for f in range(n_frames):
        img = Image.new("RGB", (W, H), BG)
        draw = ImageDraw.Draw(img)

        if f < 36:
            # Phase A (0..35): Clock scales in & hands sweep from 10:10 -> 12:00
            t_in = ease_out_cubic(min(1.0, f / 12.0))
            t_sweep = ease_in_out_cubic(max(0.0, (f - 6) / 28.0))
            base_r = 165 * t_in
            draw_scalloped_circle(draw, CX, CY, base_r, 12 * t_in, 12, SURFACE, rot=t_sweep * 0.15)
            # Subtle outer tick dots at 12, 3, 6, 9
            for k in range(12):
                a = math.radians(k * 30 - 90)
                tr = (base_r - 22)
                dr = 5 if k % 3 == 0 else 3
                tc = PRIMARY if k == 0 else PRIMARY_DIM
                tx, ty = CX + tr * math.cos(a), CY + tr * math.sin(a)
                draw.ellipse([tx - dr, ty - dr, tx + dr, ty + dr], fill=tc)
            # Hour hand sweeps 300° -> 360° (0°); Minute hand sweeps 60° -> 360° (0°)
            hr_deg = 300.0 + 60.0 * t_sweep
            mn_deg = 60.0 + 300.0 * t_sweep
            draw_hand(draw, CX, CY, hr_deg, 82 * t_in, 16, PRIMARY_DIM)
            draw_hand(draw, CX, CY, mn_deg, 118 * t_in, 12, PRIMARY)
            draw.ellipse([CX - 12, CY - 12, CX + 12, CY + 12], fill=PRIMARY)
        else:
            # Phase B (36..59): 12:00 hit -> burst into Material You bubbles + "12" badge
            t_burst = ease_out_cubic((f - 36) / 23.0)
            # Bubbles expand out from center
            for ang, dist, rad, cidx, _ in BUBBLE_SPECS:
                a = math.radians(ang)
                cur_d = dist * t_burst
                cur_r = rad * (0.2 + 0.8 * t_burst)
                bx = CX + cur_d * math.cos(a)
                by = CY + cur_d * math.sin(a)
                col = lerp_color(BG, BUBBLES_PALETTE[cidx], t_burst)
                draw.ellipse([bx - cur_r, by - cur_r, bx + cur_r, by + cur_r], fill=col)

            # Central badge smoothly becomes clean Material You circle with "12"
            badge_r = 165 - 15 * t_burst
            amp = 12 * (1.0 - t_burst)
            draw_scalloped_circle(draw, CX, CY, badge_r, amp, 12, lerp_color(SURFACE, PRIMARY, t_burst * 0.92))
            if t_burst > 0.25:
                alpha_t = (t_burst - 0.25) / 0.75
                txt_col = lerp_color(PRIMARY, (10, 22, 26), alpha_t)
                bbox = draw.textbbox((0, 0), "12", font=font_big)
                tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
                draw.text((CX - tw / 2 - bbox[0], CY - th / 2 - bbox[1] - 4), "12", fill=txt_col, font=font_big)

            # Subtle minimal subtitle
            if t_burst > 0.5:
                st = (t_burst - 0.5) / 0.5
                scol = lerp_color(BG, PRIMARY_DIM, st)
                label = "borag"
                sb = draw.textbbox((0, 0), label, font=font_sub)
                sw = sb[2] - sb[0]
                draw.text((CX - sw / 2, H - 180), label, fill=scol, font=font_sub)

        img.save(out_dir / f"{f:04d}.png", optimize=True)


def render_loop(out_dir: Path, font_big, font_sub):
    out_dir.mkdir(parents=True, exist_ok=True)
    n_frames = 60
    for f in range(n_frames):
        theta = 2.0 * math.pi * f / n_frames
        img = Image.new("RGB", (W, H), BG)
        draw = ImageDraw.Draw(img)

        # Gentle breathing orbit of pastel Material You bubbles
        for ang, dist, rad, cidx, phase in BUBBLE_SPECS:
            a = math.radians(ang) + 0.08 * math.sin(theta + phase)
            cur_d = dist + 10.0 * math.sin(theta + phase)
            cur_r = rad + 3.0 * math.cos(theta + phase)
            bx = CX + cur_d * math.cos(a)
            by = CY + cur_d * math.sin(a)
            draw.ellipse([bx - cur_r, by - cur_r, bx + cur_r, by + cur_r], fill=BUBBLES_PALETTE[cidx])

        # Gentle pulse on the central Material You "12" badge
        badge_r = 150 + 4.0 * math.sin(theta)
        draw.ellipse([CX - badge_r, CY - badge_r, CX + badge_r, CY + badge_r], fill=PRIMARY)
        bbox = draw.textbbox((0, 0), "12", font=font_big)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text((CX - tw / 2 - bbox[0], CY - th / 2 - bbox[1] - 4), "12", fill=(10, 22, 26), font=font_big)

        label = "borag"
        sb = draw.textbbox((0, 0), label, font=font_sub)
        sw = sb[2] - sb[0]
        draw.text((CX - sw / 2, H - 180), label, fill=PRIMARY_DIM, font=font_sub)

        img.save(out_dir / f"{f:04d}.png", optimize=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--work-dir", required=True)
    args = ap.parse_args()

    work = Path(args.work_dir)
    p0 = work / "part0"
    p1 = work / "part1"
    font_big = load_font(148)
    font_sub = load_font(28)

    print("[*] Rendering part0 (Android 12 Easter Egg clock -> burst, 60 frames)...")
    render_intro(p0, font_big, font_sub)
    print("[*] Rendering part1 (Material You pastel loop, 60 frames)...")
    render_loop(p1, font_big, font_sub)

    desc = f"{W} {H} {FPS}\np 1 0 part0\np 0 0 part1\n"
    out_zip = Path(args.out)
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("desc.txt", desc)
        for part_name, pdir in [("part0", p0), ("part1", p1)]:
            for png in sorted(pdir.glob("*.png")):
                zf.write(png, f"{part_name}/{png.name}")

    print(f"[+] Created {out_zip} ({out_zip.stat().st_size / (1024 * 1024):.2f} MiB, ZIP_STORED)")


if __name__ == "__main__":
    main()
