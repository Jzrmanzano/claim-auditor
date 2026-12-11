#!/usr/bin/env node
'use strict';
// Run Claim Auditor on the eval cases with an agent, then score the reports. Zero dependencies, Node 18+.
//
//   node eval/run.js                                   Claude Code (claude -p), every case, once
//   node eval/run.js --case rice-figures --runs 3      one case, three times (verdicts vary between runs)
//   node eval/run.js --model sonnet                    another model
//   node eval/run.js --budget 1                        stop a Claude Code run that has spent $1
//   node eval/run.js --cmd "codex exec --full-auto {prompt}"   any agent that takes a prompt; the skill is
//                                                      installed in the run's folder for every agent first
//
// Each run works in a new temporary folder holding only the case's draft and sources (and, for a case that
// audits again, the earlier audit in .audit/), never gold.json. The agent gets file and shell tools there,
// and web tools only in a case that tests when it may use them, and none of your own MCP servers. Results go to eval/results/<date-time>/:
// <case>/run-<n>/ holds the scored report (audit.md), workspace/ (every file the run wrote or changed),
// the agent's reply (reply.md), the tools it used (tools.json, Claude Code only) and its log, and score.md
// the scores and the behavior checks.

const crypto = require('crypto');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');
const score = require('./score');

const ROOT = path.resolve(__dirname, '..');
const CLI = path.join(ROOT, 'cli', 'claim-auditor.js');
const PROMPT = (draft) => `Audit the citations in ${draft} against the source files in the sources folder, using the claim-auditor skill. ` +
  'This is an automated test with no one to answer questions: do not ask any, audit the whole draft, and do not search ' +
  'the web or fetch anything. Write the report to .audit/audit.md as the skill says, with every claim in the All claims table.';
const WEB = ['WebFetch', 'WebSearch'];

function parse(argv) {
  const o = { runs: 1, timeout: 30 };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    const next = () => {
      if (i + 1 >= argv.length) throw new Error(`${a} needs a value`);
      return argv[++i];
    };
    if (a === '--case') o.cases = next().split(',').map((s) => s.trim()).filter(Boolean);
    else if (a === '--runs') o.runs = Math.max(1, parseInt(next(), 10) || 1);
    else if (a === '--model') o.model = next();
    else if (a === '--budget') o.budget = next();
    else if (a === '--cmd') o.cmd = next();
    else if (a === '--out') o.out = next();
    else if (a === '--timeout') o.timeout = Math.max(1, parseInt(next(), 10) || 30);
    else if (a === '--keep') o.keep = true;
    else if (a === '--help' || a === '-h') o.help = true;
    else throw new Error(`Unknown option: ${a}`);
  }
  return o;
}

function copyDir(src, dest) {
  fs.mkdirSync(dest, { recursive: true });
  for (const e of fs.readdirSync(src, { withFileTypes: true })) {
    const s = path.join(src, e.name);
    const d = path.join(dest, e.name);
    if (e.isDirectory()) copyDir(s, d);
    else fs.copyFileSync(s, d);
  }
}

// {relative path: hash} of every file under dir.
function snapshot(dir) {
  const out = {};
  const walk = (d) => {
    for (const e of fs.readdirSync(d, { withFileTypes: true })) {
      const p = path.join(d, e.name);
      if (e.isDirectory()) walk(p);
      else out[path.relative(dir, p)] = crypto.createHash('sha1').update(fs.readFileSync(p)).digest('hex');
    }
  };
  walk(dir);
  return out;
}

// Copy the files the run wrote or changed: what the behavior checks read.
function copyWritten(ws, before, dest) {
  for (const [rel, hash] of Object.entries(snapshot(ws))) {
    if (before[rel] === hash) continue;
    fs.mkdirSync(path.dirname(path.join(dest, rel)), { recursive: true });
    fs.copyFileSync(path.join(ws, rel), path.join(dest, rel));
  }
}

// The tools Claude Code used, and its result, from its stream-json output.
function readStream(stdout) {
  const tools = [];
  let result = null;
  for (const line of (stdout || '').split('\n')) {
    let j;
    try {
      j = JSON.parse(line);
    } catch (e) {
      continue;
    }
    if (j.type === 'assistant' && j.message && Array.isArray(j.message.content)) {
      for (const c of j.message.content) if (c.type === 'tool_use') tools.push({ name: c.name, input: c.input });
    } else if (j.type === 'result') result = j;
  }
  return { tools, result };
}

const quote = (a) => (/[\s"&|<>^]/.test(a) ? `"${a.replace(/"/g, '\\"')}"` : a);

// Run a program; on Windows, a program installed as a .cmd needs the shell.
function exec(cmd, args, opts) {
  let r = spawnSync(cmd, args, opts);
  if (r.error && process.platform === 'win32' && ['ENOENT', 'EINVAL'].includes(r.error.code)) {
    r = spawnSync([cmd, ...args].map(quote).join(' '), { ...opts, shell: true });
  }
  return r;
}

// A new folder with the case's files, as the agent gets them.
function setup(o, name, c) {
  const ws = fs.mkdtempSync(path.join(os.tmpdir(), `claim-auditor-eval-${name}-`));
  const dir = path.join(__dirname, 'cases', name);
  score.prepareDraft(name, ws);
  if (fs.existsSync(path.join(dir, 'sources'))) copyDir(path.join(dir, 'sources'), path.join(ws, 'sources'));
  if (c.previous) copyDir(path.join(dir, c.previous), path.join(ws, '.audit'));
  if (o.cmd) {
    const r = spawnSync(process.execPath, [CLI, 'install', '--dir', ws, '--all'], { encoding: 'utf8' });
    if (r.status !== 0) throw new Error(`Installing the skill failed: ${r.stderr}`);
  }
  return ws;
}

function runAgent(o, ws, c) {
  const prompt = c.prompt || PROMPT(c.draft);
  const opts = { cwd: ws, encoding: 'utf8', maxBuffer: 256 * 1024 * 1024, timeout: o.timeout * 60 * 1000,
    env: { ...process.env, CLAIM_AUDITOR_PROMPT: prompt } };
  if (o.cmd) return spawnSync(o.cmd.split('{prompt}').join(JSON.stringify(prompt)), { ...opts, shell: true });
  const args = ['-p', prompt, '--plugin-dir', ROOT, '--add-dir', ROOT, '--output-format', 'stream-json', '--verbose',
    '--permission-mode', 'acceptEdits', '--no-session-persistence', '--strict-mcp-config',
    '--allowedTools', 'Read', 'Write', 'Edit', 'Glob', 'Grep', 'Skill', 'Bash', 'PowerShell', ...(c.web ? WEB : [])];
  if (!c.web) args.push('--disallowedTools', ...WEB);
  if (o.model) args.push('--model', o.model);
  if (o.budget) args.push('--max-budget-usd', o.budget);
  return exec('claude', args, opts);
}

function stamp() {
  const d = new Date();
  const p = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`;
}

function main(argv) {
  const o = parse(argv);
  if (o.help) {
    console.log(fs.readFileSync(__filename, 'utf8').split('\n').filter((l) => l.startsWith('//')).map((l) => l.slice(3)).join('\n'));
    return 0;
  }
  const all = score.caseNames();
  const cases = o.cases || all;
  const unknown = cases.filter((c) => !all.includes(c));
  if (unknown.length) throw new Error(`No case named ${unknown.join(', ')}. Cases: ${all.join(', ')}`);
  const out = path.resolve(o.out || path.join(__dirname, 'results', stamp()));
  fs.mkdirSync(out, { recursive: true });
  let cost = 0;
  for (const name of cases) {
    for (let n = 1; n <= o.runs; n++) {
      const c = score.caseConfig(name);
      const ws = setup(o, name, c);
      const before = snapshot(ws);
      const dest = path.join(out, name, `run-${n}`);
      process.stdout.write(`${name} run ${n}/${o.runs}... `);
      const started = Date.now();
      const r = runAgent(o, ws, c);
      fs.mkdirSync(dest, { recursive: true });
      fs.writeFileSync(path.join(dest, 'agent.log'), `${r.stdout || ''}\n--- stderr ---\n${r.stderr || ''}${r.error ? `\n--- error ---\n${r.error.message}` : ''}`);
      let note = '';
      if (!o.cmd) {
        const { tools, result: j } = readStream(r.stdout);
        fs.writeFileSync(path.join(dest, 'tools.json'), JSON.stringify(tools, null, 2) + '\n');
        if (j) {
          cost += j.total_cost_usd || 0;
          note = ` $${(j.total_cost_usd || 0).toFixed(2)}, ${j.num_turns} turns${j.is_error ? ', ended with an error' : ''}`;
          if (j.result) fs.writeFileSync(path.join(dest, 'reply.md'), j.result + '\n');
        } else note = ' (no result: see agent.log)';
      } else if (r.stdout) fs.writeFileSync(path.join(dest, 'reply.md'), r.stdout);
      copyWritten(ws, before, path.join(dest, 'workspace'));
      const report = path.join(ws, c.report);
      if (fs.existsSync(report)) fs.copyFileSync(report, path.join(dest, 'audit.md'));
      else if (c.gold.claims.length) {
        // No report counts as a miss for every claim, not as a run left out.
        fs.writeFileSync(path.join(dest, 'audit.md'), `(the agent wrote no ${c.report})\n`);
        note += ' NO REPORT';
      }
      console.log(`${Math.round((Date.now() - started) / 1000)}s${note}`);
      if (o.keep) console.log(`  kept ${ws}`);
      else fs.rmSync(ws, { recursive: true, force: true });
    }
  }
  const { rows, byCase, checks } = score.scoreFolder(out);
  const { text, summary } = score.markdown(rows, byCase, checks);
  fs.writeFileSync(path.join(out, 'score.md'), text);
  fs.writeFileSync(path.join(out, 'score.json'), JSON.stringify({ summary, rows, checks }, null, 2) + '\n');
  console.log('\n' + text);
  if (cost) console.log(`Cost: $${cost.toFixed(2)}`);
  console.log(`Results: ${out}`);
  return 0;
}

if (require.main === module) {
  try {
    process.exitCode = main(process.argv.slice(2));
  } catch (e) {
    console.error(e.message);
    process.exitCode = 1;
  }
}
