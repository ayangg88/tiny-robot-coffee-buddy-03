#!/usr/bin/env python3
"""Tiny Robot Coffee Buddy — "Butter Sunrise" (v3).

A cute little butter-yellow robot hugging a red heart mug in front of an
arched sunrise window. Drawn procedurally with nothing but the Python
standard library: every pixel is painted by the helpers below, then the
picture is written out as a plain PNG (zlib + struct, no image libs).

Run it from the repo root:

    python3 main.py

It writes /output/entry.png (1024 x 1024, deterministic: the same bytes
every run, because nothing here depends on time, randomness or the
environment).
"""

import math
import os
import struct
import zlib

# ---------------------------------------------------------------- canvas

SIZE = 1024          # final image is SIZE x SIZE
SS = 2               # supersample factor: paint at 2x, then average down
BIG = SIZE * SS      # working resolution

# A flat RGB buffer at working resolution, row-major.
canvas = bytearray(BIG * BIG * 3)


def _row_bytes(width, colour):
    """One row of `width` pixels of `colour`, as raw bytes."""
    r, g, b = colour
    return bytes((r, g, b)) * width


def _paint_row(y, x0, x1, colour):
    """Fill working-resolution row y from pixel x0 (incl) to x1 (excl)."""
    if y < 0 or y >= BIG:
        return
    x0 = max(0, x0)
    x1 = min(BIG, x1)
    if x1 <= x0:
        return
    start = (y * BIG + x0) * 3
    canvas[start:start + (x1 - x0) * 3] = _row_bytes(x1 - x0, colour)


def _to_big(v):
    """Convert a final-image coordinate to working-resolution pixels."""
    return v * SS


# ------------------------------------------------------------ primitives

def rect(x0, y0, x1, y1, colour):
    """Axis-aligned filled rectangle (final-image coordinates)."""
    top = int(math.floor(_to_big(y0)))
    bottom = int(math.ceil(_to_big(y1)))
    left = int(math.floor(_to_big(x0)))
    right = int(math.ceil(_to_big(x1)))
    for y in range(max(0, top), min(BIG, bottom)):
        _paint_row(y, left, right, colour)


def ellipse(cx, cy, rx, ry, colour):
    """Filled ellipse centred at (cx, cy) with radii rx, ry."""
    top = int(math.floor(_to_big(cy - ry)))
    bottom = int(math.ceil(_to_big(cy + ry)))
    for y in range(max(0, top), min(BIG, bottom)):
        fy = (y + 0.5) / SS
        t = (fy - cy) / ry
        if t <= -1.0 or t >= 1.0:
            continue
        dx = rx * math.sqrt(1.0 - t * t)
        left = int(math.floor(_to_big(cx - dx)))
        right = int(math.ceil(_to_big(cx + dx)))
        _paint_row(y, left, right, colour)


def circle(cx, cy, r, colour):
    ellipse(cx, cy, r, r, colour)


def rrect(x0, y0, x1, y1, radius, colour):
    """Filled rectangle with rounded corners of the given radius."""
    top = int(math.floor(_to_big(y0)))
    bottom = int(math.ceil(_to_big(y1)))
    for y in range(max(0, top), min(BIG, bottom)):
        fy = (y + 0.5) / SS
        if fy < y0 + radius:                       # top corner band
            dy = (y0 + radius) - fy
            bite = math.sqrt(max(0.0, radius * radius - dy * dy))
            left = (x0 + radius) - bite
            right = (x1 - radius) + bite
        elif fy > y1 - radius:                     # bottom corner band
            dy = fy - (y1 - radius)
            bite = math.sqrt(max(0.0, radius * radius - dy * dy))
            left = (x0 + radius) - bite
            right = (x1 - radius) + bite
        else:                                      # straight middle
            left, right = x0, x1
        _paint_row(y, int(math.floor(_to_big(left))),
                   int(math.ceil(_to_big(right))), colour)


def poly(points, colour):
    """Filled polygon from a list of (x, y) vertices."""
    top = min(p[1] for p in points)
    bottom = max(p[1] for p in points)
    n = len(points)
    for y in range(max(0, int(math.floor(_to_big(top)))),
                   min(BIG, int(math.ceil(_to_big(bottom))))):
        fy = (y + 0.5) / SS
        hits = []
        for i in range(n):
            ax, ay = points[i]
            bx, by = points[(i + 1) % n]
            if (ay <= fy < by) or (by <= fy < ay):
                t = (fy - ay) / (by - ay)
                hits.append(ax + t * (bx - ax))
        hits.sort()
        for j in range(0, len(hits) - 1, 2):
            _paint_row(y, int(math.floor(_to_big(hits[j]))),
                       int(math.ceil(_to_big(hits[j + 1]))), colour)


def _stamp(cx, cy, r, colour):
    ellipse(cx, cy, r, r, colour)


def thick_line(x0, y0, x1, y1, width, colour):
    """A line with round caps, drawn as a chain of overlapping discs."""
    length = math.hypot(x1 - x0, y1 - y0)
    steps = max(1, int(length * SS / 2.0) + 1)
    for i in range(steps + 1):
        t = i / steps
        _stamp(x0 + t * (x1 - x0), y0 + t * (y1 - y0), width / 2.0, colour)


def arc(cx, cy, r, a0_deg, a1_deg, width, colour):
    """An arc (angles in degrees, 0 = east, positive = clockwise/down)."""
    a0 = math.radians(a0_deg)
    a1 = math.radians(a1_deg)
    span = abs(a1 - a0)
    steps = max(2, int(span * r * SS / 3.0) + 1)
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        _stamp(cx + r * math.cos(a), cy + r * math.sin(a), width / 2.0, colour)


def wavy_line(points, width, colour):
    """A smooth-ish stroke through the given points."""
    for i in range(len(points) - 1):
        thick_line(points[i][0], points[i][1],
                   points[i + 1][0], points[i + 1][1], width, colour)


def steam_curl(x, y_top, y_bottom, sway, colour):
    """A gentle S-shaped steam curl, sampled finely so it stays smooth."""
    points = []
    steps = 24
    for i in range(steps + 1):
        t = i / steps
        y = y_bottom + (y_top - y_bottom) * t
        x_off = sway * math.sin(t * math.pi * 1.6)
        points.append((x + x_off, y))
    wavy_line(points, 5, colour)


def heart(cx, cy, size, colour):
    """A small heart: two lobes and a point, centred near (cx, cy)."""
    s = size
    circle(cx - 0.42 * s, cy - 0.18 * s, 0.48 * s, colour)
    circle(cx + 0.42 * s, cy - 0.18 * s, 0.48 * s, colour)
    poly([(cx - 0.86 * s, cy - 0.05 * s),
          (cx + 0.86 * s, cy - 0.05 * s),
          (cx, cy + 0.85 * s)], colour)


# -------------------------------------------------------------- palette

PEACH_TOP = (250, 206, 152)      # warm morning sky, top of the frame
PEACH_BOTTOM = (236, 174, 120)   # warmer, deeper peach near the floor
CREAM_GLOW = (255, 243, 214)     # big soft halo behind the robot
FLOOR = (233, 174, 120)          # wooden floor band at the bottom
SHADOW = (190, 140, 98)          # soft ground shadow under the robot
WINDOW_FRAME = (255, 248, 232)   # pale cream window frame + mullions
WINDOW_PANE = (250, 214, 128)    # sunny yellow window glass
SUN = (244, 164, 58)             # orange morning sun
SUN_GLEAM = (250, 200, 120)      # lighter crescent on the sun
BIRD = (60, 45, 30)              # dark brown birds in the sky
OUTLINE = (146, 96, 38)          # warm brown outline everywhere
BUTTER = (255, 209, 102)         # the robot's butter-yellow body
FACE = (255, 250, 238)           # cream face panel
INK = (35, 30, 28)               # near-black eyes
TEAL = (42, 138, 132)            # teal scarf
BLUSH = (244, 158, 158)          # pink cheek blush
CUP_RED = (232, 72, 56)          # red coffee mug
COFFEE = (96, 58, 32)            # dark coffee surface
HEART_WHITE = (255, 255, 255)    # white heart on the mug
STEAM = (255, 255, 255)          # thin white steam curls


# -------------------------------------------------------------- picture

def draw_background():
    # Vertical peach gradient, one row at a time.
    for y in range(BIG):
        t = y / (BIG - 1)
        col = tuple(int(round(PEACH_TOP[i] + (PEACH_BOTTOM[i] - PEACH_TOP[i]) * t))
                    for i in range(3))
        _paint_row(y, 0, BIG, col)
    # Big cream halo behind the robot.
    circle(512, 545, 395, CREAM_GLOW)


def draw_window():
    # Arched window, top right: cream frame, sunny pane, orange sun.
    # Outer frame: straight sides + a semicircular arch on top.
    rect(745, 137, 940, 350, WINDOW_FRAME)
    circle(842, 137, 97, WINDOW_FRAME)
    # Inner pane, inset by the frame.
    rect(759, 137, 926, 336, WINDOW_PANE)
    circle(842, 137, 83, WINDOW_PANE)
    # Mullions: one vertical bar, one horizontal bar.
    rect(834, 56, 850, 336, WINDOW_FRAME)
    rect(759, 224, 926, 240, WINDOW_FRAME)
    # Morning sun in the top-right quarter of the pane, over the mullions.
    circle(882, 168, 34, SUN)
    circle(872, 158, 12, SUN_GLEAM)


def draw_birds():
    # Two little "m"-shaped birds, each made of two small humps.
    for cx, cy, r in ((140, 140, 13), (225, 105, 11)):
        arc(cx - r, cy, r, 180, 360, 5, BIRD)
        arc(cx + r, cy, r, 180, 360, 5, BIRD)


def draw_floor():
    rect(0, 888, 1024, 1024, FLOOR)
    ellipse(512, 890, 290, 26, SHADOW)


def draw_robot():
    # Feet first, so the body overlaps their tops.
    for fx in (440, 584):
        ellipse(fx, 824, 60, 26, OUTLINE)
        ellipse(fx, 824, 53, 20, BUTTER)

    # Body: brown shell, then butter inset by the outline width.
    rrect(350, 418, 674, 818, 105, OUTLINE)
    rrect(358, 426, 666, 810, 98, BUTTER)

    # Antenna stem + red ball + white glint.
    thick_line(512, 420, 512, 348, 7, OUTLINE)
    circle(512, 320, 27, (240, 90, 85))
    circle(503, 311, 8, HEART_WHITE)

    # Cream face panel.
    rrect(398, 468, 626, 660, 55, FACE)

    # Big sparkly eyes with lashes fanning above them.
    for ex in (463, 561):
        ellipse(ex, 565, 27, 42, INK)
        circle(ex - 10, 548, 10, HEART_WHITE)
        circle(ex - 6, 578, 4, HEART_WHITE)
    # Three lashes over each eye, leaning outwards.
    lash_bases = [(445, 516), (463, 508), (482, 515),
                  (542, 515), (561, 508), (579, 516)]
    lash_tips = [(432, 498), (460, 488), (490, 496),
                 (534, 496), (564, 488), (592, 498)]
    for (bx, by), (tx, ty) in zip(lash_bases, lash_tips):
        thick_line(bx, by, tx, ty, 6, INK)

    # Smile and pink cheeks.
    arc(512, 606, 22, 25, 155, 6, (90, 55, 30))
    ellipse(408, 648, 30, 17, BLUSH)
    ellipse(616, 648, 30, 17, BLUSH)

    # Teal scarf band across the body.
    rect(352, 652, 672, 704, TEAL)

    # Arms reaching in from the sides to hug the mug (outline, then butter).
    thick_line(372, 668, 472, 742, 42, OUTLINE)
    thick_line(372, 668, 472, 742, 28, BUTTER)
    thick_line(652, 668, 552, 742, 42, OUTLINE)
    thick_line(652, 668, 552, 742, 28, BUTTER)

    # The red mug, hugged in the centre: brown rim, red body, coffee top.
    poly([(452, 695), (572, 695), (556, 817), (468, 817)], OUTLINE)
    poly([(458, 700), (566, 700), (552, 812), (472, 812)], CUP_RED)
    ellipse(512, 701, 50, 8, COFFEE)
    heart(512, 756, 20, HEART_WHITE)
    # Handle on the right side of the mug.
    arc(566, 754, 18, -70, 70, 12, OUTLINE)
    arc(566, 754, 18, -70, 70, 7, CUP_RED)

    # Two thin steam curls rising from the coffee, in front of the face.
    steam_curl(480, 646, 696, 7, STEAM)
    steam_curl(545, 646, 696, 7, STEAM)

    # Scarf ties hang down over the mug, in front of it.
    thick_line(497, 700, 493, 742, 7, HEART_WHITE)
    thick_line(527, 700, 531, 742, 7, HEART_WHITE)


def draw():
    draw_background()
    draw_window()
    draw_birds()
    draw_floor()
    draw_robot()


# ------------------------------------------------------------ PNG output

def _downsample():
    """Average each 2x2 block of the working buffer into one final pixel."""
    out = bytearray(SIZE * SIZE * 3)
    for y in range(SIZE):
        for x in range(SIZE):
            sx = x * SS
            sy = y * SS
            di = (y * SIZE + x) * 3
            for c in range(3):
                total = 0
                for dy in range(SS):
                    base = ((sy + dy) * BIG + sx) * 3 + c
                    total += canvas[base] + canvas[base + 3]
                out[di + c] = (total + 2) // 4
    return bytes(out)


def write_png(path, pixels):
    """Write SIZE x SIZE RGB pixels as a plain deterministic PNG."""
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)  # filter: none
        raw += pixels[y * stride:(y + 1) * stride]
    blob = zlib.compress(bytes(raw), 9)

    def chunk(kind, data):
        head = struct.pack(">I", len(data)) + kind + data
        return head + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", blob)
    png += chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    draw()
    pixels = _downsample()
    os.makedirs("/output", exist_ok=True)
    write_png("/output/entry.png", pixels)
    print("wrote /output/entry.png")


if __name__ == "__main__":
    main()
