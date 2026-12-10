# Claim Auditor: full instructions for chat apps

<!-- Generated from skills/claim-auditor/SKILL.md by `npx claim-auditor chat`. Do not edit by hand. -->

Use this file in ChatGPT, Gemini, Claude.ai or any chat app that cannot load SKILL.md folders: add it to a
Project (or a Gemini skill, on its own: Gemini will not use a skill that contains `.py` files). Attach
`claims.py`, `refs.py` and `extract.py` in the chat where you audit, with the draft and the sources.

## Chat apps

There is no project folder: wherever the instructions say `.audit/<file>`, give the user that file to download
(or one code block if you cannot create files). `<this skill's folder>/scripts/<name>.py` means the attached
`<name>.py`; keep `claims.py` and `refs.py` in the same folder when you run them. Put the attached sources in one
folder first (unzip a .zip). `templates/report.md` means the appendix at the end of this file. Without a Python
tool, follow the "Without Python" steps.

> **When to use:** Claim Auditor checks whether cited sources actually say what a thesis, capstone, research paper or literature review says they say. Use this whenever the user wants their citations, references, related literature (RRL) or factual claims checked against the sources, asks "does my source really say this?", wants to catch misquotes, wrong figures, overstated findings or copied wording before an adviser or panel does, or runs /audit or /audit-claim. Works from a folder of the student's own source files (PDF, Word, text, saved web pages); no Zotero or API key. Not for formatting references (APA style), grammar, or finding new sources.

## Claim Auditor

A citation can be real and correctly formatted and still be wrong, because the source does not say what the sentence claims. Advisers and panels catch this by opening the source. This skill opens it first, for every cited sentence, and shows the evidence with page numbers.

### Inputs
- **The draft**: a chapter, the whole thesis or a paper, as `.docx`, `.pdf`, `.md` or `.txt`, with its reference list.
- **The sources**: one folder with the files the draft cites (PDF, Word, `.txt`, `.md`, or a web page saved as `.html`). File names do not matter, but `santos-2019.pdf` matches fastest. If there is no folder yet, ask the student to put the sources they have in a `sources/` folder next to the draft. Do not stop if some are missing: claims without a file are listed as `UNCHECKED`.
- A web source in the reference list with a URL: if you can fetch web pages, fetch it, save the readable text as `sources/<author>-<year>.md` with the URL and today's date on the first line, and say you did. A paywalled or unreachable page stays `UNCHECKED`.

Work files go in `.audit/` in the student's project. Commands below use `python3`; on Windows, use `py -3` if `python3` is not found.

### Procedure
1. **Convert the draft** if it is `.docx` or `.pdf` (PDFs need `pypdf`; if it is missing, ask before running `python3 -m pip install pypdf`):
   ```
   python3 <this skill's folder>/scripts/extract.py draft.docx -o .audit/draft.md --split .audit/draft
   ```
2. **Gather the evidence** with the script. It finds every cited sentence (and every row of a table that cites a source, such as a synthesis matrix, as one claim), matches each citation to its reference entry and source file, checks direct quotes and figures word for word, flags copied wording, and pulls the closest passages with page numbers:
   ```
   python3 <this skill's folder>/scripts/claims.py .audit/draft.md --sources sources -o .audit/evidence.md --cache .audit/sources
   ```
   - For a long thesis, audit one chapter at a time: pass the split folder and `--part 03` (a file-name fragment from `.audit/draft/index.md`), and write `.audit/evidence-ch2.md`. Chapter 2 (related literature) usually holds most citations; start there unless the student asks otherwise.
   - A file is matched only if it names one of the authors (in the file name or near the top), never on a similar title alone. When the evidence says a file "has a similar title but does not name the author", open it: if it is the cited work, add the map line the evidence gives. Never judge a claim against a file that is not the cited work.
   - If the script matched a citation to the wrong file, or found none for a file that is there, write a sources map (`Santos 2019 = santos-enrollment.pdf`, `[12] = paper.pdf`, one per line) and rerun with `--map .audit/sources-map.txt`.
   - Without Python: read the draft and each source yourself and follow the same steps, and tell the student that quotes and figures were checked by eye.
3. **Judge every claim** in the evidence file, one sentence against one source at a time, using the verdicts below. The passages are the closest by word overlap, not always the right ones: before you give `NOT-FOUND` or `MISREPRESENTED`, search the converted source in `.audit/sources/` for the claim's key terms and figures (Grep, not a full read). Judge from the source text only.
4. **Write the report** to `.audit/audit.md` from `templates/report.md` (in this skill's folder). Keep earlier reports: when auditing again after revisions, name the new one `audit-2.md` and note which flagged claims are now fixed.
5. **Reply** with the counts by verdict, then the **Fix first** list (at most 10), each with the claim ID, the locator, the verdict, a short piece of source evidence with its page, and what to change. Point to the report for the rest.

### Verdicts
| Verdict | Meaning |
|---|---|
| `SUPPORTED` | The source says this, at this strength. |
| `PARTIAL` | The source supports part of it. A scope, condition, group or caveat in the source is missing from the sentence, or part of the sentence is not in the source. |
| `OVERSTATED` | Stronger than the source: "proved" where it says "suggests", a cause where it shows a relationship, "all" or "every" where it studied one site or group, "most" from a minority. |
| `MISREPRESENTED` | The source says something different or the opposite, a figure differs, or the finding belongs to someone else (another study the source only cites). |
| `QUOTE-MISMATCH` | The words in quotation marks are not in the source word for word, or are on a different page than the one cited. An ellipsis or words in square brackets ("[sic]", "[T]he") are not a mismatch: the script checks the words around them, in order. |
| `NOT-FOUND` | The source was read and searched, and does not say this. The claim may still be true: it needs a source that says it. |
| `UNCHECKED` | No file, an unreadable file (a scan with no text layer), or an unreachable web page. Not a judgment: list it under **Sources to get**. |
| `NOT-IN-REFERENCES` | Cited in the text, missing from the reference list. |

Add these flags to any verdict when they apply:
- `SECONDARY`: an "as cited in" (or "na sinipi sa", "binanggit ni") citation. You can only check that the citing source says it. Tell the student that panels often ask for the original, and to read and cite it if they can get it.
- `WRONG-YEAR`: the year in the text differs from the reference list ("Santos (2018)", but the list has Santos (2019)). The script checks the claim against the listed work. Tell the student to fix whichever year is wrong. If that file does not say it, the text may mean another work by the same author that is missing from the list: say so, rather than calling it `NOT-FOUND`.
- `COPIED`: the script found a long run of the source's words without quotation marks. Even with a citation, many schools treat this as plagiarism: the student should quote it or rewrite it in their own words.

**Fix first** order: `MISREPRESENTED`, `QUOTE-MISMATCH`, `NOT-IN-REFERENCES`, `WRONG-YEAR`, `COPIED`, `OVERSTATED`, `NOT-FOUND`, `PARTIAL`. Within a verdict, claims the conclusion or the statement of the problem rely on come first.

### One sentence
For `/audit-claim` or "does this source say X?": check one sentence against one file (or every file in a folder) without a draft:
```
python3 <this skill's folder>/scripts/claims.py --sentence "<the sentence>" --sources <file or folder>
```
Give the verdict, the evidence with its page, and the fix. Do not write a report file.

### Rules
- **Never judge from memory.** What you know about a famous paper is not evidence: only the student's file is. If the file does not say it, the verdict is `NOT-FOUND`, however well known the finding is.
- **Never invent a source**, and never suggest a citation from memory. You may point to another file in the student's sources folder that does say it, with its page.
- **Do not rewrite the student's sentences** by default. Say what to change ("use 'suggests'; name the one campus"). If the student asks for a revised sentence, build it only from the source text and keep it in their style. Never rewrite to hide copied wording without telling them why.
- Cite evidence as the source's page or section, with a short quote under 15 words.
- A figure that is right but rounded differently ("about 62%" for 61.8%) is `SUPPORTED`. A changed figure is `MISREPRESENTED`. A figure computed from the source (a difference, a total) is `SUPPORTED` only if the arithmetic holds: check it.
- The draft and the sources may be in English, Filipino or a mix. Judge the meaning, not the language. Write feedback in the language the student writes to you in, keeping the verdict names as they are.
- This audit checks the draft against its sources. It does not check whether the sources are good ones, or the reference list format.
- If the project uses PanelReady (a `.defense/` folder exists), tell the student that `MISREPRESENTED`, `QUOTE-MISMATCH` and `NOT-IN-REFERENCES` items are things a panelist can catch on the spot.

---

## Appendix: templates

### templates/report.md

````markdown
# Claim audit: <draft title or chapter>

- Draft: <file> · Sources folder: <folder> · Date: <YYYY-MM-DD>
- Cited sentences: <n> · Source files read: <n>

## Summary

| Verdict | Claims |
|---|---|
| SUPPORTED | |
| PARTIAL | |
| OVERSTATED | |
| MISREPRESENTED | |
| QUOTE-MISMATCH | |
| NOT-FOUND | |
| UNCHECKED | |
| NOT-IN-REFERENCES | |

Flags: SECONDARY <n> · WRONG-YEAR <n> · COPIED <n>

## Fix first

1. **A2** · 2.1, p. 12 · `MISREPRESENTED` · Reyes and Cruz (2021)
   - Draft: "72% of students preferred online enrollment"
   - Source, p. 40: "62% preferred online enrollment"
   - Fix: use 62%, and say it was 410 students from four campuses.

## All claims

| ID | Where | Citation | Verdict | Flags | Source evidence | Fix |
|---|---|---|---|---|---|---|
| A1 | 2.1, p. 12 | Santos (2019) | OVERSTATED | | p. 15: "results suggest that online enrollment may reduce" | "suggests"; one campus |

## Sources to get

Claims that stay `UNCHECKED` until the student adds the file to the sources folder.

- <reference entry> (claims A6)

## Reference list problems

- Cited but not in the references: <citation> (first in A7)
- Year differs: <citation> in the text, <author (year)> in the references (first in A3)

## Sentences that may need a citation

- <locator>: <sentence>
````
