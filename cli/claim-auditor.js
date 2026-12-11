#!/usr/bin/env node
'use strict';
// Claim Auditor installer. Zero dependencies, Node 18+.
//   npx claim-auditor install [--agent <id,...>] [--global] [--dir <path>] [--force]
//   npx claim-auditor chat [--out <dir>]
//   npx claim-auditor agents | doctor | help

const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');

const ROOT = path.resolve(__dirname, '..');
const SKILL = 'claim-auditor';
const SKILL_DIR = path.join(ROOT, 'skills', SKILL);
const COMMANDS_DIR = path.join(ROOT, 'commands');
const CHAT_DIR = path.join(ROOT, 'chat');
const SCRIPTS = ['claims.py', 'refs.py', 'extract.py', 'annotate.py'];
const SKIP = new Set(['__pycache__', '.DS_Store']);

// Paths follow the vercel-labs/skills agent table. For any agent not listed: npx skills add Jzrmanzano/claim-auditor
const AGENTS = {
  'claude-code': { name: 'Claude Code', project: '.claude/skills', global: '~/.claude/skills', detect: '~/.claude',
    commands: { project: '.claude/commands', global: '~/.claude/commands' } },
  codex: { name: 'Codex', project: '.agents/skills', global: '~/.agents/skills', detect: '~/.codex' },
  cursor: { name: 'Cursor', project: '.agents/skills', global: '~/.cursor/skills', detect: '~/.cursor' },
  'gemini-cli': { name: 'Gemini CLI', project: '.agents/skills', global: '~/.gemini/skills', detect: '~/.gemini' },
  'github-copilot': { name: 'GitHub Copilot', project: '.agents/skills', global: '~/.copilot/skills', detect: '~/.copilot' },
  opencode: { name: 'OpenCode', project: '.agents/skills', global: '~/.config/opencode/skills', detect: '~/.config/opencode' },
  windsurf: { name: 'Windsurf', project: '.windsurf/skills', global: '~/.codeium/windsurf/skills', detect: '~/.codeium/windsurf' },
  'kiro-cli': { name: 'Kiro', project: '.kiro/skills', global: '~/.kiro/skills', detect: '~/.kiro' },
  universal: { name: 'Any other agent (.agents/skills)', project: '.agents/skills', global: '~/.config/agents/skills' },
};

const home = (p) => (p.startsWith('~/') ? path.join(os.homedir(), p.slice(2)) : p);
const readText = (p) => fs.readFileSync(p, 'utf8').replace(/\r\n/g, '\n');

function fail(message) {
  console.error(message);
  process.exit(1);
}

function parseArgs(argv) {
  const opts = { _: [] };
  for (let i = 0; i < argv.length; i++) {
    let a = argv[i];
    let inline;
    if (a.startsWith('--') && a.includes('=')) [a, inline] = [a.slice(0, a.indexOf('=')), a.slice(a.indexOf('=') + 1)];
    const value = () => {
      const v = inline !== undefined ? inline : argv[++i];
      if (!v || (inline === undefined && v.startsWith('-'))) fail(`${a} needs a value. Run "claim-auditor help" for examples.`);
      return v;
    };
    if (a === '--global' || a === '-g') opts.global = true;
    else if (a === '--force' || a === '-f') opts.force = true;
    else if (a === '--all') opts.all = true;
    else if (a === '--agent' || a === '-a') opts.agent = (opts.agent || []).concat(value().split(','));
    else if (a === '--dir') opts.dir = value();
    else if (a === '--out') opts.out = value();
    else if (a === '--help' || a === '-h') opts._.unshift('help');
    else if (a.startsWith('-')) fail(`Unknown option: ${a}. Run "claim-auditor help" for the options.`);
    else opts._.push(a);
  }
  return opts;
}

function detectAgents() {
  return Object.keys(AGENTS).filter((id) => AGENTS[id].detect && fs.existsSync(home(AGENTS[id].detect)));
}

function copyDir(src, dest) {
  fs.mkdirSync(dest, { recursive: true });
  for (const entry of fs.readdirSync(src, { withFileTypes: true })) {
    if (SKIP.has(entry.name)) continue;
    const s = path.join(src, entry.name);
    const d = path.join(dest, entry.name);
    if (entry.isDirectory()) copyDir(s, d);
    else fs.copyFileSync(s, d);
  }
}

// A command file is ours if it points at our skill; never overwrite someone else's /audit.
const isOurCommand = (file) => readText(file).includes('`' + SKILL + '`');

function install(opts) {
  let ids;
  if (opts.all) ids = Object.keys(AGENTS);
  else if (opts.agent) {
    ids = opts.agent.map((s) => s.trim()).filter(Boolean);
    if (!ids.length) fail('No agent given. Run "claim-auditor agents" for the list.');
  } else {
    ids = detectAgents();
    if (!ids.length) {
      ids = ['universal'];
      console.log('No agent folders found in your home directory; installing to .agents/skills (read by most agents).');
    } else {
      console.log('Detected: ' + ids.map((id) => AGENTS[id].name).join(', '));
    }
  }
  const unknown = ids.filter((id) => !AGENTS[id]);
  if (unknown.length) {
    fail(`Unknown agent: ${unknown.join(', ')}. Run "claim-auditor agents" for the list,\n` +
      'or use: npx skills add Jzrmanzano/claim-auditor -a <agent>');
  }

  const scope = opts.global ? 'global' : 'project';
  const base = path.resolve(opts.dir || process.cwd());
  const resolve = (p) => (opts.global ? home(p) : path.join(base, p));
  const done = new Set();

  for (const id of ids) {
    const agent = AGENTS[id];
    const skillsTarget = resolve(agent[scope]);
    if (!done.has(skillsTarget)) {
      done.add(skillsTarget);
      copyDir(SKILL_DIR, path.join(skillsTarget, SKILL));
      console.log(`  ${agent.name}: skill -> ${path.join(skillsTarget, SKILL)}`);
    } else {
      console.log(`  ${agent.name}: shares ${skillsTarget}`);
    }
    if (agent.commands) {
      const cmdTarget = resolve(agent.commands[scope]);
      fs.mkdirSync(cmdTarget, { recursive: true });
      const skipped = [];
      let n = 0;
      for (const f of fs.readdirSync(COMMANDS_DIR).filter((f) => f.endsWith('.md'))) {
        const dest = path.join(cmdTarget, f);
        if (fs.existsSync(dest) && !opts.force && !isOurCommand(dest)) { skipped.push('/' + f.slice(0, -3)); continue; }
        fs.copyFileSync(path.join(COMMANDS_DIR, f), dest);
        n++;
      }
      console.log(`  ${agent.name}: ${n} slash commands -> ${cmdTarget}`);
      if (skipped.length) console.log(`  Kept your existing ${skipped.join(', ')} (not Claim Auditor). Use --force to replace.`);
    }
  }

  console.log('\nDone. Audit files will live in .audit/ in your project; add it to .gitignore if the repo is public.');
  console.log('Start with: /audit <draft file> sources/ in Claude Code, or ask your agent to "audit the citations in <draft file>".');
  if (!findPython()) console.log(`Note: Python 3 was not found. ${WITHOUT_PYTHON}`);
}

const WITHOUT_PYTHON = 'Claim Auditor still works, but the agent reads every source itself and checks quotes and figures by eye. ' +
  'Install Python 3 for word-for-word checks with page numbers.';

function findPython() {
  for (const [cmd, ...args] of [['python3'], ['python'], ['py', '-3']]) {
    const r = spawnSync(cmd, [...args, '--version'], { encoding: 'utf8' });
    if (r.status === 0 && /Python 3/.test((r.stdout || '') + (r.stderr || ''))) return [cmd, ...args].join(' ');
  }
  return null;
}

// ---- chat bundle (ChatGPT, Gemini, Claude.ai Projects and any chat app) ----

function demoteHeadings(body) {
  let fence = false;
  return body.split('\n').map((line) => {
    if (/^\s*```/.test(line)) fence = !fence;
    return !fence && /^#{1,5} /.test(line) ? '#' + line : line;
  }).join('\n');
}

function buildChatBundle() {
  const text = readText(path.join(SKILL_DIR, 'SKILL.md'));
  const m = text.match(/^---\n([\s\S]*?)\n---\n?/);
  const description = m ? (m[1].match(/^description:\s*(.*)$/m) || [])[1] || '' : '';
  const body = m ? text.slice(m[0].length) : text;
  const out = ['# Claim Auditor: full instructions for chat apps', '',
    '<!-- Generated from skills/claim-auditor/SKILL.md by `npx claim-auditor chat`. Do not edit by hand. -->', '',
    'Use this file in ChatGPT, Gemini, Claude.ai or any chat app that cannot load SKILL.md folders: add it to a',
    'Project (or a Gemini skill, on its own: Gemini will not use a skill that contains `.py` files). Attach',
    '`claims.py`, `refs.py`, `extract.py` and `annotate.py` in the chat where you audit, with the draft and the sources.', '',
    '## Chat apps', '',
    'There is no project folder: wherever the instructions say `.audit/<file>`, give the user that file to download',
    '(or one code block if you cannot create files), and give the commented Word copy as a download too.',
    '`<this skill\'s folder>/scripts/<name>.py` means the attached `<name>.py`; keep `claims.py` and `refs.py` in the',
    'same folder when you run them. Put the attached sources in one folder first (unzip a .zip). `templates/report.md`',
    'means the appendix at the end of this file. Without a Python tool, follow the "Without Python" steps.', '',
    `> **When to use:** ${description}`, '',
    demoteHeadings(body.trim()), '', '---', '', '## Appendix: templates', '', '### templates/report.md', '',
    '````markdown', readText(path.join(SKILL_DIR, 'templates', 'report.md')).trim(), '````'];
  return out.join('\n') + '\n';
}

function chat(opts) {
  const outDir = path.resolve(opts.out || 'claim-auditor-chat');
  fs.mkdirSync(outDir, { recursive: true });
  fs.writeFileSync(path.join(outDir, 'claim-auditor.md'), buildChatBundle());
  for (const s of SCRIPTS) fs.copyFileSync(path.join(SKILL_DIR, 'scripts', s), path.join(outDir, s));
  if (path.resolve(CHAT_DIR) !== outDir) fs.copyFileSync(path.join(CHAT_DIR, 'INSTRUCTIONS.md'), path.join(outDir, 'INSTRUCTIONS.md'));
  console.log(`Chat bundle written to ${outDir}`);
  console.log('  INSTRUCTIONS.md   paste into the Project (or Gemini skill) instructions');
  console.log('  claim-auditor.md  add to the Project files (or the Gemini skill)');
  console.log('  claims.py, refs.py, extract.py, annotate.py  attach in the chat where you audit (word-for-word checks with');
  console.log('                    page numbers, and the report as comments in a copy of a Word draft)');
}

// ---- info ----

function agents() {
  console.log('Agent id         Project path        Global path');
  for (const [id, a] of Object.entries(AGENTS)) console.log(`${id.padEnd(17)}${a.project.padEnd(20)}${a.global}`);
  console.log('\nOther agents: npx skills add Jzrmanzano/claim-auditor -a <agent>');
  console.log('Chat apps (ChatGPT, Gemini, Claude.ai): npx claim-auditor chat');
}

function doctor() {
  const py = findPython();
  console.log(`Node ${process.version}`);
  console.log(py ? `Python: ${py}` : `Python 3: not found. ${WITHOUT_PYTHON}`);
  if (py) {
    const [cmd, ...args] = py.split(' ');
    const pdf = spawnSync(cmd, [...args, '-c', 'import pypdf'], { encoding: 'utf8' }).status === 0;
    console.log(pdf ? 'pypdf: installed (reads PDF files)' : `pypdf: not installed. To read PDF files: ${py} -m pip install pypdf`);
  }
  const detected = detectAgents();
  console.log('Agents detected: ' + (detected.length ? detected.map((id) => AGENTS[id].name).join(', ') : 'none'));
  const places = new Set();
  for (const a of Object.values(AGENTS)) { places.add(path.resolve(a.project)); places.add(home(a.global)); }
  const installed = [...places].filter((p) => fs.existsSync(path.join(p, SKILL, 'SKILL.md')));
  console.log('Claim Auditor installed at: ' + (installed.length ? '\n  ' + installed.join('\n  ') : 'nowhere yet (run: npx claim-auditor install)'));
}

function help() {
  console.log(`Claim Auditor: check that your sources say what your thesis says they say

Usage
  npx claim-auditor install              install into this project for every agent found on this computer
  npx claim-auditor install -a codex     pick agents (comma-separated, see "agents")
  npx claim-auditor install --all        every agent listed in "agents"
  npx claim-auditor install --global     install for all your projects instead of this one
  npx claim-auditor chat [--out dir]     files for ChatGPT, Gemini or Claude.ai Projects
  npx claim-auditor agents               supported agents and where skills go
  npx claim-auditor doctor               check Python and where Claim Auditor is installed

Claude Code plugin:  /plugin install claim-auditor@claim-auditor (after /plugin marketplace add Jzrmanzano/claim-auditor)
Other agents:        npx skills add Jzrmanzano/claim-auditor`);
}

if (require.main === module) {
  const opts = parseArgs(process.argv.slice(2));
  const cmd = opts._[0] || 'help';
  const commands = { install, i: install, chat, agents, doctor, help };
  if (!commands[cmd]) { console.error(`Unknown command: ${cmd}\n`); help(); process.exit(1); }
  commands[cmd](opts);
}

module.exports = { AGENTS, buildChatBundle };
