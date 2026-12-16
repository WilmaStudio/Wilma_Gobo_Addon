# SPDX-License-Identifier: GPL-3.0-or-later
"""Draw the coloured panel icons into ``icons/`` (needs Pillow: pip install pillow).

    python tools/make_icons.py

Each icon is a rounded colour tile with a white glyph, so it reads well on
both the dark and the light Blender theme.
"""

import math
import os

from PIL import Image, ImageDraw

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "icons")
SIZE, SCALE = 96, 4
S = SIZE * SCALE
WHITE = (255, 255, 255, 255)


def tile(color):
    """Rounded colour tile with a soft highlight on the top half."""
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = S * 0.04
    box = (pad, pad, S - pad, S - pad)
    d.rounded_rectangle(box, radius=S * 0.24, fill=color + (255,))
    shade = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(shade).rounded_rectangle(
        (pad, pad, S - pad, S * 0.52), radius=S * 0.24, fill=(255, 255, 255, 38))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle(box, radius=S * 0.24, fill=255)
    img.alpha_composite(Image.composite(shade, Image.new("RGBA", (S, S), (0, 0, 0, 0)), mask))
    return img


def p(x, y):
    """Glyph coordinates are 0..100."""
    return (x * S / 100, y * S / 100)


def line(d, pts, w=7, fill=WHITE):
    pts = [p(*q) for q in pts]
    d.line(pts, fill=fill, width=int(w * S / 100), joint="curve")
    for q in (pts[0], pts[-1]):
        r = w * S / 200
        d.ellipse((q[0] - r, q[1] - r, q[0] + r, q[1] + r), fill=fill)


def circle(d, cx, cy, r, fill=WHITE, outline=None, w=6):
    a, b = p(cx - r, cy - r), p(cx + r, cy + r)
    d.ellipse((*a, *b), fill=fill, outline=outline, width=int(w * S / 100))


def rect(d, x0, y0, x1, y1, fill=WHITE, r=3):
    d.rounded_rectangle((*p(x0, y0), *p(x1, y1)), radius=r * S / 100, fill=fill)


def poly(d, pts, fill=WHITE):
    d.polygon([p(*q) for q in pts], fill=fill)


def g_library(d):  # spot light shining down onto a pattern
    rect(d, 36, 18, 64, 34, r=4)
    poly(d, [(40, 38), (60, 38), (82, 80), (18, 80)])
    for x in (36, 50, 64):
        line(d, [(x, 56), (x, 72)], w=5, fill=(245, 166, 35, 255))


def g_add(d):
    line(d, [(50, 24), (50, 76)], w=11)
    line(d, [(24, 50), (76, 50)], w=11)


def g_three(d):
    for x, y in ((50, 28), (26, 68), (74, 68)):
        circle(d, x, y, 12)


def g_settings(d):
    for y, x in ((30, 34), (50, 66), (70, 44)):
        line(d, [(20, y), (80, y)], w=6)
        circle(d, x, y, 10, fill=(34, 184, 230, 255), outline=WHITE, w=6)


def g_pattern(d):
    for x0, y0 in ((22, 22), (54, 54)):
        rect(d, x0, y0, x0 + 24, y0 + 24, r=5)
    for x0, y0 in ((54, 22), (22, 54)):
        rect(d, x0, y0, x0 + 24, y0 + 24, fill=(255, 255, 255, 110), r=5)


def g_placement(d):
    line(d, [(50, 20), (50, 80)], w=6)
    line(d, [(20, 50), (80, 50)], w=6)
    poly(d, [(50, 12), (38, 28), (62, 28)])
    poly(d, [(50, 88), (38, 72), (62, 72)])
    poly(d, [(12, 50), (28, 38), (28, 62)])
    poly(d, [(88, 50), (72, 38), (72, 62)])


def g_finish(d):
    def star(cx, cy, r, fill=WHITE):
        pts = []
        for i in range(8):
            a = math.pi / 4 * i - math.pi / 2
            rr = r if i % 2 == 0 else r * 0.28
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        poly(d, pts, fill=fill)
    star(46, 54, 30)
    star(76, 24, 13)


def g_lamp(d):
    circle(d, 50, 42, 22)
    rect(d, 40, 62, 60, 72, r=3)
    rect(d, 43, 74, 57, 82, r=3)


def g_beam(d):
    circle(d, 50, 22, 9)
    poly(d, [(44, 30), (56, 30), (82, 82), (18, 82)], fill=(255, 255, 255, 190))


def g_haze(d):
    for cx, cy, r in ((34, 58, 15), (52, 48, 20), (70, 58, 15)):
        circle(d, cx, cy, r)
    rect(d, 24, 56, 80, 73, r=8)


def g_exclude(d):
    circle(d, 50, 50, 28, fill=None, outline=WHITE, w=9)
    line(d, [(30, 70), (70, 30)], w=9)


def g_studio(d):
    line(d, [(18, 28), (34, 74), (50, 40), (66, 74), (82, 28)], w=10)


def g_duplicate(d):
    rect(d, 20, 20, 60, 60, fill=(255, 255, 255, 120), r=6)
    rect(d, 40, 40, 80, 80, r=6)


def g_remove(d):
    line(d, [(28, 28), (72, 72)], w=11)
    line(d, [(72, 28), (28, 72)], w=11)


def g_reset(d):
    box = (*p(22, 22), *p(78, 78))
    d.arc(box, start=40, end=330, fill=WHITE, width=int(9 * S / 100))
    poly(d, [(68, 14), (84, 38), (56, 40)])


def g_dice(d):
    rect(d, 20, 20, 80, 80, r=10)
    for x, y in ((36, 36), (64, 36), (50, 50), (36, 64), (64, 64)):
        circle(d, x, y, 5.5, fill=(21, 190, 170, 255))


def g_image(d):
    rect(d, 18, 22, 82, 78, fill=(255, 255, 255, 120), r=6)
    poly(d, [(22, 74), (42, 44), (56, 62), (66, 50), (80, 74)])
    circle(d, 66, 36, 7)


def g_target(d):
    circle(d, 50, 50, 30, fill=None, outline=WHITE, w=7)
    circle(d, 50, 50, 10)


def g_gobo_on(d):
    circle(d, 50, 50, 14)
    for i in range(8):
        a = math.pi / 4 * i
        line(d, [(50 + 24 * math.cos(a), 50 + 24 * math.sin(a)),
                 (50 + 36 * math.cos(a), 50 + 36 * math.sin(a))], w=6)


def g_gobo_off(d):
    circle(d, 50, 50, 26, fill=None, outline=WHITE, w=8)
    for x in (40, 60):
        line(d, [(x, 32), (x, 68)], w=5)


ICONS = {
    "library": ("#F5A623", g_library), "add": ("#2FBF71", g_add),
    "three_point": ("#FF7A45", g_three), "settings": ("#22B8E6", g_settings),
    "pattern": ("#8E5CF7", g_pattern), "placement": ("#17BFA0", g_placement),
    "finish": ("#F0508C", g_finish), "lamp": ("#F2B01E", g_lamp),
    "beam": ("#FF8A3D", g_beam), "haze": ("#5B8DEF", g_haze),
    "exclude": ("#E5484D", g_exclude), "studio": ("#A855F7", g_studio),
    "duplicate": ("#4C8DFF", g_duplicate), "remove": ("#E5484D", g_remove),
    "reset": ("#6B7A99", g_reset), "dice": ("#15BEAA", g_dice),
    "image": ("#3B9AE8", g_image), "target": ("#E8594F", g_target),
    "gobo_on": ("#F5A623", g_gobo_on), "gobo_off": ("#6B7280", g_gobo_off),
}


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, (hex_color, glyph) in ICONS.items():
        color = tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
        img = tile(color)
        layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))  # translucent parts need compositing
        glyph(ImageDraw.Draw(layer))
        img.alpha_composite(layer)
        img.resize((SIZE, SIZE), Image.LANCZOS).save(os.path.join(OUT, name + ".png"), optimize=True)
    print(f"Wrote {len(ICONS)} icons to {OUT}")


if __name__ == "__main__":
    main()
