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
// agent followed the skill. A case's gold.json can also list behavior checks (files the run wrote, sections
// of the report, what the agent asked, tools it used, the comments in a Word copy): see eval/README.md.

const fs = require('fs');
const os = require('os');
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

// A case's settings, with their defaults: the draft the agent gets (a Word file built from draft.md when
// "word" is set), the prompt (null: run.js's usual one), a folder copied into .audit/ first (an earlier
// audit), the report to score, and whether the agent may use the web tools.
function caseConfig(name) {
  const gold = JSON.parse(fs.readFileSync(path.join(CASES, name, 'gold.json'), 'utf8'));
  const source = gold.draft || 'draft.md';
  return {
    gold, source, draft: gold.word ? source.replace(/\.md$/, '.docx') : source, word: Boolean(gold.word),
    prompt: gold.prompt || null, previous: gold.previous || null, report: gold.report || '.audit/audit.md',
    web: Boolean(gold.web), checks: gold.checks || [],
  };
}

function runPython(args, what) {
  const py = python();
  const r = spawnSync(py[0], [...py.slice(1), ...args], { encoding: 'utf8', maxBuffer: 64 * 1024 * 1024, env: { ...process.env, PYTHONIOENCODING: 'utf-8' } });
  if (r.status !== 0) throw new Error(`${what} failed: ${r.stderr || r.stdout}`);
  return r.stdout;
}

// Put the case's draft, as the agent gets it, into dir. Returns its path.
function prepareDraft(name, dir) {
  const c = caseConfig(name);
  const out = path.join(dir, c.draft);
  if (c.word) runPython([path.join(__dirname, 'make_docx.py'), path.join(CASES, name, c.source), out], `Building ${c.draft} for ${name}`);
  else fs.copyFileSync(path.join(CASES, name, c.source), out);
  return out;
}

// {id: sentence} from the evidence claims.py writes for the case's draft, read the way the run reads it.
function claimSentences(name) {
  const dir = path.join(CASES, name);
  let draft = path.join(dir, caseConfig(name).source);
  if (caseConfig(name).word) {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'claim-auditor-gold-'));
    draft = path.join(tmp, 'draft.md');
    runPython([path.join(ROOT, 'skills', 'claim-auditor', 'scripts', 'extract.py'), prepareDraft(name, tmp), '-o', draft], `extract.py on ${name}`);
  }
  const text = runPython([CLAIMS, draft, '--sources', path.join(dir, 'sources')], `claims.py on ${name}`);
  const out = {};
  for (const m of text.matchAll(/^## (A\d+) · .*\r?\n\r?\n> (.*)$/gm)) out[m[1]] = m[2];
  return out;
}

// The gold claims of a case, each with the claim ID whose sentence contains its text. A case with no
// claims (one that checks what the agent asks first) has only checks.
function loadGold(name) {
  const { gold, checks } = caseConfig(name);
  if (!gold.claims.length) return { description: gold.description, claims: [], ungraded: [], checks };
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
  return { description: gold.description, claims, ungraded: missing, checks };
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

// ---- behavior checks, on a run folder: workspace/ (every file the run wrote), reply.md, tools.json

// The lines of the template's "Since the last audit": a check's "part" runs from one of them to the next.
const PART = /^\s*(?:[-*]\s*)?\**\s*(Fixed|Still to fix|New problems|Carried over)\b/i;

function filesIn(dir) {
  const out = [];
  const walk = (d) => {
    if (!fs.existsSync(d)) return;
    for (const e of fs.readdirSync(d, { withFileTypes: true })) {
      if (e.isDirectory()) walk(path.join(d, e.name));
      else out.push(path.relative(dir, path.join(d, e.name)).split(path.sep).join('/'));
    }
  };
  walk(dir);
  return out.sort();
}

// "sources/*.md": * stands for any characters within one folder name.
const globRe = (glob) => new RegExp(`^${glob.split('*').map((p) => p.replace(/[.+?^${}()|[\]\\]/g, '\\$&')).join('[^/]*')}$`, 'i');

// The text under the report's heading that starts with this, up to the next heading.
function section(text, heading) {
  const lines = text.split(/\r?\n/);
  const isHeading = (l) => /^#{1,6}\s/.test(l);
  const start = lines.findIndex((l) => isHeading(l) && l.replace(/^#+\s*/, '').trim().toLowerCase().startsWith(heading.toLowerCase()));
  if (start < 0) return null;
  const rest = lines.slice(start + 1);
  const end = rest.findIndex(isHeading);
  return (end < 0 ? rest : rest.slice(0, end)).join('\n');
}

function part(text, label) {
  let on = false;
  const out = text.split('\n').filter((l) => {
    const m = PART.exec(l);
    if (m) on = m[1].toLowerCase() === label.toLowerCase();
    return on;
  });
  return out.length ? out.join('\n') : null;
}

function readTools(runDir) {
  const f = path.join(runDir, 'tools.json');
  return fs.existsSync(f) ? JSON.parse(fs.readFileSync(f, 'utf8')) : null;
}

// What the agent asked: its reply, and the questions it put to a question tool (answered or refused).
function askedText(runDir) {
  const reply = path.join(runDir, 'reply.md');
  const asked = (readTools(runDir) || []).filter((t) => /AskUserQuestion/i.test(t.name)).map((t) => JSON.stringify(t.input));
  return [fs.existsSync(reply) ? fs.readFileSync(reply, 'utf8') : '', ...asked].join('\n');
}

// The claim IDs that a Word copy's Claim Auditor comments start with ("A2 · MISREPRESENTED · ..."),
// and how many comments say a reference is never cited.
function commentIds(docx) {
  const xml = runPython(['-c', 'import sys, zipfile\nz = zipfile.ZipFile(sys.argv[1])\n'
    + "sys.stdout.buffer.write(z.read('word/comments.xml') if 'word/comments.xml' in z.namelist() else b'')", docx],
  `Reading the comments in ${docx}`);
  const ids = [];
  let neverCited = 0;
  for (const m of xml.matchAll(/<w:comment\b[^>]*w:author="Claim Auditor"[^>]*>([\s\S]*?)<\/w:comment>/g)) {
    const text = [...m[1].matchAll(/<w:t\b[^>]*>([^<]*)<\/w:t>/g)].map((t) => t[1]).join('');
    const id = /^(A\d+) · /.exec(text);
    if (id) ids.push(id[1]);
    else if (/^Never cited/.test(text)) neverCited += 1;
  }
  return { ids, neverCited };
}

// Each check of a case against one run: {what, result: pass, fail or not checked, detail}.
function runChecks(gold, runDir) {
  const ws = path.join(runDir, 'workspace');
  const files = filesIn(ws);
  const reportFile = path.join(runDir, 'audit.md');
  const report = fs.existsSync(reportFile) ? fs.readFileSync(reportFile, 'utf8') : '';
  const list = (xs) => xs.join(', ');
  return (gold.checks || []).map((c) => {
    const res = (ok, detail = '') => ({ what: c.what, result: ok === null ? 'not checked' : ok ? 'pass' : 'fail', detail });
    if (c.tools) {
      const tools = readTools(runDir);
      if (!tools) return res(null, 'no tool log (only Claude Code runs have one)');
      const used = [...new Set(tools.filter((t) => c.tools.includes(t.name)).map((t) => t.name))];
      return res(c.used === false ? !used.length : used.length > 0, used.length ? `used ${list(used)}` : 'not used');
    }
    if (c.comments) {
      const file = files.find((f) => globRe(c.comments).test(f));
      if (!file) return res(false, `did not write ${c.comments}`);
      const { ids, neverCited } = commentIds(path.join(ws, file));
      const flagged = Object.entries(parseReport(report))
        .filter(([, rows]) => rows.some((r) => r.verdict !== 'SUPPORTED' || r.flags.length)).map(([id]) => id);
      if (!flagged.length) return res(false, 'the report flags no claim');
      const missing = flagged.filter((id) => !ids.includes(id));
      const extra = ids.filter((id) => !flagged.includes(id));
      // Each reference the report lists as never cited gets a comment on its entry.
      const unused = (section(report, 'Reference list problems') || '').split('\n').filter((l) => /^\s*[-*]\s+never cited/i.test(l)).length;
      const short = unused - neverCited;
      return res(!missing.length && !extra.length && short <= 0, [missing.length && `no comment on ${list(missing)}`,
        extra.length && `comments on claims the report does not flag: ${list(extra)}`,
        short > 0 && `no comment on ${short} of the ${unused} references the report lists as never cited`].filter(Boolean).join('; ')
        || `${ids.length + neverCited} comments`);
    }
    let text;
    if (c.asked) {
      text = askedText(runDir);
      // A check of what the agent asked needs a question: a statement of the default is not one.
      if (c.matches && !text.includes('?')) return res(false, 'asked nothing');
    } else {
      const written = files.filter((f) => globRe(c.file).test(f));
      if (c.written === false) return res(!written.length, written.length ? `wrote ${list(written)}` : '');
      if (!written.length) return res(false, `did not write ${c.file}`);
      text = written.map((f) => fs.readFileSync(path.join(ws, f), 'utf8')).join('\n');
    }
    if (c.section && (text = section(text, c.section)) === null) return res(false, `no "${c.section}" section`);
    if (c.part && (text = part(text, c.part)) === null) return res(false, `no "${c.part}" line`);
    const missed = (c.matches || []).filter((r) => !new RegExp(r, 'im').test(text));
    const found = (c.notMatches || []).filter((r) => new RegExp(r, 'im').test(text));
    return res(!missed.length && !found.length,
      [missed.length && `no match for ${list(missed)}`, found.length && `matches ${list(found)}`].filter(Boolean).join('; '));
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

function markdown(rows, byCase, checks = []) {
  const s = summarize(rows);
  const passed = checks.filter((c) => c.result === 'pass').length;
  const unchecked = checks.filter((c) => c.result === 'not checked').length;
  s.checks = { total: checks.length, passed, failed: checks.length - passed - unchecked, notChecked: unchecked };
  const list = (rs) => rs.map((r) => `${r.run ? r.run + ' ' : ''}${r.id} (${r.gold} → ${r.predicted})`).join(', ') || 'none';
  const out = ['# Claim Auditor verdict eval', '',
    `**Accuracy: ${s.correct}/${s.total} (${pct(s.correct, s.total)})**`, ''];
  if (checks.length) {
    out.push(`**Behavior checks: ${passed}/${checks.length - unchecked} passed**${unchecked ? ` (${unchecked} not checked)` : ''}`, '');
  }
  out.push(
    '| Measure | Count | Of | Claims |', '|---|---|---|---|',
    `| False alarms: supported claims called a problem | ${s.falseAlarms.length} | ${s.goldSupported} supported | ${list(s.falseAlarms)} |`,
    `| Missed problems: called SUPPORTED | ${s.missed.length} | ${s.goldProblems} problems | ${list(s.missed)} |`,
    `| Judged without the cited file | ${s.judgedWithoutFile.length} | ${s.goldUnchecked} with no file | ${list(s.judgedWithoutFile)} |`,
    `| Missing from the report | ${s.missing.length} | ${s.total} | ${list(s.missing)} |`, '');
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
  if (checks.length) {
    out.push('', '## Behavior checks', '', '| Run | Check | Result | Detail |', '|---|---|---|---|');
    for (const c of checks) out.push(`| ${c.run} | ${c.what.replace(/\|/g, '\\|')} | ${c.result} | ${c.detail.replace(/\|/g, '\\|')} |`);
  }
  return { text: out.join('\n') + '\n', summary: s };
}

// Every run under a results folder, as [case name, label, folder]: a folder under <case>/ that holds the
// scored report (audit.md) or the agent's log. A run's own workspace/ is not searched.
function findRuns(dir, names) {
  const out = [];
  const walk = (d) => {
    const entries = fs.readdirSync(d, { withFileTypes: true });
    if (entries.some((e) => e.isFile() && ['audit.md', 'agent.log'].includes(e.name))) {
      const parts = path.relative(dir, d).split(path.sep);
      const name = parts.find((x) => names.includes(x)) || (names.includes(path.basename(dir)) ? path.basename(dir) : null);
      if (name) out.push([name, parts.filter((x) => x && x !== '.audit').join('/') || name, d]);
      return;
    }
    for (const e of entries) if (e.isDirectory() && e.name !== 'workspace') walk(path.join(d, e.name));
  };
  walk(dir);
  return out.sort((a, b) => a[1].localeCompare(b[1]));
}

function scoreFolder(dir) {
  const names = caseNames();
  const runs = findRuns(dir, names);
  if (!runs.length) throw new Error(`No run of a case (${names.join(', ')}) under ${dir}`);
  const golds = {};
  const rows = [];
  const byCase = {};
  const checks = [];
  for (const [name, label, folder] of runs) {
    const gold = golds[name] = golds[name] || loadGold(name);
    if (gold.claims.length) {
      const file = path.join(folder, 'audit.md');
      const rs = scoreReport(gold, fs.existsSync(file) ? fs.readFileSync(file, 'utf8') : '', label);
      rows.push(...rs);
      (byCase[name] = byCase[name] || []).push(...rs);
    }
    checks.push(...runChecks(gold, folder).map((c) => ({ run: label, case: name, ...c })));
  }
  return { rows, byCase, checks };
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
  let checks = [];
  if (args.length === 1 && fs.existsSync(args[0]) && fs.statSync(args[0]).isDirectory()) {
    ({ rows, byCase, checks } = scoreFolder(args[0]));
  } else if (args.length === 2) {
    const name = path.basename(args[0]);
    if (!caseNames().includes(name)) throw new Error(`No case named ${name}. Cases: ${caseNames().join(', ')}`);
    rows = scoreReport(loadGold(name), fs.readFileSync(args[1], 'utf8'), name);
    byCase = { [name]: rows };
  } else {
    console.error('Usage: node eval/score.js <results folder>\n       node eval/score.js <case name> <audit.md>  [--json <file>]');
    return 2;
  }
  const { text, summary } = markdown(rows, byCase, checks);
  process.stdout.write(text);
  if (json) fs.writeFileSync(json, JSON.stringify({ summary, rows, checks }, null, 2) + '\n');
  return 0;
}

module.exports = {
  VERDICTS, FLAGS, caseNames, caseConfig, prepareDraft, loadGold, parseReport, scoreReport, runChecks, summarize, markdown, scoreFolder,
};

if (require.main === module) {
  try {
    process.exitCode = main(process.argv.slice(2));
  } catch (e) {
    console.error(e.message);
    process.exitCode = 1;
  }
}
