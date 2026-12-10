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

test('a file is matched only when it names the author, never on a similar title alone', { skip: !PY && 'no Python' }, () => {
  const dir = tmp();
  const src = path.join(dir, 'sources');
  fs.mkdirSync(src);
  const write = (name, text) => fs.writeFileSync(path.join(src, name), text);
  write('scan-003.md', '# Effects of online enrollment on waiting time\n\nJose Santos, 2019\n\nWaiting time fell.\n');
  write('deped-order-3-2022.md', '# DepEd Order No. 3, s. 2022\n\nGuidelines on digital school records.\n');
  write('ReyesCruz2021.md', '# Student preferences for online services\n\n62% preferred online enrollment.\n');
  write('cruz-paper.md', '# Enrollment in Ilocos\n\nJ. De la Cruz (2020)\n\nEnrollment rose.\n');
  write('rights-of-students.md', '# Rights of students in enrollment\n\nM. Santos (2017)\n\nEnrollment is a right.\n');
  fs.writeFileSync(path.join(dir, 'draft.md'), [
    '# Chapter 2', '',
    'Waiting time fell (Santos, 2019). Schools keep digital records (DepEd, 2022).',
    'Most students preferred online enrollment (Reyes & Cruz, 2021). Enrollment rose (dela Cruz, 2020).',
    'Enrollment is a right (Tan, 2017).', '',
    '# References', '',
    'dela Cruz, J. (2020). Enrollment in Ilocos.', '',
    'Department of Education. (2022). DepEd Order No. 3, s. 2022: Guidelines on digital school records.', '',
    'Reyes, A., & Cruz, B. (2021). Student preferences for online services.', '',
    'Santos, J. (2019). Effects of online enrollment on waiting time.', '',
    'Tan, C. (2017). Rights of students in enrollment.', ''].join('\n'));
  const out = claims([path.join(dir, 'draft.md'), '--sources', src]);
  // A messy file name, with the author on the first page.
  assert.match(block(out, 'A1'), /`scan-003\.md` \(matched/);
  // An organization named by its abbreviation in the file name.
  assert.match(block(out, 'A2'), /`deped-order-3-2022\.md` \(matched/);
  // Authors run together in the file name.
  assert.match(block(out, 'A3'), /`ReyesCruz2021\.md` \(matched/);
  // "dela Cruz" in the reference list, "De la Cruz" in the file.
  assert.match(block(out, 'A4'), /`cruz-paper\.md` \(matched/);
  // Same title, but by Santos: "Tan" is not found inside "santos", so the file is offered, not used.
  assert.match(block(out, 'A5'), /none found\*\* \(`rights-of-students\.md` has a similar title but does not name the author; if it is this source, add `Tan 2017 = rights-of-students\.md` to a sources map\)/);
  assert.match(out, /## Cited sources with no file[\s\S]*Tan, C\. \(2017\)[\s\S]*claims A5/);
});

test('a wrong year points to the listed work, and Filipino research claims need a citation', { skip: !PY && 'no Python' }, () => {
  const dir = tmp();
  fs.writeFileSync(path.join(dir, 'draft.md'), [
    '# Kabanata 2', '',
    'Mas mabilis ang online enrollment (Santos, 2018).', '',
    'Mas gusto ng mga estudyante ang online (Lim, 2020).', '',
    'Bumaba ang gastos (Cruz, 2018).', '',
    'Ayon sa mga pag-aaral, mas gusto ng mga estudyante ang online enrollment.', '',
    'Ayon sa pag-aaral na ito, 80% ang sang-ayon.', '',
    '# References', '',
    'Lim, R. (2016). An earlier study.', '',
    'Lim, R., Ramos, P., & Villanueva, J. (2018). Design and evaluation of an online enrollment system for a state university.', '',
    'Reyes, A., & Cruz, B. (2021). Student preferences for online services in state universities.', '',
    'Santos, J. (2019). Effects of online enrollment on student waiting time.', ''].join('\n'));
  const out = claims([path.join(dir, 'draft.md'), '--sources', path.join(SAMPLE, 'sources')]);
  // One work by the author: the year is flagged and the claim is still checked against that work's file.
  assert.match(block(out, 'A1'), /Santos \(2018\)\*\* → Santos, J\. \(2019\)/);
  assert.match(block(out, 'A1'), /Year differs\*\*: the reference list has Santos, J \(2019\)\. Checked against that work/);
  assert.match(block(out, 'A1'), /`santos-2019\.md` \(matched/);
  // Two works by the author: which one is meant is unclear, so nothing is checked.
  assert.match(block(out, 'A2'), /Lim \(2020\)\*\* → NO ENTRY WITH THIS YEAR/);
  assert.match(block(out, 'A2'), /Several works by this author/);
  assert.match(out, /## Year differs from the reference list\s+- Santos \(2018\): the list has Santos, J \(2019\) \(first in A1\)\s+- Lim \(2020\): the list has Lim, R \(2016\); Lim, R\., Ramos, P\., & Villanueva, J \(2018\) \(first in A2\)/);
  // A second author is not taken for the first: Cruz (2018) is not Reyes & Cruz (2021).
  assert.match(out, /## Cited in the text but not in the reference list\s+- Cruz \(2018\) \(first in A3\)/);
  // "Ayon sa mga pag-aaral" needs a citation; "ayon sa pag-aaral na ito" is the student's own study.
  assert.match(out, /may need a citation[^\n]*\r?\n\r?\n- Kabanata 2: Ayon sa mga pag-aaral, mas gusto/);
  assert.doesNotMatch(out, /- Kabanata 2: Ayon sa pag-aaral na ito/);
});

test('a reference list headed in Filipino is found, and ends at the appendices', { skip: !PY && 'no Python' }, () => {
  const dir = tmp();
  fs.mkdirSync(path.join(dir, 'sources'));
  fs.writeFileSync(path.join(dir, 'draft.md'), [
    '# Kabanata 2', '',
    'Mabilis ang online enrollment (Santos, 2019). Ginamit ang talatanungan ni Fake (2001).', '',
    '# Talasanggunian', '',
    'Santos, J. (2019). Effects of online enrollment on student waiting time.', '',
    '## Apendiks A', '',
    'Talatanungan (Fake, 2001)', ''].join('\n'));
  const out = claims([path.join(dir, 'draft.md'), '--sources', path.join(dir, 'sources')]);
  assert.match(block(out, 'A1'), /Santos \(2019\)\*\* → Santos, J\. \(2019\)/);
  // The appendix is not part of the list, so Fake (2001) is not a reference.
  assert.match(block(out, 'A2'), /Fake \(2001\)\*\* → NOT IN THE REFERENCE LIST/);
  // In a PDF, the Filipino headings are found too.
  const code = 'import sys; sys.path.insert(0, sys.argv[1]); from extract import pdf_heading_level as h\n' +
    'cases = [("TALASANGGUNIAN",1),("MGA SANGGUNIAN",1),("BIBLIOGRAPIYA",1),("MGA APENDIKS",1),("APENDIKS A",2),' +
    '("Apendiks B: Talatanungan",2),("DAHONG-DAGDAG C",2),("Apendiks ang talatanungan na ginamit",0)]\n' +
    'bad = [c for c in cases if h(c[0]) != c[1]]\nprint(bad); sys.exit(1 if bad else 0)';
  const r = spawnSync(PY[0], [...PY.slice(1), '-c', code, path.dirname(CLAIMS)], { encoding: 'utf8' });
  assert.strictEqual(r.status, 0, r.stdout + r.stderr);
});

test('a quotation is found across a page break, around an ellipsis or brackets, and in single quotation marks', { skip: !PY && 'no Python' }, () => {
  const dir = tmp();
  fs.mkdirSync(path.join(dir, 'sources'));
  fs.writeFileSync(path.join(dir, 'sources', 'garcia-2020.md'), [
    '# Problems of manual enrollment', '', 'Maria Garcia, 2020', '',
    '[p. 4 · PDF page 4]', '', 'Interviews showed that manual enrollment is a slow and tir-', '',
    '[p. 5 · PDF page 5]', '', 'ing process for both students and registrar staff, especially in the first week.', ''].join('\n'));
  fs.writeFileSync(path.join(dir, 'draft.md'), [
    '# Chapter 2', '',
    'Garcia (2020) called it "a slow and tiring process for both students and registrar staff" (p. 4).', '',
    'Garcia (2020) called it "a slow and tiring process ... for both students" (p. 4).', '',
    'Garcia (2020) wrote that "[I]nterviews [with staff] showed that manual enrollment is a slow [sic]" (p. 4).', '',
    'Garcia (2020) called it \'a slow and tiring process for both students\' (p. 4).', '',
    'Garcia (2020) called it "a slow and tiring process ... for all the parents" (p. 4).', '',
    'The school\'s rule is that students\' records stay with the registrar (Garcia, 2020).', '',
    '# References', '', 'Garcia, M. (2020). Problems of manual enrollment. Journal.', ''].join('\n'));
  const out = claims([path.join(dir, 'draft.md'), '--sources', path.join(dir, 'sources')]);
  // Across the page break, even with the word hyphenated there.
  assert.match(block(out, 'A1'), /found word for word, pp\. 4–5/);
  // The words around an ellipsis, and around square brackets, in order.
  assert.match(block(out, 'A2'), /found word for word \(the words around the ellipsis or square brackets, in order\), pp\. 4–5/);
  assert.match(block(out, 'A3'), /found word for word \(the words around the ellipsis or square brackets, in order\), p\. 4/);
  // Single quotation marks.
  assert.match(block(out, 'A4'), /Quote "a slow and tiring process for both students": found word for word, pp\. 4–5/);
  // A part that is not in the source is named.
  assert.match(block(out, 'A5'), /NOT word for word: the longest matching run is \d+% of the part "for all the parents"/);
  // Apostrophes are not quotation marks.
  assert.doesNotMatch(block(out, 'A6'), /Quote/);
});

test('each row of a table is a claim, with its author and year cells read as a citation', { skip: !PY && 'no Python' }, () => {
  const dir = tmp();
  fs.writeFileSync(path.join(dir, 'draft.md'), [
    '# Chapter 2', '', '[p. 14 · PDF page 22]', '',
    'Table 2.1. Synthesis of related studies', '',
    '| Author | Year | Findings |', '|---|---|---|',
    '| Santos | 2019 | Online enrollment proved to cut waiting time in every state university |',
    '| Reyes & Cruz, 2021 | | 72% preferred online enrollment |',
    '| Lim et al. (2018) | 2018 | Processing time fell from 45 to 12 minutes |', '',
    'Mas mabilis ang online (Santos, 2019).', '',
    '| Author | Findings |', '|---|---|', '| Tan (2017) | Paper use fell by half |', '',
    '| Region | Source |', '|---|---|', '| Ilocos | Census, 2020 |', '',
    '# References', '',
    'Lim, R., Ramos, P., & Villanueva, J. (2018). Design and evaluation of an online enrollment system for a state university.', '',
    'Reyes, A., & Cruz, B. (2021). Student preferences for online services in state universities.', '',
    'Santos, J. (2019). Effects of online enrollment on student waiting time.', ''].join('\n'));
  const out = claims([path.join(dir, 'draft.md'), '--sources', path.join(SAMPLE, 'sources')]);
  assert.match(out, /Citations: author-date\. 5 cited sentences/);
  // The table's caption and the row number locate the claim; the author and year columns make the citation.
  assert.match(block(out, 'A1'), /^## A1 · Chapter 2, p\. 14, Table 2\.1 row 1\r?\n\r?\n> Santos \(2019\) \| Online enrollment proved/);
  assert.match(block(out, 'A1'), /`santos-2019\.md` \(matched/);
  // "Reyes & Cruz, 2021" in one cell is a citation too.
  assert.match(block(out, 'A2'), /Reyes & Cruz \(2021\)\*\* → Reyes, A\., & Cruz, B\./);
  assert.match(block(out, 'A2'), /72%: not in the source/);
  // A year column is not a figure to check.
  assert.match(block(out, 'A3'), /Figures: 45: p\. 26; 12: p\. 26\r?\n/);
  // A table with no caption before it.
  assert.match(out, /## A5 · Chapter 2, p\. 14, table row 1/);
  assert.match(out, /## Cited in the text but not in the reference list\s+- Tan \(2017\) \(first in A5\)\r?\n\r?\n/);
  // "Census, 2020" outside the Author (or first) column is not taken for a citation.
  assert.doesNotMatch(out, /Census/);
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
