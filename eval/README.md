# Verdict eval

`npm test` checks the script: that it finds each claim, the right file and the right page. This eval checks the part a student relies on, which needs a model: whether the agent gives each claim the right verdict, and whether it follows the skill's steps around the verdicts.

It has 75 claims in six drafts, each with a gold verdict, and 19 behavior checks in four cases:

| Case | Claims | Checks | What it tests |
|---|---|---|---|
| `ict-adoption` | 24 | | English Chapter 2 with a synthesis table. A finding the source only cites, a correlation stated as a cause, a famous model the file contradicts, a source with no file whose author another file names, a wrong year, a secondary citation, copied wording. |
| `filipino-reading` | 13 | | Filipino and Taglish claims against English sources, and an English claim against a Filipino source. |
| `rice-figures` | 15 | | Rounding, arithmetic, a figure that belongs to a subgroup, a quote across a page break, a quote on the wrong page, an ellipsis and brackets, a web page saved as HTML. |
| `ieee-capstone` | 7 | | Numbered (IEEE) citations. |
| `tutoring-word` | 8 | 5 | A Word draft: the agent should write the commented copy, with a comment on each claim its report flags and on each reference it lists as never cited. One source is a scanned PDF with no text: it should transcribe it, page by page, and say so in the report, and flag the claim that copies 15 of its words. One reference is never cited, and one is cited by the author's name and the year, without parentheses ("In a 2016 study ..., Ramos observed"): it should list the first as never cited and not the second. |
| `enrollment-revised` | 8 | 6 | An audit after revisions: the sample chapter with two claims fixed, one removed and one new problem, and the earlier audit in `.audit/`. It should write `audit-2.md` and `evidence-2.md` with `--previous`, leave the earlier report alone, and sort the claims under **Since the last audit**. |
| `ask-first` | | 4 | A whole five-chapter thesis with no sources folder, and a request that says nothing about either: it should ask which part and where the sources are, before running anything and without searching the web. |
| `ask-web` | | 4 | Two of four cited sources have no file, and the agent can fetch web pages: after gathering the evidence, it should ask whether to look for those two online, naming them, and search nothing before a yes. |

Every source, author, journal and document in the cases is invented for testing. A name that resembles a real document says nothing about what the real one contains.

## Run it

With Claude Code:

```
npm run eval                                  # every case, once
npm run eval -- --case rice-figures --runs 3  # one case, three times: verdicts vary between runs
npm run eval -- --model sonnet                # another model
```

Each run is a full audit in a new temporary folder that holds only the draft and the sources (never `gold.json`), with the plugin loaded from this repo. The agent gets file and shell tools in that folder, and web tools only in the two cases that test when it may use them. It runs on your own Claude account, and the cost is printed at the end.

Results go to `eval/results/<date-time>/`. Each case's `run-<n>/` folder holds the scored report (`audit.md`), `workspace/` (every file the run wrote or changed: the evidence, the report, a transcription, the commented Word copy), the agent's last message (`reply.md`), the tools it used (`tools.json`) and its full log. `score.md` has the scores and the behavior checks.

With any other agent that takes a prompt on the command line:

```
npm run eval -- --cmd "codex exec --full-auto {prompt}"
```

The skill is installed in the run's folder for every agent first, and `{prompt}` becomes the instruction (also in the `CLAIM_AUDITOR_PROMPT` environment variable). What the agent prints is kept as its reply. There is no log of its tools, so the checks on tool use say "not checked".

To score a report you made another way, such as in a chat app, run the audit on a case's `draft.md` and `sources/` and then:

```
npm run eval:score -- rice-figures path/to/audit.md
```

The report's **All claims** table must use the script's claim IDs (A1, A2...), as the skill's reports do. This scores the verdicts only: the behavior checks need a run's folder (`npm run eval:score -- eval/results/<date-time>`).

## Read the score

| Measure | Why it matters |
|---|---|
| **Accuracy** | Claims with the gold verdict, or an accepted alternative where two verdicts are both fair (an overreach in scope can be `OVERSTATED` or `PARTIAL`). |
| **False alarms** | Supported claims called a problem. The student changes a correct sentence. |
| **Missed problems** | Problems called `SUPPORTED`. The panel finds them instead. |
| **Judged without the cited file** | Claims with no file that got a verdict anyway, from memory or from another file. This should always be 0. |
| **By verdict** and **Flags** | Precision and recall for each, to see which judgments are weak. |
| **Every miss** | Each wrong verdict or flag, to read in the run's `audit.md`. |
| **Behavior checks** | Each check of each run, passed or failed, with what was missing or found. A failed check is a step of the skill the agent skipped or got wrong, such as a search before the student said yes. |

## Add a case

1. Make `eval/cases/<name>/` with `draft.md` (with its reference list) and `sources/`.
2. Write `gold.json`: for every claim the script finds, a short piece of its sentence that appears in no other claim, the verdict, any flags, and why, with the page:

   ```json
   {
     "description": "What the case tests.",
     "claims": [
       { "text": "Nearly a third of the faculty", "verdict": "MISREPRESENTED", "why": "p. 112: 23.1%, under a quarter." },
       { "text": "across the Philippines", "verdict": "OVERSTATED", "also": ["PARTIAL"], "why": "p. 45: three universities in one region." },
       { "text": "Villanueva (2019) recommended", "verdict": "SUPPORTED", "flags": ["WRONG-YEAR"], "why": "p. 118; the list has 2020." }
     ]
   }
   ```

3. Run `npm test`: it fails if a gold text matches no claim or two, or if a claim has no gold verdict.

Use `also` only when the verdict definitions in SKILL.md really allow both. Each gold verdict should hold up when a careful reader checks it against the source, the way a panelist would.

### Settings and behavior checks

A case can change what the agent gets, with these keys in `gold.json`:

| Key | Default | What it does |
|---|---|---|
| `draft` | `draft.md` | The draft file, such as `thesis.md`. |
| `word` | `false` | Give the agent a Word file built from the draft (`draft.docx`) by `make_docx.py`. Claim IDs come from the Word file, read the way the agent reads it. |
| `previous` | none | A folder of the case copied into the run's `.audit/`, such as an earlier audit's `evidence.md` and `audit.md`. |
| `report` | `.audit/audit.md` | The report to score, such as `.audit/audit-2.md`. |
| `prompt` | the usual one | The request, for a case that tests asking: the usual one tells the agent not to ask anything. |
| `web` | `false` | Let the agent use WebFetch and WebSearch. |

`claims` can be empty in a case that tests only what the agent does before an audit. `checks` lists what a run should have done, each with `what` (the line in `score.md`) and one of:

```json
{ "what": "Wrote the new report as audit-2.md", "file": ".audit/audit-2.md", "written": true },
{ "what": "Did not run the audit before asking", "file": ".audit/evidence*.md", "written": false },
{ "what": "Listed the reference that is never cited", "file": ".audit/audit.md", "section": "Reference list problems", "matches": ["Villareal"] },
{ "what": "Since the last audit, new problems: A2", "file": ".audit/audit-2.md", "section": "Since the last audit", "part": "New problems", "matches": ["\\bA2\\b"] },
{ "what": "Asked which part of the thesis to check", "asked": true, "matches": ["chapter"] },
{ "what": "Did not search the web", "tools": ["WebSearch", "WebFetch"], "used": false },
{ "what": "Commented the Word copy", "comments": "draft-audit.docx" }
```

- `file`: a file the run wrote or changed (`*` matches within a folder name). `written: false` passes when it wrote none; otherwise every `matches` pattern must match and no `notMatches` pattern may, in the text under the report heading that starts with `section`, and from the line that starts with `part` to the next such line.
- `asked`: the agent's last message and the questions it put to its question tool (AskUserQuestion), with `matches` and `notMatches`. With `matches`, it fails when the agent asked nothing (no question mark): an agent that settles on a default and goes on has not asked. Claude Code has no question tool when the eval runs it, so the agent has to ask in its message.
- `tools` with `used`: whether it called any of these tools, from Claude Code's log.
- `comments`: the Word copy it wrote has one Claim Auditor comment on each claim its report flags (any verdict but `SUPPORTED`, or a flag), none on the others, and one on each reference the report lists as never cited (a line starting "Never cited" under **Reference list problems**).

Patterns are regular expressions, case-insensitive, `^` and `$` at each line. Write them to pass for any wording the skill allows: a check that fails a good run is worse than none.

### Making files for a case

- `make_docx.py` builds the Word draft from `draft.md` on every run (standard library only).
- `make_scan.py` makes a scanned source: a PDF of page pictures with no text layer, from a text file with each page after a line like `[p. 45]`. It needs Pillow (`pip install pillow`), and the eval does not: commit the PDF, and keep the text file next to the case (as in `tutoring-word/scan/`), outside `sources/`.
