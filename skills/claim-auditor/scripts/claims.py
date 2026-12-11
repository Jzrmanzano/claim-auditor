#!/usr/bin/env python3
"""Build the evidence file for a claim audit: every cited sentence in a draft, the source file
it points to, and the passages in that source that come closest to it.

Usage: python3 claims.py <draft> --sources <folder> [-o .audit/evidence.md]
       python3 claims.py .audit/draft --sources sources --part 03 -o .audit/evidence-ch2.md
(Windows: py -3 claims.py ...)

<draft> is a .md or .txt file, or the folder that `extract.py --split` wrote. Convert a .docx or
.pdf draft with extract.py first. <folder> holds the cited sources as .pdf, .docx, .pptx, .md,
.txt or .html files, named anything (a name with the author and year matches fastest).

For each sentence with a citation, and each table row with one (a synthesis matrix), it writes
(a sentence that names a listed author and gives the year, "In a 2016 study, Ramos found", counts):
  - the citation, the reference entry it resolves to, and the source file it matched
  - direct quotes: found word for word in the source (with the page, across page breaks and around
    an ellipsis or [brackets]), or the closest match
  - figures in the sentence: the pages of the source that contain them
  - for both, whether that is the page the citation gives ("(p. 86)", "[3, p. 15]")
  - the top passages of the source by word overlap, with page locators
At the top it lists the reference entries that no citation in the whole draft points to.
It does not judge whether the source supports the sentence: the agent does that from the file.
A sources map (--map) fixes a match the script gets wrong, one line per source, and can give a
link for a source with no file yet (keep it next to the draft, not in the sources folder):
  Santos 2019 = santos-enrollment-thesis.pdf
  [12] = ieee-paper.pdf
  Reyes 2021 = https://doi.org/10.1234/pjhe.2021.033
A cited source with no file is listed with its link, from the map or from a URL or DOI in its
reference entry, so the agent can fetch it if the student agrees.
After revisions, --previous <the earlier evidence file> says, for each claim, which claim it was
in that audit (the same sentence, or revised), and lists the claims that are gone, so the new
report can say what was fixed.
Needs only the Python standard library (PDFs need pypdf, through extract.py).
"""
import argparse
import bisect
import difflib
import html
import math
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import refs  # noqa: E402  (same folder)

SOURCE_TYPES = (".pdf", ".docx", ".pptx", ".md", ".txt", ".html", ".htm")
MARKER = refs.MARKER
HEADING = refs.HEADING
ABBREV = re.compile(r"\b(?:et al|e\.g|i\.e|vs|pp|p|Dr|Mr|Ms|Mrs|No|Nos|Fig|Figs|cf|St|Sta|Vol|ed|eds|Jr|Sr|Inc|Co|Ltd)\.|\b[A-Z]\.")
SENTENCE_GAP = re.compile(r"(?:(?<=[.!?])|(?<=[.!?][\"”’)]))\s+")
PARTICLE = re.compile(refs.PARTICLE)
# A quotation in double or single quotation marks. A single mark inside a word ("school's",
# "animnapu't") is an apostrophe, and a quotation cannot open right after a word ("students' views").
QUOTE = re.compile(r"[\"“]([^\"“”]{12,600}?)[\"”]"
                   r"|(?<![\w'’])['‘]((?:[^'‘’\"“”\n]|(?<=\w)['’](?=\w)){12,600}?)['’](?!\w)")
# What a writer may leave out of a quotation: an ellipsis, or words in square brackets ("[sic]", "[T]he").
OMISSION = re.compile(r"\s*(?:\.\s?\.\s?\.|…|\[[^\]]{0,60}\])\s*")
OMISSION_GAP = 2000  # most characters an ellipsis can stand for: a few paragraphs
TABLE_CAPTION = re.compile(r"^(?:Table|Talahanayan)\s+[\dA-Z]+(?:[.\-–]\d+)*", re.I)
AUTHOR_COLUMN = re.compile(r"author|may-?akda|researcher|mananaliksik|proponent|citation|sanggunian", re.I)
YEAR_COLUMN = re.compile(r"\b(?:year|taon)\b", re.I)
NAME_YEAR = re.compile(r"^([%s][^()]{0,80}?),?\s+\(?((?:1[5-9]|20)\d\d[a-z]?|n\.\s?d\.?)\)?$" % refs.CAP)
NO_TEXT = "(No text on this page."  # how extract.py marks a page with no text layer
WORD = re.compile(r"[^\W_]+(?:['-][^\W_]+)*")  # a word, for word-for-word runs: "school's", "pag-aaral", "37"
GRAM = 5  # words in a row in the source's word index
NUMBER = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?(\s?%| percent)?(?![\w])")
PAGE_REF = re.compile(r"\b(?:pp?\.|pahina)\s*\d+(?:\s*[–—-]\s*\d+)?", re.I)  # "(p. 4)", "pp. 83-84"
CITATION_TEXT = re.compile(r"\([^()]*\b(?:1[5-9]\d\d|20\d\d|n\.\s?d)[^()]*\)|\[\d[\d,\s–—-]*\]")
SECONDARY = re.compile(r"%s|\bin [A-Z][\w-]+ \((?:1[5-9]|20)\d\d\)" % refs.CITED_IN.pattern, re.I)
NEEDS_CITATION = re.compile(
    r"\b(?:studies (?:show|have shown|found|reveal)|research (?:shows|has shown|suggests|indicates)|according to|"
    r"experts? (?:say|agree|believe)|it (?:has been|was) (?:found|reported|shown)|statistics show|data (?:from|show)|"
    r"many (?:researchers|scholars|authors)|previous (?:studies|research)|recent (?:studies|research|reports?)|"
    # The same in Filipino: "ayon sa mga pag-aaral", "ipinakita ng pananaliksik", "batay sa datos", "ayon kay"
    r"ayon (?:kay|kina)|ayon sa (?:mga |isang )?(?:pag-aaral|pananaliksik|mananaliksik|eksperto|dalubhasa|datos|ulat|estadistika)|"
    r"(?:ipinakita|ipinapakita|ipinakikita|napatunayan|pinatunayan|natuklasan|iniulat|sinasabi) ng (?:mga |isang )?"
    r"(?:pag-aaral|pananaliksik|mananaliksik|eksperto|dalubhasa|datos|ulat|estadistika)|"
    r"(?:lumabas|batay) sa (?:mga |isang )?(?:pag-aaral|pananaliksik|datos|ulat|estadistika)|"
    r"(?:maraming|naunang|nakaraang|kamakailang) (?:mga )?(?:pag-aaral|pananaliksik|mananaliksik))\b"
    r"(?!\s+na\s+ito\b)", re.I)  # "ayon sa pag-aaral na ito": the student's own study
# Common words that tell a Filipino sentence or source from an English one.
FILIPINO_WORDS = set("ang ng mga sa na ay ito iyon kanilang nila niya hindi mas para ayon kay kina si ni sina nina nang "
                     "dahil kung upang rin lamang lang naman pa ba po ating atin natin kami tayo sila siya".split())
ENGLISH_WORDS = set("the of and to in is that for with was were are this these by from as on than which a an it its be "
                    "been has have had their they who or not".split())
# Filipino words common in theses, with their English equivalents, to find the passage of an English
# source that a Filipino sentence means (or the reverse). Each line: a root or a whole word, then English words.
FILIPINO_ENGLISH = """
aral: student students learner learners study studies lesson lessons learning
pag-aaral: study studies research
paaralan: school schools
eskwelahan: school schools
estudyante: student students
bata: child children kid kids learner learners pupil pupils
anak: child children son daughter
guro: teacher teachers faculty
punong-guro: principal principals
prinsipal: principal principals
magulang: parent parents
pamilya: family families household households
tahanan: home homes household
bahay: home homes house houses household
komunidad: community communities
pamayanan: community communities
pamahalaan: government
gobyerno: government
lungsod: city cities
lalawigan: province provinces provincial
probinsya: province provinces provincial
bayan: town towns municipality municipal
barangay: barangay barangays village villages
magsasaka: farmer farmers
saka: farm farming farmer farmers
sakahan: farm farms
palay: rice palay
bigas: rice
ani: harvest yield yields
binhi: seed seeds
abono: fertilizer fertilizers
pataba: fertilizer fertilizers
tanim: plant planted planting crop crops
lupa: land soil
presyo: price prices
gastos: cost costs expense expenses spending
halaga: cost costs value amount
pera: money
pondo: fund funds funding budget
badyet: budget
trabaho: work job jobs employment
hanapbuhay: livelihood income
hirap: poverty poor difficulty difficult hardship
kahirapan: poverty
basa: read reading reader readers
pagbasa: reading
sulat: write writing written
aklat: book books
libro: book books
wika: language languages
salita: word words speak speaking
unawa: comprehension understanding understand
intindi: comprehension understanding understand
sanay: skill skills training trained proficiency
kasanayan: skill skills proficiency
marka: grade grades score scores mark
iskor: score scores
pagsusulit: test tests exam exams examination assessment
eksamen: exam exams examination
turo: teach teaching instruction taught
tuto: learn learning learned
pagkatuto: learning
alam: knowledge know
kaalaman: knowledge
klase: class classes
silid-aralan: classroom classrooms
kurikulum: curriculum
modyul: module modules
programa: program programs
interbensyon: intervention interventions
proyekto: project projects
saliksik: research
pananaliksik: research study
mananaliksik: researcher researchers
datos: data
resulta: result results finding findings
kinalabasan: outcome outcomes result results
epekto: effect effects impact
dahilan: reason reasons cause
sanhi: cause causes
bunga: result outcome effect
taas: increase increased rise higher high
mataas: high higher
baba: decrease decreased decline lower low
mababa: low lower
laki: large larger greater big
malaki: large larger greater big bigger
liit: small smaller
maliit: small smaller
dami: number many most
marami: many most
karamihan: most majority
kaunti: few little
konti: few little
lahat: all every
bahagdan: percent percentage
porsyento: percent percentage
bilang: number count
antas: level levels
kalidad: quality
lusog: health healthy
kalusugan: health
sakit: illness disease sick
nutrisyon: nutrition
kain: food eat eating meal meals
pagkain: food meal meals
gutom: hunger hungry
tubig: water
kuryente: electricity
kompyuter: computer computers
selpon: phone phones mobile
teknolohiya: technology
oras: hour hours
araw: day days daily
linggo: week weeks weekly
buwan: month months monthly
taon: year years annual
edad: age
kabataan: youth young
matanda: old older elderly adult adults
babae: female women woman girl girls
lalaki: male men man boy boys
kasarian: gender sex
tulong: help support assistance
suporta: support
pagbabago: change changes
kulang: lack shortage insufficient
kakulangan: lack shortage
problema: problem problems
suliranin: problem problems issue issues
hamon: challenge challenges
hadlang: barrier barriers obstacle
solusyon: solution solutions
patakaran: policy policies rule rules
batas: law laws
kagawaran: department
ahensya: agency
pinuno: leader leaders
payo: advice adviser
tagapayo: adviser advisers
lahok: participant participants participate
kalahok: participant participants respondent respondents
tugon: response respondent respondents
sarbey: survey
panayam: interview interviews
tanong: question questions questionnaire
talatanungan: questionnaire
masid: observation observe observed
obserbasyon: observation
pagkakaiba: difference differences different
ugnay: relationship relation correlation association
kaugnayan: relationship correlation
makabuluhan: significant significantly
positibo: positive
negatibo: negative
dalas: frequency frequent often
madalas: often frequent frequently
gamit: device devices tool tools
dalo: attendance attend
liban: absence absent absences
tigil: dropout stop
hinto: dropout stop
pasa: pass passed passing
bagsak: fail failed failure
tagumpay: success achievement
kakayahan: ability abilities capacity
ganap: performance
pagganap: performance
unlad: improve improved improvement progress development gain gains growth
ekonomiya: economy economic
negosyo: business businesses
produkto: product products
bagyo: typhoon typhoons storm
baha: flood floods flooding
panahon: weather season period
klima: climate
init: heat hot temperature
ulan: rain rainfall
patunay: prove proved proof evidence
tuklas: discover discovered discovery
sukat: measure measured measurement
suri: analysis analyze analyzed examine examined
ulat: report reported reports
layunin: objective objectives aim purpose
paraan: method methods way
pamamaraan: method methods methodology procedure
populasyon: population
sampol: sample samples
pakinabang: benefit benefits
"""
# Affixes stripped to find a word's root: "binabasahan" -> "basa", "pinakamataas" -> "mataas".
FILIPINO_PREFIXES = ("pinaka", "ipinag", "ipina", "ikina", "nakaka", "makaka", "pinag", "magka", "nagka", "pagka",
                     "maki", "naki", "paki", "ipag", "maka", "naka", "taga", "mang", "nang", "pang", "mag", "nag",
                     "pag", "pam", "pan", "ma", "na", "pa", "ka", "i")
STOPWORDS = set("""a an and are as at be been being but by can could did do does for from had has have he her his how i if in
into is it its may might more most must not of on or our over she should so such than that the their them then there these
they this those through to under up upon was we were what when where which while who will with would also however thus
therefore study studies research researcher researchers result results found finding findings show shows shown showed paper
according use used using one two three among based between within without each other per""".split())


# ---------------------------------------------------------------- text helpers

def word_list(text):
    out = {}
    for line in text.strip().split("\n"):
        root, _, english = line.partition(":")
        out[root.strip()] = sorted({stem(w) for w in english.split()})
    return out


def norm(text):
    """Folded, lower case, one space, plain quotes and dashes: for quote and figure matching."""
    text = refs.fold(text).lower()
    text = re.sub(r"[‐-‒–—―]", "-", text)
    text = re.sub(r"[‘’`´]", "'", text)
    text = re.sub(r"[“”«»]", '"', text)
    text = re.sub(r"(\w)-\s+(\w)", r"\1\2", text)  # words hyphenated across a line break
    return re.sub(r"\s+", " ", text).strip()


def stem(word):
    for suffix in ("ations", "ation", "ingly", "ings", "ing", "edly", "ies", "es", "ed", "ly", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def terms(text):
    return [stem(w) for w in re.findall(r"[a-z][a-z'-]{2,}", norm(text)) if w not in STOPWORDS]


FIL_EN = word_list(FILIPINO_ENGLISH)  # {Filipino root: [English stems]}


def strip_affixes(word):
    """The words left after taking one affix off a Filipino word: a prefix, a suffix, the infix
    -in- or -um-, or a repeated first syllable."""
    out = [word.split("-", 1)[1]] if "-" in word else []  # "mag-aaral" -> "aaral"
    out += [word[len(p):].lstrip("-") for p in FILIPINO_PREFIXES if word.startswith(p)]
    out += [word[:-len(x)] for x in ("han", "hin", "an", "in", "ng") if word.endswith(x)]  # "batang" -> "bata"
    if len(word) > 4 and word[0] not in "aeiou" and word[1:3] in ("in", "um"):
        out.append(word[0] + word[3:])  # "binasa" -> "basa", "kumain" -> "kain"
    if word[:2] in ("in", "um") and word[2:3] in ("a", "e", "i", "o", "u"):
        out.append(word[2:])  # "inunlad" -> "unlad"
    m = re.match(r"([^aeiou-]?[aeiou])\1", word)
    if m:
        out.append(word[len(m.group(1)):])  # "babasa" -> "basa", "aaral" -> "aral"
    return [w for w in out if len(w) >= 3]


def filipino_root(word):
    """The word list's entry for a Filipino word, found through up to four affixes, or None."""
    if word in FIL_EN:
        return word
    seen, todo = {word}, [word]
    for _ in range(4):
        found = []
        for w in todo:
            for root in strip_affixes(w):
                if root in FIL_EN:
                    return root
                if root not in seen:
                    seen.add(root)
                    found.append(root)
        todo = found
    return None


def english_terms(text):
    """terms(), with each Filipino word in the word list put into English: to compare a Filipino
    sentence with an English source, or the reverse."""
    out = []
    for w in re.findall(r"[a-z][a-z'-]{2,}", norm(text)):
        if w in STOPWORDS or w in FILIPINO_WORDS:
            continue
        root = filipino_root(w)
        out += FIL_EN[root] if root else [stem(w)]
    return out


def language(text):
    """"Filipino" or "English", by their common words; None if the text has too few of either."""
    words = re.findall(r"[a-z]+", text.lower())
    fil = sum(w in FILIPINO_WORDS for w in words)
    eng = sum(w in ENGLISH_WORDS for w in words)
    if fil + eng >= 3:
        return "Filipino" if fil > eng else "English"
    if eng and not fil:  # a short sentence: "Learners with their own books scored higher."
        return "English"
    if fil >= 2 and not eng:
        return "Filipino"
    return None


def numbers_in(text):
    """Figures in a sentence, without its citations and page references: "118", "45.3%", "1,200"."""
    text = PAGE_REF.sub(" ", CITATION_TEXT.sub(" ", text))
    out = []
    for m in NUMBER.finditer(text):
        whole = m.group(1).replace(",", "")
        value = whole + ("." + m.group(2) if m.group(2) else "")
        if len(whole) == 1 and not m.group(2) and not m.group(3):
            continue  # "3 groups": single digits match almost any page
        out.append(value + ("%" if m.group(3) else ""))
    return list(dict.fromkeys(out))


def number_pattern(value):
    digits = value.rstrip("%")
    whole, _, frac = digits.partition(".")
    grouped = "{:,}".format(int(whole)) if whole.isdigit() else whole
    alts = {re.escape(whole), re.escape(grouped)}
    body = "(?:%s)" % "|".join(sorted(alts)) + (r"\.%s" % re.escape(frac) if frac else r"(?![.,]\d)")
    return re.compile(r"(?<![\w.])%s(?!\d)" % body)


def starts_sentence(piece):
    """A sentence starts with a capital (in any script), a figure, or a name like "dela Cruz"."""
    s = piece.lstrip("\"“([")
    if not s:
        return False
    if s[0].isdigit() or (s[0].isalpha() and not s[0].islower()):
        return True
    m = PARTICLE.match(s)
    return bool(m) and s[m.end():m.end() + 1].isupper()


def split_sentences(text):
    protected = ABBREV.sub(lambda m: m.group(0).replace(".", "\x00"), text)
    out = []
    for piece in SENTENCE_GAP.split(protected):
        if out and not starts_sentence(piece):
            out[-1] += " " + piece  # "approx. half": lower case after a full stop is not a new sentence
        else:
            out.append(piece)
    return [s.replace("\x00", ".").strip() for s in out if s.strip()]


def trim(text, limit):
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[: limit - 3].rstrip() + "..."


def quotations(text):
    """The quoted passages in a sentence, in double or single quotation marks."""
    return [(m.group(1) or m.group(2)).strip() for m in QUOTE.finditer(text)]


# ---------------------------------------------------------------- the draft

def table_cells(line):
    s = line.strip()[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", s)]


def is_separator(line):
    return "-" in line and set(line.strip()) <= set("|-: ")


def table_rows(lines):
    """[(row number, text)] for the data rows of a Markdown table. An author cell and a year cell
    ("Santos" | "2019") are joined into a citation, "Santos (2019)", and so is an author cell like
    "Santos, 2019" (the Author column, or the first column when no header names one)."""
    header = None
    if len(lines) >= 2 and is_separator(lines[1]):
        header, lines = table_cells(lines[0]), lines[2:]
    a = next((i for i, h in enumerate(header or []) if AUTHOR_COLUMN.search(h)), None)
    y = next((i for i, h in enumerate(header or []) if YEAR_COLUMN.search(h)), None)
    out = []
    for n, line in enumerate((l for l in lines if not is_separator(l)), 1):
        cells = table_cells(line)
        if a is not None and y is not None and a != y and max(a, y) < len(cells):
            year = cells[y].strip("() ")
            if re.fullmatch(refs.YEAR + "|" + refs.ND, year):
                if cells[a] and not re.search(refs.YEAR, cells[a]):
                    cells[a] = "%s (%s)" % (cells[a], year)
                cells[y] = ""  # a year, not a figure to check
        k = a if a is not None else 0  # only there: "Census, 2020" in a results table is not a citation
        if k < len(cells):
            cells[k] = NAME_YEAR.sub(r"\1 (\2)", cells[k])
        text = " | ".join(c for c in cells if c)
        if text:
            out.append((n, text))
    return out


def draft_chunks(lines):
    """(locator, text, is a table row) per paragraph and per table row, the locator naming the
    section and the page when known. A row of a table (a synthesis matrix) is one claim."""
    out, buf, table, page, section = [], [], [], None, None
    caption = None  # "Table 2.1", from the paragraph just before a table

    def where():
        return ", ".join(x for x in (section, page) if x) or "front matter"

    def flush():
        nonlocal caption
        if buf:
            text = " ".join(buf)
            out.append((where(), text, False))
            m = TABLE_CAPTION.match(text)
            caption = m.group(0) if m else None
            buf.clear()
        if table:
            for n, text in table_rows(table):
                out.append(("%s, %s row %d" % (where(), caption or "table", n), text, True))
            table.clear()
            caption = None

    for line in lines:
        s = line.strip()
        if s.startswith("|"):
            if buf:
                flush()
            table.append(s)
            continue
        if table:
            flush()
        m, h = MARKER.match(s), HEADING.match(s)
        if m or h or not s:
            flush()
            if m:
                page = "p. %s" % m.group(1) if m.group(1) else "PDF p. %s" % m.group(2)
            elif h:
                section = trim(h.group(2).strip("* "), 40)
                cm = TABLE_CAPTION.match(section)  # a caption written as a heading
                caption = cm.group(0) if cm else None
            continue
        buf.append(s.lstrip("\\"))
    flush()
    return out


def read_draft(path, part=None):
    """(body lines, reference lines). With --part, only the matching split files count as body."""
    if os.path.isdir(path) and part:
        names = sorted(n for n in os.listdir(path) if n.endswith(".md") and n != "index.md")
        body = []
        for name in names:
            if part in name:
                with open(os.path.join(path, name), encoding="utf-8-sig") as f:
                    body += f.read().replace("\r\n", "\n").split("\n")
        if not body:
            sys.exit("No part of %s has %r in its name. See index.md for the part names." % (path, part))
        _, ref_lines = refs.split_document(refs.read_text(path).replace("\r\n", "\n").split("\n"))
        return refs.split_document(body)[0], ref_lines
    return refs.split_document(refs.read_text(path).replace("\r\n", "\n").split("\n"))


def abbreviates(abbr, name):
    """True if abbr is built from the starts of the name's words, in order: DepEd, CHED, DOH, PSA."""
    if not re.fullmatch(r"[A-Z][A-Za-z]{1,9}", abbr) or sum(ch.isupper() for ch in abbr) < 2:
        return False
    a, words = abbr.lower(), [w.lower() for w in re.findall(r"[^\W\d_]+", refs.fold(name))]
    if len(words) < 2:
        return False

    def fits(i, j):  # a[i:] from words[j:]
        if i == len(a):
            return True
        if j == len(words):
            return False
        w = words[j]
        for k in range(min(len(w), len(a) - i), 0, -1):
            if w[:k] == a[i:i + k] and fits(i + k, j + 1):
                return True
        return w in ("of", "and", "the", "for", "on", "in") and fits(i, j + 1)

    return words[0][0] == a[0] and fits(0, 0)


class Claim:
    def __init__(self, cid, loc, sentence):
        self.id, self.loc, self.sentence = cid, loc, sentence
        self.cites = []  # (label, entry or None, the listed years when the year differs, or None)
        self.secondary = bool(SECONDARY.search(sentence))
        self.quotes = [q for q in quotations(sentence) if len(q.split()) >= 4]
        self.numbers = numbers_in(sentence)
        self.language = language(CITATION_TEXT.sub(" ", sentence))
        self.page_refs = page_refs(sentence)
        self.candidates = []  # every reference entry a citation in it may mean
        self.named = set()  # the labels of works it cites by name and year alone: "In 2016, Ramos found"

    def cited_page(self, quote=None):
        """The page reference for a quote: the nearest one after it (APA puts the page after the
        quote), else the nearest before it. Without a quote, all of the sentence's page references.
        (text, {pages}), or None if the sentence gives no page."""
        if not self.page_refs:
            return None
        if quote is None:
            return "; ".join(t for _, t, _ in self.page_refs), set().union(*(p for _, t, p in self.page_refs))
        at = self.sentence.find(quote)
        after = [r for r in self.page_refs if r[0] >= at + len(quote)]
        pos, text, pages = after[0] if after else self.page_refs[-1]
        return text, pages


def page_refs(text):
    """The page references in a sentence, with where they start: [(position, "pp. 15-16", {"15", "16"})].
    "pp. 115-16" means 115 to 116."""
    out = []
    for m in PAGE_REF.finditer(text):
        nums = re.findall(r"\d+", m.group(0))
        pages = set(nums)
        if len(nums) == 2:
            a, b = nums
            if len(b) < len(a):
                b = a[:len(a) - len(b)] + b
            if 0 <= int(b) - int(a) <= 50:
                pages = {str(n) for n in range(int(a), int(b) + 1)}
        out.append((m.start(), m.group(0), pages))
    return out


def plain(text):
    """Without accents, keeping case: "García" -> "Garcia"."""
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def name_pattern(entry):
    """The first author's name as a sentence writes it: "Ramos", "dela Cruz" (or "Dela Cruz" at the
    start of a sentence), "Cruz-Santos", "Department of Education", "Dela Rosa" for "A. Dela Rosa"
    in an IEEE list. In case, so "Long sessions" is not Long (2017). None for a name too short to look for."""
    words = re.findall(r"[^\W\d_]+", plain(INITIAL.sub(" ", refs.clean_author(entry.authors))))
    if not words or len("".join(words)) < 2:
        return None
    first = words[0]
    head = "[%s%s]%s" % (first[0].upper(), first[0], re.escape(first[1:])) if first[0].islower() else re.escape(first)
    return re.compile(r"(?<![^\W\d_])" + r"[\s-]+".join([head] + [re.escape(w) for w in words[1:]])
                      + r"(?![^\W\d_]|-[^\W\d_])")


def by_name(entries):
    """(entry, name pattern, name key, year) for each entry whose name can be looked for."""
    out = []
    for e in entries:
        pattern = name_pattern(e)
        if pattern:
            out.append((e, pattern, refs.name_key(refs.clean_author(e.authors)), refs.base_year(e.year) if e.year else None))
    return out


BARE_YEAR = re.compile(r"(?<![\w.,])(?:1[5-9]|20)\d\d(?![\w]|[.,]\d)")


def named_works(sentence, works, cited):
    """The works a sentence cites by giving the author's name and the year outside a citation the
    script reads, as APA allows: "In a 2016 study of three schools, Ramos found". [(label, entry)].
    A name in one of the sentence's citations ("(Lim, Ramos, & Villanueva, 2018)") is not looked for,
    and two works by the author in that year are left out: which one is meant is unclear."""
    text = plain(CITATION_TEXT.sub(" ", sentence))
    years = set(BARE_YEAR.findall(text))
    if not years:
        return []
    keys = set().union(*(e.keys for e in cited))
    hits = {}
    for e, pattern, key, year in works:
        if year in years and key not in keys:
            m = pattern.search(text)
            if m:
                hits.setdefault((key, year), (m.group(0), []))[1].append(e)
    return [("%s (%s)" % (name, year), found[0]) for (_, year), (name, found) in hits.items() if len(found) == 1]


def find_claims(body_lines, entries, numbered):
    chunks = draft_chunks(body_lines)
    _, aliases = refs.author_date_citations([(loc, text) for loc, text, _ in chunks])
    by_number = {e.number: e for e in entries if e.number is not None}
    first_authors = [(refs.name_key(refs.clean_author(e.authors)), e) for e in entries]
    works = by_name(entries)
    claims, uncited = [], []
    for loc, text, row in chunks:
        for sentence in [text] if row else split_sentences(text):
            labels, candidates = [], []
            if numbered:
                for n in sorted(refs.numbered_citations([(loc, sentence)])):
                    labels.append(("[%d]" % n, by_number.get(n), None))
                    candidates += [by_number[n]] if n in by_number else []
            else:
                found, local = refs.author_date_citations([(loc, sentence)])
                aliases.update(local)
                seen = set()
                for display, key, year, _, _ in found:
                    if (key, year) in seen:
                        continue
                    seen.add((key, year))
                    keys = [key] + [aliases[a] for a in aliases if refs.name_key(a) == key]
                    base = refs.base_year(year)
                    same_year = [e for e in entries if any(k in e.keys for k in keys) and e.year and refs.base_year(e.year) == base]
                    abbr = display.split(" (")[0].split()[-1]
                    if not same_year:  # "DepEd", "CHED", "DOH": an abbreviation of an organization in the list
                        same_year = [e for e in entries if e.year and refs.base_year(e.year) == base and abbreviates(abbr, e.authors)]
                    # "Garcia (2021b)" means the 2021b entry; "Garcia (2021)" with 2021a and 2021b listed is unclear.
                    same = refs.pick_year(same_year, year)
                    differs = None
                    if same_year and not same:
                        differs = "; ".join(e.short() for e in same_year)
                        candidates += same_year
                    elif not same:
                        # "Santos (2018)" with only "Santos, J. (2019)" listed: a wrong year, not a missing source.
                        # Only the first author counts, so "Cruz (2018)" is not taken for "Reyes & Cruz (2021)".
                        other = [e for k, e in first_authors if k in keys or abbreviates(abbr, e.authors)]
                        if other:
                            differs = "; ".join(sorted({e.short() for e in other}))
                            candidates += other
                            same = other if len(other) == 1 else []  # several: which one is unclear
                    candidates += same
                    labels.append((display, same[0] if len(same) == 1 else (same or [None])[0], differs))
            named = named_works(sentence, works, candidates)
            labels += [(label, e, None) for label, e in named]
            candidates += [e for _, e in named]
            if labels:
                claim = Claim("A%d" % (len(claims) + 1), loc, sentence)
                claim.cites = labels
                claim.candidates = candidates
                claim.named = {label for label, _ in named}
                claims.append(claim)
            elif NEEDS_CITATION.search(sentence):
                uncited.append((loc, sentence))
    return claims, uncited


# ---------------------------------------------------------------- the sources

class Source:
    def __init__(self, path, text):
        self.path, self.name = path, os.path.basename(path)
        self.pages = []  # (locator, normalized text)
        self.passages = []  # (locator, original text)
        page, buf = None, []

        def flush():
            if buf:
                para = " ".join(buf)
                for piece in windows(para):
                    self.passages.append((page or "no page numbers", piece))
                buf.clear()

        page_text = [[None, []]]  # [locator, lines] per page, in order
        self.blank_pages = []  # pages extract.py found no text on: scanned, or a picture
        for line in text.replace("\r\n", "\n").split("\n"):
            s = line.strip()
            if s.startswith(NO_TEXT):
                self.blank_pages.append(page or "no page numbers")
                continue
            m = MARKER.match(s)
            if m:
                flush()
                page = "p. %s" % m.group(1) if m.group(1) else "PDF p. %s" % m.group(2)
                page_text.append([page, []])
                continue
            if not s or HEADING.match(s):
                flush()
                if HEADING.match(s):
                    page_text[-1][1].append(s)
                continue
            buf.append(s.lstrip("#\\"))
            page_text[-1][1].append(s)
        flush()
        self.pages = [(p or "no page numbers", norm(" ".join(t))) for p, t in page_text if t]
        # The whole text in one piece, so a quotation that runs across a page break is found.
        parts, self.starts, size = [], [], 0
        for _, t in self.pages:
            if parts and re.match(r"\w-$", parts[-1][-2:]) and t[:1].isalnum():
                parts[-1] = parts[-1][:-1]  # a word hyphenated across the page break
                size -= 1
            elif parts:
                parts.append(" ")
                size += 1
            self.starts.append(size)
            parts.append(t)
            size += len(t)
        self.full = "".join(parts)
        self._words = None  # the word index, built on first use
        self.language = language(self.full[:20000])
        self.head = norm(text[:4000])
        own = uncited_head(text[:4000])  # the names in the title and byline, not the authors it cites
        self.head_names = refs.author_keys(own)  # runs of whole words, to find an author's name
        self.head_abbrs = {w for w in re.findall(r"[^\W\d_]+", own)  # "DepEd", "DOH", as written
                           if re.fullmatch(r"[A-Z][A-Za-z]{1,9}", w) and sum(ch.isupper() for ch in w) >= 2}
        self._english = None  # the passages' words in English, built on first use
        self.df = {}
        self.passage_terms = []
        for _, p in self.passages:
            t = set(terms(p))
            self.passage_terms.append(t)
            for w in t:
                self.df[w] = self.df.get(w, 0) + 1

    def locate(self, start, end):
        """The page, or pages, of self.full[start:end]: "p. 4", "pp. 4–5"."""
        first = self.pages[bisect.bisect_right(self.starts, start) - 1][0]
        last = self.pages[bisect.bisect_right(self.starts, max(start, end - 1)) - 1][0]
        if first == last:
            return first
        a, b = first.rpartition("p. "), last.rpartition("p. ")
        if a[1] and b[1] and a[0] == b[0]:
            return "%spp. %s–%s" % (a[0], a[2], b[2])
        return "%s to %s" % (first, last)

    def english_index(self):
        """The passages' words with Filipino words put into English, and how many passages have each."""
        if self._english is None:
            sets = [set(english_terms(p)) for _, p in self.passages]
            df = {}
            for t in sets:
                for w in t:
                    df[w] = df.get(w, 0) + 1
            self._english = (sets, df)
        return self._english

    def printed(self, start, end):
        """The printed page numbers self.full[start:end] is on; empty if the source has none
        (a PDF page count is not a printed page number)."""
        i = bisect.bisect_right(self.starts, start) - 1
        j = bisect.bisect_right(self.starts, max(start, end - 1)) - 1
        return {self.pages[k][0][3:] for k in range(i, j + 1) if self.pages[k][0].startswith("p. ")}

    def longest_run(self, words, least=1):
        """The longest run of words that the source has in the same order, ignoring punctuation:
        (length, start, end), with start and end in self.full; length 0 if there is no run of at
        least `least` words. Uses an index of every GRAM words in a row, built once, so a 300-page
        source is searched about as fast as a short one."""
        if self._words is None:
            spans = [(sys.intern(m.group(0)), m.start(), m.end()) for m in WORD.finditer(self.full)]
            self._words = [w for w, _, _ in spans]
            self._spans = [(a, b) for _, a, b in spans]
            self._grams = {}
        have, best = self._words, (0, 0, 0)
        sizes = ([GRAM] if len(words) >= GRAM else []) + ([1] if least < GRAM else [])
        for k in sizes:  # runs shorter than GRAM words only when no longer run is found
            if k not in self._grams:
                index = {}
                for p in range(len(have) - k + 1):
                    index.setdefault(tuple(have[p:p + k]), []).append(p)
                self._grams[k] = index
            index = self._grams[k]
            for i in range(len(words) - k + 1):
                for p in index.get(tuple(words[i:i + k]), ()):
                    if i and p and words[i - 1] == have[p - 1]:
                        continue  # inside a run already counted from an earlier word
                    n = k
                    while i + n < len(words) and p + n < len(have) and words[i + n] == have[p + n]:
                        n += 1
                    if n > best[0]:
                        best = (n, self._spans[p][0], self._spans[p + n - 1][1])
            if best[0]:
                break
        return best if best[0] >= least else (0, 0, 0)


def uncited_head(head):
    """The top of a source without the works it cites: in a line of running text (12 words or more),
    "Ramos (2018)" and "(Ramos, 2018)" name another author, so a file that cites Ramos is not taken
    for Ramos's work. Short lines, such as the title, the byline and the journal header, are kept."""
    out = []
    for line in head.split("\n"):
        if len(line.split()) >= 12:
            line = CITATION_TEXT.sub(" ", refs.NARRATIVE.sub(" ", line))
        out.append(line)
    return "\n".join(out)


def windows(para, size=700):
    """A long paragraph in overlapping pieces of whole sentences, so a passage stays readable."""
    if len(para) <= size:
        return [para]
    sentences, out, cur = split_sentences(para), [], []
    for s in sentences:
        if cur and len(" ".join(cur + [s])) > size:
            out.append(" ".join(cur))
            cur = cur[-1:]  # one sentence of overlap
        cur.append(s)
    if cur:
        out.append(" ".join(cur))
    return out


def load_source(path, cache_dir=None):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".pdf", ".docx", ".pptx"):
        import extract  # noqa: E402  (same folder)
        try:
            text = extract.convert(path)
        except SystemExit as e:  # extract.py exits with a message on a locked or scanned file
            return None, str(e)
        except Exception as e:  # a damaged file should not stop the whole audit
            return None, "could not read: %s" % e
    else:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            text = f.read()
        if ext in (".html", ".htm"):
            text = re.sub(r"(?is)<(script|style|nav|footer|header)\b.*?</\1>", " ", text)
            text = re.sub(r"(?i)<(?:p|div|br|li|h\d|tr)\b[^>]*>", "\n\n", text)
            text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    if not norm(text):
        return None, "no text layer (a scanned PDF?)"
    if cache_dir:
        os.makedirs(cache_dir, exist_ok=True)
        with open(os.path.join(cache_dir, os.path.splitext(os.path.basename(path))[0] + ".md"), "w", encoding="utf-8") as f:
            f.write(text)
    return Source(path, text), None


def is_map_file(path):
    """True for a sources map or links file ("Santos 2019 = https://..."), which is not a source."""
    if not path.lower().endswith(".txt"):
        return False
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        lines = [l.strip() for l in f.read(20000).splitlines() if l.strip() and not l.lstrip().startswith("#")]
    return bool(lines) and all(re.match(r"^[^=]{2,80}=\s*\S+$", l) for l in lines)


def load_sources(folder, cache_dir=None):
    sources, problems = [], []
    for root, _, files in os.walk(folder):
        for name in sorted(files):
            if name.lower().endswith(SOURCE_TYPES) and not name.startswith((".", "~$")):
                if is_map_file(os.path.join(root, name)):
                    problems.append((name, "a sources map or links file, not a source: give it with --map"))
                    continue
                src, problem = load_source(os.path.join(root, name), cache_dir)
                if src:
                    sources.append(src)
                else:
                    problems.append((name, problem))
    return sources, problems


def entry_title(entry):
    """The title words of a reference entry: the text after the year, up to the next full stop."""
    m = refs.YEAR_PAREN.search(entry.text)
    rest = entry.text[m.end():] if m else entry.text
    title = re.split(r"(?<=[a-z0-9?])\.\s", rest.strip(" ."), maxsplit=1)[0]
    return [w for w in terms(title) if len(w) > 3][:12]


INITIAL = re.compile(r"\b[%s]\." % refs.CAP)


def author_names(entry):
    """The authors' names without initials, as letter keys: "Reyes, A., & Cruz, B." -> {"reyes", "cruz"},
    "M. Bautista" -> {"bautista"}. A list with no initials is one organization: "Department of
    Science and Technology" stays whole, so "technology" alone is not a name."""
    text = re.sub(r"['’]", "", entry.authors)
    pieces = re.split(r"\s*(?:&|,|;|\band\b)\s*", text) if INITIAL.search(text) else [text]
    out = set()
    for piece in pieces:
        words = [w for w in re.findall(r"[^\W\d_]+", refs.fold(piece)) if len(w) > 1 or not w.isascii()]
        if words:
            out.add("".join(words))
    return out


def names_organization(entry, words):
    """True if one of the words abbreviates an organization author: "DepEd", "DOH"."""
    return not INITIAL.search(entry.authors) and any(abbreviates(w, entry.authors) for w in words if len(w) >= 3)


def match_score(entry, src):
    """(score, names the author) for a source file against a reference entry. Only a file that names
    one of the authors (in its file name or near the top) can be matched: a similar title is not enough."""
    fname = norm(os.path.splitext(src.name)[0]).replace("_", " ").replace("-", " ")
    fwords = re.findall(r"[^\W\d_]+", fname)
    fnames, fjoined = refs.author_keys(fname), "".join(fwords)
    names = author_names(entry)
    # Whole words, so "Tan" is not found in "santos"; a long name also inside "ReyesCruz2021".
    in_fname = (any(k in fnames or (len(k) >= 5 and k in fjoined) for k in names)
                or names_organization(entry, [w.upper() for w in fwords]))
    in_head = any(k in src.head_names for k in names) or names_organization(entry, src.head_abbrs)
    score = 3 * in_fname + 2 * in_head
    year = refs.base_year(entry.year) if entry.year else None
    if year and year in fname:
        score += 2
    if year and year in src.head:
        score += 1
    title = entry_title(entry)
    if title:
        head_terms = set(terms(src.head))
        overlap = sum(1 for w in title if w in head_terms) / len(title)
        score += 5 if overlap >= 0.7 else 3 if overlap >= 0.5 else 0
    # An entry whose authors could not be read needs at least its year in the file.
    named = in_fname or in_head or (not names and bool(year) and (year in fname or year in src.head))
    return score, named


URL = re.compile(r"https?://[^\s<>\"\[\]]+", re.I)
DOI = re.compile(r"\b10\.\d{4,9}/[^\s<>\"\[\]]+")


def clean_link(link):
    """A link without the punctuation after it: "https://doi.org/10.1/x)." -> "https://doi.org/10.1/x"."""
    link = link.rstrip(".,;:")
    while link.endswith(")") and link.count(")") > link.count("("):
        link = link[:-1].rstrip(".,;:")
    return link


def as_link(value):
    """A URL, or a DOI as a doi.org link; None for anything else (a file name)."""
    value = value.strip().strip("<>")
    if URL.fullmatch(value):
        return clean_link(value)
    m = re.fullmatch(r"(?:doi:\s*)?(10\.\d{4,9}/\S+)", value, re.I)
    return "https://doi.org/" + clean_link(m.group(1)) if m else None


def entry_links(entry):
    """The URLs and DOIs in a reference entry, as links."""
    urls = [clean_link(u) for u in URL.findall(entry.text)]
    dois = ["https://doi.org/" + clean_link(d) for d in DOI.findall(URL.sub(" ", entry.text))]
    return list(dict.fromkeys(urls + dois))


def read_map(path, sources):
    """({label: Source}, {label: link}) from lines like "Santos 2019 = santos.pdf", "[12] = paper.pdf"
    or, for a source with no file yet, "Santos 2019 = https://doi.org/10.1234/abcd"."""
    out, links, by_name = {}, {}, {s.name.lower(): s for s in sources}
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            if "=" not in line or line.lstrip().startswith("#"):
                continue
            label, name = (x.strip() for x in line.split("=", 1))
            link = as_link(name)
            if link:
                links[label] = link
                continue
            src = by_name.get(name.lower())
            if src is None:
                sys.exit("%s names %s, which is not in the sources folder." % (path, name))
            out[label] = src
    return out, links


def link_for(entry, label, links):
    """The link for a source with no file: from the sources map, else from its reference entry."""
    for k, link in links.items():
        if map_key(k) == map_key(label):
            return link
    found = entry_links(entry) if entry else []
    return found[0] if found else None


def map_key(label):
    m = re.match(r"\[(\d+)\]", label)
    if m:
        return "[%s]" % m.group(1)
    m = re.match(r"(.+?)\s*\(?((?:1[5-9]|20)\d\d)", label)
    return "%s %s" % (refs.name_key(m.group(1)), m.group(2)) if m else label


def resolve(entry, label, sources, manual, cache):
    """The source file for a reference entry, or None."""
    for k, src in manual.items():
        if map_key(k) == map_key(label):
            return src, "sources map"
    if entry is None:
        return None, None
    if id(entry) in cache:
        return cache[id(entry)]
    scored = [(score, named, s) for s in sources for score, named in [match_score(entry, s)]]
    fits = sorted(((score, s) for score, named, s in scored if named), key=lambda x: -x[0])
    result = (None, None)
    if fits and fits[0][0] >= 4 and (len(fits) == 1 or fits[0][0] > fits[1][0]):
        result = (fits[0][1], "matched (score %d)" % fits[0][0])
    elif fits and fits[0][0] >= 4:
        tied = [s.name for sc, s in fits if sc == fits[0][0]]
        result = (None, "ambiguous: " + ", ".join(tied[:3]))
    else:
        # A file with a similar title that does not name the author is shown, never used.
        near = sorted(((score, s) for score, named, s in scored if not named and score >= 4), key=lambda x: -x[0])
        if near:
            line = re.sub(r"\s*\(((?:1[5-9]|20)\d\d[a-z]?)\)$", r" \1", label)  # "Santos (2019)" -> "Santos 2019"
            result = (None, "`%s` has a similar title but does not name the author; if it is this source, "
                            "add `%s = %s` to a sources map" % (near[0][1].name, line, near[0][1].name))
    cache[id(entry)] = result
    return result


# ---------------------------------------------------------------- evidence

def top_passages(claim, src, k):
    text = CITATION_TEXT.sub(" ", claim.sentence)
    if claim.language and src.language and claim.language != src.language:
        # A Filipino sentence and an English source, or the reverse: compare them in English.
        want = set(english_terms(text))
        passage_terms, df = src.english_index()
    else:
        want, passage_terms, df = set(terms(text)), src.passage_terms, src.df
    if not want or not src.passages:
        return []
    n = len(src.passages)
    scored = []
    for i, have in enumerate(passage_terms):
        score = sum(math.log(1 + n / df[w]) for w in want & have)
        scored.append((score, i))
    for value in claim.numbers:
        pat = number_pattern(value)
        for j, (_, text) in enumerate(src.passages):
            if pat.search(text):
                scored[j] = (scored[j][0] + 4, j)
    scored.sort(key=lambda x: -x[0])
    return [(src.passages[i][0], src.passages[i][1], s) for s, i in scored[:k] if s > 0]


def find_in_order(parts, text):
    """(start, end) of the parts of a quotation in text, in order, each within OMISSION_GAP
    characters of the one before; or None."""
    start = text.find(parts[0])
    for _ in range(200):
        if start < 0:
            return None
        pos = start + len(parts[0])
        for p in parts[1:]:
            k = text.find(p, pos)
            if k < 0 or k - pos > OMISSION_GAP:
                break
            pos = k + len(p)
        else:
            return start, pos
        start = text.find(parts[0], start + 1)
    return None


def closest(q, src):
    """Where the source comes closest to q: the longest run of q's words found in the source,
    as (share of q's words, locator, the source text there)."""
    words = WORD.findall(q)
    size, start, end = src.longest_run(words)
    if not size:
        return 0, None, ""
    a = src.full.rfind(" ", 0, start - 20) + 1 if start > 20 else 0  # whole words at both ends
    b = src.full.find(" ", start + len(q) + 20)
    return size / len(words), src.locate(start, end), src.full[a: b if b > 0 else len(src.full)]


def page_note(found, cited):
    """A note when a quote or figure is not on the page the citation gives."""
    if found and cited and not found & cited[1]:
        return "**not on the cited page**: the citation gives %s" % cited[0]
    return ""


def quote_check(quote, src, cited=None):
    """A quotation against the source: word for word, across page breaks, and around an ellipsis
    or words in square brackets, which the writer may leave out or add. cited is the page the
    citation gives, as Claim.cited_page returns it."""
    parts = [p.strip(" .,;:") for p in OMISSION.split(norm(quote))]
    parts = [p for p in parts if p]
    if not parts:
        return "NOT FOUND in the source"
    span = find_in_order(parts, src.full)
    if span:
        how = " (the words around the ellipsis or square brackets, in order)" if len(parts) > 1 else ""
        note = page_note(src.printed(*span), cited)
        return "found word for word%s, %s%s" % (how, src.locate(*span), ", " + note if note else "")
    missing = [p for p in parts if p not in src.full]
    if len(parts) > 1 and not missing:
        return "NOT word for word: each part around the ellipsis or square brackets is in the source, but not together in this order"
    q = max(missing, key=len) if len(parts) > 1 else parts[0]
    share, loc, near = closest(q, src)
    if loc is None:
        return "NOT FOUND in the source"
    what = "the quote" if len(parts) == 1 else "the part \"%s\"" % trim(q, 80)
    return "NOT word for word: the longest matching run is %d%% of %s, %s: \"%s\"" % (
        round(100 * share), what, loc, trim(near, 160))


def copied_check(claim, src, min_words=10):
    """A long run of the source's words in the sentence outside quotation marks: patchwriting.
    Punctuation is ignored, so a changed comma does not hide a copied run, and the run may cross
    a page break."""
    words = WORD.findall(norm(CITATION_TEXT.sub(" ", QUOTE.sub(" ", claim.sentence))))
    if len(words) < min_words:
        return None
    size, start, end = src.longest_run(words, least=min_words)
    if not size:
        return None
    return "%d words match the source word for word without quotation marks, %s: \"%s\"" % (
        size, src.locate(start, end), trim(src.full[start:end], 160))


def rounds_to(value, src):
    """Figures in the source that round to value, as "37.3 on p. 77": "about 37%" for 37.3%."""
    digits = value.rstrip("%").replace(",", "")
    places = len(digits.partition(".")[2])
    out = []
    for loc, text in src.pages:
        for m in re.finditer(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)\.(\d+)(?![\w])", text):
            if len(m.group(2)) > places and round(float(m.group(1).replace(",", "") + "." + m.group(2)), places) == float(digits):
                out.append("%s on %s" % (m.group(0), loc))
    return list(dict.fromkeys(out))[:3]


def number_check(value, src, cited=None):
    pat = number_pattern(value)
    pages = list(dict.fromkeys(loc for loc, text in src.pages if pat.search(text)))
    if not pages:
        near = rounds_to(value, src)
        return "%s: not in the source%s" % (value, " as written; it rounds from %s" % ", ".join(near) if near else "")
    found = "%s: %s" % (value, ", ".join(pages[:4]) + (" and %d more" % (len(pages) - 4) if len(pages) > 4 else ""))
    if re.fullmatch(r"(?:1[5-9]|20)\d\d", value):
        return found  # a year: the cited page need not repeat it
    note = page_note({l[3:] for l in pages if l.startswith("p. ")}, cited)
    return found + (" (%s)" % note if note else "")


def source_checks(c, src, top):
    """The evidence lines for one claim against one source file."""
    out = []
    if c.language and src.language and c.language != src.language:
        out.append("  - Language: the sentence is in %s and the source in %s. The passages below were found through a "
                   "short Filipino-English word list and may miss: search the source for the %s words for the claim's "
                   "key terms, and its figures."
                   % (c.language, src.language, src.language))
    for q in c.quotes:
        out.append("  - Quote \"%s\": %s" % (trim(q, 120), quote_check(q, src, c.cited_page(q))))
    copied = copied_check(c, src)
    if copied:
        out.append("  - **Copied wording**: " + copied)
    if c.numbers:
        out.append("  - Figures: " + "; ".join(number_check(v, src, c.cited_page()) for v in c.numbers))
    passages = top_passages(c, src, top)
    if not passages:
        out.append("  - Closest passages: none share key words with the sentence")
    for loc, text, score in passages:
        out.append("  - %s (match %.1f): %s" % (loc, score, trim(text, 600)))
    if src.blank_pages:
        out.append("  - Pages with no text (scanned, or pictures): %s. The claim may be on them." % page_list(src.blank_pages))
    return out


def page_list(pages, most=8):
    return ", ".join(pages[:most]) + (" and %d more" % (len(pages) - most) if len(pages) > most else "")


def read_previous(path):
    """The claims of an earlier evidence file, in order: [(id, sentence)]."""
    with open(path, encoding="utf-8-sig") as f:
        text = f.read().replace("\r\n", "\n")
    return re.findall(r"^## (A\d+) · [^\n]*\n\n> ([^\n]*)$", text, re.M)


def compare_previous(claims, previous):
    """Match each claim to the same claim in an earlier audit, so a re-audit can say what was fixed.
    Returns {claim id: (earlier id, "same" or "revised")} and the earlier claims that are gone."""
    def words(s):
        return WORD.findall(norm(s))

    old = [(pid, s, words(s)) for pid, s in previous]
    new = [(c.id, c.sentence, words(c.sentence)) for c in claims]
    old_sets = [set(w) for _, _, w in old]
    pairs = []
    for i, (_, _, nw) in enumerate(new):
        ns = set(nw)
        for j, (_, _, ow) in enumerate(old):
            if nw == ow:
                pairs.append((2.0, i, j))
                continue
            shared = len(ns & old_sets[j])
            if shared and shared / len(ns | old_sets[j]) >= 0.3:
                score = difflib.SequenceMatcher(None, nw, ow, autojunk=False).ratio()
                if score >= 0.5:
                    pairs.append((score, i, j))
    pairs.sort(key=lambda x: (-x[0], abs(x[1] - x[2])))  # best first; nearer in order breaks a tie
    match, used = {}, set()
    for score, i, j in pairs:
        if new[i][0] not in match and j not in used:
            match[new[i][0]] = (old[j][0], "same" if score == 2.0 else "revised")
            used.add(j)
    gone = [(pid, s) for j, (pid, s, _) in enumerate(old) if j not in used]
    return match, gone


def never_cited(entries, claims):
    """The reference entries no citation in the draft points to, in list order."""
    cited = {id(e) for c in claims for e in c.candidates}
    return [e for e in entries if id(e) not in cited]


def named_in_draft(unused, body_lines, claims):
    """Of the references never cited, those whose first author the draft names outside every citation
    the script reads, without the year that would make the sentence a claim ("As Ramos observed"):
    [(entry, [(loc, sentence)])]. Only a reader can tell whether such a sentence cites the work. At the
    start of a sentence the name needs a year too, so "Long sessions tire learners" is not taken for Long (2017)."""
    names = by_name(unused)
    if not names:
        return []
    cites = {(c.loc, c.sentence): c.candidates for c in claims}
    found = {}
    for loc, text, row in draft_chunks(body_lines):
        for sentence in [text] if row else split_sentences(text):
            s = plain(sentence)
            for e, pattern, key, year in names:
                # "(Lim, Ramos, & Villanueva, 2018)" names Ramos in a citation the script read.
                if any(key in c.keys for c in cites.get((loc, sentence), [])):
                    continue
                if any(s[:m.start()].strip() or (year and year in s) for m in pattern.finditer(s)):
                    found.setdefault(id(e), (e, []))[1].append((loc, sentence))
    return [found[id(e)] for e in unused if id(e) in found]


def write_evidence(claims, uncited, sources, problems, manual, top, numbered, links=None, previous=None, unused=(), named=()):
    cache, missing_files, no_entry, year_differs, missing_links = {}, {}, {}, {}, {}
    links = links or {}
    match, gone = compare_previous(claims, previous) if previous is not None else ({}, [])
    earlier = dict(previous or [])
    out = []
    for c in claims:
        out.append("## %s · %s" % (c.id, c.loc))
        out.append("")
        out.append("> %s" % c.sentence)
        out.append("")
        if previous is not None:
            if c.id not in match:
                out.append("- **Previous audit**: new, not in the previous audit")
            elif match[c.id][1] == "same":
                out.append("- **Previous audit**: %s, the same sentence" % match[c.id][0])
            else:
                pid = match[c.id][0]
                out.append("- **Previous audit**: %s, revised. It was: \"%s\"" % (pid, trim(earlier[pid], 300)))
        if c.secondary:
            out.append("- **Secondary citation** (\"as cited in\"): the file can show only what the citing source says.")
        for label, entry, differs in c.cites:
            src, how = resolve(entry, label, sources, manual, cache)
            ref = trim(entry.text, 160) if entry else "NO ENTRY WITH THIS YEAR" if differs else "NOT IN THE REFERENCE LIST"
            out.append("- **%s** → %s" % (label, ref))
            if label in c.named:
                out.append("  - Cited by the author's name and the year in the sentence, not in a citation: "
                           "check that the sentence means this work.")
            if differs:
                year_differs.setdefault(label, (differs, c.id))
                out.append("  - **Year differs**: the reference list has %s.%s" % (differs, (
                    " Checked against that work; if the text means another work by the same author, that one is missing "
                    "from the list." if entry else " Several works by this author: fix the year to show which one.")))
            if entry is None and not src:
                if not differs:
                    no_entry[label] = c.id
                continue
            if not src:
                why = " (%s)" % how if how else ""
                out.append("  - Source file: **none found**%s" % why)
                link = link_for(entry, label, links)
                if link:
                    out.append("  - Link: %s" % link)
                key = entry.text if entry else label
                missing_files.setdefault(key, []).append(c.id)
                if link:
                    missing_links.setdefault(key, link)
                continue
            out.append("  - Source file: `%s` (%s)" % (src.name, how))
            out += source_checks(c, src, top)
        out.append("")

    head = ["# Claim audit evidence", "",
            "Citations: %s. %d cited sentences, %d source files read." % ("numbered" if numbered else "author-date", len(claims), len(sources)),
            ""]
    if previous is not None:
        same = sum(1 for m in match.values() if m[1] == "same")
        head += ["## Compared with the previous audit", "",
                 "Cited sentences: %d the same, %d revised, %d new. Each claim below says which claim it was." % (
                     same, len(match) - same, len(claims) - len(match)), ""]
        if gone:
            head += ["Gone from the draft (removed, or rewritten past matching): " + ", ".join(pid for pid, _ in gone), ""]
            head += ["- %s: %s" % (pid, trim(s, 200)) for pid, s in gone] + [""]
    if problems:
        head += ["## Source files that could not be read", ""] + ["- `%s`: %s" % p for p in problems] + [""]
    blank = [src for src in sources if src.blank_pages]
    if blank:
        head += ["## Source files with pages that have no text (scanned, or pictures)", ""]
        head += ["- `%s`: %s" % (src.name, page_list(src.blank_pages)) for src in blank] + [""]
    if missing_files:
        head += ["## Cited sources with no file (their claims cannot be checked yet)", ""]
        head += ["- %s (claims %s)%s" % (trim(ref, 140), ", ".join(ids[:8]) + (" ..." if len(ids) > 8 else ""),
                                         " · link: %s" % missing_links[ref] if ref in missing_links else "")
                 for ref, ids in missing_files.items()] + [""]
    if no_entry:
        head += ["## Cited in the text but not in the reference list", ""]
        head += ["- %s (first in %s)" % (label, cid) for label, cid in no_entry.items()] + [""]
    if year_differs:
        head += ["## Year differs from the reference list", ""]
        head += ["- %s: the list has %s (first in %s)" % (label, listed, cid) for label, (listed, cid) in year_differs.items()] + [""]
    if unused:
        head += ["## In the reference list but never cited in the draft", "",
                 "Searched the whole draft. If the draft is one chapter of a thesis, these may be cited in another chapter.", ""]
        head += ["- %s" % trim(e.text, 160) for e in unused] + [""]
    if named:
        head += ["## In the reference list, and the author is named in the draft without a citation the script reads", "",
                 "Not listed as never cited. Read each sentence: if it cites the reference (\"As Ramos observed in a study "
                 "of three schools\"), the reference is used, though the sentence lacks the year; if it means someone else, "
                 "the reference is never cited.", ""]
        for e, where in named:
            head.append("- %s" % trim(e.text, 160))
            head += ["  - %s: %s" % (loc, trim(sentence, 200)) for loc, sentence in where[:3]]
        head.append("")
    if uncited:
        head += ["## Sentences that may need a citation (no citation, but they report what research or data says)", ""]
        head += ["- %s: %s" % (loc, trim(s, 200)) for loc, s in uncited[:40]] + [""]
    head += ["## Claims", ""]
    return head + out, len(missing_files), len(no_entry), len(year_differs), len(unused)


def check_sentence(args):
    """One sentence against one source file, or every file in a folder: no citation lookup."""
    if os.path.isdir(args.sources):
        sources, problems = load_sources(args.sources, args.cache)
    else:
        src, problem = load_source(args.sources, args.cache)
        sources, problems = ([src], []) if src else ([], [(os.path.basename(args.sources), problem)])
    claim = Claim("A1", "given sentence", args.sentence)
    out = ["# Claim check evidence", "", "> %s" % args.sentence, ""]
    out += ["- `%s`: %s" % p for p in problems]
    if claim.secondary:
        out.append("- **Secondary citation** (\"as cited in\"): the file can show only what the citing source says.")
    for src in sources:
        out.append("- Source file: `%s`" % src.name)
        out += source_checks(claim, src, max(args.top, 3))
    if not sources:
        out.append("No readable source. Check the path, or that the PDF has a text layer.")
    text = "\n".join(out) + "\n"
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print("wrote %s" % args.out)
    else:
        sys.stdout.write(text)
    return 0 if sources else 1


def main(argv):
    ap = argparse.ArgumentParser(prog="claims.py", description="Gather evidence for every cited sentence in a draft.")
    ap.add_argument("draft", nargs="?", help="the draft as .md or .txt, or the folder extract.py --split wrote")
    ap.add_argument("--sources", required=True, help="folder of the cited sources (.pdf, .docx, .md, .txt, .html), "
                    "or one source file with --sentence")
    ap.add_argument("--sentence", help="check this one sentence against the source(s) instead of a whole draft")
    ap.add_argument("-o", "--out", help="write the evidence here instead of the screen")
    ap.add_argument("--refs", help="a file holding only the reference list, if the script cannot find it")
    ap.add_argument("--map", help="a sources map: lines like 'Santos 2019 = santos.pdf' or 'Santos 2019 = https://doi.org/...'")
    ap.add_argument("--part", help="with a split folder: audit only the parts whose file name contains this")
    ap.add_argument("--top", type=int, default=2, help="passages to show per citation (default 2)")
    ap.add_argument("--cache", help="also save each converted source as Markdown in this folder")
    ap.add_argument("--previous", help="the evidence file of an earlier audit of this draft: each claim then says "
                    "which claim it was, so a re-audit can tell what was fixed")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if args.sentence:
        return check_sentence(args)
    if not args.draft:
        sys.exit("Give the draft, or one sentence with --sentence.")
    if not os.path.isdir(args.sources):
        sys.exit("%s is not a folder. Put the cited sources (PDF, Word, web pages saved as .html) in one folder." % args.sources)
    body, ref_lines = read_draft(args.draft, args.part)
    if args.refs:
        with open(args.refs, encoding="utf-8-sig") as f:
            ref_lines = f.read().replace("\r\n", "\n").split("\n")
    entries, numbered = refs.entries(ref_lines)
    if not entries:
        sys.exit("No reference list found: no References, Bibliography or Sanggunian heading, or nothing under it. Give it with --refs <file>.")
    sources, problems = load_sources(args.sources, args.cache)
    manual, links = read_map(args.map, sources) if args.map else ({}, {})
    claims, uncited = find_claims(body, entries, numbered)
    # Never-cited references: search the whole draft, not only the part being audited.
    whole_body = read_draft(args.draft)[0] if args.part else body
    whole = find_claims(whole_body, entries, numbered)[0] if args.part else claims
    unused = never_cited(entries, whole)
    named = named_in_draft(unused, whole_body, whole)
    unused = [e for e in unused if all(e is not n for n, _ in named)]
    previous = None
    if args.previous:
        if not os.path.isfile(args.previous):
            sys.exit("%s: no such evidence file. Give the evidence file of the earlier audit." % args.previous)
        previous = read_previous(args.previous)
    lines, n_missing, n_unlisted, n_year, n_unused = write_evidence(
        claims, uncited, sources, problems, manual, args.top, numbered, links, previous, unused, named)
    text = "\n".join(lines).rstrip() + "\n"
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print("wrote %s: %d cited sentences, %d source files read, %d cited sources with no file, "
              "%d citations not in the references, %d with a year that differs, %d references never cited, "
              "%s%d sentences that may need a citation."
              % (args.out, len(claims), len(sources), n_missing, n_unlisted, n_year, n_unused,
                 "%d whose author is named without a citation it reads, " % len(named) if named else "", len(uncited)))
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
