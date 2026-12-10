# Changelog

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
