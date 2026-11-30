// 실제 분석 UI를 최소 DOM에서 실행해 선택·결측·보류 상태를 검사한다.
// 실제 브라우저의 크기·키보드·초점 검증은 별도의 Playwright 검사로 수행한다.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

let document;
class Element {
  constructor(tag) { this.tagName = tag.toUpperCase(); this.className = ''; this.children = []; this.attributes = {}; this.dataset = {}; this.style = {}; this.events = {}; this.text = ''; this.open = false; }
  get textContent() { return this.text + this.children.map(n => n instanceof Element ? n.textContent : String(n)).join(''); }
  set textContent(v) { this.text = String(v); this.children = []; }
  get isConnected() { return this === document.body || !!this.parentElement?.isConnected; }
  get tabIndex() { return this._tabIndex ?? (this.attributes.tabindex !== undefined ? Number(this.attributes.tabindex) : /^(BUTTON|INPUT|SELECT|TEXTAREA|SUMMARY)$/.test(this.tagName) || this.attributes.href ? 0 : -1); }
  set tabIndex(v) { this._tabIndex = v; }
  getClientRects() {
    for (let n = this; n; n = n.parentElement) {
      if (n.hidden || n.style.display === 'none') return [];
      if (n.parentElement?.tagName === 'DETAILS' && !n.parentElement.open && n.tagName !== 'SUMMARY') return [];
    }
    return [{}];
  }
  append(...nodes) { nodes.forEach(n => { if (n instanceof Element) n.parentElement = this; this.children.push(n); }); }
  prepend(...nodes) { nodes.reverse().forEach(n => { if (n instanceof Element) n.parentElement = this; this.children.unshift(n); }); }
  replaceChildren(...nodes) { this.children.forEach(n => { if (n instanceof Element) n.parentElement = null; }); this.children = []; this.text = ''; this.append(...nodes); }
  setAttribute(k, v) { this.attributes[k] = String(v); if (k === 'class') this.className = String(v); if (k.startsWith('data-')) this.dataset[k.slice(5).replace(/-([a-z])/g, (_, x) => x.toUpperCase())] = String(v); }
  getAttribute(k) { return this.attributes[k] ?? null; }
  addEventListener(k, fn) { (this.events[k] ||= []).push(fn); }
  fire(k, fields = {}) { const ev = { target: this, preventDefault() {}, ...fields }; (this.events[k] || []).forEach(fn => fn(ev)); }
  click() { this.fire('click'); }
  focus() { document.activeElement = this; }
  showModal() { this.open = true; }
  close() { this.open = false; this.fire('close'); }
  remove() { if (this.parentElement) this.parentElement.children = this.parentElement.children.filter(n => n !== this); this.parentElement = null; }
  matches(s) {
    if (s.startsWith('#')) return this.id === s.slice(1);
    if (s.startsWith('.')) return s.slice(1).split('.').every(c => this.className.split(/\s+/).includes(c));
    const attr = s.match(/^\[([^=\]]+)(?:=["']?([^\]"']+)["']?)?\]$/);
    if (attr) return attr[2] === undefined ? this.attributes[attr[1]] !== undefined : this.attributes[attr[1]] === attr[2];
    return s === '*' || this.tagName === s.toUpperCase();
  }
  querySelectorAll(s) { const all = this.children.filter(n => n instanceof Element).flatMap(n => [n, ...n.querySelectorAll('*')]); return all.filter(n => s.split(',').some(part => n.matches(part.trim()))); }
  querySelector(s) { return this.querySelectorAll(s)[0] || null; }
}
function setup(payload) {
  document = { body: new Element('body'), createElement: t => new Element(t), createElementNS: (_ns, t) => new Element(t), activeElement: null };
  document.querySelector = s => document.body.querySelector(s);
  const window = { innerWidth: 390, addEventListener() {} };
  vm.runInContext(fs.readFileSync(new URL('../frontend/financial-analysis.js', import.meta.url), 'utf8'), vm.createContext({ window, document, URL, console, clearTimeout, setTimeout }));
  const api = window.COMPICKFinancialAnalysis;
  api.receive({ data_snapshot: { financial_analysis: payload } });
  return { api, window, modal: () => document.body.querySelector('dialog'), text: () => document.body.textContent };
}
const yr = (year, extra = {}) => ({ year, revenue: 1e8, net_income: 0, operating_cf: 0, gap: 0, net_margin: 0, cash_margin: 0, gap_margin: 0, source_name: 'DART 공시', source_url: 'https://dart.fss.or.kr/', status_text: '공시값 확인', ...extra });
const bankYear = (year, extra = {}) => ({ year, spread: 3, credit_cost: 2, roa: .3, roa_percentile: 55, score: 50, status: 'scored', status_text: '점수 산정', source_url: 'https://fisis.fss.or.kr/', ...extra });
const contributions = [{ area: 'profitability', label: '수익성', weight: .15, previous: 50, current: 60, delta: 10, contribution: 1.5 }, { area: 'asset_quality', label: '자산건전성', weight: .4, previous: 50, current: 45, delta: -5, contribution: -2 }, { area: 'capital', label: '자본적정성', weight: .3, previous: 50, current: 50, delta: 0, contribution: 0 }, { area: 'liquidity', label: '유동성', weight: .15, previous: 50, current: 50, delta: 0, contribution: 0 }];
const payload = () => ({ version: 'fixture', database_versions: { general: '2.9.0', finance: '2.9.0' }, source_snapshot_at: { general: '2026-10-29', finance: '2026-10-29' }, general: { years: [2023, 2024, 2025], companies: [
  { code: 'g1', name: '영 현금', industry: '금융IT', years: [yr(2023), yr(2024), yr(2025, { net_income: 1e7, net_margin: 10, operating_cf: -1e7, cash_margin: -10, gap: -2e7, gap_margin: -20 })] },
  { code: 'g2', name: '결측 회사', years: [yr(2023, { revenue: 0, net_margin: null, cash_margin: null, gap_margin: null }), yr(2024), yr(2025, { operating_cf: null, cash_margin: null, gap: null, gap_margin: null, status_text: '영업현금흐름 공시값 확인 안 됨' })] }
] }, finance: { years: [2023, 2024, 2025], banks: [
  { code: 'b1', name: '가람', years: [bankYear(2023, { score: 0 }), bankYear(2024), bankYear(2025, { score: 49.5, change: { previous_year: 2024, delta: -.5, contributions } })] },
  { code: 'b2', name: '보류', years: [bankYear(2023), bankYear(2024), bankYear(2025, { score: 987.65, status: 'withheld', status_text: '대출 비중 30% 미만', change: { previous_year: 2024, delta: 937.65, contributions } })] }
], benchmarks: Object.fromEntries([2023, 2024, 2025].map(y => [y, { spread_median: 3.2, spread_n: 77, credit_cost_median: 1.8, credit_cost_n: 77, roa_median: .2, roa_n: 77, scored_n: 77 }])) } });
let n = 0;
function test(name, fn) { fn(); n++; console.log('ok', name); }
function choose(modal, selector, value) { const s = modal().querySelector(selector); s.value = String(value); s.fire('change'); }

test('산점도는 두 비율이 있는 기업만 포함하고 매출 0·결측을 0%로 바꾸지 않음', () => {
  const { api, modal, text } = setup(payload()); api.open('general', 'g2');
  assert.equal(modal().querySelectorAll('.fa-scatter-point').length, 1);
  assert.match(text(), /영업현금흐름 공시값 확인 안 됨/);
  choose(modal, '#fa-year', 2023);
  assert.equal(modal().querySelectorAll('.fa-scatter-point').length, 1);
  assert.match(text(), /확인 안 됨/);
  choose(modal, '#fa-year', 2024);
  assert.equal(modal().querySelectorAll('.fa-scatter-point').length, 2, '실제 0%는 산점도에서 빠지면 안 됨');
});
test('산점도 키보드 선택·관측 문장·패키지 기록시점 노출', () => {
  const { api, modal, text } = setup(payload()); api.open('general', 'g2');
  const point = modal().querySelector('.fa-scatter-point'); point.fire('keydown', { key: 'Enter' });
  assert.equal(modal().querySelector('#fa-company').value, 'g1');
  assert.match(text(), /순이익은 플러스인데 영업활동현금흐름은 마이너스/);
  assert.match(text(), /동일 업종의 대표값은 아니/);
  assert.match(text(), /DB 패키지 2.9.0.*패키지 기록 시점 2026-10-29/);
  assert.match(text(), /현금·이익 차이 \/ 매출 \(%\)/); assert.doesNotMatch(text(), /차이 \/ 매출 \(%p\)/);
  assert.match(text(), /영업이익 \(억원\)/);
});
test('은행 지표를 서로 차감하지 않고 단위와 비교집단을 표시', () => {
  const { api, modal, text } = setup(payload()); api.open('finance', 'b1');
  assert.match(text(), /금리차 \(%p\)/); assert.match(text(), /대손비용률 \(%\)/); assert.match(text(), /77/);
  assert.match(text(), /평균 예수금.*평균 대출금/);
  assert.equal(modal().querySelectorAll('.fa-chart').length, 2);
  assert.doesNotMatch(text(), /대손비용 차감 금리차/);
});
test('정상 점수 변화는 네 영역과 음수·0 기여를 보존', () => {
  const { api, modal, text } = setup(payload()); api.open('finance', 'b1'); modal().querySelector('#fa-tab-change').click();
  assert.equal(modal().querySelectorAll('.fa-contribution').length, 4);
  assert.match(text(), /-0.50점/); assert.match(text(), /\+1.50점/); assert.match(text(), /-2.00점/); assert.match(text(), /ROA 원값/);
  assert.equal(modal().querySelector('#fa-tab-change').getAttribute('aria-selected'), 'true');
});
test('withheld에 잔존 점수·변화가 있어도 감추고 사유만 표시', () => {
  const { api, modal, text } = setup(payload()); api.open('finance', 'b2'); modal().querySelector('#fa-tab-change').click();
  assert.equal(modal().querySelectorAll('.fa-contribution').length, 0);
  assert.match(text(), /대출 비중 30% 미만/); assert.doesNotMatch(text(), /987.65|937.65/);
});
test('첫 연도 실제 0점은 보류가 아니며 이전자료가 없으면 변화만 생략', () => {
  const { api, modal, text } = setup(payload()); api.open('finance', 'b1'); modal().querySelector('#fa-tab-change').click(); choose(modal, '#fa-year', 2023);
  assert.match(text(), /0.00점/); assert.match(text(), /이전 연도의 비교 가능한 점수가 없어/);
  assert.equal(modal().querySelectorAll('.fa-contribution').length, 0);
  const roaRow = modal().querySelectorAll('tr').find(n => n.textContent.startsWith('ROA 백분위'));
  assert.equal(roaRow.children[1].textContent, '자료 없음');
});
test('이전 연도 보류이면 현재 점수가 있어도 변화 미계산', () => {
  const p = payload(); p.finance.banks[0].years[1].status = 'withheld';
  const { api, modal, text } = setup(p); api.open('finance', 'b1'); modal().querySelector('#fa-tab-change').click();
  assert.equal(modal().querySelectorAll('.fa-contribution').length, 0); assert.match(text(), /이전 연도의 비교 가능한 점수가 없어/);
});
test('탭 화살표 이동과 닫기 후 원래 버튼으로 초점 복귀', () => {
  const { api, modal } = setup(payload()), entry = new Element('button'); document.body.append(entry); entry.focus(); api.open('general', 'g1');
  modal().querySelector('#fa-tab-general').fire('keydown', { key: 'ArrowRight' });
  assert.equal(modal().querySelector('#fa-tab-business').getAttribute('aria-selected'), 'true');
  assert.equal(document.activeElement.id, 'fa-tab-business'); modal().querySelector('.fa-close').click();
  assert.equal(document.activeElement, entry); assert.equal(modal(), null);
});
test('390 SVG에 NaN·Infinity 좌표가 없고 숫자 입력을 상태로 저장하지 않음', () => {
  const { api, modal } = setup(payload()); api.open('general', 'g1');
  modal().querySelectorAll('svg').forEach(s => assert.match(s.getAttribute('viewBox'), /^0 0 320 /));
  modal().querySelectorAll('*').forEach(e => Object.values(e.attributes).forEach(v => assert.doesNotMatch(v, /NaN|Infinity/)));
});
test('빈 데이터는 안내를 표시하고 모든 탭의 패널 참조가 유효', () => {
  const p = payload(); p.general.companies = []; p.errors = [{ section: 'general', message: 'DB 확인 필요' }];
  const { api, modal, text } = setup(p); api.open('general');
  assert.match(text(), /분석 자료를 불러오지 못했어요/);
  modal().querySelectorAll('[role="tab"]').forEach(t => assert.ok(modal().querySelector('#' + t.getAttribute('aria-controls'))));
});
test('같은 업종은 산점도와 표만 필터하고 기업 변경 시 새 업종을 따라감', () => {
  const p = payload(); p.general.companies[1].industry = '다른 업종';
  p.general.companies.push({ code: 'g3', name: '같은 업종 회사', industry: '금융IT', years: [yr(2023), yr(2024), yr(2025)] });
  const before = JSON.stringify(p), { api, modal, text } = setup(p); api.open('general', 'g1');
  choose(modal, '#fa-scope', 'industry');
  assert.equal(modal().querySelectorAll('.fa-scatter-point').length, 2);
  const scatterTable = modal().querySelector('.fa-method').querySelector('.fa-table');
  assert.match(scatterTable.textContent, /영 현금/); assert.match(scatterTable.textContent, /같은 업종 회사/); assert.doesNotMatch(scatterTable.textContent, /결측 회사/);
  choose(modal, '#fa-company', 'g2');
  assert.match(text(), /선택 기업 업종 ‘다른 업종’ 1곳/);
  assert.equal(modal().querySelectorAll('.fa-scatter-point').length, 0, '결측 기업을 0점으로 그리지 않아야 함');
  choose(modal, '#fa-year', 2024);
  assert.equal(modal().querySelectorAll('.fa-scatter-point').length, 1);
  assert.equal(modal().querySelector('.fa-scatter-point').dataset.faCode, 'g2');
  assert.equal(JSON.stringify(p), before, '필터가 원자료·점수·은행 집단을 바꾸지 않아야 함');
});
test('모바일 기업 상세는 Report actions에 진입 버튼이 생기며 중복하지 않음', () => {
  const { api } = setup(payload()), root = new Element('main'), actions = new Element('section'); actions.setAttribute('data-name', 'Report actions'); root.append(actions); document.body.append(root);
  api.enhance(root, { n: 'M · 가온케미칼 · 기업 보고서' });
  assert.equal(root.querySelectorAll('.fa-entry').length, 1); assert.equal(actions.querySelectorAll('.fa-entry').length, 1);
  api.enhance(root, { n: 'M · 가온케미칼 · 기업 보고서' }); assert.equal(root.querySelectorAll('.fa-entry').length, 1);
});
test('은행 데스크톱 두 열 차트만 430 viewBox를 사용', () => {
  const { api, modal, window } = setup(payload()); window.innerWidth = 1440; api.open('finance', 'b1');
  modal().querySelectorAll('svg').forEach(s => assert.equal(s.getAttribute('viewBox'), '0 0 430 270'));
  api.open('general', 'g1'); modal().querySelectorAll('svg').forEach(s => assert.equal(s.getAttribute('viewBox'), '0 0 640 320'));
});
test('기업 변화는 일반기업 선택을 공유하고 분해 두 종류·원자료를 표시', () => {
  const p=payload();
  Object.assign(p.general.companies[0].years[1],{revenue:100e8,op_income:10e8,total_assets:200e8,total_liabilities:100e8,total_equity:100e8});
  Object.assign(p.general.companies[0].years[2],{revenue:120e8,op_income:6e8,net_income:8e8,profit_gap:2e8,profit_gap_margin:2/120*100,total_assets:210e8,total_liabilities:90e8,total_equity:120e8,
    operating_change:{previous_year:2024,previous_op_income:10e8,current_op_income:6e8,delta:-4e8,revenue_effect:1.5e8,margin_effect:-5.5e8},
    balance_change:{previous_year:2024,delta_assets:10e8,delta_liabilities:-10e8,delta_equity:20e8}});
  const before=JSON.stringify(p),{api,modal,text}=setup(p);api.open('general','g1');modal().querySelector('#fa-tab-business').click();
  assert.equal(modal().querySelector('#fa-company').value,'g1');assert.equal(modal().querySelectorAll('.fa-waterfall').length,2);
  assert.match(text(),/\+1.5억원/);assert.match(text(),/-5.5억원/);assert.match(text(),/-4.0억원/);assert.match(text(),/\+2.0억원/);
  const waterfalls = modal().querySelectorAll('.fa-waterfall');
  assert.deepEqual(waterfalls[0].querySelectorAll('.fa-waterfall-amount').map(n => n.textContent), ['10.0억원', '+1.5억원', '-5.5억원', '6.0억원']);
  assert.deepEqual(waterfalls[1].querySelectorAll('.fa-waterfall-amount').map(n => n.textContent), ['200.0억원', '-10.0억원', '+20.0억원', '210.0억원']);
  modal().querySelectorAll('.fa-table').forEach(t => {
    t.querySelectorAll('tbody').forEach(body => body.querySelectorAll('tr').forEach(row => row.children.slice(1).forEach(cell => {
      if (cell.textContent !== '확인 안 됨') assert.match(cell.textContent, /^[+-]?[\d,]+\.\d$/, '억원 표는 소수점 한 자리');
    })));
  });
  assert.match(text(),/이 차이가 모두 일회성 이익은 아니에요/);
  assert.match(text(),/부채 증가 전체가 차입금 유입/);assert.equal(modal().querySelector('#fa-scope'),null);
  modal().querySelectorAll('*').forEach(e=>Object.values(e.attributes).forEach(v=>assert.doesNotMatch(v,/NaN|Infinity/)));
  assert.equal(JSON.stringify(p),before,'분석 화면이 원자료를 바꾸면 안 됨');
});
test('기업 변화 첫해·결측은 분해 막대를 숨기고 사유를 표시', () => {
  const p=payload();Object.assign(p.general.companies[0].years[0],{op_income:-2e8,net_income:-1e8,profit_gap:1e8,profit_gap_margin:100,operating_change:null,operating_change_status_text:'비교할 전년 자료가 없어요.',balance_change:null,balance_change_status_text:'전년 재무상태 자료가 없어요.'});
  const {api,modal,text}=setup(p);api.open('general','g1');modal().querySelector('#fa-tab-business').click();choose(modal,'#fa-year',2023);
  assert.equal(modal().querySelectorAll('.fa-waterfall').length,0);assert.match(text(),/비교할 전년 자료가 없어요/);assert.match(text(),/전년 재무상태 자료가 없어요/);assert.match(text(),/-2.0억원/);assert.match(text(),/\+1.0억원/);
  choose(modal,'#fa-company','g2');assert.match(text(),/확인 안 됨/);
});
test('업종 상위 버튼 없이 현재 기업 종류에 맞는 분석 탭만 제공한다', () => {
  // 2026-10-31: 진입 기업의 데이터 종류를 유지하고 표시용 업종 버튼은 제거한다
  const {api,modal}=setup(payload());api.open('finance','b1');
  assert.deepEqual(modal().querySelectorAll('.fa-tab').map(t=>t.id),['fa-tab-finance','fa-tab-change']);
  assert.equal(modal().querySelectorAll('.fa-sector').length,0);
  assert.equal(modal().querySelectorAll('.fa-sectors').length,0);
  modal().querySelector('#fa-tab-change').fire('keydown',{key:'ArrowRight'});
  assert.equal(modal().querySelector('#fa-tab-finance').getAttribute('aria-selected'),'true');
  api.open('general','g1');
  assert.deepEqual(modal().querySelectorAll('.fa-tab').map(t=>t.id),['fa-tab-general','fa-tab-business']);
  assert.equal(modal().querySelector('#fa-tab-general').getAttribute('aria-selected'),'true');
  assert.ok(modal().querySelector('#fa-company').value.startsWith('g'));
  assert.doesNotMatch(modal().querySelectorAll('.fa-tab').map(t=>t.textContent).join(' '),/핀테크|은행/);
});
test('산점도 5~95백분위·10% 여백, 경계 표시와 원값 표 보존', () => {
  const p = payload();
  p.general.companies = Array.from({length: 34}, (_, i) => ({code: 'g' + i, name: '기업' + i, years: [yr(2025, {net_margin: i === 33 ? -571 : i, cash_margin: i === 33 ? -513 : i - 16})]}));
  const original = JSON.stringify(p), {api, modal, text} = setup(p); api.open('general', 'g10');
  const chart = modal().querySelector('.fa-chart'), point = chart.querySelectorAll('.fa-scatter-point').find(n => n.dataset.faCode === 'g10');
  // 2026-10-30: 가로·세로 1단위 길이가 같다(같은 50이 같은 길이). 데이터는 기울기 1이라 dx와 dy가 같아야 한다
  const at = code => chart.querySelectorAll('.fa-scatter-point').find(n => n.dataset.faCode === code);
  const dx = Number(at('g11').getAttribute('cx')) - Number(at('g1').getAttribute('cx'));
  const dy = Number(at('g1').getAttribute('cy')) - Number(at('g11').getAttribute('cy'));
  assert.ok(dx > 0 && Math.abs(dx - dy) < 1e-6, dx + ' vs ' + dy);
  assert.ok(Number(point.getAttribute('cx')) > 57);
  const edge = chart.querySelector('.fa-scatter-edge');
  assert.equal(edge.dataset.faCode, 'g33'); assert.equal(edge.tagName, 'TEXT'); assert.match(edge.textContent, /^◂/);
  assert.equal(Number(edge.getAttribute('x')), 57); assert.equal(Number(edge.getAttribute('y')), 241);
  assert.match(edge.getAttribute('aria-label'), /-571.00%.*-513.00%.*축 밖/);
  assert.equal(chart.querySelectorAll('.fa-scatter-point').length, 34); assert.equal(chart.querySelectorAll('.fa-zero').length, 2);
  assert.match(text(), /축 밖 1곳, 아래 표에서 확인/);
  assert.match(modal().querySelector('.fa-method').textContent, /기업33-571.00-513.00/);
  const ticks = chart.querySelectorAll('.fa-chart-tick').map(n => n.textContent);
  assert.ok(ticks.every(n => /^-?\d+0$|^0$/.test(n)), ticks.join(','));
  edge.fire('keydown', {key: 'Enter'}); assert.equal(modal().querySelector('#fa-company').value, 'g33');
  assert.equal(JSON.stringify(p), original);
});
test('양수·음수 축의 0선 범위와 위·오른쪽 경계, 균일값·소수 눈금', () => {
  for (const values of [[10, 10], [-10, -10], [0, 0], [.001, .001]]) {
    const p = payload(); p.general.companies = [{code:'g', name:'동일값', years:[yr(2025, {net_margin:values[0], cash_margin:values[1]})]}];
    const {api, modal} = setup(p); api.open('general', 'g');
    const chart = modal().querySelector('.fa-chart');
    assert.equal(chart.querySelectorAll('.fa-zero').length, Math.abs(values[0]) === 10 ? 0 : 2);
    assert.equal(chart.querySelectorAll('.fa-scatter-edge').length, 0);
    chart.querySelectorAll('*').forEach(e => Object.values(e.attributes).forEach(v => assert.doesNotMatch(v, /NaN|Infinity/)));
  }
  for (const axis of ['net_margin', 'cash_margin']) {
    const p = payload(); p.general.companies = Array.from({length:34}, (_, i) => ({code:'g'+i, name:'기업'+i, years:[yr(2025, {net_margin:i/1000, cash_margin:i/1000, ...(i===33 ? {[axis]:180.5} : {})})]}));
    const {api, modal} = setup(p); api.open('general', 'g0');
    const chart = modal().querySelector('.fa-chart'), edge = chart.querySelector('.fa-scatter-edge');
    assert.match(edge.textContent, /^▸/);
    assert.equal(Number(edge.getAttribute(axis === 'net_margin' ? 'x' : 'y')), axis === 'net_margin' ? 300 : 24);
    if (axis === 'cash_margin') assert.match(edge.getAttribute('transform'), /rotate\(-90/);
    assert.ok(chart.querySelectorAll('.fa-chart-tick').some(n => n.textContent === '0.01'));
  }
});
test('Tab·Shift+Tab은 숨김·비활성 요소를 건너뛰고 양 끝에서 순환', () => {
  const {api, modal} = setup(payload()); api.open('general', 'g1');
  const first = modal().querySelector('.fa-close'), last = modal().querySelectorAll('summary').at(-1);
  const hidden = new Element('button'); hidden.hidden = true;
  const disabled = new Element('button'); disabled.disabled = true;
  modal().append(hidden, disabled);
  let prevented = 0;
  last.focus(); modal().fire('keydown', {key:'Tab', preventDefault(){prevented++;}}); assert.equal(document.activeElement, first);
  first.focus(); modal().fire('keydown', {key:'Tab', shiftKey:true, preventDefault(){prevented++;}}); assert.equal(document.activeElement, last);
  const middle = modal().querySelector('#fa-company'); middle.focus(); modal().fire('keydown', {key:'Tab', preventDefault(){prevented++;}}); assert.equal(document.activeElement, middle);
  assert.equal(prevented, 2);
  // Re-evaluate the tab order after a collapsed disclosure is expanded.
  const details = modal().querySelectorAll('details').at(-1), link = new Element('a'); link.setAttribute('href','https://example.com'); details.append(link); details.open = true;
  link.focus(); modal().fire('keydown', {key:'Tab'}); assert.equal(document.activeElement, first);
  modal().fire('keydown', {key:'Escape'}); assert.equal(modal().open, true, 'Escape 기본 동작을 가로채지 않음');
});
test('기여 숫자 바로 아래의 반올림 안내는 접힌 출처와 독립', () => {
  const {api, modal} = setup(payload()); api.open('finance', 'b1'); modal().querySelector('#fa-tab-change').click();
  const note = modal().querySelector('.fa-rounding-note'), siblings = note.parentElement.children;
  assert.match(note.textContent, /영역 기여 합과 점수 차이가 0.01점/);
  assert.equal(siblings[siblings.indexOf(note)-1].className, 'fa-contributions');
  assert.equal(note.parentElement.tagName, 'SECTION'); assert.equal(modal().querySelector('details').open, false);
});
test('보류 문구는 한 번만 표시하고 사유와 마침표 보존', () => {
  for (const reason of ['비교 보류: 대출 비중 30% 미만', '비교 보류: 대출 비중 30% 미만.', '대출 비중 30% 미만', '비교 보류', null]) {
    const p = payload(); p.finance.banks[1].years[2].status_text = reason;
    const {api, modal} = setup(p); api.open('finance', 'b2');
    for (const tab of ['finance','change']) {
      modal().querySelector('#fa-tab-'+tab).click(); const notice = modal().querySelector('.fa-notice').textContent;
      assert.equal(notice.match(/비교 보류/g).length, 1); assert.match(notice, /[.]($| 개별)/); assert.doesNotMatch(notice, /[.]{2}/);
      if (reason?.includes('대출')) assert.match(notice, /비교 보류: 대출 비중 30% 미만[.]/);
    }
  }
});
test('저축은행 탭에 고정이하여신비율(연말 잔액)을 대손비용률(한 해 비용)과 나눠 보여 줌', () => {
  // 2026-10-30 피드백: 대손비용률은 기간 비용, 고정이하여신비율은 보유 부실여신 규모
  const p = payload();
  p.finance.banks[0].years = p.finance.banks[0].years.map(r => ({...r, npl: r.year === 2025 ? 6.5 : null}));
  Object.values(p.finance.benchmarks).forEach(b => { b.npl_median = 8.72; b.npl_n = 77; });
  const { api, modal, text } = setup(p); api.open('finance', p.finance.banks[0].code);
  assert.match(text(), /고정이하여신비율/); assert.match(text(), /6\.50%/); assert.match(text(), /연말/);
  assert.equal(modal().querySelectorAll('.fa-chart').length, 3);
  assert.match(text(), /확인 안 됨/);  // 값이 없는 해는 0이 아니라 확인 안 됨
});
console.log(`${n}/${n} passed`);
