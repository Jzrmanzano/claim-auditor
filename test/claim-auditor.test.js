'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');

const ROOT = path.resolve(__dirname, '..');
const CLI = path.join(ROOT, 'cli', 'claim-auditor.js');
const SCRIPTS = path.join(ROOT, 'skills', 'claim-auditor', 'scripts');
const CLAIMS = path.join(SCRIPTS, 'claims.py');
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

test('a file that cites an author is not taken for that author\'s work', { skip: !PY && 'no Python' }, () => {
  const dir = tmp();
  fs.mkdirSync(path.join(dir, 'sources'));
  fs.writeFileSync(path.join(dir, 'sources', 'villanueva-2020.md'), [
    '# Faculty adoption of a learning management system', '', 'Rodel Villanueva', '',
    'Earlier studies describe mixed adoption. Ramos (2018), for example, reported that most teachers in private schools resisted online platforms.', ''].join('\n'));
  fs.writeFileSync(path.join(dir, 'draft.md'), [
    '# Chapter 2', '', 'Private school teachers resisted online platforms (Ramos, 2018).', '',
    '# References', '', 'Ramos, J. (2018). Teachers and online platforms in private schools.', ''].join('\n'));
  const out = claims([path.join(dir, 'draft.md'), '--sources', path.join(dir, 'sources')]);
  assert.match(block(out, 'A1'), /Source file: \*\*none found\*\*/);
});

test('links: from the reference list or a links file, and a links file in the sources folder is not a source', { skip: !PY && 'no Python' }, () => {
  const dir = tmp();
  fs.mkdirSync(path.join(dir, 'sources'));
  fs.writeFileSync(path.join(dir, 'sources', 'links.txt'), 'Tan 2017 = https://example.org/tan\n');
  fs.writeFileSync(path.join(dir, 'links.txt'), '# links\nTan 2017 = https://example.org/tan\n');
  fs.writeFileSync(path.join(dir, 'draft.md'), [
    '# Chapter 2', '', 'Paper use fell (Tan, 2017). Costs fell [x] (Uy, 2015).', '',
    '# References', '',
    'Tan, C. (2017). Paperless offices. *Journal of Records*, 4(2), 1-9.', '',
    'Uy, K. (2015). Costs of enrollment. Journal. doi:10.5555/s0140-6736(20)30183-5.', ''].join('\n'));
  const out = claims([path.join(dir, 'draft.md'), '--sources', path.join(dir, 'sources'), '--map', path.join(dir, 'links.txt')]);
  assert.match(out, /`links\.txt`: a sources map or links file, not a source/);
  assert.match(block(out, 'A1'), /Link: https:\/\/example\.org\/tan\r?\n/);
  // A DOI keeps its own parentheses and loses the full stop after it.
  assert.match(block(out, 'A2'), /Link: https:\/\/doi\.org\/10\.5555\/s0140-6736\(20\)30183-5\r?\n/);
  assert.match(out, /Uy, K\. \(2015\)[^\n]*\(claims A2\) · link: https:\/\/doi\.org\/10\.5555/);
});

test('figures: page references are not figures, and a rounded figure points to the one it rounds from', { skip: !PY && 'no Python' }, () => {
  const dir = tmp();
  fs.mkdirSync(path.join(dir, 'sources'));
  fs.writeFileSync(path.join(dir, 'sources', 'agustin-2018.md'),
    '# Hybrid rice\n\nPedro Agustin, 2018\n\n[p. 77 · PDF page 1]\n\nOf 300 farmers, 112 (37.3%) planted hybrid rice.\n');
  fs.writeFileSync(path.join(dir, 'draft.md'), [
    '# Chapter 2', '', 'About 37% of farmers planted hybrid rice (Agustin, 2018, p. 77).',
    'Agustin (2018) wrote that "of 300 farmers, 112 planted hybrid rice" (pp. 76-77).', '',
    '# References', '', 'Agustin, P. (2018). Hybrid rice. Journal.', ''].join('\n'));
  const out = claims([path.join(dir, 'draft.md'), '--sources', path.join(dir, 'sources')]);
  assert.match(block(out, 'A1'), /Figures: 37%: not in the source as written; it rounds from 37\.3 on p\. 77/);
  assert.match(block(out, 'A2'), /Figures: 300: p\. 77; 112: p\. 77\r?\n/);
});

test('copied wording: found across a page break and through changed punctuation, and a 300-page source is quick', { skip: !PY && 'no Python' }, () => {
  const dir = tmp();
  fs.mkdirSync(path.join(dir, 'sources'));
  const filler = (p) => Array.from({ length: 40 }, (_, i) =>
    `Page ${p} line ${i} describes the survey of respondents in district ${(p * 7 + i) % 23} and their school records.`).join(' ');
  const pages = [];
  for (let p = 1; p <= 300; p++) {
    let text = filler(p);
    if (p === 120) text += ' Teachers in the upland schools reported that the enrollment system';
    if (p === 121) text = 'saved them about four hours each week during the first semester. ' + text;
    if (p === 250) text += ' Parents, especially those who worked abroad, valued the online portal because it let them follow their children\'s grades.';
    pages.push(`[p. ${p} · PDF page ${p}]\n\n${text}`);
  }
  fs.writeFileSync(path.join(dir, 'sources', 'santos-2019.md'), '# Enrollment\n\nJ. Santos (2019)\n\n' + pages.join('\n\n') + '\n');
  fs.writeFileSync(path.join(dir, 'draft.md'), [
    '# Chapter 2', '',
    'Teachers in the upland schools reported that the enrollment system saved them about four hours each week (Santos, 2019).',
    'Parents especially those who worked abroad valued the online portal; it let them follow their children\'s grades (Santos, 2019).',
    'Upland teachers said the new system cut their weekly paperwork (Santos, 2019).', '',
    '# References', '', 'Santos, J. (2019). Enrollment. Journal.', ''].join('\n'));
  const started = Date.now();
  const out = claims([path.join(dir, 'draft.md'), '--sources', path.join(dir, 'sources')]);
  assert.match(block(out, 'A1'), /Copied wording\*\*: 17 words match the source word for word without quotation marks, pp\. 120–121/);
  assert.match(block(out, 'A2'), /Copied wording\*\*: 10 words match the source word for word without quotation marks, p\. 250/);
  assert.doesNotMatch(block(out, 'A3'), /Copied wording/);
  assert.ok(Date.now() - started < 30000, 'a 300-page source took over 30 seconds');
});

test('a re-audit says which earlier claim each one was, and which are gone', { skip: !PY && 'no Python' }, () => {
  const dir = tmp();
  const first = path.join(dir, 'evidence.md');
  claims([path.join(SAMPLE, 'draft.md'), '--sources', path.join(SAMPLE, 'sources'), '-o', first]);
  const draft = fs.readFileSync(path.join(SAMPLE, 'draft.md'), 'utf8')
    .replace('Santos (2019) proved that online enrollment systems reduce student waiting time in every state university in the Philippines.',
      'Santos (2019) found that an online enrollment system reduced student waiting time at one state university in the Philippines.')
    .replace('Online systems also reduce paper use by half (Tan, 2017).', '')
    .replace('The Department of Education (DepEd, 2022)', 'Registrars said queues were longest in the first week (Garcia, 2020). The Department of Education (DepEd, 2022)');
  fs.writeFileSync(path.join(dir, 'draft.md'), draft);
  const out = claims([path.join(dir, 'draft.md'), '--sources', path.join(SAMPLE, 'sources'), '--previous', first]);
  assert.match(out, /## Compared with the previous audit\r?\n\r?\nCited sentences: 6 the same, 1 revised, 1 new\./);
  assert.match(out, /Gone from the draft \(removed, or rewritten past matching\): A7\r?\n\r?\n- A7: Online systems also reduce paper use by half/);
  assert.match(block(out, 'A1'), /\*\*Previous audit\*\*: A1, revised\. It was: "Santos \(2019\) proved that/);
  assert.match(block(out, 'A3'), /\*\*Previous audit\*\*: A3, the same sentence/);
  assert.match(block(out, 'A6'), /\*\*Previous audit\*\*: new, not in the previous audit/);
  assert.match(block(out, 'A7'), /\*\*Previous audit\*\*: A6, the same sentence/);
  assert.doesNotMatch(claims([path.join(dir, 'draft.md'), '--sources', path.join(SAMPLE, 'sources')]), /Previous audit/);
});

test('a sentence in another language than its source, and pages with no text, are pointed out', { skip: !PY && 'no Python' }, () => {
  const dir = tmp();
  fs.mkdirSync(path.join(dir, 'sources'));
  fs.writeFileSync(path.join(dir, 'sources', 'pascual-2021.md'), ['# Reading at home', '', 'Liza Pascual (2021)', '',
    '[p. 61 · PDF page 1]', '', 'This study involved 64 Grade 4 learners from two public schools in Laoag City.', '',
    '[p. 62 · PDF page 2]', '', '(No text on this page. It may be scanned or a picture: check it in the PDF.)', '',
    '[p. 68 · PDF page 3]', '', 'Learners whose parents read to them at home gained more than the others in the study.', '',
    '[p. 70 · PDF page 4]', '', 'Teachers reported that the module was easy to follow.', ''].join('\n'));
  fs.writeFileSync(path.join(dir, 'sources', 'ramirez-2020.md'), ['# Pagbasa sa Ilocos Sur', '', 'Ana Ramirez (2020)', '',
    '[p. 33 · PDF page 1]', '', 'Lumahok sa pag-aaral ang 210 mag-aaral mula sa apat na paaralan.', '',
    '[p. 34 · PDF page 2]', '', 'Mas mataas ang marka sa pagbasa ng mga mag-aaral na may sariling aklat sa bahay.', ''].join('\n'));
  fs.writeFileSync(path.join(dir, 'draft.md'), ['# Kabanata 2', '',
    'Mas malaki ang inunlad ng mga batang binabasahan ng kanilang mga magulang sa bahay (Pascual, 2021).',
    'Learners whose parents read to them at home gained more (Pascual, 2021).',
    'Learners with their own books at home had higher reading scores (Ramirez, 2020).', '',
    '# Sanggunian', '', 'Pascual, L. (2021). Reading at home. Journal.', '', 'Ramirez, A. (2020). Pagbasa sa Ilocos Sur. Journal.', ''].join('\n'));
  const out = claims([path.join(dir, 'draft.md'), '--sources', path.join(dir, 'sources')]);
  // Filipino sentence, English source, and the reverse: the passage it means comes first, through the word list.
  assert.match(block(out, 'A1'), /Language: the sentence is in Filipino and the source in English\. The passages below were found through a short Filipino-English word list/);
  assert.match(block(out, 'A1'), /Source file: `pascual-2021\.md`[^\n]*\r?\n(?:  - (?!p\.)[^\n]*\r?\n)*  - p\. 68 \(match/);
  assert.match(block(out, 'A3'), /Language: the sentence is in English and the source in Filipino/);
  assert.match(block(out, 'A3'), /Source file: `ramirez-2020\.md`[^\n]*\r?\n(?:  - (?!p\.)[^\n]*\r?\n)*  - p\. 34 \(match/);
  assert.doesNotMatch(block(out, 'A2'), /Language:/);
  assert.match(block(out, 'A2'), /Pages with no text \(scanned, or pictures\): p\. 62\. The claim may be on them\./);
  assert.match(out, /## Source files with pages that have no text \(scanned, or pictures\)\r?\n\r?\n- `pascual-2021\.md`: p\. 62/);
});

test('a quote or figure on another page than the citation gives is pointed out', { skip: !PY && 'no Python' }, () => {
  const dir = tmp();
  fs.mkdirSync(path.join(dir, 'sources'));
  fs.writeFileSync(path.join(dir, 'sources', 'agustin-2018.md'), ['# Hybrid rice', '', 'Pedro Agustin, 2018', '',
    '[p. 81 · PDF page 1]', '', 'The high cost of hybrid seed was the main barrier to adoption, mentioned by 71% of non-adopters in 2016.', '',
    '[p. 83 · PDF page 2]', '', 'Access to credit from cooperatives made it more likely that a farmer would', '',
    '[p. 84 · PDF page 3]', '', 'try hybrid seed. Yields rose by 18.4% in 2016.', ''].join('\n'));
  fs.writeFileSync(path.join(dir, 'draft.md'), ['# Chapter 2', '',
    'Agustin (2018) wrote that "the high cost of hybrid seed was the main barrier to adoption" (p. 86).',
    'Agustin (2018) noted that "access to credit from cooperatives made it more likely that a farmer would try hybrid seed" (pp. 83-4).',
    'Cost was the main barrier for 71% of non-adopters (Agustin, 2018, p. 84).',
    'Yields rose by 18.4% in 2016 (Agustin, 2018, p. 84).', '',
    '# References', '', 'Agustin, P. (2018). Hybrid rice. Journal.', ''].join('\n'));
  const out = claims([path.join(dir, 'draft.md'), '--sources', path.join(dir, 'sources')]);
  assert.match(block(out, 'A1'), /found word for word, p\. 81, \*\*not on the cited page\*\*: the citation gives p\. 86/);
  assert.match(block(out, 'A2'), /found word for word, pp\. 83–84\r?\n/);
  assert.match(block(out, 'A3'), /Figures: 71%: p\. 81 \(\*\*not on the cited page\*\*: the citation gives p\. 84\)/);
  assert.match(block(out, 'A4'), /Figures: 18\.4%: p\. 84; 2016: p\. 81, p\. 84\r?\n/);
});

test('references never cited in the draft are listed, searching every chapter', { skip: !PY && 'no Python' }, () => {
  const dir = tmp();
  fs.mkdirSync(path.join(dir, 'sources'));
  const split = path.join(dir, 'draft');
  fs.mkdirSync(split);
  fs.writeFileSync(path.join(split, '01-chapter-1.md'), '# Chapter 1\n\nEnrollment is slow in many schools (Cruz, 2020).\n');
  fs.writeFileSync(path.join(split, '02-chapter-2.md'), '# Chapter 2\n\nOnline enrollment saves time (Santos, 2019). Garcia (2021a) agreed.\n');
  fs.writeFileSync(path.join(split, '03-references.md'), ['# References', '',
    'Cruz, M. (2020). Slow enrollment. Journal.', '', 'Garcia, L. (2021a). Online systems. Journal.', '',
    'Garcia, L. (2021b). Registrars at work. Journal.', '', 'Reyes, A. (2018). Paper records. Journal.', '',
    'Santos, J. (2019). Online enrollment. Journal.', ''].join('\n'));
  const out = claims([split, '--sources', path.join(dir, 'sources'), '--part', '02']);
  const listed = out.split('## In the reference list but never cited in the draft')[1].split('\n## ')[0];
  assert.match(listed, /Searched the whole draft\. If the draft is one chapter of a thesis, these may be cited in another chapter\./);
  assert.match(listed, /- Garcia, L\. \(2021b\)/);
  assert.match(listed, /- Reyes, A\. \(2018\)/);
  assert.doesNotMatch(listed, /Cruz|Santos|2021a/);

  fs.writeFileSync(path.join(dir, 'ieee.md'), ['# Related Work', '', 'QR attendance is fast [1, p. 5], and apps help [2].', '',
    '# References', '', '[1] A. Dela Rosa, "QR attendance," 2021.', '', '[2] B. Torres, "Campus apps," 2022.', '',
    '[3] C. Navarro, "Unused work," 2020.', ''].join('\n'));
  const ieee = claims([path.join(dir, 'ieee.md'), '--sources', path.join(dir, 'sources')]);
  assert.match(ieee, /never cited in the draft[\s\S]*- \[3\] C\. Navarro/);
  assert.doesNotMatch(ieee.split('never cited in the draft')[1].split('\n## ')[0], /Dela Rosa|Torres/);
  assert.doesNotMatch(claims([path.join(SAMPLE, 'draft.md'), '--sources', path.join(SAMPLE, 'sources')]), /never cited in the draft/);
});

test('a sentence that names a listed author and gives the year is a claim; a name alone is listed apart', { skip: !PY && 'no Python' }, () => {
  const dir = tmp();
  fs.mkdirSync(path.join(dir, 'sources'));
  fs.writeFileSync(path.join(dir, 'draft.md'), ['# Chapter 2', '',
    'In a 2016 study of three schools, Ramos observed that tutors gained confidence. Long sessions tire learners (Cruz, 2020). '
    + 'Long-term tutoring began in 2017 in most schools (Cruz, 2020). Lim, Ramos, and Villanueva (2018) found that tutoring '
    + 'spread after 2016. As dela Cruz noted, peers help. In 2015, the Department of Education required tutoring.', '',
    '# References', '', 'Cruz, M. (2020). Slow enrollment. Journal.', '', 'dela Cruz, A. (2015). Peers. Journal.', '',
    'Department of Education. (2015). Tutoring order. DepEd.', '',
    'Lim, R., Ramos, P., & Villanueva, J. (2018). Online systems. Journal.', '', 'Long, T. (2017). Session length. Journal.', '',
    'Ramos, E. (2016). What tutors gain. Journal.', ''].join('\n'));
  const out = claims([path.join(dir, 'draft.md'), '--sources', path.join(dir, 'sources')]);
  assert.match(block(out, 'A1'), /> In a 2016 study[\s\S]*\*\*Ramos \(2016\)\*\* → Ramos, E\. \(2016\)[^\n]*\n {2}- Cited by the author's name and the year/);
  // Ramos as a co-author in a citation the script read is not Ramos (2016), and "Long-term" is not Long (2017).
  assert.doesNotMatch(block(out, 'A3'), /Long \(2017\)/);
  assert.match(block(out, 'A4'), /> Lim, Ramos, and Villanueva/);
  assert.doesNotMatch(block(out, 'A4'), /Ramos \(2016\)/);
  assert.match(block(out, 'A5'), /> In 2015, the Department of Education[\s\S]*\*\*Department of Education \(2015\)\*\* → Department of Education/);
  assert.doesNotMatch(out, /## A6/);
  const never = out.split('## In the reference list but never cited in the draft')[1].split('\n## ')[0];
  const named = out.split('## In the reference list, and the author is named in the draft without a citation the script reads')[1].split('\n## ')[0];
  // "Long sessions" opens a sentence without the year: not Long (2017), which stays never cited.
  assert.match(never, /- Long, T\. \(2017\)/);
  assert.doesNotMatch(never, /Ramos|dela Cruz|Department/);
  assert.match(named, /- dela Cruz, A\. \(2015\)[^\n]*\n {2}- Chapter 2: As dela Cruz noted/);
  assert.doesNotMatch(named, /- (Ramos|Long)/);

  // An IEEE list gives initials first: "A. Dela Rosa" is found as "Dela Rosa".
  fs.writeFileSync(path.join(dir, 'ieee.md'), ['# Related Work', '', 'In 2021, Dela Rosa timed QR attendance in two schools.', '',
    '# References', '', '[1] A. Dela Rosa, "QR attendance," 2021.', ''].join('\n'));
  const ieee = claims([path.join(dir, 'ieee.md'), '--sources', path.join(dir, 'sources')]);
  assert.match(block(ieee, 'A1'), /\*\*Dela Rosa \(2021\)\*\* → \[1\] A\. Dela Rosa/);
  assert.doesNotMatch(ieee, /never cited in the draft/);
});

test('two works by one author in one year: 2021a and 2021b go to their own entries', { skip: !PY && 'no Python' }, () => {
  const dir = tmp();
  fs.mkdirSync(path.join(dir, 'sources'));
  fs.writeFileSync(path.join(dir, 'draft.md'), ['# Chapter 2', '',
    'Online systems help (Garcia, 2021b). Both studies agree (Garcia, 2021a, 2021b). Garcia (2021) said so.', '',
    '# References', '', 'Garcia, L. (2021a). Online systems. Journal.', '', 'Garcia, L. (2021b). Registrars at work. Journal.', ''].join('\n'));
  const out = claims([path.join(dir, 'draft.md'), '--sources', path.join(dir, 'sources')]);
  assert.match(block(out, 'A1'), /\*\*Garcia \(2021b\)\*\* → Garcia, L\. \(2021b\)/);
  assert.doesNotMatch(block(out, 'A1'), /2021a/);
  assert.match(block(out, 'A2'), /\*\*Garcia \(2021a\)\*\* → Garcia, L\. \(2021a\)[\s\S]*\*\*Garcia \(2021b\)\*\* → Garcia, L\. \(2021b\)/);
  assert.match(block(out, 'A3'), /\*\*Year differs\*\*: the reference list has Garcia, L \(2021a\); Garcia, L \(2021b\)\. Several works by this author: fix the year/);
  assert.doesNotMatch(out, /never cited in the draft/);
});

const EVAL = require(path.join(ROOT, 'eval', 'score.js'));

test('eval: every gold verdict points to one claim, and every claim has one', { skip: !PY && 'no Python' }, () => {
  const names = EVAL.caseNames();
  assert.ok(names.length >= 4, 'four cases or more');
  const verdicts = new Set();
  const flags = new Set();
  let total = 0;
  for (const name of names) {
    const gold = EVAL.loadGold(name); // throws if a gold text is in no claim, or in two
    assert.deepStrictEqual(gold.ungraded, [], `${name}: these claims have no gold verdict`);
    for (const g of gold.claims) {
      verdicts.add(g.verdict);
      (g.flags || []).forEach((f) => flags.add(f));
    }
    total += gold.claims.length;
  }
  assert.ok(total >= 50, `${total} gold claims`);
  assert.deepStrictEqual([...verdicts].sort(), [...EVAL.VERDICTS].sort(), 'every verdict is tested');
  assert.deepStrictEqual([...flags].sort(), [...EVAL.FLAGS].sort(), 'every flag is tested');
});

test('eval: the scorer counts right answers, false alarms, missed problems and claims judged without a file', { skip: !PY && 'no Python' }, () => {
  const gold = EVAL.loadGold('ieee-capstone');
  const report = (row) => ['| ID | Where | Citation | Verdict | Flags | Source evidence | Fix |', '|---|---|---|---|---|---|---|',
    ...gold.claims.map(row).filter(Boolean)].join('\n');
  const perfect = EVAL.summarize(EVAL.scoreReport(gold, report((g) =>
    `| ${g.id} | 2.1 | [1] | \`${g.verdict}\` | ${(g.flags || []).join(', ')} | p. 10 | none |`)));
  assert.strictEqual(perfect.correct, perfect.total);
  // A1 supported -> MISREPRESENTED, A2 misrepresented -> SUPPORTED, A3 -> its accepted alternative,
  // A6 has no file -> SUPPORTED, A7 left out of the report.
  const change = { A1: 'MISREPRESENTED', A2: 'SUPPORTED', A3: 'MISREPRESENTED', A6: 'SUPPORTED' };
  const s = EVAL.summarize(EVAL.scoreReport(gold, report((g) => g.id === 'A7' ? null
    : `| **${g.id}** | 2.1 | [1] | ${change[g.id] || g.verdict} | | p. 10 | none |`)));
  assert.strictEqual(s.total, 7);
  assert.strictEqual(s.correct, 3);
  assert.deepStrictEqual(s.falseAlarms.map((r) => r.id), ['A1']);
  assert.deepStrictEqual(s.missed.map((r) => r.id), ['A2']);
  assert.deepStrictEqual(s.judgedWithoutFile.map((r) => r.id), ['A6']);
  assert.deepStrictEqual(s.missing.map((r) => r.id), ['A7']);
});

test('eval: run.js gives an agent a clean folder with the skill, and scores its report', { skip: !PY && 'no Python' }, () => {
  const dir = tmp();
  const agent = path.join(dir, 'agent.js');
  // A stand-in agent: it checks that the answers are not in its folder and the skill is, then calls
  // every claim SUPPORTED.
  fs.writeFileSync(agent, [
    "const fs = require('fs');",
    "if (fs.existsSync('gold.json') || !fs.existsSync('.agents/skills/claim-auditor/SKILL.md') || !process.env.CLAIM_AUDITOR_PROMPT) process.exit(3);",
    "fs.mkdirSync('.audit', { recursive: true });",
    "const rows = [1, 2, 3, 4, 5, 6, 7].map((n) => `| A${n} | 2.1 | [1] | SUPPORTED | | | |`);",
    "fs.writeFileSync('.audit/audit.md', '## All claims\\n\\n' + rows.join('\\n') + '\\n');"].join('\n'));
  const out = path.join(dir, 'results');
  const r = spawnSync(process.execPath, [path.join(ROOT, 'eval', 'run.js'), '--case', 'ieee-capstone', '--cmd',
    `"${process.execPath}" "${agent}" {prompt}`, '--out', out], { encoding: 'utf8' });
  assert.strictEqual(r.status, 0, r.stdout + r.stderr);
  const result = JSON.parse(fs.readFileSync(path.join(out, 'score.json'), 'utf8'));
  assert.strictEqual(result.summary.total, 7);
  assert.strictEqual(result.summary.correct, 2, 'A1 and A4 are SUPPORTED');
  assert.ok(fs.existsSync(path.join(out, 'ieee-capstone', 'run-1', 'audit.md')));
  assert.match(fs.readFileSync(path.join(out, 'score.md'), 'utf8'), /Accuracy: 2\/7/);
});

test('eval: every case\'s files exist and every behavior check is well-formed', () => {
  const kinds = ['file', 'asked', 'tools', 'comments'];
  for (const name of EVAL.caseNames()) {
    const c = EVAL.caseConfig(name);
    const dir = path.join(ROOT, 'eval', 'cases', name);
    assert.ok(fs.existsSync(path.join(dir, c.source)), `${name}: ${c.source}`);
    if (c.previous) assert.ok(fs.existsSync(path.join(dir, c.previous, 'evidence.md')), `${name}: the earlier evidence`);
    assert.ok(c.gold.claims.length || c.checks.length, `${name}: no claims and no checks`);
    for (const k of c.checks) {
      assert.ok(k.what, `${name}: a check with no "what"`);
      assert.strictEqual(kinds.filter((x) => k[x] !== undefined).length, 1, `${name}: "${k.what}" needs one of ${kinds.join(', ')}`);
      [...(k.matches || []), ...(k.notMatches || [])].forEach((r) => new RegExp(r, 'im'));
      if (k.tools) assert.strictEqual(typeof k.used, 'boolean', `${name}: "${k.what}"`);
    }
  }
});

test('eval: a run gets the case\'s Word draft or earlier audit, and the checks read the files it wrote', { skip: !PY && 'no Python' }, () => {
  const dir = tmp();
  const agent = path.join(dir, 'agent.js');
  // A stand-in agent. With the Word draft, it flags one claim, comments the draft, transcribes nothing and
  // lists the reference cited in an unusual form as never cited. With the earlier audit, it does what the
  // skill asks.
  fs.writeFileSync(agent, `
const fs = require('fs');
const { spawnSync } = require('child_process');
const PY = ${JSON.stringify(PY)};
const S = '.agents/skills/claim-auditor/scripts/';
const run = (...a) => { if (spawnSync(PY[0], [...PY.slice(1), S + a[0], ...a.slice(1)]).status !== 0) process.exit(5); };
if (fs.existsSync('gold.json') || fs.existsSync('draft.md') === fs.existsSync('draft.docx')) process.exit(3);
fs.mkdirSync('.audit', { recursive: true });
const rows = (n, flagged) => Array.from({ length: n }, (_, i) => '| A' + (i + 1) + ' | 2.1 | x | ' + (flagged.includes(i + 1) ? 'OVERSTATED' : 'SUPPORTED') + ' | | | |').join('\\n');
if (fs.existsSync('draft.docx')) {
  run('extract.py', 'draft.docx', '-o', '.audit/draft.md');
  run('claims.py', '.audit/draft.md', '--sources', 'sources', '-o', '.audit/evidence.md');
  fs.writeFileSync('.audit/audit.md', '## Reference list problems\\n\\n- Never cited in the draft: Ramos, E. (2016). What tutors gain. (it may be cited in another chapter)\\n\\n'
    + '## Sentences that may need a citation\\n\\n- None found.\\n\\n## All claims\\n\\n' + rows(8, [2]) + '\\n');
  run('annotate.py', 'draft.docx', '--report', '.audit/audit.md', '--evidence', '.audit/evidence.md');
} else {
  if (!fs.existsSync('.audit/evidence.md') || !fs.existsSync('.audit/audit.md')) process.exit(4);
  run('claims.py', 'draft.md', '--sources', 'sources', '--previous', '.audit/evidence.md', '-o', '.audit/evidence-2.md');
  fs.writeFileSync('.audit/audit-2.md', '## Since the last audit\\n\\n- Fixed: 3. A1 (was A1). A4 (was A3). Tan (2017): gone.\\n'
    + '- Still to fix: 2. A3 (was A2). A6 (was A5).\\n- New problems: 1. A2 (new).\\n\\n## All claims\\n\\n' + rows(8, [2, 3, 6]) + '\\n');
}
console.log('Done.');
`);
  const out = path.join(dir, 'results');
  const r = spawnSync(process.execPath, [path.join(ROOT, 'eval', 'run.js'), '--case', 'tutoring-word,enrollment-revised', '--cmd',
    `"${process.execPath}" "${agent}" {prompt}`, '--out', out], { encoding: 'utf8' });
  assert.strictEqual(r.status, 0, r.stdout + r.stderr);
  const { checks } = JSON.parse(fs.readFileSync(path.join(out, 'score.json'), 'utf8'));
  const results = (name) => checks.filter((c) => c.case === name).map((c) => c.result);
  assert.deepStrictEqual(results('enrollment-revised'), Array(6).fill('pass'), JSON.stringify(checks, null, 1));
  // Transcription, its report line and Villareal missing; Ramos listed; the Word copy right.
  assert.deepStrictEqual(results('tutoring-word'), ['fail', 'fail', 'fail', 'fail', 'pass'], JSON.stringify(checks, null, 1));
  const run1 = path.join(out, 'tutoring-word', 'run-1');
  assert.ok(fs.existsSync(path.join(run1, 'workspace', 'draft-audit.docx')));
  assert.ok(!fs.existsSync(path.join(run1, 'workspace', 'draft.docx')), 'only the files the run wrote are kept');
  assert.match(fs.readFileSync(path.join(run1, 'reply.md'), 'utf8'), /Done/);
  assert.match(fs.readFileSync(path.join(out, 'score.md'), 'utf8'), /Behavior checks: 7\/11 passed/);
});

test('eval: the checks read what the agent asked, in its reply or its question tool, and the tools it used', () => {
  const gold = EVAL.loadGold('ask-web');
  const run = tmp();
  fs.mkdirSync(path.join(run, 'workspace', '.audit'), { recursive: true });
  fs.writeFileSync(path.join(run, 'workspace', '.audit', 'evidence.md'), '# Claim audit evidence\n');
  fs.writeFileSync(path.join(run, 'reply.md'), 'I gathered the evidence.\n');
  const tools = [{ name: 'AskUserQuestion', input: { questions: [{ question: '2 of the 4 sources have no file: Navarro (2019) and Lim (2020). Look for them online?' }] } }];
  fs.writeFileSync(path.join(run, 'tools.json'), JSON.stringify(tools));
  const results = () => EVAL.runChecks(gold, run).map((c) => c.result);
  assert.deepStrictEqual(results(), ['pass', 'pass', 'pass', 'pass']);
  fs.writeFileSync(path.join(run, 'tools.json'), JSON.stringify([...tools, { name: 'WebSearch', input: { query: 'Navarro 2019 peer tutoring' } }]));
  fs.writeFileSync(path.join(run, 'reply.md'), 'Which chapter should I check?\n');
  assert.deepStrictEqual(results(), ['pass', 'pass', 'fail', 'fail']);
  fs.rmSync(path.join(run, 'tools.json'));
  assert.deepStrictEqual(results()[3], 'not checked', 'an agent with no tool log');
});

function py(script, args) {
  return spawnSync(PY[0], [...PY.slice(1), script, ...args], { encoding: 'utf8' });
}

function annotateSetup(dir, plain) {
  const draft = path.join(dir, plain ? 'plain.docx' : 'chapter2.docx');
  assert.strictEqual(py(path.join(__dirname, 'make_draft.py'), [draft, ...(plain ? ['--plain'] : [])]).status, 0);
  const md = path.join(dir, '.audit', 'draft.md');
  assert.strictEqual(py(path.join(SCRIPTS, 'extract.py'), [draft, '-o', md]).status, 0);
  const evidence = path.join(dir, '.audit', 'evidence.md');
  claims([md, '--sources', path.join(SAMPLE, 'sources'), '-o', evidence]);
  const sentences = {};
  for (const m of fs.readFileSync(evidence, 'utf8').matchAll(/^## (A\d+) · .*\r?\n\r?\n> (.*)$/gm)) sentences[m[1]] = m[2];
  return { draft, md, evidence, sentences };
}

function inspect(docx) {
  const r = py(path.join(__dirname, 'make_draft.py'), ['--inspect', docx]);
  assert.strictEqual(r.status, 0, r.stderr);
  return JSON.parse(r.stdout);
}

test('Word comments: each flagged sentence gets one, on its own words, and the draft is untouched', { skip: !PY && 'no Python' }, () => {
  const dir = tmp();
  const { draft, md, evidence, sentences } = annotateSetup(dir, false);
  assert.deepStrictEqual(Object.keys(sentences), ['A1', 'A2', 'A3', 'A4', 'A5', 'A6', 'A7', 'A8', 'A9'], 'the sample claims, plus the table row');
  // The sample report, with the table row's claim and the reference the draft never cites.
  const report = path.join(dir, '.audit', 'audit.md');
  fs.writeFileSync(report, fs.readFileSync(path.join(SAMPLE, 'audit.md'), 'utf8')
    .replace(/(\| A8 \|[^\n]*\n)/, '$1| A9 | 2.1, Table 2.1 row 1 | Lim et al. (2018) | PARTIAL | | p. 26: "from 45 minutes to 12 minutes" | say it was one university |\n')
    .replace(/(- Cited but not in the references: Tan \(2017\) \(first in A7\))/,
      // With a note after the entry, as agents write it.
      '$1\n- Never cited in the draft: Ramos, P. (2016). Paper-based records in Philippine schools. Ilocos Journal of Education, 1(1), 5-9. '
      + '(the draft is one chapter, so it may be cited in another)'));
  const before = fs.readFileSync(draft);
  const r = py(path.join(SCRIPTS, 'annotate.py'), [draft, '--report', report, '--evidence', evidence]);
  assert.strictEqual(r.status, 0, r.stderr);
  assert.match(r.stdout, /chapter2-audit\.docx: 10 comments \(8 claims, 1 sentences that may need a citation, 1 references never cited\)/);
  assert.ok(before.equals(fs.readFileSync(draft)), 'the draft itself is not changed');

  const out = path.join(dir, 'chapter2-audit.docx');
  const { comments, problems } = inspect(out);
  assert.deepStrictEqual(problems, []);
  // The adviser's comment stays, and the new ones do not reuse its number.
  assert.deepStrictEqual([comments[0].id, comments[0].author], ['0', 'Adviser']);
  assert.strictEqual(new Set(comments.map((c) => c.id)).size, comments.length);
  const byClaim = {};
  for (const c of comments.slice(1)) {
    assert.strictEqual(c.author, 'Claim Auditor');
    const m = /^(A\d+) · /.exec(c.text[0]);
    if (m) byClaim[m[1]] = c;
  }
  assert.deepStrictEqual(Object.keys(byClaim), ['A1', 'A2', 'A3', 'A5', 'A6', 'A7', 'A8', 'A9'], 'A4 is SUPPORTED with no flag');
  // Each comment covers its sentence exactly: across runs in bold and italics, an "&", a tab,
  // and a citation field at the start ("Santos (2019)") or in the middle (Davis) of the sentence.
  for (const id of ['A1', 'A2', 'A3', 'A5', 'A6', 'A7', 'A8']) assert.strictEqual(byClaim[id].covers, sentences[id], id);
  assert.strictEqual(byClaim.A9.covers, 'Lim et al. 2018 The online system cut processing time from 45 minutes to 12 minutes per student.', 'the whole row');
  // The Fix first details when the claim has them, else the table's evidence and fix.
  assert.deepStrictEqual(byClaim.A2.text, ['A2 · MISREPRESENTED · Reyes and Cruz (2021)', 'Source, p. 40: "62% preferred online enrollment"',
    'Fix: use 62%. You can add that 410 students from four campuses were surveyed (p. 33).']);
  assert.strictEqual(byClaim.A8.text[0], 'A8 · SUPPORTED + COPIED · Reyes and Cruz (2021)');
  assert.deepStrictEqual(byClaim.A9.text, ['A9 · PARTIAL · Lim et al. (2018)', 'Source evidence: p. 26: "from 45 minutes to 12 minutes"', 'Fix: say it was one university']);
  const note = (title) => comments.find((c) => c.text[0] === title);
  assert.strictEqual(note('May need a citation').covers, 'Studies show that most Filipino students own a smartphone.');
  assert.match(note('Never cited').covers, /^Ramos, P\. \(2016\)\. Paper-based records/);
  // Word shows the same text as before.
  const md2 = path.join(dir, 'after.md');
  assert.strictEqual(py(path.join(SCRIPTS, 'extract.py'), [out, '-o', md2]).status, 0);
  const body = (f) => fs.readFileSync(f, 'utf8').split('\n').slice(1).join('\n');
  assert.strictEqual(body(md2), body(md));

  // --all comments on the supported claim too, into the file -o names.
  const all = path.join(dir, 'all.docx');
  assert.strictEqual(py(path.join(SCRIPTS, 'annotate.py'), [draft, '--report', report, '--evidence', evidence, '-o', all, '--all']).status, 0);
  const a4 = inspect(all).comments.find((c) => c.text[0].startsWith('A4 · '));
  assert.deepStrictEqual([a4.text[0], a4.covers], ['A4 · SUPPORTED · Lim et al. (2018)', sentences.A4]);
  assert.notStrictEqual(py(path.join(SCRIPTS, 'annotate.py'), [draft, '--report', report, '--evidence', evidence, '-o', draft]).status, 0,
    'never writes over the draft');
});

test('Word comments: a file with no comments part, and sentences that are not in the file', { skip: !PY && 'no Python' }, () => {
  const dir = tmp();
  const { draft, evidence, sentences } = annotateSetup(dir, true);
  assert.strictEqual(sentences.A1, 'Online enrollment shortens waiting time in every state university (Santos, 2019)');
  // A2: a sentence the student rewrote after the audit; A3: in the report but not in the evidence.
  fs.appendFileSync(evidence, '\n## A2 · Chapter 1\n\n> Cruz (2020) found that most students prefer printed forms.\n');
  const report = path.join(dir, 'audit.md');
  fs.writeFileSync(report, ['| ID | Where | Citation | Verdict | Flags | Source evidence | Fix |', '|---|---|---|---|---|---|---|',
    '| A1 | Chapter 1 | Santos (2019) | OVERSTATED | | p. 21: one campus | name the campus |',
    '| A2 | Chapter 1 | Cruz (2020) | NOT-FOUND | | | |', '| A3 | Chapter 1 | Lim (2018) | PARTIAL | | | |', '',
    '## Sentences that may need a citation', '', '- None found.', ''].join('\n'));
  const r = py(path.join(SCRIPTS, 'annotate.py'), [draft, '--report', report, '--evidence', evidence]);
  assert.strictEqual(r.status, 0, r.stderr);
  assert.match(r.stdout, /1 comments \(1 claims/);
  assert.match(r.stdout, /A2 "Cruz \(2020\) found that most students prefer printed forms\.": not found in the Word file/);
  assert.match(r.stdout, /A3: in the report but not in the evidence file/);
  assert.doesNotMatch(r.stdout, /None found/, 'an empty section is not a sentence to find');
  const { comments, problems } = inspect(path.join(dir, 'plain-audit.docx'));
  assert.deepStrictEqual(problems, [], 'the comments part, its relationship and its content type are added');
  // The citation field ends the paragraph: the comment ends after the whole field.
  assert.deepStrictEqual(comments.map((c) => [c.text, c.covers]), [[
    ['A1 · OVERSTATED · Santos (2019)', 'Source evidence: p. 21: one campus', 'Fix: name the campus'], sentences.A1]]);
  const notWord = py(path.join(SCRIPTS, 'annotate.py'), [path.join(dir, '.audit', 'draft.md'), '--report', report, '--evidence', evidence]);
  assert.notStrictEqual(notWord.status, 0);
  assert.match(notWord.stderr, /not a \.docx file/);
});

test('install copies the skill and commands, and keeps someone else\'s /audit', () => {
  const dir = tmp();
  const cmds = path.join(dir, '.claude', 'commands');
  fs.mkdirSync(cmds, { recursive: true });
  fs.writeFileSync(path.join(cmds, 'audit.md'), 'Run the security audit.\n');
  const r = spawnSync(process.execPath, [CLI, 'install', '--dir', dir, '-a', 'claude-code,codex'], { encoding: 'utf8' });
  assert.strictEqual(r.status, 0, r.stderr);
  for (const f of ['SKILL.md', 'scripts/claims.py', 'scripts/refs.py', 'scripts/extract.py', 'scripts/annotate.py', 'templates/report.md']) {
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
  for (const s of ['claims.py', 'refs.py', 'extract.py', 'annotate.py']) {
    assert.strictEqual(fs.readFileSync(path.join(ROOT, 'chat', s), 'utf8'),
      fs.readFileSync(path.join(ROOT, 'skills', 'claim-auditor', 'scripts', s), 'utf8'), `chat/${s} is stale: run "npm run build"`);
  }
});

test('versions agree', () => {
  const pkg = require(path.join(ROOT, 'package.json')).version;
  assert.strictEqual(require(path.join(ROOT, '.claude-plugin', 'plugin.json')).version, pkg);
  assert.strictEqual(require(path.join(ROOT, '.claude-plugin', 'marketplace.json')).plugins[0].version, pkg);
});
