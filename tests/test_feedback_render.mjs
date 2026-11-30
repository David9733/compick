// 실제 UI 스크립트를 실행하는 DOM 회귀 검사. 브라우저 레이아웃 검사는 별도로 수행한다.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

class Element {
  constructor(tag, cls = '', text = '') {
    this.tagName = tag.toUpperCase(); this.className = cls; this.text = String(text);
    this.children = []; this.dataset = {}; this.style = {}; this.attributes = {};
    this.classList = {add: (...v) => { this.className += ' ' + v.join(' '); }};
  }
  get textContent() { return this.text + this.children.map(n => n.textContent ?? n).join(''); }
  set textContent(v) { this.text = String(v); this.children = []; }
  append(...nodes) { this.children.push(...nodes); }
  prepend(...nodes) { this.children.unshift(...nodes); }
  insertBefore(node, before) { const at = this.children.indexOf(before); if (at < 0) this.append(node); else this.children.splice(at, 0, node); }
  setAttribute(k, v) { this.attributes[k] = String(v); }
  addEventListener() {}
  querySelectorAll(selector) {
    // 이 검사에 필요한 단일 클래스·태그 선택자를 처리한다.
    const matches = n => n instanceof Element && (selector.startsWith('.')
      ? n.className.split(/\s+/).includes(selector.slice(1)) : n.tagName === selector.toUpperCase());
    const all = this.children.filter(n => n instanceof Element).flatMap(n => [n, ...n.querySelectorAll('*')]);
    return selector === '*' ? all : all.filter(matches);
  }
  querySelector(s) { return this.querySelectorAll(s)[0] || null; }
}

function setup(file, reports = [], state = {}, root = new Element('main')) {
  const observers = [], errors = [];
  const el = (t, c, s) => new Element(t, c, s);
  const internals = {
    el, state: () => state, reports: kind => reports.filter(r => kind === 'all' || r.kind === kind),
    weights: () => [1, 1, 1, 1], personal: r => r.personal, missingNames: {},
    publicName: r => r.card.name, find: () => null,
  };
  const document = {
    documentElement: root, getElementById: () => root,
    createElement: t => el(t), createElementNS: (_, t) => el(t), addEventListener() {},
    querySelectorAll: () => [], createTreeWalker: () => ({nextNode: () => null}),
  };
  const window = {COMPICKDataInternals: internals, COMPICKData: {enhance() {}}};
  const context = vm.createContext({window, document, NodeFilter: {SHOW_TEXT: 4},
    console: {warn: (...args) => errors.push(args)},
    MutationObserver: class {constructor(fn) { observers.push(fn); } observe() {}},
    requestAnimationFrame: fn => fn(), setInterval() {},
  });
  let src = fs.readFileSync(new URL('../frontend/' + file, import.meta.url), 'utf8');
  // 커뮤니티의 서버 요청 없이 순수한 사이드 카드만 그릴 수 있도록 참조를 노출한다.
  if (file === 'live-community.js') src = src.replace(/\}\)\(\);\s*$/, 'window.__drawSide = drawSide;})();');
  vm.runInContext(src, context, {filename: file});
  return {window, root, errors, flush: () => observers.forEach(fn => fn())};
}
// 2026-10-31 저축은행도 scoring.personal을 쓴다: 저축은행 점수가 회사·사업 점수, 고용·급여·출퇴근(출발지 없음)은 빠진다
const bankPersonal = (score, status) => {
  const ok = status !== 'withheld' && Number.isFinite(score);
  return {score: ok ? score : null, values: [ok ? score : null, null, null, null], weights: [ok ? 1 : 0, 0, 0, 0],
    used: ok ? ['회사·사업'] : [], missing: ['고용·채용', '급여·복리', '근무지·출퇴근'], partial: ok};
};
const bank = (code, name, score, status = 'scored', statusText = '') => ({kind: 'finance', card: {
  corp_code: code, name, bank_score: score, bank_score_status: status, bank_score_status_text: statusText, bank_score_rank: 1,
}, personal: bankPersonal(score, status)});
function compare(reports) {
  const root = new Element('main'), body = new Element('div', 'cp-compare-body'); root.append(body);
  const fixture = setup('feedback-v1.js', reports, {dbCompare: reports.map(r => ({kind: r.kind, code: r.card.corp_code}))}, root);
  fixture.window.COMPICKData.enhance(root, {n: 'D · 기업 비교 분석'});
  assert.deepEqual(fixture.errors, []);
  return body;
}
let count = 0;
function test(name, fn) { fn(); count++; console.log('ok', name); }
const forbidden = /좋은|나쁜|안전|위험|추천|유리|더 좋아요|퇴사율|같은 업종 안|상대 위치/;

test('은행 두 곳: 소수 한 자리와 점수 차이', () => {
  const body = compare([bank('fb167', '가람저축은행', 94.13), bank('fb183', '나래저축은행', 80.24)]);
  assert.deepEqual(body.querySelectorAll('.fb-compare-total').map(n => n.textContent), ['94.1점', '80.2점']);
  assert.match(body.querySelector('.fb-verdict').textContent, /13\.9점 더 높아요/);
  assert.doesNotMatch(body.textContent, /점수 없음|공시값만|점수 대신/);
  assert.doesNotMatch(body.textContent, forbidden);
});
for (const [score, status] of [[94.13, 'withheld'], [null, 'withheld'], [null, 'scored']]) {
  test(`은행 보류: ${status}/${score}는 점수와 차이 숨김`, () => {
    const body = compare([bank('a', '보류은행', score, status, '대출 비중 30% 미만'), bank('b', '나래은행', 80.24)]);
    assert.equal(body.querySelector('.fb-compare-total').textContent, '점수 없음');
    assert.match(body.textContent, /대출 비중 30% 미만/);
    assert.doesNotMatch(body.querySelector('.fb-verdict').textContent, /더 높아요/);
  });
}
test('두 곳 모두 보류', () => {
  const body = compare([bank('a', '가람', null, 'withheld', '가람 사유'), bank('b', '나래', null, 'withheld', '나래 사유')]);
  assert.deepEqual(body.querySelectorAll('.fb-compare-total').map(n => n.textContent), ['점수 없음', '점수 없음']);
  assert.match(body.textContent, /가람 사유/); assert.match(body.textContent, /나래 사유/);
});
test('은행 0점은 결측이 아님', () => {
  assert.equal(compare([bank('a', '가람', 0), bank('b', '나래', 20)]).querySelector('.fb-compare-total').textContent, '0.0점');
});
test('은행 동점', () => assert.match(compare([bank('a', '가람', 50), bank('b', '나래', 50)]).textContent, /점수가 거의 같아요\(차이 0\.0점\)/));
test('은행 1점 미만 차이는 핀테크와 같은 문구', () => assert.match(compare([bank('a', '가람', 94.13), bank('b', '나래', 94.16)]).textContent, /점수가 거의 같아요/));
test('은행 비교에도 내 점수와 기준별 칩', () => {
  const body = compare([bank('a', '가람', 70), bank('b', '나래', 60)]);
  assert.equal(body.querySelectorAll('.fb-total-label').length, 2);
  assert.equal(body.querySelectorAll('.fb-chips').length, 2);
  assert.match(body.textContent, /저축은행 점수/);
});
test('핀테크와 저축은행: 내 점수로 비교하고 기준 차이 한 줄', () => {
  const fintech = {kind: 'general', card: {corp_code: 'f', name: '가람페이'},
    personal: {score: 60, values: [60, 60, 60, null], weights: [1 / 3, 1 / 3, 1 / 3, 0], used: [1, 2, 3], missing: ['근무지·출퇴근'], partial: true}};
  const verdict = compare([fintech, bank('b', '나래', 50)]).querySelector('.fb-verdict').textContent;
  assert.match(verdict, /10\.0점 더 높아요/);
  assert.match(verdict, /회사·사업 점수 기준이 달라요\(핀테크=회사 점수, 저축은행=저축은행 점수\)/);
  assert.doesNotMatch(verdict, forbidden);
});
test('일반기업: 역방향 기준도 중립적인 점수 표현', () => {
  const company = (code, score, values) => ({kind: 'general', card: {corp_code: code, name: code, industry_name: code},
    personal: {score, values, weights: [.25, .25, .25, .25], used: [1, 2, 3, 4], partial: false}});
  const body = compare([company('가람', 60, [90, 30, 60, 60]), company('나래', 55, [60, 40, 60, 60])]);
  assert.match(body.querySelector('.fb-verdict').textContent, /고용 안정 및 채용 조건의 총점 기여는 나래가 더 높아요/);
  assert.doesNotMatch(body.textContent, forbidden);
  assert.match(body.textContent, /핀테크 34곳/);
});

function footer(text, state, reports = []) {
  const root = new Element('main'), note = new Element('p', 'cp-list-count', text); root.append(note);
  const fixture = setup('design-polish.js', reports, state, root); fixture.flush();
  assert.deepEqual(fixture.errors, []);
  fixture.flush(); // 재관찰해도 문구가 바뀌지 않는다.
  return note.textContent;
}
for (const range of ['1~4', '5~8', '33~34']) test(`핀테크 페이지 ${range}`, () => {
  // 2026-11-01: '전체'는 핀테크 34곳 + 저축은행 79곳 = 113곳을 함께 보여 준다
  assert.equal(footer(`전체 113곳 중 ${range}위`, {dbExplorerKind: 'all'}),
    `113곳 중 ${range}위 · 핀테크·저축은행 함께`);
});
const banks = Array.from({length: 79}, (_, i) => bank(String(i), '은행' + i, i < 77 ? 100 - i : null, i < 77 ? 'scored' : 'withheld'));
// 2026-10-31 저축은행도 내 점수 순위라 핀테크와 같은 모양으로 보인다('비교 보류 M곳은 맨 뒤'는 뺐다)
for (const range of ['1~4', '5~8', '77~79']) test(`은행 페이지 ${range}`, () => assert.equal(footer(`전체 79곳 중 ${range}위`, {dbExplorerKind: 'finance'}, banks), `저축은행 79곳 중 ${range}위`));
test('은행 관심기업', () => assert.equal(footer('전체 2곳 중 1~2위', {dbExplorerKind: 'finance', dbFavoritesOnly: true, rssFavorites: ['finance:0', 'finance:78']}, banks), '저축은행 2곳 중 1~2위'));
test('은행 검색 결과 1곳', () => assert.equal(footer('전체 1곳 중 1~1위', {dbExplorerKind: 'finance', dbQuery: '은행78'}, banks), '저축은행 검색 결과 1곳'));
test('은행 검색 결과 0곳에 0위를 붙이지 않음', () => assert.equal(footer('전체 0곳 중 0~0위', {dbExplorerKind: 'finance', dbQuery: '없는이름'}, banks), '저축은행 0곳'));
test('커뮤니티: 기존 상단 콕이와 새 하단 장식 이미지', () => {
  const {window} = setup('live-community.js');
  const side = window.__drawSide(), rules = side.querySelector('.lv-rules-card');
  assert.match(rules.querySelector('.lv-rules-kokki').src, /kokki-point\.png$/);
  const last = rules.children.at(-1), img = last.querySelector('img');
  assert.match(last.textContent, /개인정보나 비방이 올라오면 콕이가 화나요/);
  assert.match(img.src, /kokki-surprise\.png$/);
  assert.equal(img.attributes['aria-hidden'], 'true'); assert.equal(img.alt, '');
  assert.ok(fs.existsSync(new URL('../frontend/' + img.src, import.meta.url)));
});
console.log(`${count}/${count} passed`);
