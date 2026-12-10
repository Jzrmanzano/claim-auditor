<div align="center">

<img src="assets/brand/banner.png" alt="Claim Auditor: Does your source really say that?" width="720">

### Check every citation against the source it cites.

Claim Auditor opens every source your thesis cites and checks the sentence that cites it:<br/>
the figure, the quote, the strength of the finding, and whether the words are yours.<br/>
Every verdict comes with the source's page number.

[![CI](https://github.com/Jzrmanzano/claim-auditor/actions/workflows/ci.yml/badge.svg)](https://github.com/Jzrmanzano/claim-auditor/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Claude Code plugin](https://img.shields.io/badge/Claude_Code-plugin-D97757)](#claude-code)
[![Agent skills](https://img.shields.io/badge/Codex_%C2%B7_Cursor_%C2%B7_Gemini_CLI_%C2%B7_Copilot-skills-4B5563)](#codex-cursor-gemini-cli-copilot-and-more)
[![Chat apps](https://img.shields.io/badge/ChatGPT_%C2%B7_Gemini_%C2%B7_Claude.ai-projects-10A37F)](#chatgpt-gemini-or-claudeai)

</div>

---

## Why Claim Auditor

A citation can be real, correctly formatted, and still wrong, because the source does not say what your sentence says it does. Reference checkers don't catch this. Your adviser or panelist does, when they open the source.

> *"Santos says the results* suggest *a shorter wait, at one campus. Your Chapter 2 says he* proved *it for every state university."*

Claim Auditor opens the source first.

| | |
|---|---|
| 📂 **Works from your own files** | Put the PDFs, Word files and saved web pages you cite in one folder. No Zotero, no API key, no account. |
| 🔢 **Checks quotes and figures word for word** | A script finds each quote and figure in the source and gives the page, or the closest wording when it is not there. |
| ⚖️ **Catches overstated findings** | "Proved" for "suggests", a cause from a correlation, "every university" from one campus. |
| ✂️ **Flags copied wording** | A long run of the source's words without quotation marks is flagged even when it is cited. |
| 🇵🇭 **Built for local theses** | Handles "as cited in" and "na sinipi sa", "at iba pa", DepEd, CHED and DOH abbreviations, local journals and theses, and drafts in English, Filipino or Taglish. |
| 🧾 **Tells you what it could not check** | A source with no file is listed as `UNCHECKED`, never guessed from memory. |

## See it in action

*From the sample in [`examples/sample`](examples/sample): a Chapter 2 with eight citations and five source files.*

| Claim | Verdict | What the source says |
|---|---|---|
| "Santos (2019) **proved**... in **every** state university" | `OVERSTATED` | p. 15: "results **suggest**"; p. 21: one campus, "cannot be generalized" |
| "Reyes and Cruz (2021) found that **72%**..." | `MISREPRESENTED` | p. 40: "**62%** preferred online enrollment" |
| Garcia (2020): "a slow and **frustrating** process" | `QUOTE-MISMATCH` | p. 4: "a slow and **tiring** process" |
| "...reduce paper use by half (Tan, 2017)" | `NOT-IN-REFERENCES` | Tan (2017) is not in the reference list |
| "students who lived far from campus were the most likely..." | `SUPPORTED` + `COPIED` | p. 40: the same 19 words, no quotation marks |
| "...(DepEd, 2022)" | `UNCHECKED` | DepEd Order No. 3 is cited, but there is no file for it |

The full report is in [`examples/sample/audit.md`](examples/sample/audit.md).

## Quick start

| You use | Install | |
|---|---|---|
| **Claude Code** | `/plugin marketplace add Jzrmanzano/claim-auditor` then `/plugin install claim-auditor@claim-auditor` | [Details](#claude-code) |
| **Codex, Cursor, Gemini CLI, Copilot...** | `npx github:Jzrmanzano/claim-auditor install` | [Details](#codex-cursor-gemini-cli-copilot-and-more) |
| **ChatGPT, Gemini or Claude.ai** | Download the [`chat/`](chat) folder | [Details](#chatgpt-gemini-or-claudeai) |

Then put your sources in a folder and run:

```
/audit chapter2.docx sources/
```

Python 3 is recommended (for PDFs, also `pip install pypdf`). Without it, the agent reads the sources itself and checks quotes and figures by eye.

### Claude Code

```
/plugin marketplace add Jzrmanzano/claim-auditor
/plugin install claim-auditor@claim-auditor
```

### Codex, Cursor, Gemini CLI, Copilot and more

```
npx github:Jzrmanzano/claim-auditor install            # this project, every agent found
npx github:Jzrmanzano/claim-auditor install -a codex   # pick agents
npx github:Jzrmanzano/claim-auditor install --global   # all your projects
```

Or with the skills CLI: `npx skills add Jzrmanzano/claim-auditor`.

### ChatGPT, Gemini or Claude.ai

1. Create a Project. Paste [`chat/INSTRUCTIONS.md`](chat/INSTRUCTIONS.md) into its instructions and add [`chat/claim-auditor.md`](chat/claim-auditor.md) to its files.
2. In a chat, attach your draft, your sources (or a .zip of them), and `claims.py`, `refs.py` and `extract.py` from [`chat/`](chat), then type `audit`.

## Commands

| Command | What it does |
|---|---|
| `/audit <draft> [sources folder]` | Checks every cited sentence and writes `.audit/audit.md`: counts by verdict, a **Fix first** list, every claim with its evidence, the sources still missing, and sentences that may need a citation. |
| `/audit-claim <sentence> \| <source file>` | Checks one sentence against one source. |

Plain requests work too: *"check if my sources say what I wrote in Chapter 2"*.

## How it works

1. **`extract.py`** converts a Word or PDF draft to Markdown that keeps the section numbers and printed page numbers.
2. **`claims.py`** finds every cited sentence (APA and other author-date styles, or numbered `[1]`), resolves each citation to its reference entry and to a file in your sources folder, checks quotes, figures and copied wording word for word, and pulls the closest passages with page numbers into `.audit/evidence.md`.
3. **The agent** judges each sentence against its evidence, searches the source before calling anything `NOT-FOUND`, and writes the report.

The script does the matching. The agent only reads the evidence, so a long chapter fits in one session.

### Verdicts

| Verdict | Meaning |
|---|---|
| `SUPPORTED` | The source says this, at this strength. |
| `PARTIAL` | Part of it is in the source; a scope, condition or caveat is missing. |
| `OVERSTATED` | Stronger than the source. |
| `MISREPRESENTED` | Different from the source, a changed figure, or someone else's finding. |
| `QUOTE-MISMATCH` | The quoted words are not in the source word for word. |
| `NOT-FOUND` | The source was searched and does not say this. |
| `UNCHECKED` | No file for the source. Not a judgment. |
| `NOT-IN-REFERENCES` | Cited in the text, missing from the reference list. |

Flags: `SECONDARY` for "as cited in" (or "na sinipi sa") citations, `WRONG-YEAR` when the year in the text differs from the reference list, `COPIED` for unquoted copied wording.

## FAQ

**Does it look up papers online?** No. It checks only the files you give it, so nothing is judged from an AI's memory of a paper. If your agent can fetch web pages, it can save a cited web page into your sources folder first.

**My file names are messy. Will it still match?** Usually: it matches by author, year and title from the first page. A file that never names the author is not used, even with a similar title: the evidence points to it, and you confirm it. If it picks the wrong file, add a line like `Santos 2019 = scan-003.pdf` to a sources map and run it again.

**Does it rewrite my thesis?** No. It tells you what to change. If you ask, it suggests a sentence built only from the source.

**Does it check APA formatting?** No. It checks whether your sentences match your sources, and whether every citation is in the reference list.

**I also use PanelReady.** Claim Auditor uses the same `extract.py` and citation parser. Run it on Chapter 2 before your defense: a misquoted figure is something a panelist can catch on the spot.

## Development

```
npm test          # Node and Python tests
npm run build     # regenerate chat/ after changing SKILL.md, the template or a script
```

`extract.py` and `refs.py` come from [PanelReady](https://github.com/Jzrmanzano/panelready).

## License

MIT © Jed Mizar Manzano
