#!/usr/bin/env python3
"""Make an eval case's scanned source: a PDF of page pictures with no text layer, like a scan.

Usage: python3 eval/make_scan.py <pages.txt> <out.pdf>

<pages.txt> holds each page's text after a line "[p. 45]" (the printed page number, drawn at the
foot of the page). Blank lines separate paragraphs. A maintainer tool: it needs Pillow
(pip install pillow), which the eval itself does not. The text file stays next to the case as the
record of what the scan says; it is never copied into a run's folder.
"""
import re
import sys
import textwrap

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT, MARGIN = 1275, 1650, 150  # US Letter at 150 dpi


def font(size):
    for name in ("times.ttf", "Times New Roman.ttf", "DejaVuSerif.ttf", "LiberationSerif-Regular.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


def pages(text):
    out = []
    for m in re.finditer(r"^\[p\. (\w+)\]\n(.*?)(?=^\[p\. |\Z)", text, re.M | re.S):
        out.append((m.group(1), [p.strip() for p in re.split(r"\n\s*\n", m.group(2)) if p.strip()]))
    return out


def draw(number, paragraphs):
    im = Image.new("L", (WIDTH, HEIGHT), 255)
    d = ImageDraw.Draw(im)
    body = font(30)
    y = MARGIN
    for para in paragraphs:
        for line in para.split("\n"):
            for row in textwrap.wrap(line, 62) or [""]:
                d.text((MARGIN, y), row, fill=0, font=body)
                y += 44
        y += 26
    d.text((WIDTH // 2 - 20, HEIGHT - 110), number, fill=0, font=body)
    # Bilevel, slightly turned, as a photocopier scan would be: small to keep, and no text to extract.
    return im.rotate(0.4, fillcolor=255, resample=Image.BICUBIC).point(lambda v: 255 if v > 150 else 0).convert("1")


def main(argv):
    with open(argv[1], encoding="utf-8") as f:
        images = [draw(n, paras) for n, paras in pages(f.read())]
    if not images:
        sys.exit("No pages: put each page's text after a line like [p. 45].")
    images[0].save(argv[2], save_all=True, append_images=images[1:], resolution=150)
    print("wrote %s: %d pages" % (argv[2], len(images)))


if __name__ == "__main__":
    main(sys.argv)
