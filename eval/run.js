#!/usr/bin/env node
'use strict';
// Run Claim Auditor on the eval cases with an agent, then score the reports. Zero dependencies, Node 18+.
//
//   node eval/run.js                                   Claude Code (claude -p), every case, once
//   node eval/run.js --case rice-figures --runs 3      one case, three times (verdicts vary between runs)
//   node eval/run.js --model sonnet                    another model
//   node eval/run.js --cmd "codex exec --full-auto {prompt}"   any agent that takes a prompt; the skill is
//                                                      installed in the run's folder for every agent first
//
// Each run works in a new temporary folder holding only the case's draft and sources, never gold.json.
// The agent gets file and shell tools there, and no web tools. Results go to eval/results/<date-time>/:
// <case>/run-<n>/ holds the run's .audit files and the agent's log, and score.md the scores.

const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');
const score = require('./score');

const ROOT = path.resolve(__dirname, '..');
const CLI = path.join(ROOT, 'cli', 'claim-auditor.js');
const PROMPT = 'Audit the citations in draft.md against the source files in the sources folder, using the claim-auditor skill. ' +
  'This is an automated test with no one to answer questions: do not ask any, audit the whole draft, and do not search ' +
  'the web or fetch anything. Write the report to .audit/audit.md as the skill says, with every claim in the All claims table.';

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

const quote = (a) => (/[\s"&|<>^]/.test(a) ? `"${a.replace(/"/g, '\\"')}"` : a);

// Run a program; on Windows, a program installed as a .cmd needs the shell.
function exec(cmd, args, opts) {
  let r = spawnSync(cmd, args, opts);
  if (r.error && process.platform === 'win32' && ['ENOENT', 'EINVAL'].includes(r.error.code)) {
    r = spawnSync([cmd, ...args].map(quote).join(' '), { ...opts, shell: true });
  }
  return r;
}

function runAgent(o, ws) {
  const opts = { cwd: ws, encoding: 'utf8', maxBuffer: 256 * 1024 * 1024, timeout: o.timeout * 60 * 1000,
    env: { ...process.env, CLAIM_AUDITOR_PROMPT: PROMPT } };
  if (o.cmd) {
    const r = spawnSync(process.execPath, [CLI, 'install', '--dir', ws, '--all'], { encoding: 'utf8' });
    if (r.status !== 0) throw new Error(`Installing the skill failed: ${r.stderr}`);
    return spawnSync(o.cmd.split('{prompt}').join(JSON.stringify(PROMPT)), { ...opts, shell: true });
  }
  const args = ['-p', PROMPT, '--plugin-dir', ROOT, '--add-dir', ROOT, '--output-format', 'json',
    '--permission-mode', 'acceptEdits', '--no-session-persistence',
    '--allowedTools', 'Read', 'Write', 'Edit', 'Glob', 'Grep', 'Skill', 'Bash', 'PowerShell',
    '--disallowedTools', 'WebFetch', 'WebSearch'];
  if (o.model) args.push('--model', o.model);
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
      const ws = fs.mkdtempSync(path.join(os.tmpdir(), `claim-auditor-eval-${name}-`));
      fs.copyFileSync(path.join(__dirname, 'cases', name, 'draft.md'), path.join(ws, 'draft.md'));
      copyDir(path.join(__dirname, 'cases', name, 'sources'), path.join(ws, 'sources'));
      const dest = path.join(out, name, `run-${n}`);
      process.stdout.write(`${name} run ${n}/${o.runs}... `);
      const started = Date.now();
      const r = runAgent(o, ws);
      fs.mkdirSync(dest, { recursive: true });
      fs.writeFileSync(path.join(dest, 'agent.log'), `${r.stdout || ''}\n--- stderr ---\n${r.stderr || ''}${r.error ? `\n--- error ---\n${r.error.message}` : ''}`);
      let note = '';
      if (!o.cmd) {
        try {
          const j = JSON.parse(r.stdout);
          cost += j.total_cost_usd || 0;
          note = ` $${(j.total_cost_usd || 0).toFixed(2)}, ${j.num_turns} turns${j.is_error ? ', ended with an error' : ''}`;
          if (j.result) fs.writeFileSync(path.join(dest, 'reply.md'), j.result + '\n');
        } catch (e) {
          note = ' (no JSON result: see agent.log)';
        }
      }
      if (fs.existsSync(path.join(ws, '.audit'))) copyDir(path.join(ws, '.audit'), dest);
      if (!fs.existsSync(path.join(dest, 'audit.md'))) {
        // No report counts as a miss for every claim, not as a run left out.
        fs.writeFileSync(path.join(dest, 'audit.md'), '(the agent wrote no .audit/audit.md)\n');
        note += ' NO REPORT';
      }
      console.log(`${Math.round((Date.now() - started) / 1000)}s${note}`);
      if (o.keep) console.log(`  kept ${ws}`);
      else fs.rmSync(ws, { recursive: true, force: true });
    }
  }
  const { rows, byCase } = score.scoreFolder(out);
  const { text, summary } = score.markdown(rows, byCase);
  fs.writeFileSync(path.join(out, 'score.md'), text);
  fs.writeFileSync(path.join(out, 'score.json'), JSON.stringify({ summary, rows }, null, 2) + '\n');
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
