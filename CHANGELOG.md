# Changelog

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
