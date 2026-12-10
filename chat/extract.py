#!/usr/bin/env python3
"""Convert a thesis (.docx or .pdf) or a slide deck (.pptx or .pdf) to Markdown that keeps its structure.

Usage: python3 extract.py <file> [-o out.md] [--split DIR] [--slides]   (Windows: py -3 extract.py ...)

It keeps what locators need:
- .docx: headings with their automatic numbering (e.g. "1.5 Scope"), captions,
  tables, list items and footnotes. Deleted tracked changes are left out.
- .pptx: one section per slide in presentation order, with the title, bullet levels,
  tables, chart data, picture alt text and speaker notes.
- .pdf (needs the pypdf package): a marker for every page with its printed page
  number (e.g. "[p. 34 · PDF page 57]"), and chapter titles as headings. --slides
  treats each page as a slide instead.
--split DIR also writes one file per chapter (long sections in parts) and an
index.md with page ranges, so a long thesis can be read one chapter at a time.
.docx and .pptx need only the standard library. Old .doc and .ppt files are not
supported: save them as .docx, .pptx or PDF first.
"""
import argparse
import os
import posixpath
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "c": "http://schemas.openxmlformats.org/drawingml/2006/chart",
    "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
}


def q(tag):
    prefix, name = tag.split(":")
    return "{%s}%s" % (NS[prefix], name)


def walk(el):
    """Yield el and its descendants, skipping mc:Fallback copies of the same content."""
    yield el
    for child in el:
        if child.tag != q("mc:Fallback"):
            yield from walk(child)


def read_xml(z, name):
    try:
        return ET.fromstring(z.read(name))
    except KeyError:
        return None


def rels(z, part):
    """Map relationship id -> target part path for a part such as ppt/slides/slide1.xml."""
    folder, base = posixpath.split(part)
    root = read_xml(z, posixpath.join(folder, "_rels", base + ".rels"))
    out = {}
    if root is not None:
        for rel in root.findall(q("pr:Relationship")):
            if rel.get("TargetMode") == "External":
                continue
            out[rel.get("Id")] = posixpath.normpath(posixpath.join(folder, rel.get("Target")))
    return out


def escape(line):
    """Keep body text that starts with '#' (e.g. code comments) from reading as a Markdown heading."""
    return "\\" + line if line.startswith("#") else line


def cell(text):
    return text.replace("|", "\\|").replace("\n", " ").strip()


def md_table(rows):
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        return []
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    lines = ["| " + " | ".join(cell(c) for c in rows[0]) + " |", "|" + "---|" * width]
    lines += ["| " + " | ".join(cell(c) for c in r) + " |" for r in rows[1:]]
    return lines


# ---------------------------------------------------------------- docx

def to_roman(n):
    out = ""
    for value, sym in ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
                       (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= value:
            out, n = out + sym, n - value
    return out


def to_letter(n):
    s = ""
    while n > 0:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def fmt_number(n, fmt):
    if fmt in ("upperRoman", "lowerRoman"):
        s = to_roman(n)
        return s if fmt == "upperRoman" else s.lower()
    if fmt in ("upperLetter", "lowerLetter"):
        s = to_letter(n)
        return s if fmt == "upperLetter" else s.lower()
    if fmt == "decimalZero":
        return "%02d" % n
    return str(n)


class Docx:
    def __init__(self, z):
        self.z = z
        self.styles = {}
        root = read_xml(z, "word/styles.xml")
        if root is not None:
            for st in root.findall(q("w:style")):
                sid = st.get(q("w:styleId"))
                name_el, based = st.find(q("w:name")), st.find(q("w:basedOn"))
                ppr = st.find(q("w:pPr"))
                self.styles[sid] = {
                    "name": (name_el.get(q("w:val")) if name_el is not None else sid or "").lower(),
                    "based": based.get(q("w:val")) if based is not None else None,
                    "outline": self._val(ppr, "w:outlineLvl"),
                    "num": self._numpr(ppr),
                }
        self.abstract, self.nums, self.counters, self.started = {}, {}, {}, set()
        root = read_xml(z, "word/numbering.xml")
        if root is not None:
            for an in root.findall(q("w:abstractNum")):
                levels = {}
                for lvl in an.findall(q("w:lvl")):
                    levels[int(lvl.get(q("w:ilvl")))] = {
                        "start": int(self._val(lvl, "w:start") or 1),
                        "fmt": self._val(lvl, "w:numFmt") or "decimal",
                        "text": self._val(lvl, "w:lvlText") or "",
                        "style": self._val(lvl, "w:pStyle"),
                        "legal": lvl.find(q("w:isLgl")) is not None,
                    }
                self.abstract[an.get(q("w:abstractNumId"))] = levels
            for num in root.findall(q("w:num")):
                overrides = {}
                for ov in num.findall(q("w:lvlOverride")):
                    start = self._val(ov, "w:startOverride")
                    if start is not None:
                        overrides[int(ov.get(q("w:ilvl")))] = int(start)
                self.nums[num.get(q("w:numId"))] = (self._val(num, "w:abstractNumId"), overrides)

    @staticmethod
    def _val(parent, tag):
        if parent is None:
            return None
        el = parent.find(q(tag))
        return el.get(q("w:val")) if el is not None else None

    def _numpr(self, ppr):
        if ppr is None or ppr.find(q("w:numPr")) is None:
            return None
        np_ = ppr.find(q("w:numPr"))
        ilvl = self._val(np_, "w:ilvl")
        return (self._val(np_, "w:numId"), int(ilvl) if ilvl is not None else None)

    def _style_chain(self, sid):
        seen = set()
        while sid and sid in self.styles and sid not in seen:
            seen.add(sid)
            yield sid, self.styles[sid]
            sid = self.styles[sid]["based"]

    def heading_level(self, ppr, sid):
        outline = self._val(ppr, "w:outlineLvl")
        for _, st in self._style_chain(sid):
            if outline is not None:
                break
            outline = st["outline"]
            m = re.match(r"heading (\d)$", st["name"])
            if outline is None and m:
                return int(m.group(1))
            if st["name"] == "title":
                return 1
        if outline is not None and int(outline) < 9:
            return int(outline) + 1
        return 0

    def number(self, ppr, sid):
        num = self._numpr(ppr)
        for style_id, st in self._style_chain(sid):
            if num is not None:
                break
            if st["num"] is not None:
                num = (st["num"][0], st["num"][1])
                if num[1] is None:  # level linked to the style in numbering.xml
                    abs_id = self.nums.get(num[0], (None, {}))[0]
                    match = [i for i, l in self.abstract.get(abs_id, {}).items() if l["style"] == style_id]
                    num = (num[0], match[0] if match else 0)
        if num is None or num[0] in (None, "0") or num[0] not in self.nums:
            return None, False
        num_id, ilvl = num[0], num[1] or 0
        abs_id, overrides = self.nums[num_id]
        levels = self.abstract.get(abs_id, {})
        if ilvl not in levels:
            return None, False
        count = self.counters.setdefault(abs_id, {})
        if ilvl in overrides and (num_id, ilvl) not in self.started:
            self.started.add((num_id, ilvl))
            count[ilvl] = overrides[ilvl]
        else:
            count[ilvl] = count[ilvl] + 1 if ilvl in count else levels[ilvl]["start"]
        for deeper in [k for k in count if k > ilvl]:
            del count[deeper]
        for upper in range(ilvl):
            if upper not in count and upper in levels:
                count[upper] = levels[upper]["start"]
        lvl = levels[ilvl]
        if lvl["fmt"] == "bullet":
            return None, True
        if lvl["fmt"] == "none":
            return None, False

        def sub(m):
            k = int(m.group(1)) - 1
            fmt = "decimal" if lvl["legal"] else levels.get(k, {}).get("fmt", "decimal")
            return fmt_number(count.get(k, 1), fmt)
        return re.sub(r"%(\d)", sub, lvl["text"]).strip(), False

    def text(self, el):
        parts = []
        for node in walk(el):
            tag = node.tag
            if tag in (q("w:t"), q("m:t")):
                parts.append(node.text or "")
            elif tag in (q("w:tab"), q("w:br"), q("w:cr")):
                parts.append(" ")
            elif tag == q("w:noBreakHyphen"):
                parts.append("-")
            elif tag == q("w:footnoteReference"):
                parts.append("[^%s]" % node.get(q("w:id")))
        return re.sub(r"[ \t]+", " ", "".join(parts)).strip()

    def paragraph(self, p):
        ppr = p.find(q("w:pPr"))
        sid = self._val(ppr, "w:pStyle")
        text = self.text(p)
        label, bullet = self.number(ppr, sid)
        if not text:
            return []
        level = self.heading_level(ppr, sid)
        if label:
            text = label + " " + text
        if level:
            return ["", "#" * min(level, 6) + " " + text, ""]
        names = [st["name"] for _, st in self._style_chain(sid)]
        if "caption" in names:
            return ["", "*" + text + "*", ""]
        ilvl = (self._numpr(ppr) or (None, 0))[1] or 0
        if bullet:
            return ["  " * ilvl + "- " + text]
        if label:
            return ["  " * ilvl + escape(text)]
        return ["", escape(text), ""]

    def table(self, tbl):
        rows = []
        for tr in tbl.findall(q("w:tr")):
            row = []
            for tc in tr.findall(q("w:tc")):
                tcpr = tc.find(q("w:tcPr"))
                merged = tcpr is not None and tcpr.find(q("w:vMerge")) is not None \
                    and tcpr.find(q("w:vMerge")).get(q("w:val")) in (None, "continue")
                row.append("" if merged else " ".join(self.text(p) for p in tc.iter(q("w:p")) if self.text(p)))
                span = self._val(tcpr, "w:gridSpan")
                row += [""] * (int(span) - 1 if span else 0)
            rows.append(row)
        return [""] + md_table(rows) + [""]

    def block(self, el):
        if el.tag == q("w:p"):
            return self.paragraph(el)
        if el.tag == q("w:tbl"):
            return self.table(el)
        if el.tag == q("w:sdt"):
            content = el.find(q("w:sdtContent"))
            return [line for child in (content if content is not None else []) for line in self.block(child)]
        return []

    def convert(self):
        body = read_xml(self.z, "word/document.xml").find(q("w:body"))
        lines = [line for child in body for line in self.block(child)]
        notes = read_xml(self.z, "word/footnotes.xml")
        if notes is not None:
            items = [(fn.get(q("w:id")), self.text(fn)) for fn in notes.findall(q("w:footnote"))
                     if fn.get(q("w:type")) in (None, "normal")]
            items = [(i, t) for i, t in items if t]
            if items:
                lines += ["", "## Footnotes", ""] + ["[^%s]: %s" % (i, t) for i, t in items]
        return lines


# ---------------------------------------------------------------- pptx

SKIP_PLACEHOLDERS = {"dt", "sldNum", "ftr", "sldImg", "hdr"}


def a_text(el):
    parts = []
    for node in walk(el):
        if node.tag == q("a:t"):
            parts.append(node.text or "")
        elif node.tag == q("a:br"):
            parts.append(" ")
    return re.sub(r"\s+", " ", "".join(parts)).strip()


def placeholder(sp):
    ph = sp.find(".//" + q("p:ph"))
    return None if ph is None else ph.get("type", "body")


def chart_lines(z, part):
    root = read_xml(z, part)
    if root is None:
        return []
    title = root.find(".//" + q("c:title"))
    lines = ["Chart" + (": " + a_text(title) if title is not None and a_text(title) else "")]

    def points(el):
        if el is None:
            return [], None
        fmt = el.find(".//" + q("c:formatCode"))
        pts = sorted(((int(pt.get("idx")), pt.findtext(q("c:v"))) for pt in el.iter(q("c:pt"))), key=lambda t: t[0])
        return [v for _, v in pts], (fmt.text if fmt is not None else None)

    for ser in root.iter(q("c:ser")):
        name = ser.find(q("c:tx"))
        name = (name.findtext(".//" + q("c:v")) if name is not None else None) or "Series"
        cats, _ = points(ser.find(q("c:cat")) if ser.find(q("c:cat")) is not None else ser.find(q("c:xVal")))
        vals, fmt = points(ser.find(q("c:val")) if ser.find(q("c:val")) is not None else ser.find(q("c:yVal")))
        shown = []
        for i, v in enumerate(vals):
            if fmt and "%" in fmt:
                try:
                    v = ("%g" % (float(v) * 100)) + "%"
                except ValueError:
                    pass
            label = cats[i] if i < len(cats) else str(i + 1)
            shown.append("%s = %s" % (label, v))
        lines.append("- %s: %s" % (name, ", ".join(shown)))
    return lines


def shape_lines(z, el, slide_rels):
    out = []
    for sh in el:
        if sh.tag == q("p:grpSp"):
            out += shape_lines(z, sh, slide_rels)
        elif sh.tag == q("p:sp"):
            kind = placeholder(sh)
            body = sh.find(q("p:txBody"))
            if kind in SKIP_PLACEHOLDERS or kind in ("title", "ctrTitle") or body is None:
                continue
            for para in body.findall(q("a:p")):
                text = a_text(para)
                if text:
                    ppr = para.find(q("a:pPr"))
                    lvl = int(ppr.get("lvl", "0")) if ppr is not None else 0
                    out.append("  " * lvl + "- " + text)
        elif sh.tag == q("p:graphicFrame"):
            tbl = sh.find(".//" + q("a:tbl"))
            chart = sh.find(".//" + q("c:chart"))
            if tbl is not None:
                rows = [[a_text(tc) for tc in tr.findall(q("a:tc"))] for tr in tbl.findall(q("a:tr"))]
                out += [""] + md_table(rows) + [""]
            elif chart is not None and chart.get(q("r:id")) in slide_rels:
                out += [""] + chart_lines(z, slide_rels[chart.get(q("r:id"))]) + [""]
        elif sh.tag == q("p:pic"):
            pr = sh.find(".//" + q("p:cNvPr"))
            alt = (pr.get("descr") or pr.get("title") or "").strip() if pr is not None else ""
            out.append("[Picture: %s]" % alt if alt else "[Picture without alt text: check it by eye]")
    return out


def convert_pptx(z):
    pres = "ppt/presentation.xml"
    pres_rels = rels(z, pres)
    lines = []
    ids = read_xml(z, pres).find(q("p:sldIdLst"))
    for n, sld in enumerate(ids if ids is not None else [], 1):
        part = pres_rels.get(sld.get(q("r:id")))
        root = read_xml(z, part) if part else None
        if root is None:
            continue
        slide_rels = rels(z, part)
        tree = root.find(".//" + q("p:spTree"))
        title = ""
        for sp in tree.iter(q("p:sp")):
            if placeholder(sp) in ("title", "ctrTitle"):
                title = a_text(sp)
                break
        lines += ["", "## Slide %d%s" % (n, ": " + title if title else ""), ""]
        lines += shape_lines(z, tree, slide_rels)
        notes_part = next((t for t in slide_rels.values() if "notesSlide" in t), None)
        notes = read_xml(z, notes_part) if notes_part else None
        if notes is not None:
            text = " ".join(a_text(sp) for sp in notes.iter(q("p:sp"))
                            if placeholder(sp) == "body" and a_text(sp))
            if text:
                lines += ["", "Notes: " + text]
    return lines


# ---------------------------------------------------------------- pdf (needs pypdf)

ROMAN = re.compile(r"m{0,3}(cm|cd|d?c{0,3})(xc|xl|l?x{0,3})(ix|iv|v?i{0,3})", re.I)
NUMBER_WORDS = {"one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"}
# "CHAPTER III" or "APPENDIX B" ("APENDIKS B", "DAHONG-DAGDAG B") alone on its line, with the title on the next line.
LABEL = re.compile(r"^(chapter|appendix|apendiks|apendise|dahong-dagdag)\s+(\w{1,8})[.:]?$", re.I)
# "CHAPTER 3: METHODOLOGY" or "Chapter 3 Research Methodology" on one line.
CHAPTER_TITLE = re.compile(r"^chapter\s+(\w{1,8})\s*[.:–—-]?\s+(\S.*)$", re.I)
# In Filipino the letter must be a capital, so a line starting "Apendiks ang..." is not taken for "Apendiks A".
APPENDIX = re.compile(r"^(?:appendix\s+[A-Z0-9]{1,3}|(?:apendiks|apendise|dahong-dagdag)\s+(?-i:[A-Z0-9]{1,3}))\b[.:]?\s*\S.*$", re.I)
# A title that runs on to the next line ends in a comma or a word like "and".
CONTINUES = re.compile(r"(,|\b(and|of|the|in|for|on|to|a|an|with|from|by|at|or)|&)$", re.I)
SECTION_WORDS = (
    "abstract", "acknowledg", "introduction", "review of", "related literature",
    "related studies", "theoretical framework", "conceptual framework", "research framework",
    "methodology", "research methodology", "methods", "materials and methods", "results",
    "discussion", "summary", "conclusion", "recommendation", "references", "bibliography",
    "literature cited", "appendices", "contents", "table of contents", "list of tables",
    "list of figures", "list of appendices", "definition of terms", "notations", "general notations",
    # the same, in Filipino
    "talasanggunian", "mga sanggunian", "sanggunian", "bibliograpiya", "bibliyograpiya", "mga apendiks",
)
# Sections that stand outside the chapters, so they stay top-level even when chapters are labelled.
FRONT_BACK = (
    "abstract", "acknowledg", "references", "bibliography", "literature cited", "appendices",
    "contents", "table of contents", "list of tables", "list of figures", "list of appendices",
    "notations", "general notations",
    # the same, in Filipino
    "talasanggunian", "mga sanggunian", "sanggunian", "bibliograpiya", "bibliyograpiya", "mga apendiks",
)


def is_numeral(token):
    """34, xii or IV: a page or chapter number, not a word that happens to use those letters ("mild")."""
    return (token.isdigit() and len(token) <= 4) or (bool(token) and ROMAN.fullmatch(token) is not None)


def page_label(line):
    """The printed page number if the line holds nothing else ("34", "xii", "Page 34"), else None."""
    m = re.match(r"^(?:page\s+)?(\w+)$", line, re.I)
    return m.group(1) if m and is_numeral(m.group(1)) else None


def toc_entry(line):
    """A table-of-contents line: text, often dot leaders, then a page number."""
    m = re.search(r"[\s.](\w+)$", line)
    return bool(m) and is_numeral(m.group(1))


def title_like(line):
    """Short, no closing full stop, in capitals or Title Case: a heading's text rather than a sentence."""
    s = line.strip()
    words = re.findall(r"[^\W\d_]+", s)
    if not words or len(s) > 80 or s.endswith((".", ";", ":")) or toc_entry(s) or page_label(s):
        return False
    return s.isupper() or all(w[0].isupper() for w in words if len(w) > 3)


def bare_label(line):
    """1 for "CHAPTER III" alone on a line, 2 for "APPENDIX B" alone, else 0."""
    m = LABEL.match(line.strip())
    if not m:
        return 0
    if m.group(1).lower() == "chapter":
        return 1 if is_numeral(m.group(2)) or m.group(2).lower() in NUMBER_WORDS else 0
    filipino_ok = m.group(1).lower() == "appendix" or m.group(2).isupper() or m.group(2).isdigit()  # not "Apendiks ang"
    return 2 if len(m.group(2)) <= 3 and filipino_ok else 0


def chapter_heading(line):
    """True for "CHAPTER 3: METHODOLOGY", not for a sentence such as "Chapter 3 describes the sample"."""
    m = CHAPTER_TITLE.match(line.strip())
    return bool(m) and (is_numeral(m.group(1)) or m.group(1).lower() in NUMBER_WORDS) and title_like(m.group(2))


def pdf_heading_level(line, chapters=False):
    """1 for chapter titles, 2 for appendices and sub-sections, else 0.

    chapters: the document labels its chapters ("CHAPTER III"), so a section word in capitals
    inside a chapter ("SUMMARY OF FINDINGS") is a sub-section, not a new chapter.
    """
    s = line.strip()
    low = s.lower()
    if bare_label(s):
        return bare_label(s)
    if chapter_heading(s):
        return 1
    if len(s) > 80 or s.endswith((".", ",", ";", ":")) or toc_entry(s):
        return 0  # sentences, and table-of-contents lines that end in a page number
    if APPENDIX.match(s):
        return 2
    if not low.startswith(SECTION_WORDS):
        return 0
    top = s.isupper() or low.startswith(("definition of terms", "notations", "general notations"))
    if top and (not chapters or low.startswith(FRONT_BACK)):
        return 1
    if len(s.split()) <= (8 if s.isupper() else 5) and s[0].isupper():
        return 2
    return 0


def ranges(numbers):
    """[1, 2, 3, 7] -> "1-3, 7"."""
    out = []
    for n in numbers:
        if out and out[-1][1] == n - 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return ", ".join(str(a) if a == b else "%d-%d" % (a, b) for a, b in out)


# pypdf errors that mean the whole file cannot be read (it is locked), not just one page.
LOCKED = ("DependencyError", "FileNotDecryptedError", "WrongPasswordError")


def pdf_error(path, e):
    name = type(e).__name__
    if name == "DependencyError":
        return ("%s is encrypted, and reading it needs the cryptography package. Install it with:\n"
                "python3 -m pip install cryptography   (Windows: py -3 -m pip install cryptography)" % path)
    if name in LOCKED:
        return "%s is password-protected. Save a copy without the password (or export it again from Word) and convert that." % path
    return "%s could not be read as a PDF (%s: %s). Export it again, or read it directly." % (path, name, e)


def page_lines(page):
    try:
        text = page.extract_text() or ""
    except Exception as e:
        if type(e).__name__ in LOCKED:
            raise
        return []  # a page pypdf cannot read is reported like a page with no text
    return [l.strip() for l in text.splitlines() if l.strip()]


def convert_pdf(path, slides=False):
    try:
        from pypdf import PdfReader
    except ImportError:
        sys.exit("Reading PDFs needs the pypdf package. Install it with: python3 -m pip install pypdf\n"
                 "(Windows: py -3 -m pip install pypdf). Or read the PDF directly instead.")
    try:
        pages = [page_lines(p) for p in PdfReader(path).pages]
    except Exception as e:
        sys.exit(pdf_error(path, e))
    if sum(len(" ".join(p)) for p in pages) < 20 * max(len(pages), 1):
        sys.exit("%s has almost no text layer (it is probably scanned). Read it directly, or run OCR first." % path)
    empty = [i for i, p in enumerate(pages, 1) if not p]
    if empty:
        print("warning: %d of %d pages have no text (PDF pages %s). They may be scanned or pictures: "
              "check them in the PDF." % (len(empty), len(pages), ranges(empty)), file=sys.stderr)
    # Printed page numbers sit on the first or the last line of a page: use whichever edge has them more often.
    top = sum(1 for p in pages if p and page_label(p[0]))
    bottom = sum(1 for p in pages if p and page_label(p[-1]))
    edge = 0 if top >= bottom else -1
    numbered = max(top, bottom) >= len(pages) / 2
    chapters = any(bare_label(l) == 1 or chapter_heading(l) for p in pages for l in p)
    lines, last_chapter = [], None
    for i, page in enumerate(pages, 1):
        label = page_label(page[edge]) if numbered and page else None
        if label:
            page = page[1:] if edge == 0 else page[:-1]
        if slides:
            title = page[0] if page else ""
            lines += ["", "## Slide %d%s" % (i, ": " + title if title else ""), ""] + ["- " + l for l in page[1:]]
            if not page:
                lines.append("[No text on this slide: check it by eye]")
            continue
        lines += ["", "[p. %s · PDF page %d]" % (label, i) if label else "[PDF page %d]" % i, ""]
        if not page:
            lines.append("(No text on this page. It may be scanned or a picture: check it in the PDF.)")
        j = 0
        while j < len(page):
            line, level = page[j], pdf_heading_level(page[j], chapters)
            j += 1
            if bare_label(line):
                if j < len(page) and toc_entry(page[j]):
                    level = 0  # a contents page that lists the chapter on two lines
                else:
                    # Join the title lines that follow: "CHAPTER III" + "RESEARCH METHODOLOGY".
                    title = []
                    while j < len(page) and title_like(page[j]) and (not title or CONTINUES.search(title[-1])):
                        title.append(page[j])
                        j += 1
                    if title:
                        line = "%s: %s" % (line.rstrip(".:"), " ".join(title))
            if level == 1:
                # A running header repeats the chapter on every page: only its first line is a heading.
                m = re.match(r"chapter\s+\w+", line, re.I)
                key = (m.group(0) if m else line).lower()
                level, last_chapter = (0, last_chapter) if key == last_chapter else (1, key)
            lines += ["", "#" * level + " " + line, ""] if level else [escape(line)]
    return lines


# ---------------------------------------------------------------- split

MARKER = re.compile(r"^\[(?:p\. (\S+) · )?PDF page (\d+)\]$")


def slug(title):
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40].rstrip("-") or "section"


def split(text, out_dir, max_chars=40000):
    """Write one file per top-level section (long ones in parts) and an index.md. Returns the index rows."""
    lines = text.split("\n")
    sections, current, last_marker = [], {"title": "Front matter", "lines": []}, None
    for line in lines[1:]:  # lines[0] is the "# <file name>" title
        if line.startswith("# "):
            # A chapter that opens a new page takes that page's marker with it; one that starts
            # mid-page repeats the marker so its first lines still have a page.
            prev = current["lines"]
            while prev and not prev[-1].strip():
                prev.pop()
            if prev and prev[-1] == last_marker:
                prev.pop()
            if any(l.strip() and not MARKER.match(l) for l in prev):
                sections.append(current)
            current = {"title": line[2:].strip(), "lines": ([last_marker, ""] if last_marker else []) + [line]}
            continue
        if MARKER.match(line):
            last_marker = line
        current["lines"].append(line)
    sections.append(current)

    # A long section is cut at a page marker. A Word file has none, so it is cut at a
    # sub-heading, or failing that at a paragraph break.
    paged = any(MARKER.match(l) for l in lines)

    def cut_before(line, size):
        if paged:
            return bool(MARKER.match(line))
        return line.startswith("#") or (not line.strip() and size > max_chars * 1.25)

    parts = []
    for sec in sections:
        chunk, chunks, size = [], [], 0
        for line in sec["lines"]:
            if chunk and size > max_chars and cut_before(line, size):
                chunks.append(chunk)
                chunk, size = [], 0
            chunk.append(line)
            size += len(line) + 1
        if chunks and not any(l.strip() for l in chunk):
            chunks[-1] += chunk  # never end on a part that holds only blank lines
        else:
            chunks.append(chunk)
        for k, chunk in enumerate(chunks, 1):
            title = sec["title"] + (" (part %d of %d)" % (k, len(chunks)) if len(chunks) > 1 else "")
            parts.append((title, "\n".join(chunk).strip() + "\n"))

    os.makedirs(out_dir, exist_ok=True)
    # Remove the parts an earlier split listed, so a revised thesis with fewer sections leaves no stale files.
    old_index = os.path.join(out_dir, "index.md")
    if os.path.isfile(old_index):
        with open(old_index, encoding="utf-8") as f:
            for name in re.findall(r"^\| (\d{2,}-[a-z0-9-]*\.md) \|", f.read(), re.M):
                if os.path.isfile(os.path.join(out_dir, name)):
                    os.remove(os.path.join(out_dir, name))
    rows = []
    for n, (title, body) in enumerate(parts, 1):
        name = "%02d-%s.md" % (n, slug(title))
        with open(os.path.join(out_dir, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(body)
        # Printed page numbers where the part has them. A part with none (e.g. a title page) is
        # labelled by its PDF pages, so "PDF 1" never reads as printed page 1.
        markers = [m for m in (MARKER.match(l) for l in body.split("\n")) if m]
        pages = [m.group(1) for m in markers if m.group(1)] or ["PDF " + m.group(2) for m in markers]
        if not pages:
            span = "-"
        elif pages[0] == pages[-1]:
            span = pages[0]
        elif pages[0].startswith("PDF "):
            span = "PDF %s-%s" % (pages[0][4:], pages[-1][4:])
        else:
            span = "%s-%s" % (pages[0], pages[-1])
        rows.append((name, title, span, len(body)))
    index = [lines[0] + " (split)", "",
             "Read these in order. Pages are printed page numbers where the document has them.", "",
             "| File | Section | Pages | Characters |", "|---|---|---|---|"]
    index += ["| %s | %s | %s | %s |" % (name, cell(title), span, format(size, ",")) for name, title, span, size in rows]
    with open(os.path.join(out_dir, "index.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(index) + "\n")
    return rows


# ---------------------------------------------------------------- main

def convert(path, slides=False):
    if not os.path.isfile(path):
        sys.exit("%s: file not found." % path)
    with open(path, "rb") as f:
        is_pdf = f.read(5) == b"%PDF-"
    if is_pdf:
        body = convert_pdf(path, slides)
    else:
        try:
            z = zipfile.ZipFile(path)
        except zipfile.BadZipFile:
            sys.exit("%s is not a .docx, .pptx or PDF file. Old .doc/.ppt files: save as .docx/.pptx or PDF first." % path)
        names = set(z.namelist())
        if "word/document.xml" in names:
            body = Docx(z).convert()
        elif "ppt/presentation.xml" in names:
            body = convert_pptx(z)
        else:
            sys.exit("%s is not a Word or PowerPoint file." % path)
    lines = ["# " + os.path.basename(path), ""] + body
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"


def main(argv):
    ap = argparse.ArgumentParser(prog="extract.py", description="Convert a thesis or slide deck to Markdown for PanelReady.")
    ap.add_argument("file", help=".docx, .pptx or .pdf")
    ap.add_argument("-o", "--out", help="write the Markdown to this file instead of the screen")
    ap.add_argument("--split", metavar="DIR", help="also write one file per chapter, plus index.md, to DIR")
    ap.add_argument("--slides", action="store_true", help="PDF only: treat each page as a slide")
    args = ap.parse_args(argv[1:])
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows pipes default to a code page that lacks "·"
    text = convert(args.file, args.slides)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print("wrote %s" % args.out)
    if args.split:
        rows = split(text, args.split)
        print("wrote %d parts and index.md to %s" % (len(rows), args.split))
    if not args.out and not args.split:
        sys.stdout.write(text)


if __name__ == "__main__":
    main(sys.argv)
