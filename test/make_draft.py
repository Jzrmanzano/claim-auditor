#!/usr/bin/env python3
"""Write the sample chapter as a Word draft for the annotate.py tests, or inspect a commented copy.

Usage: python3 make_draft.py <out.docx> [--plain]
       python3 make_draft.py --inspect <file.docx>     prints JSON: comments, the text each covers, problems

The draft has what real ones have: sentences split across runs with their own formatting, an "&"
written as an entity, a tab inside a run, a synthesis-matrix table, citations inside Zotero-style
fields, a comment by an adviser, and a reference that is never cited. --plain writes one paragraph
and a reference list, with no relationships part and no comments, like a file from a simple tool.
Standard library only.
"""
import json
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = ('xmlns:w="%s" xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" '
      'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" mc:Ignorable="w14"' % W)
TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
%s</Types>"""
COMMENTS_TYPE = ('<Override PartName="/word/comments.xml" '
                 'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"/>\n')
PACKAGE_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""
DOCUMENT_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="comments.xml"/>
</Relationships>"""
ADVISER_COMMENT = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:comments %s><w:comment w:id="0" w:author="Adviser" w:date="2026-12-01T08:00:00Z" w:initials="AD"><w:p>
<w:r><w:annotationRef/></w:r><w:r><w:t>Add a short introduction to the chapter.</w:t></w:r></w:p></w:comment></w:comments>""" % NS


def esc(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def run(text, fmt=""):
    rpr = "<w:rPr>%s</w:rPr>" % "".join("<w:%s/>" % f for f in fmt) if fmt else ""
    space = ' xml:space="preserve"' if text != text.strip() else ""
    return "<w:r>%s<w:t%s>%s</w:t></w:r>" % (rpr, space, esc(text))


def para(*runs, level=None):
    ppr = '<w:pPr><w:outlineLvl w:val="%d"/></w:pPr>' % level if level is not None else ""
    return '<w:p w14:paraId="1A2B3C4D">%s%s</w:p>' % (ppr, "".join(r if r.startswith("<") else run(r) for r in runs))


def field(code, result):
    """A Zotero-style citation: a complex field whose result is the citation text."""
    return ('<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> %s </w:instrText></w:r>'
            '<w:r><w:fldChar w:fldCharType="separate"/></w:r>%s<w:r><w:fldChar w:fldCharType="end"/></w:r>'
            % (esc(code), run(result)))


def table(rows):
    def cell(text):
        return "<w:tc><w:tcPr><w:tcW w:w=\"3000\" w:type=\"dxa\"/></w:tcPr>%s</w:tc>" % para(text)
    return "<w:tbl><w:tblPr><w:tblW w:w=\"0\" w:type=\"auto\"/></w:tblPr>%s</w:tbl>" % "".join(
        "<w:tr>%s</w:tr>" % "".join(cell(c) for c in r) for r in rows)


REFERENCES = [
    "Department of Education. (2022). DepEd Order No. 3, s. 2022: Guidelines on digital school records. DepEd.",
    "Garcia, M. (2020). Problems of manual enrollment in a state college. Ilocos Journal of Education, 5(1), 1-10.",
    "Lim, R., Ramos, P., & Villanueva, J. (2018). Design and evaluation of an online enrollment system for a state university. Journal of Philippine Computing, 3(2), 21-30.",
    "Mendoza, L. (2020). Technology acceptance among Filipino college students. Asian Journal of Information Systems, 8(1), 44-59.",
    "Ramos, P. (2016). Paper-based records in Philippine schools. Ilocos Journal of Education, 1(1), 5-9.",
    "Reyes, A., & Cruz, B. (2021). Student preferences for online services in state universities. Philippine Journal of Higher Education, 12(2), 33-48.",
    "Santos, J. (2019). Effects of online enrollment on student waiting time. Northern Luzon Research Journal, 7(1), 15-27.",
]


def body():
    title = ('<w:p><w:pPr><w:outlineLvl w:val="0"/></w:pPr><w:commentRangeStart w:id="0"/>%s<w:commentRangeEnd w:id="0"/>'
             '<w:r><w:commentReference w:id="0"/></w:r></w:p>' % run("Chapter 2: Review of Related Literature"))
    refs = []
    for r in REFERENCES:
        m = re.match(r"(.*?\(\d{4}\)\. [^.]*\. )(.*)$", r)  # the journal in italics
        refs.append(para(m.group(1), run(m.group(2), "i")) if m else para(r))
    return "".join([
        title,
        para("2.1 Online Enrollment Systems", level=1),
        para(field('ADDIN ZOTERO_ITEM CSL_CITATION {"citationID":"x0"}', "Santos (2019)"), " ", run("proved", "b"),
             " that online enrollment systems reduce student waiting time in every state university in the Philippines. "
             "In a survey of four campuses, Reyes and Cruz (2021) found that 72% of students preferred online enrollment "
             "over manual enrollment. Garcia (2020) described manual enrollment as ",
             "\"a slow and frustrating process for both students and registrar staff\" (p. 4)."),
        para("Lim et al. (2018) reported that the system cut the average processing time from 45 minutes to 12 minutes "
             "per student. Perceived usefulness ", run("strongly", "i"), " predicts whether users adopt a new system ",
             field('ADDIN ZOTERO_ITEM CSL_CITATION {"citationID":"x1"}', "(Davis, 1989, as cited in Mendoza, 2020)"),
             ". The Department of Education (DepEd, 2022) requires all schools to keep enrollment records in digital form. "
             "Online systems also reduce paper use by half (Tan, 2017)."),
        para("<w:r><w:t>Studies show</w:t><w:tab/><w:t>that most Filipino students own a smartphone.</w:t></w:r>",
             " Distance also matters, as students who lived far from campus were the most likely to prefer online "
             "enrollment because it saved them travel costs (Reyes & Cruz, 2021)."),
        para("Table 2.1 Synthesis of studies"),
        table([["Author", "Year", "Finding"],
               ["Lim et al.", "2018", "The online system cut processing time from 45 minutes to 12 minutes per student."]]),
        para("References", level=1),
    ] + refs)


def document(content):
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:document %s><w:body>%s'
            '<w:sectPr><w:pgSz w:w="12240" w:h="15840"/></w:sectPr></w:body></w:document>' % (NS, content))


def write(path, plain=False):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        if plain:
            z.writestr("[Content_Types].xml", TYPES % "")
            z.writestr("_rels/.rels", PACKAGE_RELS)
            z.writestr("word/document.xml", document("".join([
                para("Chapter 1", level=0),
                # The citation field is the last thing in the paragraph: no full stop after it.
                para("Online enrollment shortens waiting time in every state university ",
                     field('ADDIN ZOTERO_ITEM CSL_CITATION {"citationID":"x2"}', "(Santos, 2019)")),
                para("References", level=0),
                para(REFERENCES[-1])])))
            return
        z.writestr("[Content_Types].xml", TYPES % COMMENTS_TYPE)
        z.writestr("_rels/.rels", PACKAGE_RELS)
        z.writestr("word/document.xml", document(body()))
        z.writestr("word/_rels/document.xml.rels", DOCUMENT_RELS)
        z.writestr("word/comments.xml", ADVISER_COMMENT)


def inspect(path):
    """Every part must parse. For each comment: its author, its text, and the draft text it covers."""
    problems = []
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        for name in names:
            if name.endswith((".xml", ".rels")):
                try:
                    ET.fromstring(z.read(name))
                except ET.ParseError as e:
                    problems.append("%s does not parse: %s" % (name, e))
        doc_xml = z.read("word/document.xml").decode("utf-8")
        doc = ET.fromstring(doc_xml)
        rels = z.read("word/_rels/document.xml.rels").decode("utf-8") if "word/_rels/document.xml.rels" in names else ""
        types = z.read("[Content_Types].xml").decode("utf-8")
        comments = ET.fromstring(z.read("word/comments.xml")) if "word/comments.xml" in names else None
    root = re.search(r"<w:document\b[^>]*>", doc_xml).group(0)
    ignorable = re.search(r'mc:Ignorable="([^"]*)"', root)
    for prefix in (ignorable.group(1).split() if ignorable else []):
        if "xmlns:%s=" % prefix not in root:  # Word refuses a file whose ignorable prefix is not declared
            problems.append("document.xml lists %s as ignorable but does not declare it" % prefix)
    if comments is not None and "relationships/comments" not in rels:
        problems.append("no relationship to comments.xml")
    if comments is not None and "/word/comments.xml" not in types:
        problems.append("no content type for comments.xml")
    q = lambda n: "{%s}%s" % (W, n)  # noqa: E731
    covered, open_ids, counts = {}, set(), {}
    for el in doc.iter():
        if el.tag == q("commentRangeStart"):
            open_ids.add(el.get(q("id")))
            covered.setdefault(el.get(q("id")), "")
        elif el.tag == q("commentRangeEnd"):
            open_ids.discard(el.get(q("id")))
        elif el.tag in (q("t"), q("tab")):
            for i in open_ids:
                covered[i] += (el.text or "") if el.tag == q("t") else " "
        elif el.tag == q("p"):
            for i in open_ids:
                covered[i] += " "
        if el.tag in (q("commentRangeStart"), q("commentRangeEnd"), q("commentReference")):
            key = (el.get(q("id")), el.tag.split("}")[1])
            counts[key] = counts.get(key, 0) + 1
        if el.tag == q("t") and (el.text or "") != (el.text or "").strip() and \
                el.get("{http://www.w3.org/XML/1998/namespace}space") != "preserve":
            problems.append("text with a space at its edge and no xml:space=\"preserve\": %r" % el.text)
    out = []
    for c in (comments.findall(q("comment")) if comments is not None else []):
        cid = c.get(q("id"))
        for kind in ("commentRangeStart", "commentRangeEnd", "commentReference"):
            if counts.get((cid, kind)) != 1:
                problems.append("comment %s has %s %s marks" % (cid, counts.get((cid, kind), 0), kind))
        paragraphs = ["".join(t.text or "" for t in p.iter(q("t"))) for p in c.findall(q("p"))]
        out.append({"id": cid, "author": c.get(q("author")), "text": paragraphs,
                    "covers": re.sub(r"\s+", " ", covered.get(cid, "")).strip()})
    return {"comments": out, "problems": problems}


if __name__ == "__main__":
    if sys.argv[1] == "--inspect":
        sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps(inspect(sys.argv[2]), ensure_ascii=False, indent=1))
    else:
        write(sys.argv[1], plain="--plain" in sys.argv)
