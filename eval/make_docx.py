#!/usr/bin/env python3
"""Build a Word draft from an eval case's draft.md, for the cases that test a .docx draft.

Usage: python3 eval/make_docx.py <draft.md> <out.docx>

Headings (#, ##) become Word headings by outline level, each paragraph one Word paragraph, and
*italics* and **bold** become formatted runs. Page markers ("[p. 12 · PDF page 20]") are left out:
a Word file has no printed pages. Standard library only, so the eval can build it on every run.
"""
import re
import sys
import zipfile

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
</Types>"""
RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""
DOC_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""
STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="%s">
<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman"/><w:sz w:val="24"/></w:rPr></w:rPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:pPr><w:spacing w:after="160" w:line="480" w:lineRule="auto"/></w:pPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:pPr><w:jc w:val="center"/><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:pPr><w:outlineLvl w:val="1"/></w:pPr><w:rPr><w:b/></w:rPr></w:style>
</w:styles>""" % W
MARKER = re.compile(r"^\[(?:p\. \S+ · )?PDF page \d+\]$")


def esc(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def runs(text):
    out = []
    for m in re.finditer(r"\*\*(.+?)\*\*|\*(.+?)\*|([^*]+)", text):
        piece, fmt = (m.group(1), "<w:b/>") if m.group(1) else (m.group(2), "<w:i/>") if m.group(2) else (m.group(3), "")
        rpr = "<w:rPr>%s</w:rPr>" % fmt if fmt else ""
        out.append('<w:r>%s<w:t xml:space="preserve">%s</w:t></w:r>' % (rpr, esc(piece)))
    return "".join(out)


def build(markdown):
    paras, buf = [], []

    def flush():
        if buf:
            paras.append("<w:p>%s</w:p>" % runs(" ".join(buf)))
            buf.clear()

    for line in markdown.replace("\r\n", "\n").split("\n"):
        s = line.strip()
        h = re.match(r"^(#{1,2})\s+(.*)$", s)
        if not s or MARKER.match(s) or h:
            flush()
            if h:
                paras.append('<w:p><w:pPr><w:pStyle w:val="Heading%d"/></w:pPr>%s</w:p>' % (len(h.group(1)), runs(h.group(2))))
            continue
        buf.append(s)
    flush()
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:document xmlns:w="%s"><w:body>%s'
            '<w:sectPr><w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="2160"/>'
            '</w:sectPr></w:body></w:document>' % (W, "".join(paras)))


def main(argv):
    with open(argv[1], encoding="utf-8-sig") as f:
        document = build(f.read())
    with zipfile.ZipFile(argv[2], "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", TYPES)
        z.writestr("_rels/.rels", RELS)
        z.writestr("word/document.xml", document)
        z.writestr("word/_rels/document.xml.rels", DOC_RELS)
        z.writestr("word/styles.xml", STYLES)


if __name__ == "__main__":
    main(sys.argv)
