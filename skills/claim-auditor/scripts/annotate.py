#!/usr/bin/env python3
"""Put a claim audit into a copy of the student's Word draft, as comments on the sentences.

Usage: python3 annotate.py <draft.docx> --report .audit/audit.md --evidence .audit/evidence.md [-o out.docx] [--all]
(Windows: py -3 annotate.py ...)

Each flagged claim in the report gets a comment on its sentence: the claim ID, the verdict and
flags, the citation, the source evidence with its page, and the fix. The sentence comes from the
evidence file claims.py wrote; the verdict, evidence and fix come from the report's "All claims"
table, and from its "Fix first" list for the claims listed there. A claim is flagged unless it is
SUPPORTED with no flag; --all comments on those too. Sentences that may need a citation, and
references never cited, also get a comment.

The draft is never changed. The copy goes next to it, named after the report (chapter2.docx with
audit-2.md gives chapter2-audit-2.docx), or to -o. Only comments are added: the text, formatting,
tracked changes and any comments already in the file stay as they are. A sentence that is not in
the Word file (edited after the audit, or in a footnote) is listed instead.
Needs only the Python standard library.
"""
import argparse
import datetime
import os
import posixpath
import re
import sys
import tempfile
import zipfile

W_MAIN = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
COMMENTS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments"
COMMENTS_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"
DOCUMENT, DOCUMENT_RELS, TYPES = "word/document.xml", "word/_rels/document.xml.rels", "[Content_Types].xml"
AUTHOR, INITIALS = "Claim Auditor", "CA"

VERDICTS = ("SUPPORTED", "PARTIAL", "OVERSTATED", "MISREPRESENTED", "QUOTE-MISMATCH", "NOT-FOUND",
            "UNCHECKED", "NOT-IN-REFERENCES")
FLAGS = ("SECONDARY", "WRONG-YEAR", "COPIED")

# A tag (quoted attribute values may hold ">"), a comment, a processing instruction, or text.
TOKEN = re.compile(r"""<!--.*?-->|<\?.*?\?>|<!\[CDATA\[.*?\]\]>|<!DOCTYPE[^>]*>|<(?:[^>"']|"[^"]*"|'[^']*')*>|[^<]+""", re.S)
TAG_NAME = re.compile(r"</?([^\s/>]+)")
XMLNS = re.compile(r"""\sxmlns(?::([\w.-]+))?\s*=\s*(?:"([^"]*)"|'([^']*)')""")
ENTITY = re.compile(r"&(#[xX][0-9a-fA-F]+|#[0-9]+|[A-Za-z]+);")
NAMED = {"amp": "&", "lt": "<", "gt": ">", "quot": '"', "apos": "'"}
FOOTNOTE = re.compile(r"\[\^[^\]]*\]")  # extract.py writes a footnote reference as [^3]
OPENERS, CLOSERS = "\"“‘'([«", ".,;:!?\"”’')]»"
NOT_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f]")


def qname(prefix, local):
    return "%s:%s" % (prefix, local) if prefix else local


def prefixes(xml):
    """{namespace: prefix} from the root element's declarations."""
    for m in TOKEN.finditer(xml):
        tok = m.group(0)
        if tok.startswith("<") and not tok.startswith(("<?", "<!")):
            out = {}
            for d in XMLNS.finditer(tok):
                out.setdefault(d.group(2) if d.group(2) is not None else d.group(3), d.group(1) or "")
            return out
    return {}


def chars(raw, base):
    """(character, raw start, raw end) for each character of XML text found at offset base."""
    i = 0
    while i < len(raw):
        m = ENTITY.match(raw, i) if raw[i] == "&" else None
        if m:
            name = m.group(1)
            if name[0] == "#":
                ch = chr(int(name[2:], 16) if name[1] in "xX" else int(name[1:]))
            else:
                ch = NAMED.get(name, "")
            yield ch, base + i, base + m.end()
            i = m.end()
        else:
            yield raw[i], base + i, base + i + 1
            i += 1


def fold(text):
    """Letters and digits only, case-folded: how a sentence is found whatever its runs and spaces."""
    return "".join(c.casefold() for c in text if c.isalnum())


# ---------------------------------------------------------------- reading document.xml

class Run:
    def __init__(self, start, end):
        self.open_start, self.open_end = start, end
        self.rpr, self.rpr_end = "", end  # the run's formatting, copied when the run is split
        self.close_start = self.close_end = None


class Text:
    def __init__(self, start, end, tag, run):
        self.open_start, self.open_end, self.tag, self.run = start, end, tag, run
        self.close_start = self.close_end = None


class Wrap:
    """A field or an inline content control, such as a Zotero, EndNote or Mendeley citation. A comment
    starts before it and ends after it, so refreshing the citations does not remove the comment."""

    def __init__(self, start, complex_field=False):
        self.start, self.end, self.end_run, self.complex = start, None, None, complex_field

    def end_pos(self):
        return self.end_run.close_end if self.end_run is not None else self.end


class Atom:
    __slots__ = ("char", "start", "end", "text", "para", "row", "wrap")

    def __init__(self, char, start, end, text, para, row, wrap):
        self.char, self.start, self.end, self.text, self.para, self.row, self.wrap = char, start, end, text, para, row, wrap


class Document:
    """document.xml as text, with every character of the body's w:t elements and where it sits."""

    def __init__(self, xml):
        self.xml = xml
        ns = prefixes(xml)
        if W_MAIN not in ns:
            sys.exit("This Word file uses a format annotate.py cannot read (no WordprocessingML body).")
        self.w = ns[W_MAIN]
        mc = ns.get(MC, "mc")
        R, T, P, TR, RPR, BODY, SDT, FLD, FLDCHAR = (qname(self.w, x) for x in (
            "r", "t", "p", "tr", "rPr", "body", "sdt", "fldSimple", "fldChar"))
        FALLBACK = qname(mc, "Fallback")  # a second copy of a text box: extract.py skips it too
        FIELD_TYPE = re.compile(r"\b%s=\"(begin|end)\"" % re.escape(qname(self.w, "fldCharType")))
        self.atoms, stack, wraps = [], [], []
        self.preserve = set()  # w:t elements split inside their text: they need xml:space="preserve"
        paras = rows = fallback = 0
        body = False
        for m in TOKEN.finditer(xml):
            tok = m.group(0)
            if tok[0] != "<":
                if body and not fallback and stack and stack[-1][0] == T and stack[-1][1] is not None:
                    para = next((i for n, i in reversed(stack) if n == P), None)
                    row = next((i for n, i in reversed(stack) if n == TR), None)
                    wrap = wraps[0] if wraps else None
                    for ch, a, b in chars(tok, m.start()):
                        self.atoms.append(Atom(ch, a, b, stack[-1][1], para, row, wrap))
                continue
            if tok.startswith(("<?", "<!")):
                continue
            name = TAG_NAME.match(tok).group(1)
            if tok.startswith("</"):
                while stack:
                    n, info = stack.pop()
                    if n == FALLBACK:
                        fallback -= 1
                    elif n == BODY:
                        body = False
                    elif n in (R, T) and info is not None:
                        info.close_start, info.close_end = m.start(), m.end()
                    elif n == RPR and info is not None:
                        info[0].rpr, info[0].rpr_end = xml[info[1]:m.end()], m.end()
                    elif isinstance(info, Wrap):
                        info.end = m.end()
                        wraps.remove(info)
                    if n == name:
                        break
                continue
            parent = stack[-1] if stack else (None, None)
            if name == FLDCHAR:  # a complex field runs from the run with "begin" to the run with "end"
                kind = FIELD_TYPE.search(tok)
                run = next((i for n, i in reversed(stack) if n == R), None)
                if kind and run is not None and kind.group(1) == "begin":
                    wraps.append(Wrap(run.open_start, complex_field=True))
                elif kind and run is not None:
                    field = next((f for f in reversed(wraps) if f.complex and f.end_run is None), None)
                    if field is not None:
                        field.end_run = run
                        wraps.remove(field)
            if tok.endswith("/>"):
                if name == RPR and parent[0] == R:
                    parent[1].rpr, parent[1].rpr_end = tok, m.end()
                continue
            info = None
            if name == R:
                info = Run(m.start(), m.end())
            elif name == T and parent[0] == R:
                info = Text(m.start(), m.end(), tok, parent[1])
            elif name == P:
                info, paras = paras, paras + 1
            elif name == TR:
                info, rows = rows, rows + 1
            elif name == RPR and parent[0] == R:
                info = (parent[1], m.start())
            elif name in (SDT, FLD) and any(n == P for n, _ in stack):
                info = Wrap(m.start())
                wraps.append(info)
            elif name == BODY:
                body = True
            elif name == FALLBACK:
                fallback += 1
            stack.append([name, info])
        # The letters and digits of the whole body in order, each pointing to its character.
        letters, self.owner = [], []
        for i, a in enumerate(self.atoms):
            if a.char.isalnum():
                for f in a.char.casefold():
                    letters.append(f)
                    self.owner.append(i)
        self.letters = "".join(letters)
        self.rows, self.paras = {}, {}
        for k, i in enumerate(self.owner):
            for spans, key in ((self.rows, self.atoms[i].row), (self.paras, self.atoms[i].para)):
                if key is not None:
                    lo, hi = spans.get(key, (k, k))
                    spans[key] = (min(lo, k), max(hi, k))

    def search(self, folded, cursor):
        """Where folded text starts, looking after the cursor first. None if it is not there."""
        i = self.letters.find(folded, cursor)
        if i < 0:
            i = self.letters.find(folded)
        return None if i < 0 else i

    def find(self, sentence, cursor=0):
        """(first, last) letter of a sentence from the evidence, or None."""
        sentence = FOOTNOTE.sub(" ", sentence)
        if " | " in sentence:
            return self.find_row(sentence, cursor)
        words = sentence.split()
        # A numbered paragraph's label ("1.", "a)") is in the evidence but not in the text runs.
        for drop in range(4):
            folded = fold(" ".join(words[drop:]))
            if len(folded) < 8:
                break
            i = self.search(folded, cursor)
            if i is not None:
                return i, i + len(folded) - 1
        folded = fold(sentence)
        if len(folded) >= 60:  # its start and its end, when something in the middle differs
            k = 30
            i = self.search(folded[:k], cursor)
            if i is not None:
                j = self.letters.find(folded[-k:], i + k, i + int(len(folded) * 1.5) + k)
                if j >= 0:
                    return i, j + k - 1
        return None

    def find_row(self, text, cursor):
        """A table row from the evidence ("Santos (2019) | 72% preferred ..."): the whole row in the file."""
        cells = sorted((fold(c) for c in text.split(" | ")), key=len, reverse=True)
        for folded in cells[:3]:
            if len(folded) < 8:
                break
            i = self.search(folded, cursor)
            if i is not None:
                atom = self.atoms[self.owner[i]]
                return self.rows.get(atom.row) if atom.row is not None else self.paras.get(atom.para)
        return None

    def find_paragraph(self, text):
        """The last paragraph that starts with this text (a reference entry). The report may give the
        entry with a note after it ("... A review. (it may be cited in another chapter)") or with a number
        Word puts in itself ("[3] "): the longest start of it that starts a paragraph counts, down to
        the author, the year and a word or two."""
        words = re.sub(r"\.\.\.$|…$", "", text.strip()).split()
        for drop in range(2):
            tried = set()
            for n in range(len(words), drop, -1):
                folded = fold(" ".join(words[drop:n]))[:80]
                if len(folded) < 16:
                    break
                if folded in tried:
                    continue
                tried.add(folded)
                i = self.letters.rfind(folded)
                while i >= 0:
                    span = self.paras.get(self.atoms[self.owner[i]].para)
                    if span and span[0] == i:
                        return span
                    i = self.letters.rfind(folded, 0, i + len(folded) - 1)
        return None

    def widen(self, span):
        """Character indexes for a span of letters, taking in the full stop, brackets and quotation marks
        around it in the same paragraph."""
        a, b = self.owner[span[0]], self.owner[span[1]]
        atoms = self.atoms
        for _ in range(4):
            if b + 1 < len(atoms) and atoms[b + 1].para == atoms[b].para and atoms[b + 1].char in CLOSERS:
                b += 1
            if a > 0 and atoms[a - 1].para == atoms[a].para and atoms[a - 1].char in OPENERS:
                a -= 1
        return a, b

    def edits(self, a, b, cid, mark):
        """Insertions that put comment cid around characters a..b: a list of (position, order, text)."""
        x, w = self.xml, self.w
        start, end = self.atoms[a], self.atoms[b]
        R, T = qname(w, "r"), qname(w, "t")
        out = []

        def reopen(run, with_text):
            rpr = re.sub(r"<(%s)\b[^>]*?(?:/>|>.*?</\1>)" % re.escape(qname(w, "rPrChange")), "", run.rpr, flags=re.S)
            return "<%s>%s" % (R, rpr) + ('<%s xml:space="preserve">' % T if with_text else "")

        t, run = start.text, start.text.run
        marker = mark("commentRangeStart", cid)
        if start.wrap is not None:
            out.append((start.wrap.start, 1, marker))
        elif start.start == t.open_end and not x[run.rpr_end:t.open_start].strip():
            out.append((run.open_start, 1, marker))
        elif start.start == t.open_end:
            out.append((t.open_start, 1, "</%s>%s%s" % (R, marker, reopen(run, False))))
        else:
            out.append((start.start, 1, "</%s></%s>%s%s" % (T, R, marker, reopen(run, True))))
            self.preserve.add(t)

        t, run = end.text, end.text.run
        marker = mark("commentRangeEnd", cid) + "<%s>%s</%s>" % (R, mark("commentReference", cid), R)
        if end.wrap is not None and end.wrap.end_pos() is not None:
            out.append((end.wrap.end_pos(), 0, marker))
        elif end.end == t.close_start and not x[t.close_end:run.close_start].strip():
            out.append((run.close_end, 0, marker))
        elif end.end == t.close_start:
            out.append((t.close_end, 0, "</%s>%s%s" % (R, marker, reopen(run, False))))
        else:
            out.append((end.end, 0, "</%s></%s>%s%s" % (T, R, marker, reopen(run, True))))
            self.preserve.add(t)
        return out

    def preserve_edits(self):
        """A split leaves a space at the edge of the text before it, which Word drops without this."""
        return [(t.open_end - 1, 2, ' xml:space="preserve"') for t in self.preserve if "xml:space" not in t.tag]


# ---------------------------------------------------------------- reading the report

def inline(text):
    """A Markdown cell or bullet as plain text."""
    text = text.replace("\\|", "|").replace("**", "").replace("`", "")
    return re.sub(r"\s+", " ", text).strip()


def names_in(cell, names):
    up = cell.upper()
    found = [n for n in names if re.search(r"(^|[^A-Z-])%s([^A-Z-]|$)" % re.escape(n), up)]
    return sorted(found, key=up.index)


def cells_of(line):
    s = line.strip()
    s = s[1:] if s.startswith("|") else s
    s = s[:-1] if s.endswith("|") and not s.endswith("\\|") else s
    return [c.strip() for c in re.split(r"(?<!\\)\|", s)]


def read_report(text):
    """{claim id: [row]} from the "All claims" table, {claim id: [line]} from "Fix first", the sentences
    that may need a citation, and the references never cited."""
    rows, details, uncited, unused = {}, {}, [], []
    header, current, section = None, None, ""
    for line in text.replace("\r\n", "\n").split("\n"):
        s = line.strip()
        h = re.match(r"^#{1,6}\s+(.*)$", s)
        if h:
            section, current, header = h.group(1).lower(), None, None
            continue
        if s.startswith("|"):
            cells = cells_of(s)
            m = re.match(r"^[`*]*(A\d+)\b", cells[0])
            if not m:
                if not set(s) <= set("|-: "):
                    header = cells
                continue
            v = next((i for i, c in enumerate(cells) if i > 0 and names_in(c, VERDICTS)), None)
            if v is None:
                continue
            get = lambda i: inline(cells[i]) if 0 <= i < len(cells) else ""  # noqa: E731
            label = lambda i, default: inline(header[i]) if header and 0 <= i < len(header) and header[i] else default  # noqa: E731
            rows.setdefault(m.group(1), []).append({
                "verdict": names_in(cells[v], VERDICTS)[0],
                "flags": names_in(cells[v] + " " + get(v + 1), FLAGS),
                "citation": get(v - 1),
                "evidence": (label(v + 2, "Source evidence"), get(v + 2)),
                "fix": (label(v + 3, "Fix"), get(v + 3)),
            })
            continue
        header = None
        m = re.match(r"^\d+[.)]\s+\*\*(A\d+)\*\*", s)
        if m and "fix first" in section:
            current = m.group(1)
            details[current] = []
            continue
        bullet = re.match(r"^[-*]\s+(.*)$", s)
        if current and bullet and line[:1] in (" ", "\t"):
            details[current].append(inline(bullet.group(1)))
            continue
        if current and s and line[:1] in (" ", "\t") and details[current]:
            details[current][-1] += " " + inline(s)  # a bullet that runs on to the next line
            continue
        if s and not line[:1].isspace():
            current = None
        if bullet and re.match(r"(?:none|nothing|n/a|wala)\b", inline(bullet.group(1)), re.I):
            continue  # "- None found.": an empty section
        if bullet and "need a citation" in section:
            uncited.append(inline(bullet.group(1)))
        elif bullet and "reference list problems" in section:
            m = re.match(r"never cited[^:]*:\s*(.+)$", inline(bullet.group(1)), re.I)
            if m:
                unused.append(m.group(1))
    return rows, details, uncited, unused


def read_evidence(path):
    """{claim id: sentence}, in the draft's order."""
    with open(path, encoding="utf-8-sig") as f:
        text = f.read().replace("\r\n", "\n")
    return dict(re.findall(r"^## (A\d+) · [^\n]*\n\n> ([^\n]*)$", text, re.M))


def claim_comment(cid, rows, details):
    """The comment's paragraphs: (text, bold)."""
    def head(row):
        return row["verdict"] + "".join(" + " + f for f in row["flags"]) + (" · " + row["citation"] if row["citation"] else "")

    out = []
    lines = [d for d in details if not re.match(r"draft\b", d, re.I)]  # the sentence itself is what is commented on
    for i, row in enumerate(rows):
        out.append(((cid + " · " if i == 0 else "") + head(row), True))
        if not lines:
            for label, value in (row["evidence"], row["fix"]):
                if value and value.lower().strip(".") not in ("none", "-", "—"):
                    out.append(("%s: %s" % (label, value), False))
    return out + [(d, False) for d in lines]


NOT_IN_FILE = "not found in the Word file (changed after the audit, or in a footnote or text box)"
UNCITED_NOTE = [("May need a citation", True),
                ("This sentence reports a finding or a figure but cites no source. Cite the source it comes from.", False)]
UNUSED_NOTE = [("Never cited", True),
               ("No sentence in the draft cites this reference. Cite it where you use it, or remove it from the list.", False)]


# ---------------------------------------------------------------- writing the copy

def comment_xml(w, cid, date, paragraphs):
    declare = ""
    if not w:  # the comments part uses WordprocessingML as its default namespace
        w, declare = "w", ' xmlns:w="%s"' % W_MAIN

    def run(text, bold):
        text = NOT_XML.sub("", text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return "<%s>%s<%s xml:space=\"preserve\">%s</%s></%s>" % (
            qname(w, "r"), "<%s><%s/></%s>" % (qname(w, "rPr"), qname(w, "b"), qname(w, "rPr")) if bold else "",
            qname(w, "t"), text, qname(w, "t"), qname(w, "r"))

    ps = []
    for i, (text, bold) in enumerate(paragraphs):
        ref = "<%s><%s/></%s>" % (qname(w, "r"), qname(w, "annotationRef"), qname(w, "r")) if i == 0 else ""
        ps.append("<%s><%s><%s %s=\"CommentText\"/></%s>%s%s</%s>" % (
            qname(w, "p"), qname(w, "pPr"), qname(w, "pStyle"), qname(w, "val"), qname(w, "pPr"),
            ref, run(text, bold), qname(w, "p")))
    return "<%s%s %s=\"%d\" %s=\"%s\" %s=\"%s\" %s=\"%s\">%s</%s>" % (
        qname(w, "comment"), declare, qname(w, "id"), cid, qname(w, "author"), AUTHOR, qname(w, "date"), date,
        qname(w, "initials"), INITIALS, "".join(ps), qname(w, "comment"))


def comments_part(z, names):
    """(path of the comments part, its text or None, the relationships text or None)."""
    rels = z.read(DOCUMENT_RELS).decode("utf-8") if DOCUMENT_RELS in names else None
    for m in re.finditer(r"<(?:[\w.-]+:)?Relationship\b[^>]*>", rels or ""):
        if 'Type="%s"' % COMMENTS_REL in m.group(0):
            target = re.search(r'\bTarget="([^"]*)"', m.group(0)).group(1)
            path = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("word", target))
            if path in names:
                return path, z.read(path).decode("utf-8"), rels
    path, n = "word/comments.xml", 1
    while path in names:
        n += 1
        path = "word/comments%d.xml" % n
    return path, None, rels


def add_relationship(rels, target):
    if rels is None:
        rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"></Relationships>')
    used = set(re.findall(r'\bId="([^"]*)"', rels))
    n = 1
    while "rId%d" % n in used:
        n += 1
    rel = '<Relationship Id="rId%d" Type="%s" Target="%s"/>' % (n, COMMENTS_REL, target)
    if re.search(r"<Relationships\b[^>]*/>\s*$", rels):
        return re.sub(r"/>\s*$", ">%s</Relationships>" % rel, rels)
    i = rels.rfind("</")
    return rels[:i] + rel + rels[i:]


def add_content_type(types, part):
    if 'PartName="/%s"' % part in types:
        return types
    i = types.rfind("</")
    return types[:i] + '<Override PartName="/%s" ContentType="%s"/>' % (part, COMMENTS_TYPE) + types[i:]


def add_comments(existing, new):
    if existing is None:
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                '<w:comments xmlns:w="%s">%s</w:comments>' % (W_MAIN, new))
    root = qname(prefixes(existing).get(W_MAIN, "w"), "comments")
    m = re.search(r"<%s\b[^>]*/>" % re.escape(root), existing)
    if m:  # an empty comments part: <w:comments .../>
        return existing[:m.end() - 2] + ">" + new + "</%s>" % root + existing[m.end():]
    i = existing.rfind("</%s>" % root)
    return existing[:i] + new + existing[i:]


def write_zip(z, out, changed):
    """Copy the Word file to out with the changed parts, through a temporary file next to it."""
    folder = os.path.dirname(os.path.abspath(out))
    fd, tmp = tempfile.mkstemp(suffix=".docx", dir=folder)
    os.close(fd)
    try:
        with zipfile.ZipFile(tmp, "w") as zo:
            for info in z.infolist():
                copy = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                copy.compress_type, copy.external_attr = info.compress_type, info.external_attr
                data = changed.pop(info.filename, None)
                zo.writestr(copy, data if data is not None else z.read(info.filename))
            for name, data in changed.items():
                zo.writestr(name, data, compress_type=zipfile.ZIP_DEFLATED)
        os.replace(tmp, out)
    except PermissionError:
        sys.exit("Could not write %s: it is probably open in Word. Close it and run this again." % out)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def main(argv):
    ap = argparse.ArgumentParser(prog="annotate.py", description="Put a claim audit into a copy of the Word draft, as comments.")
    ap.add_argument("draft", help="the student's draft, as .docx")
    ap.add_argument("--report", required=True, help="the audit report (.audit/audit.md)")
    ap.add_argument("--evidence", required=True, help="the evidence file claims.py wrote for that report")
    ap.add_argument("-o", "--out", help="the commented copy (default: next to the draft, <draft>-<report>.docx)")
    ap.add_argument("--all", action="store_true", help="also comment on SUPPORTED claims with no flag")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    for path in (args.draft, args.report, args.evidence):
        if not os.path.isfile(path):
            sys.exit("%s: file not found." % path)
    stem = os.path.splitext(os.path.basename(args.draft))[0]
    report_stem = os.path.splitext(os.path.basename(args.report))[0]
    out = args.out or os.path.join(os.path.dirname(os.path.abspath(args.draft)), "%s-%s.docx" % (stem, report_stem))
    if os.path.abspath(out) == os.path.abspath(args.draft):
        sys.exit("The copy would replace the draft. Give another file name with -o.")
    try:
        z = zipfile.ZipFile(args.draft)
    except zipfile.BadZipFile:
        sys.exit("%s is not a .docx file. Comments can only be added to a Word (.docx) draft." % args.draft)
    names = set(z.namelist())
    if DOCUMENT not in names:
        sys.exit("%s is not a Word document." % args.draft)

    with open(args.report, encoding="utf-8-sig") as f:
        rows, details, uncited, unused = read_report(f.read())
    sentences = read_evidence(args.evidence)
    doc = Document(z.read(DOCUMENT).decode("utf-8"))

    placed, missing = [], []  # placed: (first, last, paragraphs, what)
    cursor = 0
    for cid, sentence in sentences.items():
        if cid not in rows or not (args.all or any(r["verdict"] != "SUPPORTED" or r["flags"] for r in rows[cid])):
            continue
        span = doc.find(sentence, cursor)
        if span is None:
            missing.append('%s "%s": %s' % (cid, sentence[:70] + ("..." if len(sentence) > 70 else ""), NOT_IN_FILE))
            continue
        cursor = span[1] + 1
        placed.append(doc.widen(span) + (claim_comment(cid, rows[cid], details.get(cid, [])), "claim"))
    missing += ["%s: in the report but not in the evidence file (are both from the same audit?)" % cid
                for cid in rows if cid not in sentences]
    cursor = 0
    for item in uncited:
        # "2.1, p. 13: "Studies show ..."": the locator ends at one of the colons.
        pieces = item.split(": ")
        tries = [": ".join(pieces[i:]) for i in range(1, len(pieces))] + [item]
        span = None
        for t in tries:
            t = re.sub(r"(\.\.\.|…)$", "", t.strip().strip("\"“”'"))
            span = doc.find(t, cursor) if len(fold(t)) >= 8 else None
            if span:
                break
        if span is None:
            missing.append("may need a citation, %s: %s" % (item[:80], NOT_IN_FILE))
            continue
        cursor = span[1] + 1
        placed.append(doc.widen(span) + (UNCITED_NOTE, "uncited"))
    for entry in unused:
        span = doc.find_paragraph(entry)
        if span is None:
            missing.append("never cited, %s: %s" % (entry[:80], NOT_IN_FILE))
            continue
        placed.append(doc.widen(span) + (UNUSED_NOTE, "unused"))

    if not placed:
        print("Nothing to comment on%s. No copy written." % (
            ": none of the flagged sentences is in the Word file" if missing else ": every claim is SUPPORTED with no flag"))
        for m in missing:
            print("  not commented: %s" % m)
        return 0

    part, existing, rels = comments_part(z, names)
    ids = [int(i) for text in (doc.xml, existing or "")
           for i in re.findall(r"<(?:[\w.-]+:)?comment(?:RangeStart|RangeEnd|Reference)?\b[^>]*?\s(?:[\w.-]+:)?id=\"(-?\d+)\"", text)]
    first_id = max(ids) + 1 if ids else 0
    date = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    w = doc.w

    def mark(local, cid):
        if w:
            return "<%s %s=\"%d\"/>" % (qname(w, local), qname(w, "id"), cid)
        return "<cw:%s xmlns:cw=\"%s\" cw:id=\"%d\"/>" % (local, W_MAIN, cid)

    placed.sort(key=lambda p: (p[0], p[1]))
    cw = prefixes(existing).get(W_MAIN, "w") if existing else "w"
    edits, comments = [], []
    for n, (a, b, paragraphs, _) in enumerate(placed):
        cid = first_id + n
        edits += doc.edits(a, b, cid, mark)
        comments.append(comment_xml(cw, cid, date, paragraphs))
    edits += doc.preserve_edits()
    edits.sort(key=lambda e: (e[0], e[1]))
    pieces, last = [], 0
    for pos, _, text in edits:
        pieces += [doc.xml[last:pos], text]
        last = pos
    pieces.append(doc.xml[last:])

    changed = {
        DOCUMENT: "".join(pieces).encode("utf-8"),
        part: add_comments(existing, "".join(comments)).encode("utf-8"),
    }
    if existing is None:
        changed[DOCUMENT_RELS] = add_relationship(rels, posixpath.relpath(part, "word")).encode("utf-8")
        changed[TYPES] = add_content_type(z.read(TYPES).decode("utf-8"), part).encode("utf-8")
    write_zip(z, out, changed)

    kinds = [p[3] for p in placed]
    print("wrote %s: %d comments (%d claims, %d sentences that may need a citation, %d references never cited)."
          % (out, len(placed), kinds.count("claim"), kinds.count("uncited"), kinds.count("unused")))
    if missing:
        print("Not commented:")
        for m in missing:
            print("  %s" % m)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
