'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');

const ROOT = path.resolve(__dirname, '..');
const CLI = path.join(ROOT, 'cli', 'claim-auditor.js');
const CLAIMS = path.join(ROOT, 'skills', 'claim-auditor', 'scripts', 'claims.py');
const SAMPLE = path.join(ROOT, 'examples', 'sample');

function python() {
  for (const [cmd, ...args] of [['python3'], ['python'], ['py', '-3']]) {
    const r = spawnSync(cmd, [...args, '--version'], { encoding: 'utf8' });
    if (r.status === 0 && /Python 3/.test((r.stdout || '') + (r.stderr || ''))) return [cmd, ...args];
  }
  return null;
}
const PY = python();
const hasPypdf = PY && spawnSync(PY[0], [...PY.slice(1), '-c', 'import pypdf']).status === 0;
const tmp = () => fs.mkdtempSync(path.join(os.tmpdir(), 'claim-auditor-'));

function claims(args) {
  const r = spawnSync(PY[0], [...PY.slice(1), CLAIMS, ...args], { encoding: 'utf8' });
  assert.strictEqual(r.status, 0, r.stderr);
  return r.stdout;
}

function block(text, id) {
  const start = text.indexOf(`## ${id} ·`);
  assert.ok(start >= 0, `${id} is in the evidence`);
  const next = text.indexOf('\n## ', start + 1);
  return text.slice(start, next < 0 ? undefined : next);
}

test('sample chapter: every planted problem shows up in the evidence', { skip: !PY && 'no Python' }, () => {
  const out = claims([path.join(SAMPLE, 'draft.md'), '--sources', path.join(SAMPLE, 'sources')]);
  assert.match(out, /Citations: author-date\. 8 cited sentences, 5 source files read\./);
  // A1: the overstated claim reaches the passage that says "suggest" and "one campus".
  assert.match(block(out, 'A1'), /santos-2019\.md/);
  assert.match(block(out, 'A1'), /results suggest/);
  // A2: the changed figure.
  assert.match(block(out, 'A2'), /72%: not in the source/);
  assert.match(block(out, 'A2'), /62% preferred online enrollment/);
  // A3: the misquote, with the closest wording and page.
  assert.match(block(out, 'A3'), /NOT word for word.*p\. 4/);
  // A4: figures found, on the right page.
  assert.match(block(out, 'A4'), /45: p\. 26; 12: p\. 26/);
  // A5: "as cited in".
  assert.match(block(out, 'A5'), /Secondary citation/);
  assert.match(block(out, 'A5'), /mendoza-2020\.md/);
  // A6: DepEd resolves to the Department of Education entry, which has no file.
  assert.match(block(out, 'A6'), /Department of Education\. \(2022\)/);
  assert.match(out, /## Cited sources with no file[\s\S]*Department of Education[\s\S]*claims A6/);
  // A7: not in the reference list.
  assert.match(out, /## Cited in the text but not in the reference list\s+- Tan \(2017\) \(first in A7\)/);
  // A8: copied wording, no quotation marks.
  assert.match(block(out, 'A8'), /Copied wording\*\*: \d+ words match the source word for word/);
  // A sentence reporting research with no citation.
  assert.match(out, /may need a citation[\s\S]*Studies show that most Filipino students own a smartphone\./);
});

test('numbered citations against Word and PDF sources', { skip: !(PY && hasPypdf) && 'no Python or pypdf' }, () => {
  const dir = tmp();
  assert.strictEqual(spawnSync(PY[0], [...PY.slice(1), path.join(__dirname, 'make_sources.py'), path.join(dir, 'src')]).status, 0);
  fs.writeFileSync(path.join(dir, 'draft.md'), [
    '# Chapter 1', '',
    'Nearly all students own a smartphone [1]. Cloud hosting cut hosting costs by 40% [2]. Another source agrees [3].', '',
    '## References', '',
    '[1] M. Bautista, "Mobile phone ownership among Filipino students," Phil. J. ICT, vol. 2, 2023.',
    '[2] K. Torres, "Cloud hosting for school systems," in Proc. NCITE, 2022.',
    '[3] P. Ramos, "An unrelated work," 2020.', ''].join('\n'));
  const cache = path.join(dir, 'cache');
  const out = claims([path.join(dir, 'draft.md'), '--sources', path.join(dir, 'src'), '--cache', cache]);
  assert.match(out, /Citations: numbered\./);
  assert.match(block(out, 'A1'), /bautista\.docx/);
  assert.match(block(out, 'A1'), /94\.5% own a smartphone/);
  assert.match(block(out, 'A2'), /torres2022\.pdf/);
  assert.match(block(out, 'A2'), /40%: not in the source/);
  assert.match(block(out, 'A2'), /p\. 2 \(match/);
  assert.match(block(out, 'A3'), /Source file: \*\*none found\*\*/);
  assert.ok(fs.existsSync(path.join(cache, 'torres2022.md')), 'converted sources are cached');
});

test('a sources map overrides the automatic match', { skip: !PY && 'no Python' }, () => {
  const dir = tmp();
  const map = path.join(dir, 'map.txt');
  fs.writeFileSync(map, 'Lim 2018 = mendoza-2020.md\n');
  const out = claims([path.join(SAMPLE, 'draft.md'), '--sources', path.join(SAMPLE, 'sources'), '--map', map]);
  assert.match(block(out, 'A4'), /mendoza-2020\.md` \(sources map\)/);
  fs.writeFileSync(map, 'Lim 2018 = missing.pdf\n');
  const r = spawnSync(PY[0], [...PY.slice(1), CLAIMS, path.join(SAMPLE, 'draft.md'), '--sources', path.join(SAMPLE, 'sources'), '--map', map],
    { encoding: 'utf8' });
  assert.notStrictEqual(r.status, 0);
  assert.match(r.stderr, /missing\.pdf, which is not in the sources folder/);
});

test('one sentence against one file', { skip: !PY && 'no Python' }, () => {
  const out = claims(['--sentence', 'Garcia called manual enrollment "a slow and tiring process" (p. 4).',
    '--sources', path.join(SAMPLE, 'sources', 'garcia-ijoe-2020.txt')]);
  assert.match(out, /found word for word, p\. 4/);
});

test('organization abbreviations match their full names', { skip: !PY && 'no Python' }, () => {
  const code = 'import sys; sys.path.insert(0, sys.argv[1]); from claims import abbreviates as a\n' +
    'pairs = [("CHED","Commission on Higher Education",1),("DOH","Department of Health",1),("DepEd","Department of Education",1),' +
    '("PSA","Philippine Statistics Authority",1),("DepEd","Department of Health",0),("Santos","Santos, J.",0)]\n' +
    'bad = [p for p in pairs if a(p[0], p[1]) != bool(p[2])]\nprint(bad); sys.exit(1 if bad else 0)';
  const r = spawnSync(PY[0], [...PY.slice(1), '-c', code, path.dirname(CLAIMS)], { encoding: 'utf8' });
  assert.strictEqual(r.status, 0, r.stdout + r.stderr);
});

test('Filipino and non-Latin citations resolve to their references', { skip: !PY && 'no Python' }, () => {
  const dir = tmp();
  fs.mkdirSync(path.join(dir, 'sources'));
  fs.writeFileSync(path.join(dir, 'draft.md'), [
    '# Kabanata 2', '',
    'Mas gusto ng mga estudyante ang online (Reyes at iba pa, 2021).',
    'Pumayag ang mga guro (Mendoza, 2020, na sinipi sa Garcia, 2020).',
    'Bumilis ang proseso. dela Cruz (2020) studied enrollment in Ilocos.',
    'Иванов (2015) reported lower costs. The same held in Beijing (王小明, 2018).',
    'Ávila (2019) disagreed (Reyes at Cruz, 2021).', '',
    '# References', '',
    'Ávila, R. (2019). Desacuerdo.', '',
    'dela Cruz, J. (2020). Enrollment in Ilocos.', '',
    'Garcia, A. (2020). Teachers.', '',
    'Reyes, A., & Cruz, B. (2021). Online enrollment.', '',
    'Иванов, И. И. (2015). Затраты.', '',
    '王小明. (2018). 标题.', ''].join('\n'));
  const out = claims([path.join(dir, 'draft.md'), '--sources', path.join(dir, 'sources')]);
  assert.doesNotMatch(out, /not in the reference list/i);
  // "at iba pa" is "et al."
  assert.match(block(out, 'A1'), /Reyes \(2021\)\*\* → Reyes, A\., & Cruz, B\. \(2021\)/);
  // "na sinipi sa" is "as cited in": only the citing source is checked.
  assert.match(block(out, 'A2'), /Secondary citation/);
  assert.match(block(out, 'A2'), /Garcia \(2020\)\*\* → Garcia, A\. \(2020\)/);
  assert.doesNotMatch(block(out, 'A2'), /\*\*Mendoza/);
  // A sentence that starts with "dela Cruz" is a sentence of its own.
  assert.match(block(out, 'A3'), /^## A3 · .*\r?\n\r?\n> dela Cruz \(2020\) studied/);
  // Names in Cyrillic and Chinese, and an accented capital that starts a sentence.
  assert.match(block(out, 'A4'), /Иванов \(2015\)\*\* → Иванов, И\. И\. \(2015\)/);
  assert.match(block(out, 'A5'), /王小明 \(2018\)\*\* → 王小明\. \(2018\)/);
  assert.match(block(out, 'A6'), /Ávila \(2019\)\*\* → Ávila, R\./);
  assert.match(block(out, 'A6'), /Reyes \(2021\)\*\* → Reyes, A\., & Cruz, B\./);
});

test('install copies the skill and commands, and keeps someone else\'s /audit', () => {
  const dir = tmp();
  const cmds = path.join(dir, '.claude', 'commands');
  fs.mkdirSync(cmds, { recursive: true });
  fs.writeFileSync(path.join(cmds, 'audit.md'), 'Run the security audit.\n');
  const r = spawnSync(process.execPath, [CLI, 'install', '--dir', dir, '-a', 'claude-code,codex'], { encoding: 'utf8' });
  assert.strictEqual(r.status, 0, r.stderr);
  for (const f of ['SKILL.md', 'scripts/claims.py', 'scripts/refs.py', 'scripts/extract.py', 'templates/report.md']) {
    assert.ok(fs.existsSync(path.join(dir, '.claude', 'skills', 'claim-auditor', f)), f);
    assert.ok(fs.existsSync(path.join(dir, '.agents', 'skills', 'claim-auditor', f)), f);
  }
  assert.strictEqual(fs.readFileSync(path.join(cmds, 'audit.md'), 'utf8'), 'Run the security audit.\n');
  assert.ok(fs.existsSync(path.join(cmds, 'audit-claim.md')));
  assert.match(r.stdout, /Kept your existing \/audit/);
});

test('the chat bundle in chat/ is up to date', () => {
  const { buildChatBundle } = require(CLI);
  assert.strictEqual(fs.readFileSync(path.join(ROOT, 'chat', 'claim-auditor.md'), 'utf8'), buildChatBundle(),
    'run "npm run build" after changing SKILL.md or the template');
  for (const s of ['claims.py', 'refs.py', 'extract.py']) {
    assert.strictEqual(fs.readFileSync(path.join(ROOT, 'chat', s), 'utf8'),
      fs.readFileSync(path.join(ROOT, 'skills', 'claim-auditor', 'scripts', s), 'utf8'), `chat/${s} is stale: run "npm run build"`);
  }
});

test('versions agree', () => {
  const pkg = require(path.join(ROOT, 'package.json')).version;
  assert.strictEqual(require(path.join(ROOT, '.claude-plugin', 'plugin.json')).version, pkg);
  assert.strictEqual(require(path.join(ROOT, '.claude-plugin', 'marketplace.json')).plugins[0].version, pkg);
});
