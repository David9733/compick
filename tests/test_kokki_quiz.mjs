/** Real app snapshots only; no member DB access. Run: node tests/test_kokki_quiz.mjs */
import assert from 'node:assert/strict';
import {existsSync, readFileSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import vm from 'node:vm';
import {fileURLToPath} from 'node:url';
const root = fileURLToPath(new URL('../', import.meta.url));
const context = vm.createContext({});
vm.runInContext(readFileSync(root + 'frontend/kokki-quiz.js', 'utf8'), context);
const core = context.COMPICKQuizCore;
// 맥·리눅스는 .venv/bin, Windows는 .venv/Scripts. 없으면 PATH의 python3
const python = ['.venv/bin/python', '.venv/Scripts/python.exe'].map(x => root + x).find(x => existsSync(x)) || 'python3';
const reports = JSON.parse(execFileSync(python, ['-c', `
import json, sys
sys.path.insert(0, 'backend')
from data_reports import load_catalog, load_report
print(json.dumps([load_report(k,c['corp_code']) for k in ('general','finance') for c in load_catalog(k)], ensure_ascii=False, default=str))
`], {cwd: root, maxBuffer: 20 * 1024 * 1024, encoding: 'utf8'}));
assert.equal(reports.filter(x => x.kind === 'general').length, 34);
assert.equal(reports.filter(x => x.kind === 'finance').length, 79);
assert.equal(core.terms.length, 18);
assert.equal(core.templates.length, 30);
let seed = 819;
const rng = () => ((seed = (1664525 * seed + 1013904223) >>> 0) / 4294967296);
const forbidden = /좋은|나쁜|안전|위험|추천|유리|퇴사율/;
let generated = 0;
function check(q) {
  assert(q);
  assert.equal(q.options.length, 4);
  assert.equal(new Set(q.options).size, 4);
  assert(q.options.includes(q.answer));
  assert(!forbidden.test([q.stem, q.answer, q.explanation, ...q.options].join(' ')));
  assert(!/null|undefined|NaN|Infinity/.test([q.stem, q.answer, q.explanation, ...q.options].join(' ')));
  assert(q.evidence.length > 0);
  for (const e of q.evidence) {
    assert.equal(typeof e.value, 'number'); assert(Number.isFinite(e.value));
    assert(e.r.card.name); assert(Number.isInteger(e.r.card.fiscal_year));
  }
  generated++;
}
for (let iteration = 0; iteration < 25; iteration++) {
  for (const t of core.templates) {
    const q = core.generate(t, reports, rng); check(q);
    if (t.type === 'calc') {
      const [a, b] = q.evidence;
      const expected = (a.value / b.value - (t.previous ? 1 : 0)) * 100;
      assert.equal(q.answer, expected.toLocaleString('ko-KR', {minimumFractionDigits: 2, maximumFractionDigits: 2}) + '%');
      assert.equal(a.r.card.corp_code, b.r.card.corp_code);
      assert.equal(b.year, a.r.card.fiscal_year - (t.previous ? 1 : 0));
    }
    if (t.type === 'compare') {
      const [a, b] = q.evidence;
      assert.equal(a.r.kind, b.r.kind); assert.equal(a.r.card.fiscal_year, b.r.card.fiscal_year);
      assert.notEqual(a.r.card.corp_code, b.r.card.corp_code);
    }
  }
  const round = core.round(reports, rng);
  assert.equal(round.length, 5); assert.equal(new Set(round.map(q => q.key)).size, 5);
  for (const type of ['calc', 'meaning', 'compare']) assert(round.some(q => q.key.includes(type + '-')));
  round.forEach(check);
}
const nullReports = reports.map(r => ({...r,
  card: Object.fromEntries(Object.entries(r.card).map(([k, v]) => [k, typeof v === 'number' && k !== 'fiscal_year' ? null : v])),
  metrics: r.metrics.map(x => ({...x, value: null})), trend: r.trend.map(x => ({...x, value: null}))}));
assert.equal(core.round(nullReports, rng).length, 0);
assert.equal(core.round([], rng).length, 0);
for (const t of core.terms) { assert.equal(core.examples(t, nullReports).length, 0); assert(!forbidden.test(t.text)); }
// Explicit zero is an observed number, while null, numeric strings and nonfinite values are omitted.
const ratioTerm = core.terms.find(t => t.key === 'employment_regular_ratio');
const sample = reports.find(r => r.kind === 'general');
for (const [value, count] of [[0, 1], [null, 0], ['0', 0], [NaN, 0], [Infinity, 0]]) {
  assert.equal(core.examples(ratioTerm, [{...sample, card: {...sample.card, employment_regular_ratio: value}}]).length, count);
}
// 2026-11-02 CLASS-06: 5문제 연습 첫 화면 문구·성장 기준(0/10/30/60, 서로 다른 문제만 셈)
const quizSource = readFileSync(root + 'frontend/kokki-quiz.js', 'utf8');
for (const copy of ['5문제씩 연습하고,', '정답을 쌓아 콕이를 성장시켜요.', '실제 회사의 공시값으로 풀어요.', '틀려도 괜찮아요. 풀이를 보며 하나씩 익혀 보세요.',
  '콕이는 이렇게 자라요', '정답 수는 연습할 때마다 누적돼요.', '같은 문제를 다시 맞혀도 중복으로 계산하지 않아요.', '5문제 시작하기',
  '한 번의 연습에서 5문제 모두 맞히면 만점 배지를 받아요.', "개 더 맞히면 '${next.name}'로 변해요."]) assert(quizSource.includes(copy), copy);
const stages = [...quizSource.matchAll(/\{min: (\d+), name: '([^']+)'/g)].map(m => [Number(m[1]), m[2]]);
assert.deepEqual(stages, [[0, '알 속 콕이'], [10, '아기 콕이'], [30, '학생 콕이'], [60, '졸업 콕이']]);
assert(quizSource.includes("new Set(progress.filter(x => x.correct).map(x => x.question_key)).size"));
const home = quizSource.slice(quizSource.indexOf('CLASS-06'), quizSource.indexOf('function updatePracticeHome'));
assert(!forbidden.test(home));
console.log(`PASS: ${generated} real-data questions; 30 templates; 18 cards; NULL/zero/answer/word checks`);
