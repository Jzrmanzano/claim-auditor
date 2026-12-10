# Verdict eval

`npm test` checks the script: that it finds each claim, the right file and the right page. This eval checks the part a student relies on, which needs a model: whether the agent gives each claim the right verdict.

It has 59 claims in four drafts, each with a gold verdict:

| Case | Claims | What it tests |
|---|---|---|
| `ict-adoption` | 24 | English Chapter 2 with a synthesis table. A finding the source only cites, a correlation stated as a cause, a famous model the file contradicts, a source with no file whose author another file names, a wrong year, a secondary citation, copied wording. |
| `filipino-reading` | 13 | Filipino and Taglish claims against English sources, and an English claim against a Filipino source. |
| `rice-figures` | 15 | Rounding, arithmetic, a figure that belongs to a subgroup, a quote across a page break, a quote on the wrong page, an ellipsis and brackets, a web page saved as HTML. |
| `ieee-capstone` | 7 | Numbered (IEEE) citations. |

Every source, author, journal and document in the cases is invented for testing. A name that resembles a real document says nothing about what the real one contains.

## Run it

With Claude Code:

```
npm run eval                                  # every case, once
npm run eval -- --case rice-figures --runs 3  # one case, three times: verdicts vary between runs
npm run eval -- --model sonnet                # another model
```

Each run is a full audit in a new temporary folder that holds only the draft and the sources (never `gold.json`), with the plugin loaded from this repo. The agent gets file and shell tools in that folder and no web tools. It runs on your own Claude account, and the cost is printed at the end. Results go to `eval/results/<date-time>/`: each run's `.audit/` files and log, and `score.md`.

With any other agent that takes a prompt on the command line:

```
npm run eval -- --cmd "codex exec --full-auto {prompt}"
```

The skill is installed in the run's folder for every agent first, and `{prompt}` becomes the instruction (also in the `CLAIM_AUDITOR_PROMPT` environment variable).

To score a report you made another way, such as in a chat app, run the audit on a case's `draft.md` and `sources/` and then:

```
npm run eval:score -- rice-figures path/to/audit.md
```

The report's **All claims** table must use the script's claim IDs (A1, A2...), as the skill's reports do.

## Read the score

| Measure | Why it matters |
|---|---|
| **Accuracy** | Claims with the gold verdict, or an accepted alternative where two verdicts are both fair (an overreach in scope can be `OVERSTATED` or `PARTIAL`). |
| **False alarms** | Supported claims called a problem. The student changes a correct sentence. |
| **Missed problems** | Problems called `SUPPORTED`. The panel finds them instead. |
| **Judged without the cited file** | Claims with no file that got a verdict anyway, from memory or from another file. This should always be 0. |
| **By verdict** and **Flags** | Precision and recall for each, to see which judgments are weak. |
| **Every miss** | Each wrong verdict or flag, to read in the run's `audit.md`. |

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
