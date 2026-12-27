#!/usr/bin/env python3
"""The Penguin on the Night Shift at the Tiny Lighthouse.

A deterministic, standard-library-only picture drawn pixel by pixel:
a very large, very sleepy penguin in a nightcap works the night shift
at a lighthouse far too small for him, hand-cranking its lamp so a
little boat can sleep safely past the rocks.  Writes /output/entry.png
(1024x1024) when run by the harness, or ./entry.png locally.
"""

import math
import os
import struct
import zlib

W = H = 1024
SS = 2  # supersampling factor for soft edges


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = bytearray(w * h * 3)

    def blend(self, x, y, rgb, a):
        if 0 <= x < self.w and 0 <= y < self.h and a > 0:
            i = (y * self.w + x) * 3
            if a >= 1.0:
                self.px[i:i + 3] = bytes(rgb)
            else:
                for k in range(3):
                    self.px[i + k] = int(self.px[i + k] * (1 - a) + rgb[k] * a)

    def shape(self, bbox, sdf, rgb, alpha=1.0):
        """Fill where sdf(x, y) <= 0, with a 1px soft edge."""
        x0, y0, x1, y1 = bbox
        for y in range(max(0, int(y0)), min(self.h, int(y1) + 1)):
            for x in range(max(0, int(x0)), min(self.w, int(x1) + 1)):
                d = sdf(x + 0.5, y + 0.5)
                if d < 0.5:
                    self.blend(x, y, rgb, alpha * min(1.0, 0.5 - d))


def ellipse(cx, cy, rx, ry, rot=0.0):
    c, s = math.cos(rot), math.sin(rot)

    def sdf(x, y):
        dx, dy = x - cx, y - cy
        u, v = dx * c + dy * s, -dx * s + dy * c
        return (math.hypot(u / rx, v / ry) - 1.0) * min(rx, ry)
    return sdf


def capsule(xa, ya, xb, yb, r):
    vx, vy = xb - xa, yb - ya
    ll = vx * vx + vy * vy

    def sdf(x, y):
        t = max(0.0, min(1.0, ((x - xa) * vx + (y - ya) * vy) / ll))
        return math.hypot(x - xa - t * vx, y - ya - t * vy) - r
    return sdf


def polygon(pts):
    def sdf(x, y):
        inside = False
        d = 1e9
        n = len(pts)
        for i in range(n):
            xa, ya = pts[i]
            xb, yb = pts[(i + 1) % n]
            if (ya > y) != (yb > y) and x < (xb - xa) * (y - ya) / (yb - ya) + xa:
                inside = not inside
            vx, vy = xb - xa, yb - ya
            ll = vx * vx + vy * vy or 1.0
            t = max(0.0, min(1.0, ((x - xa) * vx + (y - ya) * vy) / ll))
            d = min(d, math.hypot(x - xa - t * vx, y - ya - t * vy))
        return -d if inside else d
    return sdf


def ring(cx, cy, r, width):
    return lambda x, y: abs(math.hypot(x - cx, y - cy) - r) - width / 2


def bbox_of(cx, cy, r):
    return (cx - r - 2, cy - r - 2, cx + r + 2, cy + r + 2)


def lerp(a, b, t):
    return tuple(int(a[k] + (b[k] - a[k]) * t) for k in range(3))


# palette
SKY_TOP, SKY_LOW = (16, 22, 58), (43, 72, 110)
SEA_TOP, SEA_LOW = (24, 62, 96), (10, 30, 58)
CREAM = (252, 244, 222)
INK = (28, 34, 54)
RED = (214, 74, 62)
ORANGE = (244, 150, 52)
GOLD = (255, 205, 92)
TEAL = (64, 170, 168)


def draw(cv):
    s = SS
    # ---- sky gradient -------------------------------------------------
    for y in range(cv.h):
        t = y / cv.h
        col = lerp(SKY_TOP, SKY_LOW, min(1.0, t / 0.68)) if t < 0.68 \
            else lerp(SEA_TOP, SEA_LOW, (t - 0.68) / 0.32)
        row = bytes(col) * cv.w
        cv.px[y * cv.w * 3:(y + 1) * cv.w * 3] = row

    # stars (deterministic scatter)
    seed = 1234567
    for _ in range(340):
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        x = seed % cv.w
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        y = seed % int(cv.h * 0.60)
        r = 1.6 * s if seed % 7 else 2.8 * s
        cv.shape(bbox_of(x, y, r), ellipse(x, y, r, r),
                 (255, 250, 225), 0.55 + (seed % 40) / 90.0)

    # crescent moon, top left, wearing a sleepy face
    mx, my, mr = 150 * s, 140 * s, 62 * s
    cv.shape(bbox_of(mx, my, mr + 30 * s), ellipse(mx, my, mr + 26 * s, mr + 26 * s),
             (255, 238, 190), 0.10)
    cv.shape(bbox_of(mx, my, mr), ellipse(mx, my, mr, mr), (250, 233, 178))
    cv.shape(bbox_of(mx + 34 * s, my - 16 * s, mr),
             ellipse(mx + 34 * s, my - 16 * s, mr * 0.92, mr * 0.92),
             lerp(SKY_TOP, SKY_LOW, 0.18))
    # closed eye + tiny smile on the crescent
    cv.shape(bbox_of(mx - 34 * s, my + 2 * s, 20 * s),
             capsule(mx - 46 * s, my, mx - 24 * s, my + 6 * s, 3.4 * s), INK)
    cv.shape(bbox_of(mx - 40 * s, my + 30 * s, 18 * s),
             capsule(mx - 48 * s, my + 26 * s, mx - 32 * s, my + 34 * s, 3.2 * s), INK)

    # soft clouds
    for cx, cy, rx in ((330, 120, 120), (760, 92, 140), (920, 210, 95), (560, 180, 80)):
        for k in range(4):
            ex, ey = (cx + (k - 1.5) * rx * 0.42) * s, (cy + (k % 2) * 10) * s
            cv.shape(bbox_of(ex, ey, rx * 0.5 * s),
                     ellipse(ex, ey, rx * 0.5 * s, rx * 0.20 * s),
                     (52, 70, 112), 0.75)

    # ---- sea sparkle + wave crests ------------------------------------
    seed = 987654
    for _ in range(150):
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        x = seed % cv.w
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        y = int(cv.h * 0.70) + seed % int(cv.h * 0.28)
        ln = (10 + seed % 26) * s
        cv.shape((x - ln, y - 3 * s, x + ln, y + 3 * s),
                 capsule(x - ln, y, x + ln, y, 2.2 * s), (140, 195, 220), 0.35)

    # ---- the sleepy little boat (right) -------------------------------
    bx, by = 800 * s, 800 * s
    # hull
    cv.shape((bx - 120 * s, by - 10 * s, bx + 125 * s, by + 70 * s),
             polygon([(bx - 118 * s, by), (bx + 118 * s, by),
                      (bx + 78 * s, by + 58 * s), (bx - 70 * s, by + 58 * s)]),
             (150, 84, 52))
    cv.shape((bx - 122 * s, by - 16 * s, bx + 122 * s, by + 6 * s),
             polygon([(bx - 120 * s, by - 14 * s), (bx + 120 * s, by - 14 * s),
                      (bx + 118 * s, by + 2 * s), (bx - 118 * s, by + 2 * s)]), RED)
    # mast + droopy sail
    cv.shape(bbox_of(bx, by - 90 * s, 100 * s),
             capsule(bx, by - 168 * s, bx, by - 6 * s, 5 * s), (110, 72, 44))
    cv.shape((bx, by - 170 * s, bx + 96 * s, by - 12 * s),
             polygon([(bx + 6 * s, by - 164 * s), (bx + 92 * s, by - 30 * s),
                      (bx + 6 * s, by - 22 * s)]), CREAM)
    cv.shape((bx - 78 * s, by - 130 * s, bx, by - 12 * s),
             polygon([(bx - 6 * s, by - 128 * s), (bx - 74 * s, by - 28 * s),
                      (bx - 6 * s, by - 22 * s)]), (238, 224, 196))
    # sleepy face on the sail: closed eyes, small o mouth
    for ex in (bx + 26 * s, bx + 50 * s):
        cv.shape(bbox_of(ex, by - 84 * s, 16 * s),
                 capsule(ex - 9 * s, by - 88 * s, ex + 9 * s, by - 81 * s, 3.4 * s), INK)
    cv.shape(bbox_of(bx + 38 * s, by - 58 * s, 12 * s),
             ring(bx + 38 * s, by - 58 * s, 7 * s, 4 * s), INK)
    # Zzz drifting up from the boat
    for zx, zy, zs in ((bx + 88 * s, by - 210 * s, 17 * s),
                       (bx + 128 * s, by - 262 * s, 24 * s),
                       (bx + 178 * s, by - 328 * s, 32 * s)):
        zx, zy, zs = zx, zy, zs
        pts = [(zx - zs * 0.55, zy - zs * 0.55), (zx + zs * 0.55, zy - zs * 0.55),
               (zx - zs * 0.55, zy + zs * 0.55), (zx + zs * 0.55, zy + zs * 0.55)]
        for a, b in zip(pts, pts[1:]):
            cv.shape((min(a[0], b[0]) - 8 * s, min(a[1], b[1]) - 8 * s,
                      max(a[0], b[0]) + 8 * s, max(a[1], b[1]) + 8 * s),
                     capsule(a[0], a[1], b[0], b[1], 4.6 * s), (190, 220, 245), 0.95)
    # boat reflection
    cv.shape(bbox_of(bx, by + 92 * s, 130 * s),
             ellipse(bx, by + 92 * s, 125 * s, 14 * s), (90, 150, 190), 0.30)

    # ---- rocky islet ---------------------------------------------------
    cv.shape((40 * s, 640 * s, 640 * s, 1024 * s),
             polygon([(60 * s, 1024 * s), (90 * s, 800 * s), (180 * s, 712 * s),
                      (330 * s, 672 * s), (500 * s, 700 * s), (600 * s, 790 * s),
                      (640 * s, 1024 * s)]), (58, 66, 92))
    cv.shape((40 * s, 640 * s, 640 * s, 900 * s),
             polygon([(90 * s, 800 * s), (180 * s, 712 * s), (330 * s, 672 * s),
                      (500 * s, 700 * s), (600 * s, 790 * s), (560 * s, 830 * s),
                      (300 * s, 770 * s), (140 * s, 850 * s)]), (84, 94, 124))
    # foam where rock meets sea
    for fx, fy, fr in ((110, 858, 60), (600, 842, 66), (330, 905, 90)):
        cv.shape(bbox_of(fx * s, fy * s, fr * s),
                 ellipse(fx * s, fy * s, fr * s, 13 * s), (200, 232, 244), 0.55)

    # ---- lamp beam (behind lighthouse head, over the sea) -------------
    lx = 232 * s
    lamp = (lx, 408 * s)

    def wedge(y_top, y_bot):
        # signed distance-ish wedge from the lamp to the right edge
        def sdf(x, y):
            t = (x - lamp[0]) / max(1.0, cv.w - lamp[0])
            top = lamp[1] + (y_top * s - lamp[1]) * t
            bot = lamp[1] + (y_bot * s - lamp[1]) * t
            return max(top - y, y - bot, lamp[0] - x)
        return sdf

    # (the beam itself is drawn later, translucent over the scene)

    # ---- the TINY lighthouse ------------------------------------------
    # tapered tower with red/white stripes, clipped by trapezoid
    tower = polygon([(lx - 56 * s, 700 * s), (lx + 56 * s, 700 * s),
                     (lx + 40 * s, 452 * s), (lx - 40 * s, 452 * s)])
    for i, col in enumerate((CREAM, RED, CREAM, RED, CREAM)):
        y0 = (452 + i * 50) * s
        stripe = polygon([(lx - 70 * s, y0), (lx + 70 * s, y0),
                          (lx + 70 * s, y0 + 50 * s), (lx - 70 * s, y0 + 50 * s)])
        both = lambda x, y, a=tower, b=stripe: max(a(x, y), b(x, y))
        cv.shape((lx - 70 * s, y0, lx + 70 * s, y0 + 50 * s), both, col)
    # little door + window, sized for someone much smaller than a penguin
    cv.shape(bbox_of(lx, 664 * s, 30 * s),
             capsule(lx, 640 * s, lx, 688 * s, 17 * s), (92, 58, 40))
    cv.shape(bbox_of(lx, 560 * s, 20 * s), ellipse(lx, 560 * s, 13 * s, 17 * s), GOLD)
    cv.shape(bbox_of(lx, 560 * s, 20 * s), ring(lx, 560 * s, 15 * s, 4 * s), INK)
    # gallery + lamp room + roof
    cv.shape((lx - 62 * s, 430 * s, lx + 62 * s, 456 * s),
             polygon([(lx - 62 * s, 452 * s), (lx + 62 * s, 452 * s),
                      (lx + 52 * s, 432 * s), (lx - 52 * s, 432 * s)]), INK)
    cv.shape(bbox_of(lamp[0], lamp[1], 90 * s),
             ellipse(lamp[0], lamp[1], 84 * s, 84 * s), GOLD, 0.28)
    cv.shape((lx - 36 * s, 372 * s, lx + 36 * s, 434 * s),
             polygon([(lx - 34 * s, 432 * s), (lx + 34 * s, 432 * s),
                      (lx + 34 * s, 376 * s), (lx - 34 * s, 376 * s)]), (255, 224, 140))
    cv.shape(bbox_of(lamp[0], lamp[1], 30 * s),
             ellipse(lamp[0], lamp[1], 24 * s, 27 * s), (255, 246, 205))
    for gx in (-34, -12, 12, 34):
        cv.shape(bbox_of(lx + gx * s, 404 * s, 34 * s),
                 capsule(lx + gx * s, 376 * s, lx + gx * s, 432 * s, 3.4 * s), INK)
    cv.shape((lx - 52 * s, 322 * s, lx + 52 * s, 380 * s),
             polygon([(lx - 52 * s, 378 * s), (lx + 52 * s, 378 * s),
                      (lx, 326 * s)]), RED)
    cv.shape(bbox_of(lx, 320 * s, 14 * s), ellipse(lx, 320 * s, 10 * s, 10 * s), GOLD)

    # ---- the penguin: far too big for this lighthouse ------------------
    px, py = 508 * s, 520 * s          # body centre; feet near y=760
    # tail
    cv.shape(bbox_of(px - 118 * s, py + 190 * s, 70 * s),
             ellipse(px - 118 * s, py + 196 * s, 62 * s, 26 * s, 0.5), INK)
    # body
    cv.shape(bbox_of(px, py, 270 * s),
             ellipse(px, py, 128 * s, 218 * s, -0.06), (38, 46, 72))
    # belly
    cv.shape(bbox_of(px + 16 * s, py + 66 * s, 200 * s),
             ellipse(px + 16 * s, py + 70 * s, 92 * s, 158 * s, -0.05), CREAM)
    # feet
    for fx in (px - 62 * s, px + 66 * s):
        cv.shape(bbox_of(fx, py + 238 * s, 62 * s),
                 ellipse(fx, py + 240 * s, 56 * s, 20 * s), ORANGE)
    # crank wheel beside the lamp room; the penguin's flipper turns it
    wx, wy = lamp[0] + 78 * s, lamp[1] + 30 * s
    hx, hy = wx + 42 * s * math.cos(0.5), wy + 42 * s * math.sin(0.5)
    cv.shape(bbox_of(wx, wy, 52 * s), ring(wx, wy, 42 * s, 9 * s), (120, 82, 50))
    for ang in (0.5, 0.5 + math.pi / 2, 0.5 + math.pi, 0.5 + 3 * math.pi / 2):
        cv.shape(bbox_of(wx, wy, 52 * s),
                 capsule(wx, wy, wx + 42 * s * math.cos(ang),
                         wy + 42 * s * math.sin(ang), 5 * s), (120, 82, 50))
    # left flipper reaching across to the crank handle
    cv.shape((hx - 40 * s, hy - 60 * s, px - 60 * s, py + 60 * s),
             capsule(px - 104 * s, py - 2 * s, hx, hy, 32 * s), (38, 46, 72))
    cv.shape(bbox_of(hx, hy, 18 * s), ellipse(hx, hy, 15 * s, 15 * s), RED)
    # motion arcs around the crank
    for r in (58, 74):
        cv.shape(bbox_of(wx, wy, (r + 8) * s),
                 lambda x, y, r=r: abs(math.hypot(x - wx, y - wy) - r * s) - 3 * s
                 if y < wy else 99, (200, 220, 245), 0.7)
    # right flipper holding a steaming mug
    cv.shape(bbox_of(px + 150 * s, py + 60 * s, 150 * s),
             capsule(px + 106 * s, py + 10 * s, px + 176 * s, py + 104 * s, 33 * s),
             (38, 46, 72))
    mugx, mugy = px + 168 * s, py + 110 * s
    cv.shape((mugx - 34 * s, mugy - 30 * s, mugx + 40 * s, mugy + 34 * s),
             polygon([(mugx - 30 * s, mugy - 26 * s), (mugx + 30 * s, mugy - 26 * s),
                      (mugx + 24 * s, mugy + 30 * s), (mugx - 24 * s, mugy + 30 * s)]),
             TEAL)
    cv.shape(bbox_of(mugx + 40 * s, mugy, 26 * s),
             ring(mugx + 40 * s, mugy + 2 * s, 17 * s, 8 * s), TEAL)
    cv.shape(bbox_of(mugx, mugy - 26 * s, 34 * s),
             ellipse(mugx, mugy - 26 * s, 30 * s, 8 * s), (110, 66, 38))
    # steam curls
    for k, dx in enumerate((-14, 4, 20)):
        pts = [(mugx + dx * s + 10 * s * math.sin(t / 22.0 + k),
                mugy - (44 + t) * s) for t in range(0, 64, 8)]
        for a, b in zip(pts, pts[1:]):
            cv.shape((min(a[0], b[0]) - 8 * s, min(a[1], b[1]) - 8 * s,
                      max(a[0], b[0]) + 8 * s, max(a[1], b[1]) + 8 * s),
                     capsule(a[0], a[1], b[0], b[1], 4.2 * s),
                     (225, 240, 250), 0.75)
    # face: white mask, heavy eyelids, yawning beak
    cv.shape(bbox_of(px + 6 * s, py - 168 * s, 110 * s),
             ellipse(px + 6 * s, py - 166 * s, 84 * s, 78 * s), CREAM)
    for ex in (px - 34 * s, px + 46 * s):
        cv.shape(bbox_of(ex, py - 182 * s, 26 * s),
                 ellipse(ex, py - 182 * s, 17 * s, 19 * s), (255, 255, 255))
        cv.shape(bbox_of(ex, py - 178 * s, 16 * s),
                 ellipse(ex + 3 * s, py - 176 * s, 8 * s, 10 * s), INK)
        # drooping lid, half-mast
        cv.shape(bbox_of(ex, py - 198 * s, 26 * s),
                 ellipse(ex, py - 201 * s, 19 * s, 12 * s), (38, 46, 72))
        cv.shape(bbox_of(ex, py - 188 * s, 24 * s),
                 capsule(ex - 15 * s, py - 186 * s, ex + 15 * s, py - 188 * s,
                         3.2 * s), (120, 104, 92))
    # eye bags
    for ex in (px - 34 * s, px + 46 * s):
        cv.shape(bbox_of(ex, py - 152 * s, 24 * s),
                 capsule(ex - 15 * s, py - 150 * s, ex + 15 * s, py - 147 * s,
                         3.0 * s), (196, 178, 160))
    # cheeks
    for cx in (px - 58 * s, px + 72 * s):
        cv.shape(bbox_of(cx, py - 138 * s, 30 * s),
                 ellipse(cx, py - 138 * s, 24 * s, 14 * s), (248, 170, 150), 0.65)
    # open yawning beak
    cv.shape(bbox_of(px + 8 * s, py - 122 * s, 46 * s),
             ellipse(px + 8 * s, py - 120 * s, 34 * s, 26 * s), (146, 62, 58))
    cv.shape(bbox_of(px + 8 * s, py - 106 * s, 30 * s),
             ellipse(px + 8 * s, py - 104 * s, 22 * s, 12 * s), (232, 120, 118))
    cv.shape((px - 34 * s, py - 160 * s, px + 50 * s, py - 118 * s),
             polygon([(px - 30 * s, py - 140 * s), (px + 46 * s, py - 140 * s),
                      (px + 8 * s, py - 116 * s)]), ORANGE)
    # striped nightcap: a dome with a long flop drooping to one side
    flop = capsule(px - 30 * s, py - 292 * s, px - 168 * s, py - 238 * s, 40 * s)
    cv.shape((px - 230 * s, py - 360 * s, px + 40 * s, py - 180 * s), flop, TEAL)
    for t in (0.30, 0.58, 0.84):
        cxp = px - 30 * s + (-168 + 30) * s * t
        cyp = py - 292 * s + 54 * s * t
        band = capsule(cxp - 16 * s, cyp - 34 * s, cxp + 16 * s, cyp + 34 * s,
                       10 * s)
        both = lambda x, y, a=flop, b=band: max(a(x, y), b(x, y))
        cv.shape((px - 230 * s, py - 360 * s, px + 40 * s, py - 180 * s),
                 both, CREAM)
    cv.shape(bbox_of(px - 2 * s, py - 262 * s, 120 * s),
             ellipse(px - 2 * s, py - 258 * s, 98 * s, 58 * s, -0.05), TEAL)
    cv.shape(bbox_of(px - 186 * s, py - 232 * s, 36 * s),
             ellipse(px - 186 * s, py - 230 * s, 29 * s, 29 * s), CREAM)
    cv.shape(bbox_of(px - 4 * s, py - 232 * s, 120 * s),
             ellipse(px - 4 * s, py - 230 * s, 100 * s, 30 * s, -0.04), RED)
    # scarf, sitting below the beak
    cv.shape(bbox_of(px + 2 * s, py - 64 * s, 130 * s),
             ellipse(px + 2 * s, py - 62 * s, 104 * s, 27 * s, 0.05), RED)
    cv.shape((px + 62 * s, py - 70 * s, px + 130 * s, py + 60 * s),
             polygon([(px + 70 * s, py - 68 * s), (px + 116 * s, py - 56 * s),
                      (px + 102 * s, py + 48 * s), (px + 64 * s, py + 30 * s)]), RED)
    for fy in (py + 34 * s, py + 48 * s):
        cv.shape(bbox_of(px + 84 * s, fy, 40 * s),
                 capsule(px + 66 * s, fy, px + 104 * s, fy + 8 * s, 4 * s), GOLD)

    # alarm clock at his feet, ringing for the shift change
    ax, ay = 640 * s, 742 * s
    for dx in (-26, 26):
        cv.shape(bbox_of(ax + dx * s, ay + 40 * s, 22 * s),
                 capsule(ax + dx * s, ay + 30 * s, ax + dx * 1.5 * s,
                         ay + 52 * s, 5 * s), INK)
    cv.shape(bbox_of(ax, ay, 52 * s), ellipse(ax, ay, 46 * s, 46 * s), CREAM)
    cv.shape(bbox_of(ax, ay, 54 * s), ring(ax, ay, 46 * s, 9 * s), RED)
    for dx in (-38, 38):
        cv.shape(bbox_of(ax + dx * s, ay - 44 * s, 30 * s),
                 ellipse(ax + dx * s, ay - 44 * s, 24 * s, 15 * s, dx / 60.0), GOLD)
    cv.shape(bbox_of(ax, ay, 40 * s),
             capsule(ax, ay, ax, ay - 30 * s, 5 * s), INK)          # minute hand: 12
    cv.shape(bbox_of(ax, ay, 40 * s),
             capsule(ax, ay, ax + 22 * s, ay + 12 * s, 6 * s), INK)  # hour hand: ~4
    cv.shape(bbox_of(ax, ay, 12 * s), ellipse(ax, ay, 7 * s, 7 * s), RED)
    for r in (62, 80):
        cv.shape(bbox_of(ax, ay, (r + 8) * s),
                 lambda x, y, r=r: abs(math.hypot(x - ax, y - ay) - r * s) - 3.4 * s
                 if y < ay - 20 * s else 99, GOLD, 0.85)

    # the lamp beam, translucent over rock, penguin and sea alike
    cv.shape((lamp[0], 380 * s, cv.w, 900 * s), wedge(585, 895), GOLD, 0.13)
    cv.shape((lamp[0], 380 * s, cv.w, 880 * s), wedge(645, 845),
             (255, 226, 150), 0.13)
    # soft warm halo around the lamp, feathered in thin rings
    for r in range(150, 40, -10):
        cv.shape(bbox_of(lamp[0], lamp[1], (r + 16) * s),
                 ring(lamp[0], lamp[1], r * s, 12 * s), GOLD, 0.028)


def downsample(cv):
    out = bytearray(W * H * 3)
    for y in range(H):
        for x in range(W):
            i = (y * W + x) * 3
            for k in range(3):
                tot = 0
                for dy in range(SS):
                    base = ((y * SS + dy) * cv.w + x * SS) * 3 + k
                    for dx in range(SS):
                        tot += cv.px[base + dx * 3]
                out[i + k] = tot // (SS * SS)
    return bytes(out)


def write_png(path, rgb):
    raw = b"".join(b"\x00" + rgb[y * W * 3:(y + 1) * W * 3] for y in range(H))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    cv = Canvas(W * SS, H * SS)
    draw(cv)
    rgb = downsample(cv)
    out = "/output/entry.png" if os.path.isdir("/output") else "entry.png"
    size = write_png(out, rgb)
    print(f"wrote {out}: {W}x{H}, {size} bytes")


if __name__ == "__main__":
    main()
