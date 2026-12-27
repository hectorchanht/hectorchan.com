#!/usr/bin/env python3
"""Rebuild the installable icons from assets/avatar.png: the portrait fades into one black field (conv-686/687).

Run: python3 lint/make_app_icons.py   (then bump ?v= in site.webmanifest)
assets/apple-touch-icon.png is not built here: it is the portrait to the edge, which iOS masks itself.
"""
import pathlib
from png_codec import decode_png, encode_png

ASSETS = pathlib.Path(__file__).resolve().parent.parent / "assets"
# In avatar.png pixels: the circle that holds hair, face and collar, and where its fade to black starts.
CX, CY, RADIUS, FADE_FROM = 400, 385, 385, 285
# file -> (size, radius of the picture as a share of the width). The crop circle is 0.46, or 0.40 for maskable.
ICONS = {"icon-192.png": (192, 0.41), "icon-512.png": (512, 0.41), "icon-512-maskable.png": (512, 0.37)}


def render(src, size, share):
    w, h, px = src
    step, c, out = RADIUS / (share * size), (size - 1) / 2, []
    for y in range(size):
        for x in range(size):
            dx, dy = (x - c) * step, (y - c) * step
            t = (RADIUS - (dx * dx + dy * dy) ** 0.5) / (RADIUS - FADE_FROM)
            if t <= 0:
                out.append((0, 0, 0))
                continue
            t = min(t, 1)
            a = t * t * (3 - 2 * t)
            # box average over the source pixels this pixel covers
            x0, y0 = max(0, round(CX + dx - step / 2)), max(0, round(CY + dy - step / 2))
            x1, y1 = min(w, max(x0 + 1, round(CX + dx + step / 2))), min(h, max(y0 + 1, round(CY + dy + step / 2)))
            box = [px[v * w + u] for v in range(y0, y1) for u in range(x0, x1)]
            out.append(tuple(round(a * sum(p[k] for p in box) / len(box)) for k in range(3)))
    return encode_png(size, size, out)


if __name__ == "__main__":
    source = decode_png((ASSETS / "avatar.png").read_bytes())
    for name, (size, share) in ICONS.items():
        (ASSETS / name).write_bytes(render(source, size, share))
        print("wrote", name)
