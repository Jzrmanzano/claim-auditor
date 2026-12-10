#!/usr/bin/env python3
"""Check a thesis's in-text citations against its reference list, and how recent the references are.

Usage: python3 refs.py .defense/thesis --year 2026        (the folder extract.py --split wrote)
       python3 refs.py .defense/thesis.md --year 2026
       python3 refs.py .defense/thesis.md --refs list.md  (a reference list the script cannot find itself)
(Windows: py -3 refs.py ...)

Reads author-date citations ("(Santos, 2019)", "Santos and Cruz (2020)", "(DOH, 2021)") and
numbered ones ("[12]", "[3]-[5]"). The body is the text before the References, Bibliography or Sanggunian
heading, so appendices after it (code, transcripts) are left out. It lists:
  - sources cited in the text but missing from the references, with the page and a snippet.
    Check each snippet: a place or a law followed by a year can read like a citation.
  - citations whose year differs from the reference list
  - references never cited. A citation may be spelled differently: check before acting.
  - how recent the references are, counted from --year (default: this year)
Needs only the Python standard library.
"""
import argparse
import datetime
import os
import re
import sys
import unicodedata

MARKER = re.compile(r"^\[(?:p\. (\S+) · )?PDF page (\d+)\]$")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
# The reference list's heading, in English or Filipino ("Talasanggunian", "Mga Sanggunian", "Bibliograpiya").
REF_TITLE = re.compile(r"^(?:[\dIVXivx]+[.)]?\s+)?(?:references?(?:\s+cited|\s+list)?|bibliography|literature\s+cited|works\s+cited|"
                       r"(?:(?:talaan|listahan)\s+ng\s+)?(?:mga\s+)?(?:sanggunian|talasanggunian)|bibli[y]?ograpiya)$", re.I)
# Headings after the list: appendices ("Apendiks", "Dahong-dagdag") and the researcher's biography ("Talambuhay").
AFTER_REFS = re.compile(r"^(?:mga\s+)?(?:append|apendi|dahong[\s-]dagdag|curriculum vitae|kurikulum vitae|"
                        r"about the (?:author|researcher)|biographical|talambuhay)", re.I)


def capitals():
    """The letters a name can start with, for a character class: capitals in any script, and the
    letters of scripts that have no capitals (Chinese, Japanese, Korean, Arabic, Thai...)."""
    ranges, start = [], None
    for c in range(0xC0, 0x10001):
        ok = c < 0x10000 and chr(c).isalpha() and not chr(c).islower()
        if ok and start is None:
            start = c
        elif not ok and start is not None:
            ranges.append(re.escape(chr(start)) + ("-" + re.escape(chr(c - 1)) if c - 1 > start else ""))
            start = None
    return "A-Z" + "".join(ranges)


CAP = capitals()
YEAR = r"(?:1[5-9]\d\d|20\d\d)[a-z]?"
ND = r"n\.\s?d\.?"
YEARS = r"(?:%s|%s)(?:\s*,\s*(?:%s|%s))*" % (YEAR, ND, YEAR, ND)
PAGE_TAIL = r"(?:\s*,\s*(?:pp?|para|paras|ch|chap|sec|slide)\.?\s*[\w–-]+.*)?"
PARTICLE = r"(?:(?:[Dd]e(?:\s+(?:la|los|las))?|[Dd]el|[Dd]ela|[Dd]ella|[Dd]elos|[Vv]an(?:\s+der)?|[Vv]on|[Dd]a|[Dd]i|[Dd]u|[Ll]e|[Ll]a|[Ss]an|[Ss]ta?\.)\s+)"
NAME = r"[%s][^\W\d_]*(?:['’-][^\W\d_]+)*" % CAP
# "et al." in English and Filipino; "and" is "at" in Filipino ("Reyes at Cruz", "Reyes at iba pa").
ETAL = r"(?:et\.?\s*al\.?|at\s+iba\s+pa|at\s+mga\s+kasama)"
AND = r"(?:and|&|at)"
# "as cited in" in English and Filipino ("na sinipi sa", "binanggit ni").
CITED_IN = re.compile(r"\b(?:as\s+)?(?:cited|quoted)\s+in\b|\b(?:na\s+)?(?:sinipi|binanggit|binabanggit)\s+(?:sa|ni|nina|kay|kina)\b", re.I)
NARRATIVE = re.compile(
    r"(?<![\w'’-])(?P<auth>%s*%s)(?:\s+%s\s+%s*%s)?(?:\s+%s)?(?:['’]s?)?\s+\((?P<years>%s)%s\)"
    % (PARTICLE, NAME, AND, PARTICLE, NAME, ETAL, YEARS, PAGE_TAIL))
PAREN = re.compile(r"\(([^()]{2,400})\)")
PIECE = re.compile(r"^(?P<auth>[^\d]+?)[,\s]\s*(?P<years>%s)%s\s*$" % (YEARS, PAGE_TAIL))
LEAD_IN = re.compile(r"^\s*(?:e\.g\.,?|i\.e\.,?|see also|see|cf\.|for example,?|also)\s+", re.I)
BRACKET = re.compile(r"\[(\d{1,4}(?:\s*[-–—,]\s*\d{1,4})*)(?:\s*,\s*(?:pp?|ch|sec|fig|eq)\.?\s*[\w–-]+)?\]")
BRACKET_RANGE = re.compile(r"\[(\d{1,4})\]\s*[-–—]\s*\[(\d{1,4})\]")
NUMBERED = re.compile(r"^\s*(?:\[(\d{1,4})\]|(\d{1,4})\.)\s+\S")
NUMBER_PREFIX = re.compile(r"^\s*(?:\[\d{1,4}\]|\d{1,4}\.)\s+")
YEAR_PAREN = re.compile(r"\((?:(1[5-9]\d\d|20\d\d)[a-z]?(?:[,/][^)]*)?|(%s))\)" % ND, re.I)
YEAR_BARE = re.compile(r"\b(1[5-9]\d\d|20\d\d)\b")
AUTHOR_START = re.compile(r"^%s*%s(?:[\s-]+%s*%s){0,3}\s*,\s*(?:[%s]\.|[%s][^\W\d_]+)" % (PARTICLE, NAME, PARTICLE, NAME, CAP, CAP))
ORG_START = re.compile(r"^[%s][^.()]{2,150}?\.?\s*\((?:1[5-9]\d\d|20\d\d|n\.\s?d)" % CAP, re.I)
# Capitalised words that come before a year in brackets without being an author.
NOT_AUTHORS = {
    "january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
    "november", "december", "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov",
    "dec", "table", "figure", "fig", "chapter", "section", "appendix", "equation", "eq", "version", "grade",
    "year", "sy", "ay", "act", "order", "memorandum", "circular", "republic", "since", "in", "from", "until",
    "the", "this", "these", "that", "of", "and", "or", "for", "with", "by", "as", "at", "on", "to", "an", "a",
}


# Latin letters that have no accent to strip: "Łukasz" -> "lukasz", "Søren" -> "soren".
PLAIN = str.maketrans({"ł": "l", "Ł": "L", "ø": "o", "Ø": "O", "đ": "d", "Đ": "D", "ı": "i",
                       "æ": "ae", "Æ": "AE", "œ": "oe", "Œ": "OE", "ß": "ss"})


def fold(text):
    """Lower case without accents: "García" -> "garcia"."""
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c)).translate(PLAIN).lower()


def name_key(name):
    """"dela Cruz" and "De la Cruz" -> "delacruz"; "Santos et al." -> "santos". Letters in any script."""
    name = re.sub(r"\b" + ETAL, "", name)
    name = re.sub(r"['’]s?\s*$", "", name.strip())
    return "".join(re.findall(r"[^\W\d_]+", fold(name)))


def author_keys(author_part):
    """Every run of up to eight words in the authors, run together, so any author's name matches."""
    words = re.findall(r"[^\W\d_]+", fold(re.sub(r"['’]", "", author_part)))
    return {"".join(words[i:j]) for i in range(len(words)) for j in range(i + 1, min(len(words), i + 8) + 1)}


def base_year(year):
    year = year.strip().lower()
    return "n.d." if year.startswith("n") else year[:4]


def cited_year(year):
    """A year as cited, with its letter: "2021b", "2021", "n.d."."""
    year = year.strip().lower()
    return "n.d." if year.startswith("n") else year[:5]


def split_years(text):
    """The years in "2019, 2021b": ["2019", "2021b"]."""
    return [cited_year(y) for y in re.split(r"\s*,\s*", text.strip()) if y.strip()]


def pick_year(entries, year):
    """Which of an author's entries from the cited year's base year the citation means. "2021b"
    means the 2021b entry; "2021" means the 2021 entry. With 2021a and 2021b listed, "2021" and
    "2021c" are unclear: none."""
    letter = year[4:5] if year[:4].isdigit() else ""
    if letter:
        exact = [e for e in entries if e.letter == letter]
        return exact or (entries if len(entries) == 1 and not entries[0].letter else [])
    return [e for e in entries if not e.letter] or (entries if len(entries) == 1 else [])


# ---------------------------------------------------------------- reading


def read_text(path):
    if os.path.isdir(path):
        names = sorted(n for n in os.listdir(path) if n.endswith(".md") and n != "index.md")
        if not names:
            sys.exit("%s has no .md parts. Give the folder that extract.py --split wrote, or the converted .md file." % path)
        parts = []
        for name in names:
            with open(os.path.join(path, name), encoding="utf-8-sig") as f:
                parts.append(f.read())
        return "\n\n".join(parts)
    with open(path, encoding="utf-8-sig") as f:
        return f.read()


def split_document(lines):
    """(body lines, reference lines). The body ends at the first References heading."""
    body, refs, level, seen = [], [], None, False
    for line in lines:
        h = HEADING.match(line)
        title = h.group(2).strip().strip("*").strip() if h else ""
        if h and REF_TITLE.match(title):
            level, seen = len(h.group(1)), True
            continue
        if level is not None and h and (len(h.group(1)) <= level or AFTER_REFS.match(title)):
            level = None  # appendices and anything else after the list
        if level is not None:
            refs.append(line)
        elif not seen:
            body.append(line)
    return body, refs


def chunks(lines):
    """(locator, text) for each run of text between blank lines, headings and page markers."""
    out, buf, page, heading = [], [], None, "front matter"

    def flush():
        if buf:
            out.append((page or heading, " ".join(buf)))
            buf.clear()

    for line in lines:
        s = line.strip()
        m, h = MARKER.match(s), HEADING.match(s)
        if m or h or not s:
            flush()
            if m:
                page = "p. %s" % m.group(1) if m.group(1) else "PDF p. %s" % m.group(2)
            elif h and page is None:
                heading = h.group(2)[:50]
            continue
        buf.append(s.lstrip("\\"))
    flush()
    return out


# ---------------------------------------------------------------- the reference list


class Entry:
    def __init__(self, text, number=None):
        self.text = re.sub(r"\s+", " ", text).strip()
        self.number = number
        body = NUMBER_PREFIX.sub("", self.text)
        m = YEAR_PAREN.search(body)
        years = YEAR_BARE.findall(body)
        if m:  # APA: the authors, then (2019)
            self.year, authors = m.group(1) or "n.d.", body[:m.start()]
        elif number is not None:  # IEEE: the authors, "Title," ..., 2019.
            self.year, authors = (years[-1] if years else None), re.split(r"[\"“]", body)[0]
        else:  # Harvard: the authors 2019. Title
            b = YEAR_BARE.search(body)
            self.year, authors = (years[0] if years else None), (body[:b.start()] if b else body[:80])
        # "b" in "Garcia, L. (2021b)": one of several works by the same author that year
        letter = re.match(r"\((?:1[5-9]\d\d|20\d\d)([a-z])", m.group(0)) if m else None
        self.letter = letter.group(1) if letter else ""
        self.keys = author_keys(authors)
        self.authors = authors.strip(" .,")
        self.cited = False

    def label(self):
        return self.text if len(self.text) <= 70 else self.text[:67].rstrip() + "..."

    def short(self):
        """"Mendoza, L., Ramos, P. (2020)": the authors and year, for a year that differs."""
        authors = self.authors if len(self.authors) <= 40 else self.authors[:37].rstrip() + "..."
        return "%s (%s%s)" % (authors, self.year or "no year", self.letter)


def entries(ref_lines):
    """(entries, numbered) from the lines under the References heading."""
    lines = [l.strip() for l in ref_lines if not MARKER.match(l.strip()) and not HEADING.match(l.strip())]
    content = [l for l in lines if l]
    if not content:
        return [], False
    count = sum(1 for l in content if NUMBERED.match(l))
    numbered = count >= 3 and count >= 0.3 * len(content)
    if numbered:
        out, current, number = [], [], None
        for line in content:
            m = NUMBERED.match(line)
            if m:
                if current:
                    out.append(Entry(" ".join(current), number))
                number = int(m.group(1) or m.group(2))
                current = [line]
            else:
                current.append(line)
        if current:
            out.append(Entry(" ".join(current), number))
        return out, True
    # A Word file gives one paragraph per entry; a PDF gives the printed lines, so entries are rebuilt.
    paragraphs, block = [], []
    for line in lines + [""]:
        if line:
            block.append(line)
        elif block:
            paragraphs.append(" ".join(block))
            block = []
    anchors = len(YEAR_PAREN.findall(" ".join(content)))
    if len(paragraphs) > 1 and len(paragraphs) >= 0.6 * anchors:
        return [Entry(p) for p in paragraphs], False
    groups = []
    for line in content:
        starts = AUTHOR_START.match(line) or ORG_START.match(line)
        if not groups:
            groups.append([line])
        elif not starts:
            groups[-1].append(line)
        elif YEAR_PAREN.search(" ".join(groups[-1])):
            groups.append([line])
        elif re.search(r"(,|&|\band)$", groups[-1][-1]):
            groups[-1].append(line)  # a long author list wrapping onto this line
        else:
            # The last "entry" had no year, so it was a wrapped line ("Manila, Philippines: Rex."): rejoin it.
            if len(groups) > 1:
                wrapped = groups.pop()
                groups[-1] += wrapped
            groups.append([line])
    merged = []
    for g in groups:  # a "new entry" with no year was a wrapped line ("Manila, Philippines: ...")
        if merged and not YEAR_PAREN.search(" ".join(g)) and not YEAR_BARE.search(" ".join(g)):
            merged[-1] += g
        else:
            merged.append(g)
    return [Entry(" ".join(g)) for g in merged], False


# ---------------------------------------------------------------- citations in the text


def snippet(text, start, end):
    a, b = max(0, start - 45), min(len(text), end + 25)
    return ("..." if a else "") + text[a:b] + ("..." if b < len(text) else "")


def clean_author(auth):
    """The first author: "Cruz & Reyes" -> "Cruz", "Santos et al." and "Santos at iba pa" -> "Santos"."""
    auth = re.sub(r"\b" + ETAL, "", auth).strip(" ,;")
    auth = re.split(r"\s*(?:&|,|\band\b|\bat\b)\s*", auth)[0]
    return re.sub(r"['’]s?$", "", auth)


def usable(auth):
    words, key = auth.split(), name_key(auth)
    # Two letters at least, except in scripts like Chinese, where one character can be a name.
    return (bool(words) and len(words) <= 12 and fold(words[0]).strip(".,") not in NOT_AUTHORS
            and (len(key) >= 2 or (key != "" and not key.isascii())))


def acronym_of(words):
    """Initials with and without the small words: "Department of Health" -> {"DOH", "DH"}."""
    every = "".join(w[0] for w in words if w[:1].isalpha()).upper()
    big = "".join(w[0] for w in words if w[:1].isupper())
    return {every, big}


def author_date_citations(body_chunks):
    """[(display, key, year, locator, snippet)] and {acronym: full name key}."""
    found, aliases = [], {}
    for loc, text in body_chunks:
        for m in NARRATIVE.finditer(text):
            auth = clean_author(m.group("auth"))
            if usable(auth):
                for y in split_years(m.group("years")):
                    found.append(("%s (%s)" % (m.group(0).split("(")[0].strip(), y), name_key(auth), y, loc,
                                  snippet(text, m.start(), m.end())))
        for m in PAREN.finditer(text):
            for piece in m.group(1).split(";"):
                if CITED_IN.search(piece):  # only the citing source can be checked
                    piece = CITED_IN.split(piece)[-1]
                previous = None
                while previous != piece:
                    previous, piece = piece, LEAD_IN.sub("", piece)
                p = PIECE.match(piece.strip())
                if not p:
                    continue
                raw = p.group("auth").strip(" ,")
                full = re.search(r"\[([A-Z][A-Za-z]{1,9})\]", raw)
                auth = clean_author(re.sub(r"\s*\[[^\]]*\]", "", raw))
                if full:  # "(Department of Health [DOH], 2020)" defines DOH
                    aliases[full.group(1)] = name_key(auth)
                elif re.fullmatch(r"[A-Z][A-Z&]{1,9}", auth):
                    # "the Philippine Statistics Authority (PSA, 2020)" defines PSA from the words before it
                    before = re.findall(r"[^\W\d_]+", text[max(0, m.start() - 120):m.start()])
                    for n in range(len(auth), len(auth) + 4):
                        if auth in acronym_of(before[-n:]):
                            aliases[auth] = name_key(" ".join(before[-n:]))
                            break
                if usable(auth):
                    for y in split_years(p.group("years")):
                        found.append(("%s (%s)" % (auth, y), name_key(auth), y, loc, snippet(text, m.start(), m.end())))
    return found, aliases


def numbered_citations(body_chunks):
    """{number: (locator, snippet)} for the first citation of each number."""
    cited = {}

    def add(n, loc, text, m):
        if 0 < n and n not in cited:
            cited[n] = (loc, snippet(text, m.start(), m.end()))

    for loc, text in body_chunks:
        for m in BRACKET_RANGE.finditer(text):
            a, b = int(m.group(1)), int(m.group(2))
            if 0 < b - a <= 50:
                for n in range(a, b + 1):
                    add(n, loc, text, m)
        for m in BRACKET.finditer(text):
            if re.search(r"(?<!\d)0+(?!\d)", m.group(1)):
                continue  # no reference is numbered 0: "[0, 255]" is a range, not a citation
            for part in re.split(r"\s*,\s*", m.group(1)):
                ends = [int(x) for x in re.split(r"\s*[-–—]\s*", part) if x]
                if len(ends) == 2 and 0 < ends[1] - ends[0] <= 50:
                    for n in range(ends[0], ends[1] + 1):
                        add(n, loc, text, m)
                elif ends:
                    add(ends[0], loc, text, m)
    return cited


# ---------------------------------------------------------------- report


def listing(title, rows, limit=25):
    if not rows:
        return []
    out = ["%s (%d):" % (title, len(rows))]
    out += ["  " + r for r in rows[:limit]]
    if len(rows) > limit:
        out.append("  ... and %d more" % (len(rows) - limit))
    return out + [""]


def recency(refs, year):
    years = sorted(int(e.year) for e in refs if e.year and e.year.isdigit())
    if not years:
        return ["Recency: no years found in the reference list."]
    n = len(years)
    five = sum(1 for y in years if y >= year - 5)
    ten = sum(1 for y in years if y >= year - 10)
    return ["Recency, counted from %d (%d of %d references have a year):" % (year, n, len(refs)),
            "  from %d on (last 5 years): %d (%d%%)" % (year - 5, five, round(100.0 * five / n)),
            "  from %d on (last 10 years): %d (%d%%)" % (year - 10, ten, round(100.0 * ten / n)),
            "  median %d, oldest %d" % (years[(n - 1) // 2], years[0])]


def report(text, year, refs_text=None):
    lines = text.replace("\r\n", "\n").split("\n")
    body, ref_lines = split_document(lines)
    if refs_text is not None:
        ref_lines = refs_text.replace("\r\n", "\n").split("\n")
    refs, numbered = entries(ref_lines)
    if not refs:
        return None
    body_chunks = chunks(body)
    out = []
    by_number = {e.number: e for e in refs if e.number is not None}
    cited_numbers = numbered_citations(body_chunks) if numbered else {}
    if numbered and len(set(cited_numbers) & set(by_number)) >= min(3, len(by_number)):
        out.append("Citations: numbered. %d references, %d cited in the text." % (len(refs), len(set(cited_numbers) & set(by_number))))
        out.append("")
        missing = ["[%d]  %s  \"%s\"" % (n, loc, snip) for n, (loc, snip) in sorted(cited_numbers.items()) if n not in by_number]
        out += listing("Cited in the text but not in the references", missing)
        never = [by_number[n].label() for n in sorted(by_number) if n not in cited_numbers]
        out += listing("Listed in the references but never cited", never)
        return out + recency(refs, year)

    found, aliases = author_date_citations(body_chunks)
    works = {}
    for display, key, y, loc, snip in found:
        works.setdefault((key, y), {"display": display, "locs": [], "snip": snip})
        if loc not in works[(key, y)]["locs"]:
            works[(key, y)]["locs"].append(loc)
    missing, differs = [], []
    for (key, y), w in works.items():
        keys = [key] + [aliases[a] for a in aliases if name_key(a) == key]
        named = [e for e in refs if any(k in e.keys for k in keys)]
        same_year = [e for e in named if e.year and base_year(e.year) == base_year(y)]
        same = pick_year(same_year, y)
        for e in same:
            e.cited = True
        where = ", ".join(w["locs"][:4]) + (" and %d more" % (len(w["locs"]) - 4) if len(w["locs"]) > 4 else "")
        if not named:
            missing.append("%s  %s  \"%s\"" % (w["display"], where, w["snip"]))
        elif not same:
            differs.append("%s  %s  -- the references have: %s" % (w["display"], where, "; ".join(sorted({e.short() for e in named}))))
            # Plainly the same work, or "Garcia (2021)" for 2021a and 2021b: reported here, so not again as never cited
            for e in same_year or (named if len(named) == 1 else []):
                e.cited = True
    out.append("Citations: author-date. %d sources cited in the text, %d references listed." % (len(works), len(refs)))
    out.append("")
    out += listing("Cited in the text but not in the references (check each snippet: a place or a law followed by a year can read like a citation)", missing)
    out += listing("Year differs from the references", differs)
    out += listing("Listed in the references but never cited (a citation may be spelled differently: check before acting)",
                   [e.label() for e in refs if not e.cited])
    return out + recency(refs, year)


def main(argv):
    parser = argparse.ArgumentParser(description="Check in-text citations against the reference list.")
    parser.add_argument("thesis", help="the converted thesis: the --split folder or the .md file extract.py wrote")
    parser.add_argument("--year", type=int, default=datetime.date.today().year, help="the thesis's year (default: this year)")
    parser.add_argument("--refs", help="a file holding only the reference list, if the script cannot find it")
    args = parser.parse_args(argv)
    refs_text = None
    if args.refs:
        with open(args.refs, encoding="utf-8-sig") as f:
            refs_text = f.read()
    out = report(read_text(args.thesis), args.year, refs_text)
    if out is None:
        sys.exit("No reference list found: no References, Bibliography or Sanggunian heading, or nothing under it. "
                 "Give the list with --refs <file>, or skip this check.")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print("\n".join(out).rstrip())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
