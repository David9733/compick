// 실제 점수 엔진의 유효 비중을 UI 기여 표시가 그대로 쓰는지 검증한다.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

class Element {
  constructor(tag, cls = '', text = '') { this.tagName = tag.toUpperCase(); this.className = cls; this.text = String(text); this.children = []; this.style = {}; this.dataset = {}; this.attributes = {}; this.open = false; this.classList = { add: (...xs) => { this.className += ' ' + xs.join(' '); } }; }
  get textContent() { return this.text + this.children.map(n => n instanceof Element ? n.textContent : String(n)).join(''); }
  set textContent(v) { this.text = String(v); this.children = []; }
  get childNodes() { return this.children; }
  append(...nodes) { this.children.push(...nodes); }
  prepend(...nodes) { this.children.unshift(...nodes); }
  setAttribute(k, v) { this.attributes[k] = String(v); }
  getAttribute(k) { return this.attributes[k] ?? null; }
  addEventListener() {}
  querySelectorAll(s) { const all = this.children.filter(n => n instanceof Element).flatMap(n => [n, ...n.querySelectorAll('*')]); return all.filter(n => s === '*' || (s.startsWith('.') ? n.className.split(/\s+/).includes(s.slice(1)) : n.tagName === s.toUpperCase())); }
  querySelector(s) { return this.querySelectorAll(s)[0] || null; }
}
const el = (t, c, s) => new Element(t, c, s);
const window = { addEventListener() {}, COMPICKDataInternals: { el } };
const document = { documentElement: new Element('html'), createElement: t => el(t), createElementNS: (_ns, t) => el(t), addEventListener() {} };
const ctx = vm.createContext({ window, document, console, MutationObserver: class { observe() {} }, requestAnimationFrame() {} });
vm.runInContext(fs.readFileSync(new URL('../frontend/scoring.js', import.meta.url), 'utf8'), ctx);
vm.runInContext(fs.readFileSync(new URL('../frontend/feedback-v1.js', import.meta.url), 'utf8').replace(/\}\)\(\);\s*$/, 'window.__contributions = {contributions,chips};})();'), ctx);
vm.runInContext(fs.readFileSync(new URL('../frontend/team-fixes-1029.js', import.meta.url), 'utf8').replace(/\}\)\(\);\s*$/, 'window.__basis = {companyScoreBasis,criterionRankText};})();'), ctx);
const { contributions, chips } = window.__contributions, { companyScoreBasis, criterionRankText } = window.__basis;
function personal(values, importance) { return window.COMPICKScoring.personal({ card: { company_score: values[0], employment_score: values[1], pay_score: values[2] } }, importance, values[3]); }
function close(a, b) { assert.ok(Math.abs(a - b) < 1e-10, `${a} != ${b}`); }
let count = 0;
function test(label, fn) { fn(); count++; console.log('ok', label); }

test('실제 점수 엔진의 전항목 가중합을 원값 그대로 설명', () => {
  const importance = [3, 2, 1, 4], p = personal([85.123456, 72.5, 40, 60], importance), before = JSON.stringify(p);
  const entries = contributions(p, importance);
  close(entries.reduce((sum, x) => sum + x.contribution, 0), p.score);
  entries.forEach((x, i) => { assert.equal(x.weight, p.weights[i]); assert.equal(x.contribution, p.values[i] * p.weights[i]); });
  assert.equal(JSON.stringify(p), before, '원래 점수·유효 비중을 수정하지 않아야 함');
});
test('결측 제외 후 재정규화한 유효 비중을 그대로 사용', () => {
  const importance = [5, 3, 2, 4], p = personal([80, null, 40, null], importance), entries = contributions(p, importance);
  close(entries[0].weight, 5 / 7); close(entries[2].weight, 2 / 7);
  assert.equal(entries[1].status, 'excluded'); assert.equal(entries[1].contribution, null);
  assert.equal(entries[3].status, 'excluded'); assert.equal(entries[3].contribution, null);
  close(entries.filter(x => x.status === 'included').reduce((sum, x) => sum + x.contribution, 0), p.score);
  const view = chips({}, p, importance);
  assert.deepEqual(view.querySelectorAll('.fb-chip-points').map(x => x.textContent), ['57.14점', '계산 제외', '11.43점', '계산 제외']);
  assert.match(view.textContent, /남은 기준의 중요도 합으로 비중을 다시 나눠요/);
});
test('중요도 0과 실제 0점 기여 및 결측이 다른 상태', () => {
  const importance = [0, 3, 2, 1], p = personal([90, 0, 50, null], importance), entries = contributions(p, importance);
  assert.equal(entries[0].status, 'off'); assert.equal(entries[0].contribution, null);
  assert.equal(entries[1].status, 'included'); assert.equal(entries[1].contribution, 0);
  assert.equal(entries[3].status, 'excluded'); assert.equal(entries[3].contribution, null);
  assert.deepEqual(chips({}, p, importance).querySelectorAll('.fb-chip-points').map(x => x.textContent), ['반영 안 함', '0.00점', '20.00점', '계산 제외']);
});
test('모든 중요도 0이면 가짜 0점 총점·기여를 만들지 않음', () => {
  const importance = [0, 0, 0, 0], p = personal([80, 70, 60, 50], importance);
  assert.equal(p.score, null);
  assert.ok(contributions(p, importance).every(x => x.status === 'off' && x.contribution === null));
});
test('전부 결측이거나 비유한 값이면 기여 계산 제외', () => {
  const importance = [1, 1, 1, 1], p = personal([null, NaN, Infinity, -1], importance);
  assert.equal(p.score, null);
  assert.ok(contributions(p, importance).every(x => x.status === 'excluded' && x.contribution === null));
});
test('표시 합계 차이를 임의 보정하지 않고 반올림 정책 안내', () => {
  const importance = [1, 1, 1, 0], p = personal([100, 100, 100, null], importance), entries = contributions(p, importance), view = chips({}, p, importance);
  entries.slice(0, 3).forEach((x, i) => { assert.equal(x.contribution, 100 * p.weights[i]); close(x.contribution, 100 / 3); });
  assert.deepEqual(view.querySelectorAll('.fb-chip-points').map(x => x.textContent), ['33.33점', '33.33점', '33.33점', '반영 안 함']);
  assert.equal(p.score, 100); assert.match(view.textContent, /합계가 조금 다를 수 있어요.*반올림 전/);
  assert.doesNotMatch(view.textContent, /33\.34/);
});
test('자료 반영 범위가 다른 두 회사의 기여 차이도 총점 차이와 일치', () => {
  const w = [5, 3, 2, 1], a = personal([80, null, 40, 70], w), b = personal([50, 90, 40, null], w);
  const ca = contributions(a, w), cb = contributions(b, w);
  close(ca.reduce((sum, x, i) => sum + (x.contribution ?? 0) - (cb[i].contribution ?? 0), 0), a.score - b.score);
});
test('기준점수·유효비중 근거는 native details에 접힌 상태로 보존', () => {
  const w = [2, 1, 1, 0], p = personal([80, 60, 40, null], w), view = chips({}, p, w), details = view.querySelector('details');
  assert.equal(details.getAttribute('open'), null); assert.equal(details.querySelector('summary').textContent, '기준점수·반영 비중 보기');
  assert.match(details.textContent, /80.00점 × 50.00% = 40.00점/);
  assert.equal(view.querySelector('.fb-chips').children.length, 4, '기존 4칩 아이콘 후처리 계약 보존');
});
test('상세 회사 하위 4영역은 계산 근거 details 안에만 있고 결측 막대는 비움', () => {
  const details = companyScoreBasis({ axis_growth: 0, axis_profit: 76.1234, axis_balance: null, axis_cash: 55.1 });
  assert.equal(details.tagName, 'DETAILS'); assert.equal(details.getAttribute('open'), null);
  assert.equal(details.querySelector('summary').textContent, '회사 점수 계산 근거');
  assert.equal(details.querySelectorAll('.tf-axis').length, 4);
  assert.deepEqual(details.querySelectorAll('.tf-axis').map(x => x.querySelector('strong').textContent), ['0.0', '76.1', '확인 안 됨', '55.1']);
  assert.equal(details.querySelectorAll('.tf-axis-bar')[2].children.length, 0);
});
test('회사 점수의 순위·비교 수를 개인 적합도 순위와 구분', () => {
  assert.equal(criterionRankText({ company_rank: 4, company_rank_n: 33 }, 0), '회사 점수 순위 · 비교 가능한 33곳 중 4위');
  assert.equal(criterionRankText({ employment_rank_text: '부분 점수(요소 2개, 순위 제외)' }, 1), '고용 점수 · 부분 점수(요소 2개, 순위 제외)');
  assert.doesNotMatch(criterionRankText({ company_rank: 4, company_rank_n: 33 }, 0), /내 순위|개인/);
});
console.log(`${count}/${count} passed`);
