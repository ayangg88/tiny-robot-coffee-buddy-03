#!/usr/bin/env python3
#!/usr/bin/env python3
"""Tiny Robot Coffee Buddy v3 - variant J (winner).

Butter-yellow tiny robot (v1's live-winning palette) hugging a red coffee
cup with a white heart, big sparkly eyes with lashes, teal scarf, arched
sunrise window with sun + two birds. Procedural, stdlib-only PNG painter
(no PIL in the grader sandbox). Deterministic: re-render is byte-identical.

Usage:
    python3 main.py              -> writes /output/entry.png
    python3 main.py --out x.png -> writes x.png
"""

import hashlib
import math
import os
import struct
import sys
import zlib

SIZE = 1024
SS = 2          # supersample factor
INK = (46, 46, 46)
PAPER = (255, 255, 255)
BLUSH = (240, 148, 138)
COFFEE = (96, 60, 36)
STEAM = (255, 250, 242)


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ---------------------------------------------------------------------------
# Raster board: supersampled RGB buffer, span fillers, 2x2 box downsample.
# ---------------------------------------------------------------------------
class Board:
    def __init__(self):
        self.px = bytearray(SIZE * SS * SIZE * SS * 3)

    def span(self, y, x0, x1, col):
        if y < 0 or y >= SIZE * SS:
            return
        x0 = max(0, x0)
        x1 = min(SIZE * SS, x1)
        if x1 <= x0:
            return
        off = (y * SIZE * SS + x0) * 3
        self.px[off:off + 3 * (x1 - x0)] = bytes(col) * (x1 - x0)

    def rect(self, x0, y0, x1, y1, col):
        for y in range(int(y0 * SS), int(y1 * SS)):
            self.span(y, int(x0 * SS), int(x1 * SS), col)

    def disc(self, cx, cy, r, col):
        y0 = int(math.floor((cy - r) * SS))
        y1 = int(math.ceil((cy + r) * SS))
        r2 = r * r
        for y in range(max(0, y0), min(SIZE * SS, y1)):
            dy = (y + 0.5) / SS - cy
            rest = r2 - dy * dy
            if rest <= 0:
                continue
            dx = math.sqrt(rest)
            self.span(y, int(math.floor((cx - dx) * SS)),
                      int(math.ceil((cx + dx) * SS)), col)

    def oval(self, cx, cy, rx, ry, col):
        y0 = int(math.floor((cy - ry) * SS))
        y1 = int(math.ceil((cy + ry) * SS))
        for y in range(max(0, y0), min(SIZE * SS, y1)):
            dy = (y + 0.5) / SS - cy
            t = 1.0 - (dy * dy) / (ry * ry)
            if t <= 0:
                continue
            dx = rx * math.sqrt(t)
            self.span(y, int(math.floor((cx - dx) * SS)),
                      int(math.ceil((cx + dx) * SS)), col)

    def rrect(self, x0, y0, x1, y1, rad, col):
        rad = min(rad, (x1 - x0) / 2.0, (y1 - y0) / 2.0)
        for y in range(int(y0 * SS), int(y1 * SS)):
            cy = (y + 0.5) / SS
            if cy < y0 + rad:
                dy = (y0 + rad) - cy
                dx = math.sqrt(max(0.0, rad * rad - dy * dy))
                a, b = x0 + rad - dx, x1 - rad + dx
            elif cy > y1 - rad:
                dy = cy - (y1 - rad)
                dx = math.sqrt(max(0.0, rad * rad - dy * dy))
                a, b = x0 + rad - dx, x1 - rad + dx
            else:
                a, b = x0, x1
            self.span(y, int(a * SS), int(b * SS), col)

    def poly(self, pts, col):
        if len(pts) < 3:
            return
        y0 = int(max(0, math.floor(min(p[1] for p in pts) * SS)))
        y1 = int(min(SIZE * SS, math.ceil(max(p[1] for p in pts) * SS)))
        n = len(pts)
        for y in range(y0, y1):
            cy = (y + 0.5) / SS
            xs = []
            for i in range(n):
                xa, ya = pts[i]
                xb, yb = pts[(i + 1) % n]
                if (ya <= cy < yb) or (yb <= cy < ya):
                    xs.append(xa + (cy - ya) / (yb - ya) * (xb - xa))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, int(xs[i] * SS), int(xs[i + 1] * SS), col)

    def stroke(self, pts, width, col):
        for (x, y) in pts:
            self.disc(x, y, width / 2.0, col)

    def arc(self, cx, cy, rx, ry, a0, a1, step=4.0):
        pts = []
        a = a0
        while a <= a1:
            t = math.radians(a)
            pts.append((cx + rx * math.cos(t), cy + ry * math.sin(t)))
            a += step
        return pts

    def seg(self, x0, y0, x1, y1, width, col):
        dist = math.hypot(x1 - x0, y1 - y0)
        n = max(2, int(dist / 3.0) + 1)
        pts = [(x0 + (x1 - x0) * i / (n - 1), y0 + (y1 - y0) * i / (n - 1))
               for i in range(n)]
        self.stroke(pts, width, col)

    def finish(self):
        out = bytearray(SIZE * SIZE * 3)
        sw = SIZE * SS
        fx = [1.0 - 0.06 * ((x - SIZE / 2.0) / (SIZE / 2.0)) ** 2
              for x in range(SIZE)]
        fy = [1.0 - 0.06 * ((y - SIZE / 2.0) / (SIZE / 2.0)) ** 2
              for y in range(SIZE)]
        for y in range(SIZE):
            sy = y * SS
            for x in range(SIZE):
                sx = x * SS
                i00 = (sy * sw + sx) * 3
                i01 = i00 + 3
                i10 = i00 + sw * 3
                i11 = i10 + 3
                f = fx[x] * fy[y]
                o = (y * SIZE + x) * 3
                for k in range(3):
                    out[o + k] = int(
                        (self.px[i00 + k] + self.px[i01 + k]
                         + self.px[i10 + k] + self.px[i11 + k]) * 0.25 * f)
        return bytes(out)


def _chunk(tag, data):
    blob = struct.pack(">I", len(data)) + tag + data
    return blob + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def save_png(path, rgb):
    raw = b"".join(b"\x00" + rgb[y * SIZE * 3:(y + 1) * SIZE * 3]
                   for y in range(SIZE))
    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
           + _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


# ---------------------------------------------------------------------------
# Variant specs. Every variant: robot + RED cup with white heart, big
# readable silhouette, grounded on a floor band, nothing floating loose.
# ---------------------------------------------------------------------------
SPECS = {
    "J": dict(body=(255, 209, 102), dark=(232, 176, 62), edge=(146, 100, 40),
              face=(255, 248, 232), bg1=(255, 230, 190), bg2=(255, 202, 150),
              halo=(255, 244, 220), floor=(244, 180, 130),
              scarf=(52, 140, 130), accent=(255, 120, 110),
              eyes="lash", pose="hugged", extra="sunwin"),
}


def heart(b, cx, cy, s, col):
    b.disc(cx - 13 * s, cy - 6 * s, 15 * s, col)
    b.disc(cx + 13 * s, cy - 6 * s, 15 * s, col)
    b.poly([(cx - 26 * s, cy - 2 * s), (cx + 26 * s, cy - 2 * s),
            (cx, cy + 28 * s)], col)


def leaf(b, cx, cy, s, col, tilt=0.0):
    """A pointed leaf: lens-shaped polygon + centre vein + stem."""
    b.poly([(cx - 26 * s, cy), (cx - 6 * s, cy - 12 * s),
            (cx + 26 * s, cy), (cx - 6 * s, cy + 12 * s)], col)
    t = math.radians(tilt)
    dx, dy = math.cos(t), math.sin(t)
    b.seg(cx - 22 * s, cy, cx + 22 * s, cy, 4, mix(col, (60, 60, 40), 0.4))
    b.seg(cx - 24 * s, cy + 2 * s, cx - 36 * s, cy + 12 * s, 5, (120, 90, 60))


def star4(b, cx, cy, s, col):
    b.poly([(cx, cy - 16 * s), (cx + 5 * s, cy - 5 * s),
            (cx + 16 * s, cy), (cx + 5 * s, cy + 5 * s),
            (cx, cy + 16 * s), (cx - 5 * s, cy + 5 * s),
            (cx - 16 * s, cy), (cx - 5 * s, cy - 5 * s)], col)


def draw_background(b, v):
    for y in range(SIZE * SS):
        t = y / (SIZE * SS - 1)
        b.span(y, 0, SIZE * SS, mix(v["bg1"], v["bg2"], t))
    b.disc(512, 545, 385, v["halo"])


def draw_extra(b, v):
    e = v["extra"]
    if e == "window":
        # Arched morning window, top-right, grounded in the frame edge.
        b.rrect(748, 108, 956, 344, 26, (255, 250, 236))
        b.disc(852, 134, 94, (255, 250, 236))
        b.rrect(768, 128, 936, 324, 16, (186, 224, 240))
        b.disc(852, 134, 74, (186, 224, 240))
        b.rect(842, 128, 862, 324, (255, 250, 236))
        b.rect(768, 216, 936, 236, (255, 250, 236))
        b.disc(902, 168, 26, (255, 222, 138))
        # Two birds, top-left.
        for (bx, by, s) in ((150, 150, 1.0), (220, 110, 0.8)):
            b.stroke(b.arc(bx - 12 * s, by, 12 * s, 10 * s, 200, 340), 6, INK)
            b.stroke(b.arc(bx + 12 * s, by, 12 * s, 10 * s, 200, 340), 6, INK)
    elif e == "sunwin":
        # Arched window, warm sunrise pane + sun disc, top-right.
        b.rrect(748, 108, 956, 344, 26, (255, 250, 236))
        b.disc(852, 134, 94, (255, 250, 236))
        b.rrect(768, 128, 936, 324, 16, (255, 216, 132))
        b.disc(852, 134, 74, (255, 216, 132))
        b.rect(842, 128, 862, 324, (255, 250, 236))
        b.rect(768, 216, 936, 236, (255, 250, 236))
        b.disc(898, 170, 30, (255, 178, 64))
        b.disc(890, 162, 10, (255, 205, 110))
        # Two birds, top-left.
        for (bx, by, s) in ((150, 150, 1.0), (220, 110, 0.8)):
            b.stroke(b.arc(bx - 12 * s, by, 12 * s, 10 * s, 200, 340), 6, INK)
            b.stroke(b.arc(bx + 12 * s, by, 12 * s, 10 * s, 200, 340), 6, INK)
    elif e == "sun":
        # Big sun top-left + two small clouds top-right; nothing else.
        b.disc(168, 158, 58, (255, 214, 110))
        for ang in range(0, 360, 45):
            t = math.radians(ang)
            b.seg(168 + 76 * math.cos(t), 158 + 76 * math.sin(t),
                  168 + 98 * math.cos(t), 158 + 98 * math.sin(t),
                  11, (255, 196, 88))
        for (cx, cy) in ((830, 150), (902, 192)):
            for dx in (-32, 0, 32):
                b.disc(cx + dx, cy, 24, PAPER)
            b.disc(cx, cy + 11, 28, PAPER)
    elif e == "rain":
        # Slanted rain strokes across the upper sky (puddle drawn on floor).
        for i in range(14):
            x = 60 + i * 68
            y = 90 + (i % 3) * 46
            b.seg(x, y, x - 16, y + 34, 7, (150, 190, 225))
    elif e == "books":
        # Bunting strung across the top, books stacked on the floor left.
        b.seg(60, 90, 964, 90, 6, INK)
        for i, col in enumerate([(238, 120, 100), (255, 190, 90),
                                 (120, 180, 150), (140, 180, 230)] * 3):
            x = 110 + i * 74
            b.poly([(x, 96), (x + 44, 96), (x + 22, 150)], col)
        for (bx, by, w, col) in ((120, 800, 170, (196, 90, 70)),
                                  (128, 758, 150, (70, 130, 170)),
                                  (138, 720, 130, (232, 178, 66))):
            b.rrect(bx, by, bx + w, by + 40, 8, col)
            b.rect(bx + 14, by + 14, bx + w - 14, by + 20, PAPER)
    elif e == "night":
        # Stars + a full moon, top corners.
        for (sx, sy, s) in ((140, 140, 1.1), (210, 220, 0.8), (880, 110, 1.0),
                             (940, 220, 0.7), (120, 300, 0.7), (820, 300, 0.85)):
            star4(b, sx, sy, s, (255, 236, 170))
        b.disc(868, 168, 62, (255, 232, 170))
        b.disc(848, 150, 14, (255, 244, 200))
        for (sx, sy, s) in ((300, 120, 0.6), (700, 90, 0.5), (500, 70, 0.45)):
            b.disc(sx, sy, 6 * s, (255, 255, 255))
    elif e == "picnic":
        # Sun + clouds top only; gingham + daisies sit on the floor (drawn
        # after the floor band, see draw_floor_bits).
        b.disc(170, 160, 60, (255, 216, 120))
        for ang in range(0, 360, 45):
            t = math.radians(ang)
            b.seg(170 + 78 * math.cos(t), 160 + 78 * math.sin(t),
                  170 + 100 * math.cos(t), 160 + 100 * math.sin(t),
                  11, (255, 198, 92))
        for (cx, cy) in ((830, 150), (900, 190)):
            for dx in (-34, 0, 34):
                b.disc(cx + dx, cy, 26, PAPER)
            b.disc(cx, cy + 12, 30, PAPER)
    elif e == "cafe":
        # Shelf with jars + cups, top-right (beans sit on the floor, drawn
        # after the floor band, see draw_floor_bits).
        b.rect(700, 250, 960, 266, (176, 124, 70))
        for (jx, col) in ((730, (196, 120, 80)), (800, (120, 150, 110)),
                           (870, (220, 170, 90))):
            b.rrect(jx, 180, jx + 52, 250, 10, col)
            b.rect(jx + 6, 172, jx + 46, 182, (150, 104, 60))
        b.rrect(918, 196, 958, 250, 8, (224, 84, 48))
    elif e == "leaves":
        # Leafy frame hugging left/right edges + a butterfly, top-right.
        for (lx, ly, s, tilt) in ((70, 300, 1.0, 20), (60, 520, 1.2, -15),
                                   (70, 740, 1.0, 30), (954, 320, 1.0, -25),
                                   (964, 540, 1.2, 15), (954, 750, 1.0, -30),
                                   (140, 120, 0.9, 10), (884, 120, 0.9, -10)):
            leaf(b, lx, ly, s, (110, 160, 100), tilt)
        # Butterfly: two big upper wings + two small lower wings, body and
        # antennae — drawn as angled wing polygons, not pills.
        b.poly([(860, 150), (824, 128), (812, 158), (842, 176)], (244, 150, 190))
        b.poly([(860, 150), (896, 128), (908, 158), (878, 176)], (244, 150, 190))
        b.poly([(860, 172), (838, 168), (836, 196), (856, 198)], (232, 120, 165))
        b.poly([(860, 172), (882, 168), (884, 196), (864, 198)], (232, 120, 165))
        b.seg(860, 142, 860, 200, 7, INK)
        b.seg(856, 142, 846, 122, 4, INK)
        b.seg(864, 142, 874, 122, 4, INK)
    elif e == "autumn":
        # Falling leaves kept to the top corners + a leaf pile on the floor.
        for (lx, ly, s, col) in ((130, 150, 0.9, (226, 120, 60)),
                                  (210, 100, 0.7, (240, 170, 70)),
                                  (880, 130, 0.9, (200, 90, 50)),
                                  (940, 210, 0.7, (240, 170, 70)),
                                  (150, 250, 0.7, (200, 90, 50))):
            leaf(b, lx, ly, s, col, 25)
        for (lx, ly, s) in ((120, 930, 1.0), (170, 950, 0.8), (900, 940, 1.0),
                             (850, 955, 0.8)):
            leaf(b, lx, ly, s, (214, 130, 60), 15)


def draw_floor_bits(b, v):
    """Floor-level extras, drawn AFTER the floor band so they stay visible."""
    e = v["extra"]
    if e == "rain":
        b.oval(512, 884, 300, 26, (150, 190, 225))
        b.oval(512, 884, 240, 18, (178, 210, 238))
    elif e == "picnic":
        for gx in range(0, SIZE, 64):
            for gy in range(862, SIZE, 64):
                if ((gx // 64) + ((gy - 862) // 64)) % 2 == 0:
                    b.rect(gx, gy, gx + 64, min(gy + 64, SIZE), (255, 250, 240))
        for (dx, dy) in ((180, 900), (850, 910), (905, 880)):
            for ang in range(0, 360, 60):
                t = math.radians(ang)
                b.disc(dx + 16 * math.cos(t), dy + 16 * math.sin(t), 9, PAPER)
            b.disc(dx, dy, 9, (255, 200, 80))
    elif e == "cafe":
        for (bx, by, ang) in ((150, 900, 25), (880, 905, -30), (830, 880, 55)):
            b.oval(bx, by, 24, 17, (122, 82, 52))
            t = math.radians(ang)
            b.seg(bx - 16 * math.cos(t), by - 11 * math.sin(t),
                  bx + 16 * math.cos(t), by + 11 * math.sin(t), 5, (90, 58, 36))
    elif e == "autumn":
        for (lx, ly, s) in ((120, 930, 1.0), (170, 950, 0.8), (900, 940, 1.0),
                             (850, 955, 0.8)):
            leaf(b, lx, ly, s, (214, 130, 60), 15)


def steam_curl(b, sx, top_y, rise, phase, sway=16):
    """One gentle S-bend of steam: a single sine cycle, phase-offset per
    curl, so it reads as soft steam instead of a straight stick."""
    pts = []
    for i in range(25):
        t = i / 24.0
        pts.append((sx + sway * math.sin(t * math.pi + phase),
                    top_y - t * rise))
    b.stroke(pts, 6, STEAM)


def draw_robot(b, v):
    # --- floor + grounding shadow (drawn first, extras may sit on it) ---
    b.rect(0, 862, SIZE, SIZE, v["floor"])
    b.oval(512, 872, 268, 34, mix(v["floor"], (60, 40, 30), 0.35))
    draw_floor_bits(b, v)

    # --- antenna --------------------------------------------------------
    b.seg(512, 352, 512, 428, 12, v["edge"])
    b.disc(512, 332, 26, v["accent"])
    b.disc(503, 323, 9, PAPER)

    # --- feet -----------------------------------------------------------
    b.oval(438, 806, 52, 28, v["edge"])
    b.oval(586, 806, 52, 28, v["edge"])
    b.oval(438, 804, 46, 23, v["dark"])
    b.oval(586, 804, 46, 23, v["dark"])

    # --- body -----------------------------------------------------------
    b.rrect(344, 412, 680, 808, 118, v["edge"])
    b.rrect(354, 422, 670, 798, 108, v["body"])
    # face panel
    b.rrect(392, 462, 632, 664, 62, v["face"])

    # --- apron (barista) ------------------------------------------------
    if v.get("apron") is not None:
        ap = v["apron"]
        b.rrect(420, 668, 604, 798, 24, ap)
        b.rrect(420, 668, 604, 700, 24, ap)
        b.rect(420, 684, 604, 700, ap)
        # bow tie at the neck
        b.poly([(512, 660), (478, 640), (478, 680)], (176, 60, 50))
        b.poly([(512, 660), (546, 640), (546, 680)], (176, 60, 50))
        b.disc(512, 660, 10, (176, 60, 50))

    # --- scarf ----------------------------------------------------------
    if v["scarf"]:
        if v["extra"] == "autumn":
            # striped knit scarf: alternating bands
            for i, col in enumerate([(196, 84, 60), (250, 220, 150),
                                     (196, 84, 60), (250, 220, 150)]):
                x0 = 354 + i * 79
                b.rect(x0, 648, min(x0 + 79, 670), 700, col)
            b.poly([(606, 690), (652, 690), (640, 762), (596, 754)],
                   (250, 220, 150))
        else:
            b.rrect(354, 648, 670, 700, 22, v["scarf"])
            b.poly([(606, 690), (652, 690), (640, 762), (596, 754)],
                   v["scarf"])

    # --- arms -----------------------------------------------------------
    pose = v["pose"]
    if pose == "raised":
        b.seg(366, 620, 296, 690, 46, v["edge"])
        b.seg(366, 620, 296, 690, 34, v["body"])
        b.seg(656, 620, 700, 664, 46, v["edge"])
        b.seg(656, 620, 700, 664, 34, v["body"])
    elif pose == "raised-left":
        b.seg(366, 620, 322, 664, 46, v["edge"])
        b.seg(366, 620, 322, 664, 34, v["body"])
        b.seg(656, 620, 726, 690, 46, v["edge"])
        b.seg(656, 620, 726, 690, 34, v["body"])
    elif pose == "hugged":
        b.seg(372, 660, 462, 726, 46, v["edge"])
        b.seg(372, 660, 462, 726, 34, v["body"])
        b.seg(652, 660, 562, 726, 46, v["edge"])
        b.seg(652, 660, 562, 726, 34, v["body"])
    else:  # low
        b.seg(372, 660, 448, 760, 46, v["edge"])
        b.seg(372, 660, 448, 760, 34, v["body"])
        b.seg(652, 660, 576, 760, 46, v["edge"])
        b.seg(652, 660, 576, 760, 34, v["body"])

    # --- face -----------------------------------------------------------
    eyes = v["eyes"]
    if eyes == "open":
        for ex in (462, 562):
            b.oval(ex, 556, 31, 41, INK)
            b.disc(ex - 10, 540, 11, PAPER)
            b.disc(ex + 9, 570, 5, PAPER)
        b.stroke(b.arc(512, 592, 36, 30, 25, 155), 9, INK)
    elif eyes == "lash":
        for ex in (462, 562):
            b.oval(ex, 556, 31, 41, INK)
            b.disc(ex - 10, 540, 11, PAPER)
            b.disc(ex + 9, 570, 5, PAPER)
            for k in range(3):
                a = math.radians(-70 + k * 35)
                b.seg(ex + 26 * math.cos(a), 520 + 26 * math.sin(a) * 0.8,
                      ex + 40 * math.cos(a), 520 + 40 * math.sin(a) * 0.8,
                      7, INK)
        b.stroke(b.arc(512, 592, 36, 30, 25, 155), 9, INK)
    elif eyes == "happy":
        for ex in (462, 562):
            b.stroke(b.arc(ex, 566, 28, 26, 180, 360), 10, INK)
        b.oval(512, 616, 26, 18, INK)
        b.oval(512, 622, 16, 9, (224, 110, 110))
    elif eyes == "wink":
        b.oval(462, 556, 31, 41, INK)
        b.disc(452, 540, 11, PAPER)
        b.disc(471, 570, 5, PAPER)
        b.stroke(b.arc(562, 566, 28, 26, 180, 360), 10, INK)
        b.stroke(b.arc(512, 592, 36, 30, 25, 155), 9, INK)
    else:  # sleepy
        for ex in (462, 562):
            b.stroke(b.arc(ex, 566, 30, 22, 180, 360), 10, INK)
            b.disc(ex, 586, 4, INK)
        b.stroke(b.arc(512, 600, 30, 24, 25, 155), 9, INK)

    b.oval(416, 636, 27, 15, BLUSH)
    b.oval(608, 636, 27, 15, BLUSH)


def draw_cup(b, v):
    pose = v["pose"]
    cup = (224, 84, 48)
    cup_dark = (186, 60, 32)
    if pose == "raised":
        cx, top, bot = 724, 596, 692
        b.stroke(b.arc(776, 644, 28, 28, -75, 75), 10, cup)
        b.poly([(676, top), (772, top), (754, bot), (694, bot)], cup)
        b.oval(cx, top + 2, 46, 11, COFFEE)
        # steam rises clear of the face, S-bent, drifting outward
        steam_curl(b, 702, 586, 84, 0.0)
        steam_curl(b, 744, 586, 84, 1.4)
        heart(b, 723, 646, 0.5, PAPER)
    elif pose == "raised-left":
        cx, top, bot = 300, 596, 692
        b.stroke(b.arc(248, 644, 28, 28, 105, 255), 10, cup)
        b.poly([(252, top), (348, top), (330, bot), (270, bot)], cup)
        b.oval(cx, top + 2, 46, 11, COFFEE)
        steam_curl(b, 280, 586, 84, 0.0)
        steam_curl(b, 322, 586, 84, 1.4)
        heart(b, 301, 646, 0.5, PAPER)
    elif pose == "hugged":
        cx, top, bot = 512, 686, 792
        b.stroke(b.arc(566, 738, 26, 26, -75, 75), 10, cup)
        b.poly([(464, top), (560, top), (544, bot), (480, bot)], cup)
        b.oval(cx, top + 2, 46, 11, COFFEE)
        if v.get("heart_steam"):
            # one soft heart of steam, clear of the mouth and the cup rim
            heart(b, 512, 650, 0.75, STEAM)
            b.disc(512, 618, 7, STEAM)
        else:
            # short rise ending well below the mouth, S-bent outward
            _rise = v.get("steam_rise", 44)
            steam_curl(b, 492, 676, _rise, 0.0, sway=11)
            steam_curl(b, 530, 676, _rise, 1.4, sway=11)
        heart(b, 511, 740, 0.5, PAPER)
    else:  # low — cup held down in front, steam rises clear of the face
        cx, top, bot = 512, 742, 838
        b.stroke(b.arc(566, 790, 26, 26, -75, 75), 10, cup)
        b.poly([(464, top), (560, top), (544, bot), (480, bot)], cup)
        b.oval(cx, top + 2, 46, 11, COFFEE)
        steam_curl(b, 492, 732, 58, 0.0, sway=13)
        steam_curl(b, 530, 732, 58, 1.4, sway=13)
        heart(b, 511, 792, 0.5, PAPER)


def draw(name):
    v = SPECS[name]
    b = Board()
    draw_background(b, v)
    draw_extra(b, v)
    draw_robot(b, v)
    draw_cup(b, v)
    return b.finish()


def render(name, out_path):
    rgb = draw(name)
    return save_png(out_path, rgb)


OUT = "/output/entry.png"


def main(argv):
    out = OUT
    if "--out" in argv:
        out = argv[argv.index("--out") + 1]
    n = render("J", out)
    print("wrote %s (J, %d bytes)" % (out, n))


if __name__ == "__main__":
    main(sys.argv[1:])
