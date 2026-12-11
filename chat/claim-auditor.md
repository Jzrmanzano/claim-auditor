# Claim Auditor: full instructions for chat apps

<!-- Generated from skills/claim-auditor/SKILL.md by `npx claim-auditor chat`. Do not edit by hand. -->

Use this file in ChatGPT, Gemini, Claude.ai or any chat app that cannot load SKILL.md folders: add it to a
Project (or a Gemini skill, on its own: Gemini will not use a skill that contains `.py` files). Attach
`claims.py`, `refs.py`, `extract.py` and `annotate.py` in the chat where you audit, with the draft and the sources.

## Chat apps

There is no project folder: wherever the instructions say `.audit/<file>`, give the user that file to download
(or one code block if you cannot create files), and give the commented Word copy as a download too.
`<this skill's folder>/scripts/<name>.py` means the attached `<name>.py`; keep `claims.py` and `refs.py` in the
same folder when you run them. Put the attached sources in one folder first (unzip a .zip). `templates/report.md`
means the appendix at the end of this file. Without a Python tool, follow the "Without Python" steps.

> **When to use:** Claim Auditor checks whether cited sources actually say what a thesis, capstone, research paper or literature review says they say. Use this whenever the user wants their citations, references, related literature (RRL) or factual claims checked against the sources, asks "does my source really say this?", wants to catch misquotes, wrong figures, overstated findings or copied wording before an adviser or panel does, or runs /audit or /audit-claim. Puts the feedback as comments in a copy of a Word draft. Works from a folder of the student's own source files (PDF, Word, text, saved web pages), and asks before it looks up cited sources they have no file for; no Zotero or API key. Not for formatting references (APA style), grammar, or finding new sources.

## Claim Auditor

A citation can be real and correctly formatted and still be wrong, because the source does not say what the sentence claims. Advisers and panels catch this by opening the source. This skill opens it first, for every cited sentence, and shows the evidence with page numbers.

### Inputs
- **The draft**: a chapter, the whole thesis or a paper, as `.docx`, `.pdf`, `.md` or `.txt`, with its reference list.
- **The sources**: one folder with the files the draft cites (PDF, Word, `.txt`, `.md`, or a web page saved as `.html`). File names do not matter, but `santos-2019.pdf` matches fastest. Do not stop if some are missing: claims without a file are listed as `UNCHECKED`.
- **Links** (optional), for sources the student has no file for. A URL or DOI in a reference entry is found by the script. The student can add others in a text file next to the draft, not inside the sources folder, one per line: `Santos 2019 = https://doi.org/10.1234/abcd`. Pass it with `--map`; the same file can also map files (`Santos 2019 = scan-003.pdf`).

Work files go in `.audit/` in the student's project.

**Find Python before step 1.** Run `python3 --version`; if it fails, `py -3 --version`; if that fails, `python --version`. Use the first that prints `Python 3` in place of `python3` in every command below. On Windows, `python3` often answers "Python was not found" (a Microsoft Store shortcut) even when Python is installed, and `py -3` works: never conclude that Python is missing from `python3` alone. Only when all three fail, follow the without-Python step below.

### Ask first
Settle what you need before you run anything, as a careful assistant would. Ask only what the request and the folder do not already answer: look for the draft and a `sources/` folder yourself first, and do not ask about something you can find. Ask all of a round's questions at once: with your question tool if you have one (in Claude Code, AskUserQuestion), recommended option first; otherwise in one short message, numbered, each with its default, and stop there until the answer comes. If the request says not to ask, or no one can answer (a scheduled or automated run), use the defaults and say which ones you used. Tell that no one can answer only from the request or the run itself, never from having no question tool.

**Before running:**
1. **Which part** (only for a whole thesis, when the request does not say): the whole draft, or one chapter. Ask it as one of the numbered questions, however short the thesis, rather than assuming an answer. Default: Chapter 2 (related literature), which holds most citations.
2. **Where the sources are** (only when there is no sources folder and none was given):
   - "I'll put my source files in `sources/`" (recommended: wait for them)
   - "I have links to them" (a links file, or pasted links)
   - "Search the web for them" (offer only if you can fetch web pages)
   - "Go ahead without them": say that every claim will then be `UNCHECKED`, and only the reference list is checked.

**After step 2 of the procedure**, if some cited sources have no file and you can fetch web pages:

3. **Look for the missing sources online?** Name them: "N of the M sources Chapter 2 cites have no file: Santos (2019), DepEd (2022), ...". Options:
   - "Yes, look for all of them"
   - "Only the ones with a link" (in the references or the links file)
   - "No, list them as UNCHECKED" (the default when no one can answer)

   Say what a search involves: only each reference's title, authors and year are searched, never the draft's text; paywalled papers stay `UNCHECKED`; and every copy found is saved in `sources/`, with its link, and checked to be the cited work before it is used.

Never search the web for sources before the student says yes. If a student asked for the web search in the request itself, that counts as yes.

### Procedure
1. **Convert the draft** if it is `.docx` or `.pdf` (PDFs need `pypdf`; if it is missing, ask before running `python3 -m pip install pypdf`):
   ```
   python3 <this skill's folder>/scripts/extract.py draft.docx -o .audit/draft.md --split .audit/draft
   ```
2. **Gather the evidence** with the script. It finds every cited sentence (and every row of a table that cites a source, such as a synthesis matrix, as one claim, and a sentence that names a listed author and gives the year, "In a 2016 study, Ramos found"), matches each citation to its reference entry and source file, checks direct quotes and figures word for word and against the page the citation gives, flags copied wording, lists references the draft never cites, and pulls the closest passages with page numbers:
   ```
   python3 <this skill's folder>/scripts/claims.py .audit/draft.md --sources sources -o .audit/evidence.md --cache .audit/sources
   ```
   - For a long thesis, audit one chapter at a time: pass the split folder and `--part 03` (a file-name fragment from `.audit/draft/index.md`), and write `.audit/evidence-ch2.md`.
   - A file is matched only if it names one of the authors (in the file name or near the top), never on a similar title alone. When the evidence says a file "has a similar title but does not name the author", open it: if it is the cited work, add the map line the evidence gives. Never judge a claim against a file that is not the cited work.
   - If the script matched a citation to the wrong file, or found none for a file that is there, write a sources map (`Santos 2019 = santos-enrollment.pdf`, `[12] = paper.pdf`, one per line) and rerun with `--map .audit/sources-map.txt`. Copy the student's links file into the same map.
   - The evidence lists each cited source with no file, with its link when there is one. If there are any, ask question 3 now.
   - A scanned PDF, with no text for the script to read, is listed under "Source files that could not be read". If you can see a PDF's pages (in Claude Code, Read shows them), transcribe it: see **Scanned sources** below. If you cannot, its claims are `UNCHECKED`: tell the student to find a copy with text, or run OCR on it.
   - **Auditing again after revisions**: keep the earlier files and number the new ones (`evidence-2.md`, `audit-2.md`, then `-3`), and add `--previous` with the last round's evidence file (`--previous .audit/evidence.md`). Each claim then says which claim it was: the same sentence, revised (with the old wording), or new; claims gone from the draft are listed at the top.
   - Without Python (all three commands failed): read the draft and each source yourself and follow the same steps. Say at the top of the report and in your reply that quotes and figures were checked by eye and copied wording was not checked, and that installing Python 3 gives the full check and the comments in a copy of the Word draft.
3. **Get the sources from the web**, only if the student said yes to question 3: see **Sources from the web** below. Transcribe scanned sources: see **Scanned sources**. Then run step 2 again so the new files are matched.
4. **Judge every claim** in the evidence file, one sentence against one source at a time, using the verdicts below. The passages are the closest by word overlap, not always the right ones: before you give `NOT-FOUND` or `MISREPRESENTED`, search the converted source in `.audit/sources/` for the claim's key terms and figures (Grep, not a full read). Judge from the source text only.
   - When the evidence says the sentence and the source are in different languages (a Filipino draft citing an English paper), the passages are found through a short Filipino-English word list and can still miss: search the source for the key terms in the source's language, and for the figures, before you judge.
   - A claim the evidence marks as cited by the author's name and the year in the sentence is judged like any other: APA allows that form. If the sentence plainly means another person or another work, say so in its row.
   - When it lists pages of the source with no text, the claim may be on one of them: look at those pages in the PDF before you give `NOT-FOUND`.
   - **References never cited**: the evidence lists them, and apart from them each reference whose author the draft names without a citation the script reads, with the sentence. Read those sentences: a reference one cites ("As Ramos observed in a study of three schools") is used, so do not report it as never cited, though the sentence should give the year; one whose sentences mean someone else is never cited. If the draft is one chapter, say the never-cited ones may be cited in another chapter.
   - In a re-audit, a claim with the same sentence that cites the same source file as before keeps its earlier verdict: copy it from the previous report and mark it carried over. Judge revised and new claims, and any claim whose source file is new or changed.
5. **Write the report** to `.audit/audit.md` (in a re-audit, `audit-2.md`) from `templates/report.md` (in this skill's folder). Keep the template's headings and the columns of **All claims**, in English, even when you write the rest in Filipino: step 6 reads them. In a re-audit, fill in **Since the last audit** from the previous report and the evidence's **Previous audit** lines: fixed (flagged before, now `SUPPORTED`, or gone from the draft), still to fix, and new problems, with both IDs ("A4, was A3").
6. **Comment the Word draft**, if the draft is a `.docx`: put the report into a copy of it as Word comments, so the student sees each problem on its sentence. Give the report and the evidence file of this audit:
   ```
   python3 <this skill's folder>/scripts/annotate.py draft.docx --report .audit/audit.md --evidence .audit/evidence.md
   ```
   - It comments on each claim that is not `SUPPORTED` or has a flag (verdict, citation, source evidence with its page, and fix, from **Fix first** when the claim is there, else from **All claims**), on each sentence that may need a citation, and on each reference never cited. It writes `draft-audit.docx` next to the draft (with `audit-2.md`, `draft-audit-2.docx`) and never changes the draft.
   - It lists any sentence it could not find in the Word file (one in a footnote or a text box, or edited after the audit): name those in your reply.
   - A `.pdf` or `.md` draft gets no comments; the report is the whole output.
7. **Reply** with the counts by verdict, then the **Fix first** list (at most 10), each with the claim ID, the locator, the verdict, a short piece of source evidence with its page, and what to change. Point to the report, and to the commented Word copy if there is one, for the rest.

### Sources from the web
For each source with no file that the student agreed to look for:
1. **Find it**: the link from the evidence (the links file or the reference entry) first, then its DOI, then a search for the exact title with the first author's surname. Search only the reference's title, authors and year.
2. **Check it is the cited work** before you use it: the authors, year and title must match the reference entry (capitalization and a subtitle may differ). A preprint, conference version or thesis version of a cited journal article is a different version: use it only if the student agrees, and say which version you used.
3. **Save it** in the sources folder. A PDF: save the PDF itself (the script reads its page numbers). A web page: save the readable text as `sources/<author>-<year>.md`, starting with the title, the authors and the year, then `Fetched from <URL> on <YYYY-MM-DD>`.
4. **Only the abstract is open**: save it as `sources/<author>-<year>-abstract.md`. Judge only what the abstract states; a claim it does not cover stays `UNCHECKED` (abstract only), never `NOT-FOUND`.
5. **Report** under **Sources added during the audit**: each source you saved (link, full text or abstract only, version), each you could not find or open, and each whose published details differ from the reference entry (another year, title, journal or author list), with the fix for the entry. A source you could not find is not proof that it does not exist, but tell the student to check it: an invented or garbled reference is something a panel can catch.

### Scanned sources
A scanned PDF has pictures of pages and no text. If you can see a PDF's pages:
1. **Check what it is**: look at the first pages. Transcribe it only if it is a work the draft cites.
2. **Choose the pages**: all of it if it is short (up to about 30 pages). For a longer scan, the pages the draft cites ("p. 45") and the abstract, results and conclusion; if the citations give no pages, ask the student which ones.
3. **Transcribe** into `sources/<author>-<year>-transcribed.md`: the title, the authors and the year first, then `Transcribed from <file> (a scan) on <YYYY-MM-DD>`, then each page under a line `[p. <printed page> · PDF page <n>]`. Copy the words exactly, errors included; write `[unreadable]` for a word you cannot read. Never summarize or fill a gap.
4. **Report** each one under **Sources added during the audit**, and tell the student that quotes and figures from it were checked against your transcription, so they should check those against the scan.

### Verdicts
| Verdict | Meaning |
|---|---|
| `SUPPORTED` | The source says this, at this strength. |
| `PARTIAL` | The source supports part of it. A scope, condition, group or caveat in the source is missing from the sentence, or part of the sentence is not in the source. |
| `OVERSTATED` | Stronger than the source: "proved" where it says "suggests", a cause where it shows a relationship, "all" or "every" where it studied one site or group, "most" from a minority. |
| `MISREPRESENTED` | The source says something different or the opposite, a figure differs, or the finding belongs to someone else (another study the source only cites). |
| `QUOTE-MISMATCH` | The words in quotation marks are not in the source word for word, or are on a different page than the one cited. An ellipsis or words in square brackets ("[sic]", "[T]he") are not a mismatch: the script checks the words around them, in order. The evidence marks a quote found on another page: **not on the cited page**. |
| `NOT-FOUND` | The source was read and searched, and does not say this. The claim may still be true: it needs a source that says it. |
| `UNCHECKED` | No file, an unreadable file (a scan you could not transcribe), an unreachable web page, or only an abstract that does not cover the claim. Not a judgment: list it under **Sources to get**. |
| `NOT-IN-REFERENCES` | Cited in the text, missing from the reference list. |

When two verdicts seem to fit:
- **`OVERSTATED`, not `MISREPRESENTED`**, for a sentence that widens what the source studied ("every", "all", "regardless of", "always"), even when the source warns against widening it. Example: the source covers one province in two years of good weather and says yields may differ in drought years; "in every province regardless of the weather" is `OVERSTATED`.
- **`NOT-FOUND`, not `MISREPRESENTED`**, for a sentence that credits the source with a finding or recommendation it does not make, when the source is silent on it. Example: the source recommends explaining how reliable forecasts are and never mentions text messages; "Reyes recommended sending forecasts by text message" is `NOT-FOUND`, and the fix names what Reyes did recommend. It is `MISREPRESENTED` only when the source states something that conflicts with the sentence: the opposite result, another figure, or someone else's finding.

Add these flags to any verdict when they apply:
- `SECONDARY`: an "as cited in" (or "na sinipi sa", "binanggit ni") citation. You can only check that the citing source says it. Tell the student that panels often ask for the original, and to read and cite it if they can get it.
- `WRONG-YEAR`: the year in the text differs from the reference list ("Santos (2018)", but the list has Santos (2019)). The script checks the claim against the listed work. Tell the student to fix whichever year is wrong. If that file does not say it, the text may mean another work by the same author that is missing from the list: say so, rather than calling it `NOT-FOUND`.
- `COPIED`: the script found a long run of the source's words without quotation marks (**Copied wording** in the evidence). Give it whenever the evidence shows one, with any verdict, `SUPPORTED` included, and for a source you transcribed too. Even with a citation, many schools treat this as plagiarism: the student should quote it or rewrite it in their own words.

**Fix first** order: `MISREPRESENTED`, `QUOTE-MISMATCH`, `NOT-IN-REFERENCES`, `WRONG-YEAR`, `COPIED`, `OVERSTATED`, `NOT-FOUND`, `PARTIAL`. Within a verdict, claims the conclusion or the statement of the problem rely on come first.

### One sentence
For `/audit-claim` or "does this source say X?": check one sentence against one file (or every file in a folder) without a draft:
```
python3 <this skill's folder>/scripts/claims.py --sentence "<the sentence>" --sources <file or folder>
```
Give the verdict, the evidence with its page, and the fix. Do not write a report file.

### Rules
- **Never judge from memory.** What you know about a famous paper is not evidence: only the student's file is. If the file does not say it, the verdict is `NOT-FOUND`, however well known the finding is.
- **Search the web only with the student's yes** (question 3), and only for the cited sources with no file. A page you found is evidence only after you saved it and checked it is the cited work.
- **Never invent a source**, and never suggest a citation from memory. You may point to another file in the student's sources folder that does say it, with its page.
- **Do not rewrite the student's sentences** by default. Say what to change ("use 'suggests'; name the one campus"). If the student asks for a revised sentence, build it only from the source text and keep it in their style. Never rewrite to hide copied wording without telling them why.
- Cite evidence as the source's page or section, with a short quote under 15 words.
- A figure that is right but rounded differently ("about 62%" for 61.8%) is `SUPPORTED`. A changed figure is `MISREPRESENTED`. A figure computed from the source (a difference, a total) is `SUPPORTED` only if the arithmetic holds: check it. A figure on another page than the one cited keeps the verdict its wording earns: give the right page in the fix.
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

## Since the last audit

Only in a re-audit (`audit-2.md` and later). Leave this section out otherwise.

- Fixed: <n>. A4 (was A3): MISREPRESENTED → SUPPORTED. A7 (was A9): gone from the draft.
- Still to fix: <n>. A12 (was A11): OVERSTATED, unchanged.
- New problems: <n>. A15 (new): NOT-FOUND.
- Carried over: <n> claims with the same sentence and source keep their earlier verdicts.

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

## Sources added during the audit

Only for sources found on the web (with the student's yes) or transcribed from a scan. Leave this section out otherwise.

- Saved: <reference> from <link> (full text / abstract only; version) as `sources/<file>`
- Not found or not open: <reference> (claims A6)
- Published details differ: <reference> is <what the published record shows>; fix the entry
- Transcribed from a scan: <file> as `sources/<file>` (pages <n>–<n>). Check quotes and figures from it against the scan.

## Reference list problems

- Cited but not in the references: <citation> (first in A7)
- Year differs: <citation> in the text, <author (year)> in the references (first in A3)
- Never cited in the draft: <reference entry>

## Sentences that may need a citation

- <locator>: <sentence>
````
