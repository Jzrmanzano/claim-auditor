# Changelog

## 0.4.2 (2026-12-11)

### Fixed

- **A sentence that cites a work by the author's name and the year was never checked.** "In a 2016 study of three high schools, Ramos observed that the tutors gained confidence" cites Ramos (2016), as APA allows, but it got no claim number: since 0.4.1 the reference was no longer called never cited, yet what the sentence says was not checked against the source, and a Word draft got no comment on it. `claims.py` now makes such a sentence a claim when it names a listed author (as the list writes the name, "Dela Rosa" for "A. Dela Rosa") and gives the year outside a citation, and the evidence says it was cited that way. A co-author named in one of the sentence's citations, a name inside another word ("Long-term"), and two works by the author in that year are not taken for one. A name with no year ("As Ramos observed") is still listed apart, for the agent to read.
- **A reference never cited got no comment in the Word copy when the report added a note after it.** An eval run's report said "Never cited in the draft: Villareal, C. (2018). ... A review. (the draft is one chapter, so it may be cited elsewhere)", and `annotate.py` looked for the note in the reference list too. It now takes the longest start of the entry that starts a paragraph. It also no longer looks for "None found." (an empty section) as a sentence that may need a citation. The eval's `comments` check now also wants a comment on each reference the report lists as never cited.
- **Copied wording found in a transcribed source was dropped from the report.** In the eval's scanned source, the draft copies 15 words of a page unquoted. The evidence said so in all three runs, but two of the reports gave the claim `SUPPORTED` with no `COPIED` flag. The skill now says to give the flag whenever the evidence shows copied wording, with any verdict and for a source the agent transcribed too. The eval now expects the flag there.
- **The agent assumed which part of a whole thesis to check.** Given a whole thesis, it sometimes said "I'll assume you want the whole thesis checked" in place of asking, against the default of Chapter 2. The skill now says to ask it as one of the numbered questions, however short the thesis.

### Changed

- **The eval's ask-first thesis is a whole thesis.** It was 300 words, so the agent fairly audited all of it instead of asking which part. It now has five chapters, front matter and eight references.

## 0.4.1 (2026-12-11)

### Added

- **The eval checks the steps around the verdicts.** Four new cases, with 15 more gold claims (74 in all) and 19 behavior checks: a Word draft whose commented copy must flag the claims its report flags, a scanned PDF to transcribe page by page, a reference cited in a form the script misses, an audit after revisions (`audit-2.md`, **Since the last audit**), and two requests where the agent should ask first: which part and where the sources are, and whether to look for missing sources online, with no web search before a yes. Each run now keeps the files it wrote, the agent's reply and the tools it used, runs without your own MCP servers, and can be capped with `--budget`. See [`eval/README.md`](eval/README.md).

### Fixed

- **A reference cited in an unusual form was reported as never cited.** "In a 2016 study of three high schools, Ramos observed" cites Ramos (2016), but the script does not read it as a citation. The agent was meant to search the draft for the surname first, and skipped it in an eval run. `claims.py` now does that search itself: a reference whose first author the draft names outside every citation it reads is listed apart, with the sentence, for the agent to read. The name must match in case, and at the start of a sentence the year must be there too, so "Long sessions tire learners" is not taken for Long (2017).
- **No question tool was taken to mean no one could answer.** Asked to check a draft with two sources missing, the agent finished the audit without asking whether to look for them online, saying no one was there to say yes. Without a question tool it now asks in its message and stops there, and uses the defaults only when the request or the run says no one can answer.

## 0.4.0 (2026-12-11)

### Added

- **Comments in the student's Word file.** For a `.docx` draft, the new `annotate.py` writes a copy next to it (`chapter2-audit.docx`, or `chapter2-audit-2.docx` in a re-audit) with a Word comment on each flagged sentence: the claim ID, the verdict and flags, the citation, the source evidence with its page, and the fix. Sentences that may need a citation, and references never cited, get one too. The draft is not changed, and the copy keeps its text, formatting, tracked changes and the comments already in it, such as an adviser's. A comment goes around a citation field or content control (Zotero, EndNote, Mendeley), never inside it, so refreshing the citations keeps it. A sentence it cannot find (in a footnote or a text box, or edited after the audit) is listed instead, and the agent names it. Checked in Word: the copy opens without a repair prompt, and comments can be answered, resolved and saved.

## 0.3.3 (2026-12-10)

### Fixed

- **Python on Windows was sometimes taken for missing.** On Windows, `python3` usually answers "Python was not found" from the Microsoft Store even when Python is installed. The agent sometimes stopped there and checked everything by eye, skipping the copied-wording check (3 of 20 eval runs). It now tries `python3`, then `py -3`, then `python`, and checks by eye only when all three fail, saying in the report that copied wording was not checked.

### Changed

- **Clearer lines between verdicts.** Two rules settle claims where two verdicts both fit, which runs of the eval judged differently: a sentence that widens what the source studied ("every province regardless of the weather") is `OVERSTATED`, even when the source warns against it; a finding or recommendation the source never makes is `NOT-FOUND` when the source is silent on it, and `MISREPRESENTED` only when the source states something that conflicts with it.

## 0.3.2 (2026-12-10)

### Added

- **Filipino sentences find their English passages.** A Filipino sentence citing an English source (or an English sentence citing a Filipino one) used to share no words with it, so the evidence often showed no passage at all. A word list of about 190 common thesis terms, with a stripper for Filipino affixes ("binabasahan" → basa → read, "batang" → bata → child, learner), now matches them. It is used only when the sentence and the source are in different languages, so other matches are unchanged. A short English sentence is also recognized as English more often.

### Changed

- **`refs.py` keeps the letter after a year** ("2021b"), the same fix as in PanelReady, which shares the file. Claim Auditor's own workaround from 0.3.1 is gone; citations resolve as before.

## 0.3.1 (2026-12-10)

### Added

- **References never cited.** Entries in the reference list that no citation in the draft points to are listed. With `--part`, the whole draft is searched, so a reference cited in another chapter is not listed.
- **The wrong page in a citation.** A quote or figure found on another page than the citation gives ("(p. 86)", "[3, p. 15]") is marked **not on the cited page**, with the page where it is. Years are not checked this way.

### Fixed

- **Two works by one author in one year.** "Garcia (2021b)" was checked against Garcia (2021a), the first entry, and "(Garcia, 2021a, 2021b)" counted as one citation. Each letter now goes to its own entry, and "Garcia (2021)" with both listed is reported as a year to fix.

## 0.3.0 (2026-12-10)

### Added

- **It asks before it runs.** Like a careful assistant, the audit first asks only what your files don't answer: which part of a long thesis to check, and where your sources are if there is no `sources/` folder. After matching your citations to your files, it lists the sources with no file and asks whether to look for them online.
- **Sources from the web, with your yes.** It searches only each reference's title, authors and year, never your draft. It saves each open copy into `sources/` with its link and date, and checks that it is the cited work (authors, year, title) before using it. It reports the references it could not find and those whose published details differ from your entry. Paywalled papers stay `UNCHECKED`; with only an abstract, only what the abstract says is checked.
- **Links for sources you don't have.** DOIs and URLs in the reference list are picked up, and a links file (`Santos 2019 = https://doi.org/...`) can add others. The evidence lists each missing source with its link.
- **Scanned sources.** An agent that can see PDF pages (such as Claude Code) types out the pages a scan's claims need into `sources/`, with their page numbers, instead of leaving every claim that cites it `UNCHECKED`. The report lists each transcribed scan and tells the student to check quotes from it against the scan. Pages of a source with no text (scanned pages or pictures in an otherwise readable PDF) are listed in the evidence, so a claim is not called `NOT-FOUND` before they are read.
- **Re-audits after revisions.** `claims.py --previous <earlier evidence>` says, for each claim, which claim it was in the last audit (the same sentence, or revised, with the old wording) and lists the claims gone from the draft. The new report (`audit-2.md`) opens with **Since the last audit**: what is fixed, what is still to fix, and new problems, with old and new claim numbers. Unchanged sentences keep their earlier verdicts.
- **A Filipino sentence citing an English source** (or the reverse) is pointed out in the evidence, since passages found by shared words miss it; the agent then searches the source in its own language.
- **A figure that was rounded** ("about 37%") now points to the figure it rounds from ("37.3 on p. 77"), instead of only "not in the source".
- **A verdict eval** (`npm run eval`): 59 claims in four drafts with gold verdicts, covering every verdict and flag, Filipino and Taglish drafts, and IEEE citations. It reports accuracy, false alarms, missed problems, and claims judged without the cited file. See [`eval/README.md`](eval/README.md).

### Fixed

- **Long sources were slow.** The copied-wording check compared each sentence with every page character by character: about a minute per 40 sentences against a 300-page book, and several minutes when the book had no page numbers. It now looks words up in an index built once per source, so the same 300-page book takes about a second.
- **Copied wording was missed across a page break or a changed comma.** The check now runs across page breaks and ignores punctuation, and counts whole words only ("18 words", not "19" with a fragment of the next word).
- **A file that cites an author was taken for that author's work.** A source whose introduction cites "Ramos (2018)" could be matched to the Ramos (2018) reference, so a claim with no file was judged against the wrong paper. Citations in a file's running text no longer count as its author's name.
- **Page references were checked as figures.** In "(p. 86)" or "(pp. 83-84)", the page numbers were reported as figures not found in the source.
- **A links or sources-map file left in the sources folder** was read as a source. It is now listed as a map to give with `--map`.

## 0.2.1 (2026-12-10)

### Fixed

- **Correct quotes were reported as not word for word.** A quote that runs across a page break, or that leaves words out with an ellipsis or adds them in square brackets ("[sic]", "[T]he"), was reported as not word for word, inviting a `QUOTE-MISMATCH`. The quote is now found across pages ("pp. 4–5"), and the words around an ellipsis or brackets are checked in order. When a part is missing, the evidence names that part.
- **Quotes in single quotation marks** ('...') were never checked. Apostrophes ("school's", "students'", "animnapu't") are not taken for quotation marks.
- **A reference list headed in Filipino** ("Talasanggunian", "Mga Sanggunian", "Bibliograpiya") gave "No reference list found". The list now also ends at Filipino appendix and biography headings ("Apendiks A", "Dahong-dagdag A", "Talambuhay").

### Added

- **Tables are checked.** Each row of a table that cites a source, such as a synthesis matrix in Chapter 2, is a claim, located by the table's caption and row ("Table 2.1 row 3"). Before, every table was skipped. An Author column and a Year column are read together as a citation, and so is a cell like "Santos, 2019".

## 0.2.0 (2026-12-10)

### Fixed

- **A source with no file was sometimes checked against the wrong file.** A file with a similar title could be picked even when it never named the author, so a correct figure could come out `MISREPRESENTED`. A file is now used only if it names one of the authors, in its file name or near the top. A file with a similar title that does not name the author is shown in the evidence with the sources-map line to add, but never used.
- **A wrong year was reported as a missing reference.** "Santos (2018)" with only Santos (2019) in the list was `NOT-IN-REFERENCES`, and the claim was never checked. It is now checked against the listed work and flagged `WRONG-YEAR`.
- **Filipino citations.** "at iba pa" is read as "et al.", "Reyes at Cruz" as two authors, and "na sinipi sa" or "binanggit ni" as "as cited in" (flagged `SECONDARY`). Before, these were reported as missing references or skipped.
- **A sentence starting with "dela Cruz" or an accented capital** was merged into the sentence before it, so two claims were judged as one.

### Added

- Author names in Cyrillic, Chinese and other scripts are found and matched to the reference list.
- Sentences that report research without a citation are caught in Filipino too ("ayon sa mga pag-aaral", "ipinakita ng pananaliksik", "batay sa datos"), not only in English.

## 0.1.0 (2026-12-10)

First release.
