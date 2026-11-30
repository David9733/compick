/** 콕이에게 물어보기 화면 조각 검사 (브라우저 없이). Run: node tests/test_kokki_chat.mjs */
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {fileURLToPath} from 'node:url';

const root = fileURLToPath(new URL('../', import.meta.url));
const source = readFileSync(root + 'frontend/kokki-chat.js', 'utf8');
const css = readFileSync(root + 'frontend/kokki-chat.css', 'utf8');
const html = readFileSync(root + 'frontend/index.html', 'utf8');

// ---- 아주 작은 DOM: innerHTML을 쓰면 바로 실패한다 ----
class Node {
  constructor(tag, text) {
    this.tagName = tag; this.children = []; this.attrs = {}; this.listeners = {}; this._text = text ?? '';
    this.classList = {add: c => { this.className = (this.className + ' ' + c).trim(); }, remove: () => {}};
    this.className = '';
  }
  set innerHTML(v) { throw new Error('innerHTML used'); }
  get innerHTML() { throw new Error('innerHTML used'); }
  set textContent(v) { this.children = []; this._text = String(v); }
  get textContent() { return this._text + this.children.map(c => c.textContent).join(''); }
  append(...nodes) { nodes.forEach(n => this.children.push(n)); }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k] ?? null; }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  click() { (this.listeners.click || []).forEach(fn => fn({preventDefault() {}})); }
  all(pred, out = []) { this.children.forEach(c => { if (pred(c)) out.push(c); c.all(pred, out); }); return out; }
  byClass(cls) { return this.all(n => (' ' + n.className + ' ').includes(' ' + cls + ' ')); }
}
const document = {createElement: tag => new Node(tag), createTextNode: text => new Node('#text', text)};
const context = vm.createContext({document, window: {}});
context.window = context;
vm.runInContext(source, context);
const core = context.COMPICKKokkiChatCore;
assert(core, 'COMPICKKokkiChatCore 노출');

// ---- 순수 함수 ----
assert.equal(core.isReportScreen('D · 가온케미칼 · 기업 보고서'), true);
assert.equal(core.isReportScreen('M · 한빛소재 · 기업 보고서'), true);
assert.equal(core.isReportScreen('D · 가온케미칼 · 기업 분석 보고서 미리보기'), false);
assert.equal(core.isReportScreen(undefined), false);
assert.equal(core.companyKey({kind: 'general', card: {corp_code: '00264547'}}), 'general:00264547');
assert.equal(core.companyKey({kind: 'finance', card: {corp_code: 'fb001'}}), 'finance:fb001');
assert.equal(core.companyKey({kind: 'other', card: {corp_code: 'x'}}), null);
assert.equal(core.companyKey(null), null);
assert.equal(core.examplesFor('general').length, 3);
assert.equal(core.examplesFor('finance')[0], '이 저축은행은 어떤 대출을 주로 해요?');

assert.equal(core.validateQuestion('  ').ok, false);
assert.equal(core.validateQuestion(' 사업은? ').value, '사업은?');
assert.equal(core.validateQuestion('가'.repeat(300)).ok, true);
assert.equal(core.validateQuestion('가'.repeat(301)).ok, false);

const msgs = Array.from({length: 9}, (_, i) => ({role: i % 2 ? 'assistant' : 'user', text: 'm' + i + 'x'.repeat(700)}));
msgs.push({role: 'error', text: '실패'}, {pending: true});
const hist = core.trimHistory(msgs);
assert.equal(hist.length, 6);
assert.equal(hist[5].text.startsWith('m8'), true);
assert(hist.every(h => h.text.length <= 600 && ['user', 'assistant'].includes(h.role)));
assert.deepEqual([...Object.keys(hist[0]).sort()], ['role', 'text']);

assert.equal(core.safeUrl('https://dart.fss.or.kr/dsaf001/main.do?rcpNo=1'), 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=1');
assert.equal(core.safeUrl('javascript:alert(1)'), null);
assert.equal(core.safeUrl('data:text/html,x'), null);
assert.equal(core.safeUrl(null), null);

const sug = core.normalizeResponse({ok: true, data: {answer: 'a', suggestions: ['q1', 7, '', 'x'.repeat(999), 'q2', 'q3', 'q4']}});
assert.equal(JSON.stringify(sug.data.suggestions), JSON.stringify(['q1', '7', 'q2']));
assert.equal(core.normalizeResponse({ok: true, data: {answer: 'a'}}).data.suggestions.length, 0);

const bad = core.normalizeResponse({ok: false, error: '오늘 질문을 다 썼어요.'});
assert.deepEqual({...bad}, {ok: false, error: '오늘 질문을 다 썼어요.'});
assert.equal(core.normalizeResponse(undefined).ok, false);
assert.equal(core.normalizeResponse({ok: false}).error, core.TEXT.fallbackError);
assert.equal(core.isNotReady('챗봇이 아직 준비되지 않았어요.'), true);
assert.equal(core.isNotReady('응답이 늦어요.'), false);

const good = core.normalizeResponse({ok: true, data: {
  answer: '<img src=x onerror=alert(1)> PG 수수료로 매출을 내요[1]. 없는 번호[9]도 있어요[2].',
  citations: [
    {n: 1, label: '2025 사업보고서 · 사업의 개요', snippet: '<b>원문</b>', url: 'https://dart.fss.or.kr/x'},
    {n: 2, label: '홈페이지', snippet: '', url: 'javascript:alert(1)'},
    {n: 'x', label: 'bad'}],
  facts: [{label: '영업이익률', value: '7.2%', year: 2025, source: 'COMPICK DB'}, {label: '', value: '1'}],
  status: 'weird', remaining_today: 37}});
assert.equal(good.ok, true);
assert.equal(good.data.citations.length, 2);
assert.equal(good.data.citations[1].url, null);
assert.equal(good.data.facts.length, 1);
assert.equal(good.data.status, 'answered');
assert.equal(good.data.remaining_today, 37);
assert.equal(core.remainingText(37), '오늘 남은 질문 37개');
assert.equal(core.remainingText(null), '');

const parts = core.splitAnswer('가[1]나[9]다[2]', [1, 2]);
assert.deepEqual([...parts.map(p => p.type === 'cite' ? p.n : p.text)], ['가', 1, '나[9]다', 2]);
assert.deepEqual(core.splitAnswer('', []).length, 0);

// ---- 화면 조각: 서버 글자는 textContent로만 ----
let cited = null;
const node = core.renderAssistant({id: 'a1', data: good.data}, (id, n) => { cited = [id, n]; });
const text = node.textContent;
assert(text.includes('<img src=x onerror=alert(1)>'), '태그가 글자로 남는다');
assert.equal(node.all(n => n.tagName === 'img').length, 1, '콕이 그림 하나뿐');
assert.equal(node.all(n => n.tagName === 'img')[0].src, 'illustrations/kokki/kokki-chatbot.png');
const citeButtons = node.byClass('kc-cite-btn');
assert.deepEqual([...citeButtons.map(b => b.textContent)], ['1', '2']);
citeButtons[1].click();
assert.deepEqual(cited, ['a1', 2]);
const links = node.all(n => n.tagName === 'a');
assert.equal(links.length, 1, 'javascript: 주소는 링크로 만들지 않는다');
assert.equal(links[0].href, 'https://dart.fss.or.kr/x');
assert.equal(links[0].target, '_blank');
assert(links[0].rel.includes('noopener'));
assert.equal(links[0].textContent, '원문 ↗');
assert(text.includes('근거'));
assert.equal(node.byClass('kc-fact').length, 1);
assert(node.byClass('kc-source')[0].id === 'kc-cite-a1-1');

for (const status of ['not_found', 'refused']) {
  const soft = core.renderAssistant({id: 's', data: {...good.data, status, citations: [], facts: []}});
  assert(soft.className.includes('kc-msg-soft'));
  assert.equal(soft.byClass('kc-hint').length, 1);
}
let retried = null;
const err = core.renderError({text: '<script>x</script>', retry: {question: 'q'}}, m => { retried = m; });
assert(err.textContent.includes('<script>x</script>'));
err.byClass('kc-retry')[0].click();
assert.equal(retried.retry.question, 'q');
assert.equal(core.renderError({text: core.TEXT.unavailable}).byClass('kc-retry').length, 0);
assert.equal(core.renderUser({text: '<b>hi</b>'}).textContent, '<b>hi</b>');

const fab = core.launcher();
assert(fab.textContent.includes('궁금한 거 물어봐!'));
assert(fab.getAttribute('aria-label').includes('콕이에게 물어보기'));
assert.equal(fab.getAttribute('aria-haspopup'), 'dialog');
// 보고서 밖: 회사를 고르지 않고 auto 키로 묻는다
assert.equal(core.companyKey({kind: core.AUTO_KEY, card: {corp_code: core.AUTO_KEY}}), 'auto');
assert.equal(core.examplesFor('auto').length, 3);
{ const r = core.normalizeResponse({ok: true, data: {answer: 'a', company: {key: 'general:1', name: '카카오페이'}}});
  assert.equal(r.data.company.name, '카카오페이');
  assert(core.renderAssistant({data: r.data, id: 'x'}, null, true).textContent.includes('카카오페이')); }
assert(fab.className.includes('kc-fab'));
// 끌어서 옮기기: 화면 밖으로 못 나가고, 넓은 창에서는 그대로
assert.deepEqual({...core.clampFab(-50, 9999, 100, 120, 1000, 600)}, {x: 8, y: 472});
assert.deepEqual({...core.clampFab(300, 200, 100, 120, 1000, 600)}, {x: 300, y: 200});
assert(/\.kc-fab\{touch-action:none/.test(css), '터치로 끌 때 페이지가 스크롤되지 않음');

// ---- 문구·소스 규칙 ----
const forbidden = /좋은|나쁜|안전|위험|추천|유리|퇴사율/;
const copy = [...Object.values(core.TEXT).flatMap(v => typeof v === 'string' ? [v] : Object.values(v)),
  ...core.EXAMPLES.general, ...core.EXAMPLES.finance].join(' ');
assert(!forbidden.test(copy), '금지어 없음');
assert(!/innerHTML|insertAdjacentHTML|outerHTML/.test(source), 'HTML 문자열 삽입 없음');
assert(source.includes("call(action, params, resolve)"), 'COMPICKLive.call 통로');
assert(source.includes("'rag_ask'"));
assert(/@media\(max-width:700px\)/.test(css));
assert(/\.kc-fab\{position:fixed;right:/.test(css), '오른쪽 아래 고정 버튼');
assert(!/showModal\(/.test(source), '떠 있는 창은 모달이 아님');
assert(/function install\(\)/.test(source) && /\n  install\(\);/.test(source), 'install 정의·호출');
// 실제 브라우저처럼 전체를 실행해 ReferenceError가 없는지 본다.
{ const vm = await import('node:vm'); const w = {addEventListener(){}}; const ctx = vm.createContext({window: w, document: {addEventListener(){}, querySelector(){return null}}}); vm.runInContext(source, ctx); assert(w.COMPICKKokkiChat && typeof w.COMPICKKokkiChat.open === 'function', '끝까지 실행됨'); }
assert(/kokki-chat\.css\?v=[\w-]+/.test(html) && /kokki-chat\.js\?v=[\w-]+/.test(html))   // 버전 문자열은 배포 때마다 바뀐다(11/03);
assert(html.lastIndexOf('kokki-chat.js') > html.lastIndexOf('<script src="kokki-friends.js'), 'js는 마지막');
assert(html.indexOf('kokki-chat.css') < html.indexOf('</head>'), 'css는 head 안');

console.log('kokki chat ok');
