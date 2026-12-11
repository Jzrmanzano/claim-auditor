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
| 💬 **Feedback inside your Word file** | For a `.docx` draft, it writes a copy with a comment on each flagged sentence: the verdict, the source page and the fix. Your draft is not changed. |

## See it in action

*From the sample in [`examples/sample`](examples/sample): a Chapter 2 with eight citations and five source files.*

| Claim | Verdict | What the source says |
|---|---|---|
| "Santos (2019) **proved**... in **every** state university" | `OVERSTATED` | p. 15: "results **suggest**"; p. 21: one campus, "cannot be generalized" |
| "Reyes and Cruz (2021) found that **72%**..." | `MISREPRESENTED` | p. 40: "**62%** preferred online enrollment" |
| Garcia (2020): "a slow and **frustrating** process" | `QUOTE-MISMATCH` | p. 4: "a slow and **tiring** process" |
| "...reduce paper use by half (Tan, 2017)" | `NOT-IN-REFERENCES` | Tan (2017) is not in the reference list |
| "students who lived far from campus were the most likely..." | `SUPPORTED` + `COPIED` | p. 40: the same 18 words, no quotation marks |
| "...(DepEd, 2022)" | `UNCHECKED` | DepEd Order No. 3 is cited, but there is no file for it |

The full report is in [`examples/sample/audit.md`](examples/sample/audit.md). For a Word draft, the same feedback also arrives as comments in a copy of it:

<img src="assets/word-comments.png" alt="The sample chapter in Word, with a Claim Auditor comment beside each flagged sentence" width="720">

## Quick start

| You use | Install | |
|---|---|---|
| **Claude Code** | `/plugin marketplace add Jzrmanzano/claim-auditor` then `/plugin install claim-auditor@claim-auditor` | [Details](#claude-code) |
| **Codex, Cursor, Gemini CLI, Copilot...** | `npx github:Jzrmanzano/claim-auditor install` | [Details](#codex-cursor-gemini-cli-copilot-and-more) |
| **ChatGPT, Gemini or Claude.ai** | Download the [`chat/`](chat) folder | [Details](#chatgpt-gemini-or-claudeai) |

Then put your sources in a folder ([what you need](#before-you-start)) and run:

```
/audit chapter2.docx sources/
```

Python 3 is recommended (for PDFs, also `pip install pypdf`). On Windows, the agent tries `py -3` when `python3` is not found, so a normal Python install works. Without Python, the agent reads the sources itself and checks quotes and figures by eye, and copied wording is not checked.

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
2. In a chat, attach your draft, your sources (or a .zip of them), and `claims.py`, `refs.py`, `extract.py` and `annotate.py` from [`chat/`](chat), then type `audit`.

## Before you start

You need three things in one folder:

```
my-thesis/
├── chapter2.docx      your draft, with its reference list (.docx, .pdf, .md or .txt)
├── sources/           the files you cited: PDFs, Word files, web pages saved as .html
│   ├── santos-2019.pdf
│   └── scan-003.pdf   file names don't matter: it reads the author and title inside
└── links.txt          optional: links to sources you don't have as files
```

1. **Your draft.** A chapter or the whole thesis. Keep the reference list in it.
2. **Your sources.** Every source you can get, in `sources/`. To keep a web page, open it in your browser and use *Save page as*. A scanned PDF (pictures of pages, no text) works with agents that can see PDF pages, such as Claude Code: it types out the pages it needs into `sources/`, and tells you to check quotes from it against the scan. With other agents, look for a copy with text or run OCR on it first.
3. **Links (optional).** Links to sources you don't have as files. DOIs and URLs already in your reference list are found on their own. For others, make `links.txt` next to the draft (not inside `sources/`), one per line:
   ```
   Santos 2019 = https://doi.org/10.1234/nlrj.2019.015
   Reyes 2021 = https://journal.example.edu.ph/article/44
   ```

Then run `/audit chapter2.docx sources/ links.txt`, or just ask: *"check if my sources say what I wrote in Chapter 2"*.

### What it asks you first

Claim Auditor asks only what it can't tell from your files, the way a careful assistant would, before it runs:

- **Which part to check**, if the draft is a whole thesis. It suggests Chapter 2, where most citations are.
- **Where your sources are**, if there is no `sources/` folder.

After it matches your citations to your files, it lists the sources that have no file and asks one more question:

> *5 of the 14 sources Chapter 2 cites have no file: Santos (2019), DepEd (2022), ... Do you want me to look for them online?*
> **Yes, look for all of them** · **Only the ones with a link** · **No, list them as UNCHECKED**

If you say yes, it searches only each reference's title, authors and year, never your draft. It saves every copy it finds into `sources/` with its link and the date, and checks that each one is the paper you cited (authors, year and title) before using it. It also tells you which references it could not find, or whose published details differ from your entry. Paywalled papers stay `UNCHECKED`. If it can only open the abstract, it checks only what the abstract says.

## Commands

| Command | What it does |
|---|---|
| `/audit <draft> [sources folder] [links file]` | Checks every cited sentence and writes `.audit/audit.md`: counts by verdict, a **Fix first** list, every claim with its evidence, the sources still missing, references the draft never cites, and sentences that may need a citation. For a Word draft, it also writes `chapter2-audit.docx` next to it, with the same feedback as comments. |
| `/audit-claim <sentence> \| <source file>` | Checks one sentence against one source. |

Plain requests work too: *"check if my sources say what I wrote in Chapter 2"*.

## How it works

1. **`extract.py`** converts a Word or PDF draft to Markdown that keeps the section numbers and printed page numbers.
2. **`claims.py`** finds every cited sentence (APA and other author-date styles, or numbered `[1]`), resolves each citation to its reference entry and to a file in your sources folder, checks quotes, figures and copied wording word for word (and quotes and figures against the page you cite), lists references the draft never cites, and pulls the closest passages with page numbers into `.audit/evidence.md`.
3. **The agent** judges each sentence against its evidence, searches the source before calling anything `NOT-FOUND`, and writes the report.
4. **`annotate.py`** puts the report into a copy of a Word draft, as a comment on each flagged sentence.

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
| `UNCHECKED` | No file for the source, or a scan it could not read. Not a judgment. |
| `NOT-IN-REFERENCES` | Cited in the text, missing from the reference list. |

Flags: `SECONDARY` for "as cited in" (or "na sinipi sa") citations, `WRONG-YEAR` when the year in the text differs from the reference list, `COPIED` for unquoted copied wording.

## FAQ

**Does it look up papers online?** Only if you say yes. When some cited sources have no file and your agent can browse the web, it asks first ([what it asks](#what-it-asks-you-first)). Everything is judged from a saved file, never from an AI's memory of a paper.

**My file names are messy. Will it still match?** Usually: it matches by author, year and title from the first page. A file that never names the author is not used, even with a similar title: the evidence points to it, and you confirm it. If it picks the wrong file, add a line like `Santos 2019 = scan-003.pdf` to a sources map and run it again.

**I fixed my draft. Can it check again?** Yes: run `/audit` again on the revised draft. It writes `audit-2.md` next to the first report, with a **Since the last audit** section: which problems are fixed, which are still there, and any new ones, each with its old and new claim number. Sentences you didn't change keep their earlier verdicts.

**My draft is in Filipino and my sources are in English.** That works. A word list of common thesis terms (magulang, pagbasa, mag-aaral, ...) matches a Filipino sentence to the right passage of an English source, and the reverse. The agent judges the meaning, not the words, and searches the source in its own language before calling anything `NOT-FOUND`.

**Does it rewrite my thesis?** No. It tells you what to change. If you ask, it suggests a sentence built only from the source.

**Does it change my Word file?** No. The comments go in a copy, `chapter2-audit.docx`, next to your draft. Its text, formatting, tracked changes and your adviser's comments stay as they are, and a comment never sits inside a Zotero, EndNote or Mendeley citation, so refreshing your citations keeps it. Writing in Google Docs? Download it as `.docx`, audit that, and open the commented copy in Google Docs. A sentence in a footnote or a text box gets no comment: the agent names it, and it is in the report.

**Does it check APA formatting?** No. It checks whether your sentences match your sources, whether every citation is in the reference list, and whether every reference is cited.

**I also use PanelReady.** Claim Auditor uses the same `extract.py` and citation parser. Run it on Chapter 2 before your defense: a misquoted figure is something a panelist can catch on the spot.

## Development

```
npm test          # Node and Python tests
npm run build     # regenerate chat/ after changing SKILL.md, the template or a script
npm run eval      # verdict accuracy: a full audit of 59 graded claims with Claude Code (uses your account)
```

The [verdict eval](eval/README.md) measures what the tests cannot: whether the agent gives each claim the right verdict, how often it calls a correct sentence a problem, and whether it ever judges a source it has no file for.

`extract.py` and `refs.py` come from [PanelReady](https://github.com/Jzrmanzano/panelready).

## License

MIT © Jed Mizar Manzano
