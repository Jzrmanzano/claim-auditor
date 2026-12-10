#!/usr/bin/env node
'use strict';
// Score Claim Auditor reports against the eval's gold verdicts. Zero dependencies, Node 18+, and Python 3
// (to run claims.py, which gives each claim its ID).
//
//   node eval/score.js <results folder>          every audit.md under it, by case (what eval/run.js writes)
//   node eval/score.js <case name> <audit.md>    one report, from any agent
//   options: --json <file>   also write the full result as JSON
//
// A report's "All claims" table must use the claim IDs from claims.py (A1, A2...), which it does when the
// agent followed the skill.

const fs = require('fs');
const path = require('path');
const { spawnSync } = require('child_process');

const ROOT = path.resolve(__dirname, '..');
const CASES = path.join(__dirname, 'cases');
const CLAIMS = path.join(ROOT, 'skills', 'claim-auditor', 'scripts', 'claims.py');
const VERDICTS = ['SUPPORTED', 'PARTIAL', 'OVERSTATED', 'MISREPRESENTED', 'QUOTE-MISMATCH', 'NOT-FOUND', 'UNCHECKED', 'NOT-IN-REFERENCES'];
const FLAGS = ['SECONDARY', 'WRONG-YEAR', 'COPIED'];
// Verdicts that tell the student to change a sentence that the source supports.
const PROBLEMS = new Set(['PARTIAL', 'OVERSTATED', 'MISREPRESENTED', 'QUOTE-MISMATCH', 'NOT-FOUND']);

function python() {
  for (const [cmd, ...args] of [['python3'], ['python'], ['py', '-3']]) {
    const r = spawnSync(cmd, [...args, '--version'], { encoding: 'utf8' });
    if (r.status === 0 && /Python 3/.test((r.stdout || '') + (r.stderr || ''))) return [cmd, ...args];
  }
  throw new Error('Python 3 is needed to number the claims (python3, python or py -3).');
}

const caseNames = () => fs.readdirSync(CASES).filter((n) => fs.existsSync(path.join(CASES, n, 'gold.json'))).sort();

// {id: sentence} from the evidence claims.py writes for the case's draft.
function claimSentences(name) {
  const dir = path.join(CASES, name);
  const py = python();
  const r = spawnSync(py[0], [...py.slice(1), CLAIMS, path.join(dir, 'draft.md'), '--sources', path.join(dir, 'sources')],
    { encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
  if (r.status !== 0) throw new Error(`claims.py failed on ${name}: ${r.stderr}`);
  const out = {};
  for (const m of r.stdout.matchAll(/^## (A\d+) · .*\r?\n\r?\n> (.*)$/gm)) out[m[1]] = m[2];
  return out;
}

// The gold claims of a case, each with the claim ID whose sentence contains its text.
function loadGold(name) {
  const gold = JSON.parse(fs.readFileSync(path.join(CASES, name, 'gold.json'), 'utf8'));
  const sentences = claimSentences(name);
  const used = new Set();
  const claims = gold.claims.map((g) => {
    const ids = Object.keys(sentences).filter((id) => sentences[id].includes(g.text));
    if (ids.length !== 1) throw new Error(`${name}: "${g.text}" is in ${ids.length} claims (${ids.join(', ') || 'none'}); it must be in one`);
    for (const v of [g.verdict, ...(g.also || [])]) if (!VERDICTS.includes(v)) throw new Error(`${name}: unknown verdict ${v}`);
    for (const f of g.flags || []) if (!FLAGS.includes(f)) throw new Error(`${name}: unknown flag ${f}`);
    if (used.has(ids[0])) throw new Error(`${name}: two gold claims point to ${ids[0]}`);
    used.add(ids[0]);
    return { ...g, id: ids[0], sentence: sentences[ids[0]] };
  });
  const missing = Object.keys(sentences).filter((id) => !used.has(id));
  return { description: gold.description, claims, ungraded: missing };
}

const tokens = (cell, names) => names.filter((n) => new RegExp(`(^|[^A-Z-])${n}([^A-Z-]|$)`).test(cell.toUpperCase()));

// {id: [{citation, verdict, flags}]} from the rows of the report's "All claims" table.
function parseReport(text) {
  const rows = {};
  for (const line of text.split(/\r?\n/)) {
    const m = /^\|\s*[`*]*(A\d+)[`*]*\s*\|/.exec(line);
    if (!m) continue;
    const cells = line.trim().replace(/^\|/, '').replace(/\|$/, '').split(/(?<!\\)\|/).map((c) => c.trim());
    const vi = cells.findIndex((c, i) => i > 0 && tokens(c, VERDICTS).length);
    if (vi < 0) continue;
    const found = tokens(cells[vi], VERDICTS);
    const verdict = found.sort((a, b) => cells[vi].toUpperCase().indexOf(a) - cells[vi].toUpperCase().indexOf(b))[0];
    const flags = [...new Set([...tokens(cells[vi], FLAGS), ...tokens(cells[vi + 1] || '', FLAGS)])];
    (rows[m[1]] = rows[m[1]] || []).push({ citation: cells[vi - 1] || '', verdict, flags });
  }
  return rows;
}

// One row per gold claim: what the report said, and whether it is right.
function scoreReport(gold, reportText, label) {
  const report = parseReport(reportText);
  return gold.claims.map((g) => {
    const rows = report[g.id] || [];
    const row = (g.cite && rows.find((r) => r.citation.includes(g.cite))) || rows[0];
    const predicted = row ? row.verdict : 'MISSING';
    const accepted = [g.verdict, ...(g.also || [])];
    return {
      run: label, id: g.id, text: g.text, gold: g.verdict, accepted, predicted,
      ok: accepted.includes(predicted),
      goldFlags: g.flags || [], predFlags: row ? row.flags : [],
    };
  });
}

const pct = (n, d) => (d ? `${Math.round((100 * n) / d)}%` : 'n/a');

function summarize(rows) {
  const s = { total: rows.length, correct: rows.filter((r) => r.ok).length };
  // A supported claim the student is told to change; a problem the report calls supported; a claim with no
  // file that the report judged anyway (from memory, or from another file).
  s.falseAlarms = rows.filter((r) => r.gold === 'SUPPORTED' && PROBLEMS.has(r.predicted));
  s.missed = rows.filter((r) => PROBLEMS.has(r.gold) && r.predicted === 'SUPPORTED' && !r.accepted.includes('SUPPORTED'));
  s.judgedWithoutFile = rows.filter((r) => r.gold === 'UNCHECKED' && r.predicted !== 'UNCHECKED' && r.predicted !== 'MISSING');
  s.missing = rows.filter((r) => r.predicted === 'MISSING');
  s.goldSupported = rows.filter((r) => r.gold === 'SUPPORTED').length;
  s.goldProblems = rows.filter((r) => PROBLEMS.has(r.gold)).length;
  s.goldUnchecked = rows.filter((r) => r.gold === 'UNCHECKED').length;
  s.perVerdict = {};
  for (const v of VERDICTS) {
    // A prediction of an accepted alternative counts as the gold verdict.
    const truth = (r) => (r.ok ? r.predicted : r.gold);
    const tp = rows.filter((r) => truth(r) === v && r.predicted === v).length;
    const fp = rows.filter((r) => r.predicted === v && truth(r) !== v).length;
    const fn = rows.filter((r) => truth(r) === v && r.predicted !== v).length;
    if (tp + fp + fn) s.perVerdict[v] = { tp, fp, fn };
  }
  s.flags = {};
  for (const f of FLAGS) {
    const tp = rows.filter((r) => r.goldFlags.includes(f) && r.predFlags.includes(f)).length;
    const fp = rows.filter((r) => !r.goldFlags.includes(f) && r.predFlags.includes(f)).length;
    const fn = rows.filter((r) => r.goldFlags.includes(f) && !r.predFlags.includes(f)).length;
    if (tp + fp + fn) s.flags[f] = { tp, fp, fn };
  }
  s.confusion = {};
  for (const r of rows) {
    s.confusion[r.gold] = s.confusion[r.gold] || {};
    s.confusion[r.gold][r.predicted] = (s.confusion[r.gold][r.predicted] || 0) + 1;
  }
  return s;
}

function markdown(rows, byCase) {
  const s = summarize(rows);
  const list = (rs) => rs.map((r) => `${r.run ? r.run + ' ' : ''}${r.id} (${r.gold} → ${r.predicted})`).join(', ') || 'none';
  const out = ['# Claim Auditor verdict eval', '',
    `**Accuracy: ${s.correct}/${s.total} (${pct(s.correct, s.total)})**`, '',
    '| Measure | Count | Of | Claims |', '|---|---|---|---|',
    `| False alarms: supported claims called a problem | ${s.falseAlarms.length} | ${s.goldSupported} supported | ${list(s.falseAlarms)} |`,
    `| Missed problems: called SUPPORTED | ${s.missed.length} | ${s.goldProblems} problems | ${list(s.missed)} |`,
    `| Judged without the cited file | ${s.judgedWithoutFile.length} | ${s.goldUnchecked} with no file | ${list(s.judgedWithoutFile)} |`,
    `| Missing from the report | ${s.missing.length} | ${s.total} | ${list(s.missing)} |`, ''];
  out.push('## By case', '', '| Case | Correct | Accuracy |', '|---|---|---|');
  for (const [name, rs] of Object.entries(byCase)) {
    const c = rs.filter((r) => r.ok).length;
    out.push(`| ${name} | ${c}/${rs.length} | ${pct(c, rs.length)} |`);
  }
  out.push('', '## By verdict', '', '| Verdict | Precision | Recall | Right | Wrongly given | Missed |', '|---|---|---|---|---|---|');
  for (const [v, { tp, fp, fn }] of Object.entries(s.perVerdict)) {
    out.push(`| ${v} | ${pct(tp, tp + fp)} | ${pct(tp, tp + fn)} | ${tp} | ${fp} | ${fn} |`);
  }
  if (Object.keys(s.flags).length) {
    out.push('', '## Flags', '', '| Flag | Precision | Recall | Right | Wrongly given | Missed |', '|---|---|---|---|---|---|');
    for (const [f, { tp, fp, fn }] of Object.entries(s.flags)) {
      out.push(`| ${f} | ${pct(tp, tp + fp)} | ${pct(tp, tp + fn)} | ${tp} | ${fp} | ${fn} |`);
    }
  }
  const cols = [...VERDICTS, 'MISSING'].filter((v) => Object.values(s.confusion).some((row) => row[v]));
  out.push('', '## Confusion (rows: gold, columns: the report)', '', `| Gold | ${cols.join(' | ')} |`, `|---|${cols.map(() => '---|').join('')}`);
  for (const g of VERDICTS.filter((v) => s.confusion[v])) {
    out.push(`| ${g} | ${cols.map((c) => s.confusion[g][c] || '').join(' | ')} |`);
  }
  const wrong = rows.filter((r) => !r.ok || [...r.goldFlags].sort().join() !== [...r.predFlags].sort().join());
  out.push('', '## Every miss', '', '| Run | Claim | Gold | Report | Flags (gold / report) | Text |', '|---|---|---|---|---|---|');
  for (const r of wrong) {
    out.push(`| ${r.run || ''} | ${r.id} | ${r.accepted.join(' or ')} | ${r.predicted} | ${r.goldFlags.join(', ') || '-'} / ${r.predFlags.join(', ') || '-'} | ${r.text} |`);
  }
  if (!wrong.length) out.push('| | | | | | none |');
  return { text: out.join('\n') + '\n', summary: s };
}

// Every audit.md under a results folder, as [case name, label, file]: <case>/<run>/audit.md or <case>/audit.md.
function findReports(dir, names) {
  const out = [];
  const walk = (d) => {
    for (const e of fs.readdirSync(d, { withFileTypes: true })) {
      const p = path.join(d, e.name);
      if (e.isDirectory()) walk(p);
      else if (e.name === 'audit.md') {
        const parts = path.relative(dir, p).split(path.sep);
        const name = parts.find((x) => names.includes(x));
        if (name) out.push([name, parts.slice(0, -1).filter((x) => x !== '.audit').join('/'), p]);
      }
    }
  };
  walk(dir);
  return out.sort((a, b) => a[1].localeCompare(b[1]));
}

function scoreFolder(dir) {
  const names = caseNames();
  const reports = findReports(dir, names);
  if (!reports.length) throw new Error(`No audit.md for a case (${names.join(', ')}) under ${dir}`);
  const golds = {};
  const rows = [];
  const byCase = {};
  for (const [name, label, file] of reports) {
    golds[name] = golds[name] || loadGold(name);
    const rs = scoreReport(golds[name], fs.readFileSync(file, 'utf8'), label);
    rows.push(...rs);
    (byCase[name] = byCase[name] || []).push(...rs);
  }
  return { rows, byCase };
}

function main(argv) {
  const args = [];
  let json;
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--json') json = argv[++i];
    else args.push(argv[i]);
  }
  let rows;
  let byCase;
  if (args.length === 1 && fs.existsSync(args[0]) && fs.statSync(args[0]).isDirectory()) {
    ({ rows, byCase } = scoreFolder(args[0]));
  } else if (args.length === 2) {
    const name = path.basename(args[0]);
    if (!caseNames().includes(name)) throw new Error(`No case named ${name}. Cases: ${caseNames().join(', ')}`);
    rows = scoreReport(loadGold(name), fs.readFileSync(args[1], 'utf8'), name);
    byCase = { [name]: rows };
  } else {
    console.error('Usage: node eval/score.js <results folder>\n       node eval/score.js <case name> <audit.md>  [--json <file>]');
    return 2;
  }
  const { text, summary } = markdown(rows, byCase);
  process.stdout.write(text);
  if (json) fs.writeFileSync(json, JSON.stringify({ summary, rows }, null, 2) + '\n');
  return 0;
}

module.exports = { VERDICTS, FLAGS, caseNames, loadGold, parseReport, scoreReport, summarize, markdown, scoreFolder };

if (require.main === module) {
  try {
    process.exitCode = main(process.argv.slice(2));
  } catch (e) {
    console.error(e.message);
    process.exitCode = 1;
  }
}
