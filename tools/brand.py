#!/usr/bin/env python3
"""Maintainer tool: regenerate assets/brand/ and .claude-plugin/icon.png.
Needs fontTools, Pillow, rsvg-convert, and the woff files of the @fontsource/manrope npm package:
  npm pack @fontsource/manrope && tar xzf fontsource-manrope-*.tgz && MANROPE=package/files python3 tools/brand.py
"""
import os, subprocess
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from PIL import Image

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "brand")
NAVY, BLUE, WHITE = "#0E1525", "#2563EB", "#FFFFFF"
F = os.environ.get("MANROPE", "fonts") + "/manrope-latin-%s-normal.woff"  # @fontsource/manrope files

def text_path(text, weight, size, x, y, tracking=-0.02):
    font = TTFont(F % weight)
    gs, cmap, hmtx = font.getGlyphSet(), font.getBestCmap(), font["hmtx"]
    upm = font["head"].unitsPerEm
    s = size / upm
    pen = SVGPathPen(gs)
    cx = 0
    for ch in text:
        g = cmap[ord(ch)]
        gs[g].draw(TransformPen(pen, (s, 0, 0, -s, x + cx, y)))
        cx += hmtx[g][0] * s + tracking * size
    return pen.getCommands(), cx - tracking * size

def mark(ink, accent, t=""):
    return (f'<g{t}><circle cx="19" cy="27" r="9" fill="{ink}"/>'
            f'<path d="M27.6 29C27.6 40 22 48 13 51L11.6 47C17 44.5 19.6 40 19.8 35Z" fill="{ink}"/>'
            f'<path d="M33 33L41 41L56 23" fill="none" stroke="{accent}" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/></g>')

def svg(w, h, body, bg=None, title="Claim Auditor"):
    rect = f'<rect width="{w}" height="{h}" fill="{bg}"/>' if bg else ""
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{title}"><title>{title}</title>{rect}{body}</svg>\n'

def write(name, content):
    with open(os.path.join(OUT, name), "w") as f: f.write(content)

def png(name, out, w, h=None):
    h = h or w
    subprocess.run(["rsvg-convert", "-w", str(w), "-h", str(h), "-o", os.path.join(OUT, out), os.path.join(OUT, name)], check=True)

# marks: crop the 64 grid to the drawn area (x 8..60, y 15..53) with even padding: use viewBox 6 12 56 44 -> keep square 4..60
write("mark.svg", svg(64, 64, mark(NAVY, BLUE)))
write("mark-dark.svg", svg(64, 64, mark(WHITE, BLUE)))

# lockup: mark 64 high + wordmark
def lockup(ink, accent, bg=None):
    d, tw = text_path("Claim Auditor", 800, 40, 80, 46)
    w = int(80 + tw + 8)
    return svg(w, 64, mark(ink, accent) + f'<path d="{d}" fill="{ink}"/>', bg), w
s, lw = lockup(NAVY, BLUE); write("logo.svg", s)
s, _ = lockup(WHITE, BLUE); write("logo-dark.svg", s)
png("logo.svg", "logo.png", lw * 4, 256); png("logo-dark.svg", "logo-dark.png", lw * 4, 256)

# app icon: navy rounded square, white mark, scaled to the square
icon = (f'<rect width="512" height="512" rx="112" fill="{NAVY}"/>'
        + mark(WHITE, BLUE, ' transform="translate(29 21.4) scale(6.53)"'))
write("icon.svg", svg(512, 512, icon))
for size in (512, 1024): png("icon.svg", f"icon-{size}.png", size)
# favicon: same, tighter
fav = (f'<rect width="64" height="64" rx="14" fill="{NAVY}"/>' + mark(WHITE, BLUE, ' transform="translate(-1.4 -1.3) scale(0.96)"'))
write("favicon.svg", svg(64, 64, fav))
for size in (16, 32, 48, 180): png("favicon.svg", f"favicon-{size}.png", size)
Image.open(os.path.join(OUT, "favicon-48.png")).save(os.path.join(OUT, "favicon.ico"), sizes=[(16, 16), (32, 32), (48, 48)])

# social preview 1280x640 and README banner 1440x360
def card(w, h, title_y, size, tag, tag_size):
    d, tw = text_path("Claim Auditor", 800, size, 0, 0)
    t, ttw = text_path(tag, 600, tag_size, 0, 0, tracking=0)
    ms = size * 1.9 / 64
    total = 64 * ms + size * 0.4 + tw
    x0 = (w - total) / 2
    body = mark(NAVY, BLUE, f' transform="translate({x0:.1f} {title_y - 44*ms:.1f}) scale({ms:.3f})"')
    body += f'<path d="{d}" fill="{NAVY}" transform="translate({x0 + 64*ms + size*0.4:.1f} {title_y})"/>'
    body += f'<path d="{t}" fill="#3D4757" transform="translate({(w - ttw)/2:.1f} {title_y + size*1.25:.1f})"/>'
    return body
write("social-preview.svg", svg(1280, 640, card(1280, 640, 330, 96, "Does your source really say that?", 40), "#F2F4F7"))
png("social-preview.svg", "social-preview.png", 1280, 640)
write("banner.svg", svg(1440, 360, card(1440, 360, 180, 80, "Does your source really say that?", 34), "#F2F4F7"))
png("banner.svg", "banner.png", 1440, 360)
import shutil
shutil.copyfile(os.path.join(OUT, "icon-512.png"), os.path.join(OUT, "..", "..", ".claude-plugin", "icon.png"))
print(sorted(os.listdir(OUT)))
