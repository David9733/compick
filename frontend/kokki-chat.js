/* 콕이에게 물어보기 — 기업 보고서 화면의 RAG 챗봇 화면 (2026-11-01).
 * 서버 규격: work/rag_v1/CONTRACT.md 2장. 통로는 퀴즈와 같은 window.COMPICKLive.call('rag_ask', …).
 * 서버 글자는 언제나 textContent로만 넣는다(HTML 문자열 삽입 금지). */
(function () {
  'use strict';
  const MAX_QUESTION = 300;
  const HISTORY_LIMIT = 6;
  const HISTORY_TEXT_LIMIT = 600;
  const KOKKI_IMG = 'illustrations/kokki/kokki-chatbot.png';
  const TEXT = {
    title: '콕이에게 물어보기',
    subtitle: '공시와 회사 홈페이지를 근거로 답해요',
    bubble: '궁금한 거 물어봐!',
    autoEyebrow: '회사·용어 무엇이든',
    autoIntro: '회사 이름을 넣어 물어보면 공시와 홈페이지에서, 용어를 물어보면 재무 교실에서 근거를 찾아 답해요.',
    typing: '콕이가 공시를 찾는 중…',
    // 11/02 팀원 요청: 조작 안내 대신 예시 질문을 보여 준다
    placeholder: '예: 이 회사는 무슨 사업으로 돈을 벌어요?',
    placeholderAuto: '예: 카카오페이 인재상 알려줘 · 부채비율이 뭐예요?',
    send: '보내기',
    close: '닫기 ×',
    sources: '근거',
    original: '원문 ↗',
    retry: '다시 시도',
    unavailable: '챗봇을 불러오지 못했어요',
    fallbackError: '답을 받지 못했어요. 잠시 후 다시 시도해 주세요.',
    empty: '질문을 적어 주세요.',
    tooLong: `질문은 ${MAX_QUESTION}자까지 쓸 수 있어요.`,
    intro: '이 회사의 공시와 홈페이지에서 근거를 찾아 답해요. 아래 예시를 눌러도 돼요.',
    followUp: '이어서 물어보기',
    tryThese: '이렇게 물어보세요',
    hints: {
      not_found: '질문을 조금 바꾸거나 예시 질문을 눌러 보세요.',
      refused: '회사의 사업, 공시값, 인재상에 관한 질문에 답할 수 있어요.'
    }
  };
  const EXAMPLES = {
    general: ['무슨 사업으로 돈을 벌어요?', '면접에서 물어볼 만한 리스크는?', '인재상에 맞춰 자소서 포부를 쓰려면?'],
    finance: ['이 저축은행은 어떤 대출을 주로 해요?', '회사 가치와 인재상은?', '면접 전에 확인할 공시값은?']
  };
  const STATUSES = ['answered', 'not_found', 'refused'];
  // 기업 보고서 밖에서 열면 회사를 고르지 않고, 서버가 질문 속 회사 이름을 찾는다.
  const AUTO_KEY = 'auto';
  const AUTO_REPORT = {kind: AUTO_KEY, card: {corp_code: AUTO_KEY, name: ''}};
  EXAMPLES[AUTO_KEY] = ['부채비율이 뭐예요?', '카카오페이는 무슨 사업으로 돈을 벌어요?', '페퍼저축은행 인재상 알려줘'];

  // ---------- 순수 함수 (테스트 대상) ----------
  const isReportScreen = name => typeof name === 'string' && name.includes(' · 기업 보고서');
  function companyKey(report) {
    if (report?.kind === AUTO_KEY) return AUTO_KEY;
    const kind = report?.kind, code = report?.card?.corp_code;
    if (!['general', 'finance'].includes(kind) || typeof code !== 'string' || !code) return null;
    return `${kind}:${code}`;
  }
  const examplesFor = kind => (EXAMPLES[kind] || EXAMPLES.general).slice();
  function validateQuestion(raw) {
    const value = String(raw ?? '').trim();
    if (!value) return {ok: false, error: TEXT.empty};
    if ([...value].length > MAX_QUESTION) return {ok: false, error: TEXT.tooLong};
    return {ok: true, value};
  }
  function trimHistory(messages) {
    return (Array.isArray(messages) ? messages : [])
      .filter(m => (m?.role === 'user' || m?.role === 'assistant') && typeof m.text === 'string' && m.text && !m.pending)
      .slice(-HISTORY_LIMIT)
      .map(m => ({role: m.role, text: m.text.slice(0, HISTORY_TEXT_LIMIT)}));
  }
  function safeUrl(url) {
    if (typeof url !== 'string') return null;
    const m = /^https?:\/\/[^\s]+$/i.exec(url.trim());
    return m ? m[0] : null;
  }
  const str = v => (typeof v === 'string' ? v : v == null ? '' : String(v));
  function normalizeResponse(res) {
    if (!res || typeof res !== 'object') return {ok: false, error: TEXT.fallbackError};
    if (res.ok !== true || !res.data || typeof res.data !== 'object') {
      return {ok: false, error: str(res.error).trim() || TEXT.fallbackError};
    }
    const d = res.data;
    const citations = (Array.isArray(d.citations) ? d.citations : [])
      .filter(c => c && Number.isInteger(c.n) && c.n > 0)
      .map(c => ({n: c.n, label: str(c.label), snippet: str(c.snippet), url: safeUrl(c.url), source: str(c.source)}));
    const facts = (Array.isArray(d.facts) ? d.facts : [])
      .filter(f => f && str(f.label) && str(f.value))
      .map(f => ({label: str(f.label), value: str(f.value), year: Number.isInteger(f.year) ? f.year : null, source: str(f.source)}));
    const remaining = Number.isInteger(d.remaining_today) && d.remaining_today >= 0 ? d.remaining_today : null;
    const company = d.company && typeof d.company === 'object' && str(d.company.name) ? {name: str(d.company.name)} : null;
    // 서버가 고른 추천 질문(최대 3개). 글자가 아닌 값·너무 긴 값은 버린다
    const suggestions = (Array.isArray(d.suggestions) ? d.suggestions : [])
      .map(str).map(q => q.trim()).filter(q => q && [...q].length <= MAX_QUESTION).slice(0, 3);
    return {ok: true, data: {answer: str(d.answer), citations, facts, company, suggestions,
      status: STATUSES.includes(d.status) ? d.status : 'answered', remaining_today: remaining}};
  }
  // "[1]"을 인용 조각으로 나눈다. citations에 없는 번호는 글자로 둔다.
  function splitAnswer(text, ns) {
    const known = new Set(ns || []), parts = [], re = /\[(\d{1,2})\]/g;
    let last = 0, m;
    const source = str(text);
    while ((m = re.exec(source))) {
      const n = Number(m[1]);
      if (!known.has(n)) continue;
      if (m.index > last) parts.push({type: 'text', text: source.slice(last, m.index)});
      parts.push({type: 'cite', n});
      last = m.index + m[0].length;
    }
    if (last < source.length) parts.push({type: 'text', text: source.slice(last)});
    return parts;
  }
  const remainingText = n => (Number.isInteger(n) ? `오늘 남은 질문 ${n}개` : '');
  const isNotReady = error => /준비되지 않았/.test(str(error));

  // ---------- DOM 조각 ----------
  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function button(text, onClick, cls) {
    const b = el('button', cls, text);
    b.type = 'button';
    if (onClick) b.addEventListener('click', onClick);
    return b;
  }
  function kokki(cls) {
    const img = el('img', cls);
    img.src = KOKKI_IMG; img.alt = ''; img.setAttribute('aria-hidden', 'true'); img.decoding = 'async';
    return img;
  }
  function chips(kind, onPick, list, label) {
    const box = el('div', 'kc-chips');
    if (label) box.append(el('p', 'kc-chips-label', label));
    (list && list.length ? list : examplesFor(kind)).forEach(q => box.append(button(q, () => onPick(q), 'kc-chip')));
    return box;
  }
  // 도우미 답변 하나. msg = {data, id}. onCite(n)으로 근거 줄에 초점을 옮긴다.
  function renderAssistant(msg, onCite, showCompany) {
    const d = msg.data, id = msg.id || 'm';
    const row = el('div', 'kc-msg kc-msg-assistant' + (d.status !== 'answered' ? ' kc-msg-soft' : ''));
    row.append(kokki('kc-avatar'));
    const bubble = el('div', 'kc-bubble');
    if (d.company && showCompany) bubble.append(el('small', 'kc-answer-company', d.company.name));
    const answer = el('p', 'kc-answer');
    splitAnswer(d.answer, d.citations.map(c => c.n)).forEach(part => {
      if (part.type === 'text') { answer.append(document.createTextNode(part.text)); return; }
      const sup = el('sup', 'kc-cite-ref');
      const b = button(String(part.n), () => onCite && onCite(id, part.n), 'kc-cite-btn');
      b.setAttribute('aria-label', `근거 ${part.n} 보기`);
      sup.append(b); answer.append(sup);
    });
    bubble.append(answer);
    if (d.status !== 'answered' && !d.suggestions?.length && TEXT.hints[d.status]) bubble.append(el('p', 'kc-hint', TEXT.hints[d.status]));
    if (d.facts.length) {
      const facts = el('ul', 'kc-facts');
      facts.setAttribute('aria-label', 'COMPICK DB 공시값');
      d.facts.forEach(f => {
        const chip = el('li', 'kc-fact');
        chip.append(el('span', 'kc-fact-label', f.label), el('strong', 'kc-fact-value', f.value));
        const meta = [f.year ? `${f.year}년` : '', f.source].filter(Boolean).join(' · ');
        if (meta) chip.title = meta;
        facts.append(chip);
      });
      bubble.append(facts);
    }
    if (d.citations.length) {
      const box = el('div', 'kc-sources');
      box.append(el('strong', 'kc-sources-title', TEXT.sources));
      const list = el('ol', 'kc-source-list');
      d.citations.forEach(c => {
        const item = el('li', 'kc-source');
        item.id = `kc-cite-${id}-${c.n}`; item.tabIndex = -1;
        const head = el('div', 'kc-source-head');
        head.append(el('span', 'kc-source-n', `[${c.n}]`), el('span', 'kc-source-label', c.label || '원문'));
        if (c.url) {
          const a = el('a', 'kc-source-link', TEXT.original);
          a.href = c.url; a.target = '_blank'; a.rel = 'noopener noreferrer';
          a.setAttribute('aria-label', `${c.label || '원문'} 원문 새 창으로 열기`);
          head.append(a);
        }
        item.append(head);
        if (c.snippet) item.append(el('p', 'kc-source-snippet', c.snippet));
        list.append(item);
      });
      box.append(list); bubble.append(box);
    }
    row.append(bubble);
    return row;
  }
  function renderUser(msg) {
    const row = el('div', 'kc-msg kc-msg-user');
    row.append(el('p', 'kc-bubble kc-bubble-user', msg.text));
    return row;
  }
  function renderError(msg, onRetry) {
    const row = el('div', 'kc-msg kc-msg-error');
    row.append(kokki('kc-avatar'));
    const bubble = el('div', 'kc-bubble');
    bubble.append(el('p', 'kc-error-text', msg.text));
    if (msg.retry && onRetry) bubble.append(button(TEXT.retry, () => onRetry(msg), 'kq-secondary kc-retry'));
    row.append(bubble);
    return row;
  }

  // ---------- 상태와 대화창 ----------
  const threads = new Map(); // companyKey → {messages, remaining, notReady}
  let dialog = null, active = null, seq = 0;
  const thread = key => {
    if (!threads.has(key)) threads.set(key, {messages: [], remaining: null, notReady: false});
    return threads.get(key);
  };
  const live = () => (window.COMPICKLive && typeof window.COMPICKLive.call === 'function' ? window.COMPICKLive : null);
  const apiCall = (action, params) => new Promise(resolve => {
    const api = live();
    if (!api) { resolve({ok: false, error: TEXT.unavailable}); return; }
    try { api.call(action, params, resolve); } catch (err) { resolve({ok: false, error: TEXT.fallbackError}); }
  });
  const isPending = t => t.messages.some(m => m.pending);

  function draw(focusInput) {
    if (!dialog || !active) return;
    const t = thread(active.key);
    const log = dialog.querySelector('.kc-log');
    log.replaceChildren();
    if (!live()) log.append(renderError({text: TEXT.unavailable}));
    else if (!t.messages.length) {
      const intro = el('div', 'kc-msg kc-msg-assistant');
      const bubble = el('div', 'kc-bubble');
      bubble.append(el('p', 'kc-answer', active.key === AUTO_KEY ? TEXT.autoIntro : TEXT.intro), chips(active.kind, q => ask(q)));
      intro.append(kokki('kc-avatar'), bubble); log.append(intro);
    }
    t.messages.forEach(m => {
      if (m.pending) {
        const row = el('div', 'kc-msg kc-msg-assistant kc-typing');
        const bubble = el('p', 'kc-bubble', TEXT.typing);
        row.append(kokki('kc-avatar'), bubble); log.append(row);
      } else if (m.role === 'user') log.append(renderUser(m));
      else if (m.role === 'assistant') log.append(renderAssistant(m, focusCitation, active.key === AUTO_KEY));
      else log.append(renderError(m, retry));
    });
    // 2026-11-02 팀 메모: 안내는 '예시 질문을 눌러 보라'는데 대화가 시작되면 예시가 사라졌다. 못 찾은 답 아래에 다시 보여 준다
    const lastMsg = t.messages[t.messages.length - 1];
    // 11/03: 서버가 회사·질문에 맞춘 추천 질문을 주면 그걸, 답했으면 '이어서 물어보기'로 보여 준다
    if (lastMsg && lastMsg.role === 'assistant' && lastMsg.data) {
      const d = lastMsg.data, answered = d.status === 'answered';
      const bubbles = log.querySelectorAll('.kc-msg-assistant .kc-bubble');
      if (!answered || d.suggestions.length) {
        bubbles[bubbles.length - 1]?.append(chips(active.kind, q => ask(q), d.suggestions,
          answered ? TEXT.followUp : TEXT.tryThese));
      }
    }
    log.scrollTop = log.scrollHeight;
    const busy = isPending(t), blocked = !live() || t.notReady;
    const input = dialog.querySelector('.kc-input'), send = dialog.querySelector('.kc-send');
    input.disabled = busy || blocked; send.disabled = busy || blocked;
    dialog.querySelector('.kc-composer').setAttribute('aria-busy', String(busy));
    dialog.querySelector('.kc-remaining').textContent = remainingText(t.remaining);
    updateCount();
    if (focusInput && !input.disabled) input.focus();
  }
  function updateCount() {
    if (!dialog) return;
    const input = dialog.querySelector('.kc-input');
    dialog.querySelector('.kc-count').textContent = `${[...input.value].length}/${MAX_QUESTION}`;
  }
  function focusCitation(id, n) {
    const node = dialog && dialog.querySelector(`#kc-cite-${id}-${n}`);
    if (!node) return;
    dialog.querySelectorAll('.kc-source.is-current').forEach(x => x.classList.remove('is-current'));
    node.classList.add('is-current');
    node.scrollIntoView?.({block: 'nearest'});
    node.focus({preventScroll: true});
  }
  async function send(question, key, kind, history) {
    const res = normalizeResponse(await apiCall('rag_ask', {company_key: key, question, history}));
    const t = thread(key);
    t.messages = t.messages.filter(m => !m.pending);
    if (res.ok) {
      if (res.data.remaining_today != null) t.remaining = res.data.remaining_today;
      t.messages.push({role: 'assistant', text: res.data.answer, data: res.data, id: `a${++seq}`});
    } else {
      if (isNotReady(res.error)) t.notReady = true;
      t.messages.push({role: 'error', text: res.error, retry: t.notReady ? null : {question, history}});
    }
    if (active && active.key === key) draw(true);
  }
  function ask(raw) {
    if (!active) return;
    const t = thread(active.key), check = validateQuestion(raw);
    if (!live() || t.notReady || isPending(t)) return;
    const status = dialog.querySelector('.kc-status');
    if (!check.ok) { status.textContent = check.error; return; }
    status.textContent = '';
    const history = trimHistory(t.messages);
    t.messages.push({role: 'user', text: check.value}, {pending: true});
    dialog.querySelector('.kc-input').value = '';
    draw(false);
    send(check.value, active.key, active.kind, history);
  }
  function retry(msg) {
    if (!active || !msg.retry) return;
    const t = thread(active.key);
    if (isPending(t)) return;
    t.messages = t.messages.filter(m => m !== msg).concat({pending: true});
    draw(false);
    send(msg.retry.question, active.key, active.kind, msg.retry.history);
  }
  // 떠 있는 창이라 화면 뒤를 막지 않는다(모달 아님). Escape로 닫는다.
  function build(name) {
    const d = el('dialog', 'kq-dialog kc-dialog kc-panel');
    d.setAttribute('aria-labelledby', 'kc-title');
    const header = el('header', 'kq-header kc-header'), copy = el('div');
    const h2 = el('h2', '', TEXT.title); h2.id = 'kc-title';
    copy.append(el('small', 'kq-eyebrow', name), h2, el('small', 'kc-header-sub', TEXT.subtitle));
    header.append(copy, button(TEXT.close, () => d.close(), 'kq-close'));
    const log = el('div', 'kc-log');
    log.setAttribute('role', 'log'); log.setAttribute('aria-live', 'polite'); log.setAttribute('aria-label', '대화 기록');
    const form = el('form', 'kc-composer');
    const input = el('textarea', 'kc-input');
    input.rows = 2; input.maxLength = MAX_QUESTION; input.placeholder = active?.key === AUTO_KEY ? TEXT.placeholderAuto : TEXT.placeholder;
    input.setAttribute('aria-label', '질문'); input.setAttribute('aria-describedby', 'kc-count');
    input.addEventListener('input', updateCount);
    input.addEventListener('keydown', e => {
      if (e.key !== 'Enter' || e.shiftKey || e.isComposing || e.keyCode === 229) return;
      e.preventDefault(); ask(input.value);
    });
    const sendBtn = el('button', 'kq-primary kc-send', TEXT.send); sendBtn.type = 'submit';
    form.addEventListener('submit', e => { e.preventDefault(); ask(input.value); });
    const meta = el('div', 'kc-meta'), count = el('small', 'kc-count');
    count.id = 'kc-count';
    const status = el('small', 'kc-status'); status.setAttribute('role', 'status');
    meta.append(status, el('small', 'kc-remaining'), count);
    form.append(input, sendBtn, meta);
    d.append(header, log, form);
    d.addEventListener('keydown', e => { if (e.key === 'Escape') { e.preventDefault(); d.close(); } });
    d.addEventListener('close', () => {
      d.remove();
      if (dialog !== d) return; // 다른 회사 창으로 바꾸는 중이면 새 창 상태를 지우지 않는다
      dialog = null; active = null;
      syncLauncher();
      document.querySelector('.kc-fab')?.focus({preventScroll: true});
    });
    return d;
  }
  function open(report, question) {
    const key = companyKey(report);
    if (!key) return;
    const name = key === AUTO_KEY ? TEXT.autoEyebrow : (window.COMPICKDataInternals?.publicName?.(report) || report.card.name || '');
    if (dialog?.open) {
      if (active.key === key) { if (question) ask(question); return; }
      dialog.close();
    }
    active = {key, kind: report.kind};
    dialog = build(name);
    document.body.append(dialog);
    dialog.show();
    syncLauncher();
    draw(true);
    if (question) ask(question);
  }
  const close = () => dialog?.close();

  // ---------- 오른쪽 아래 떠 있는 버튼 (모든 화면) ----------
  // 기업 보고서 화면이면 그 회사로 바로 열고, 아니면 회사부터 고른다.
  let launcherReport = null;
  const anyOpen = () => !!dialog?.open;
  function launcher() {
    const fab = button(null, () => {
      if (anyOpen()) close();
      else open(launcherReport || AUTO_REPORT);
    }, 'kc-fab');
    fab.setAttribute('aria-haspopup', 'dialog');
    fab.setAttribute('aria-label', `${TEXT.title} 창 열기`);
    const say = el('span', 'kc-fab-bubble', TEXT.bubble);
    say.setAttribute('aria-hidden', 'true');
    fab.append(say, kokki('kc-fab-kokki'));
    return fab;
  }
  // ---------- 콕이 버튼 끌어서 옮기기 (2026-11-01) ----------
  // 6px 넘게 움직이면 옮기기, 아니면 클릭. 위치는 창 크기에 대한 비율로 이 브라우저에만 기억한다.
  const FAB_KEY = 'compick.kokkiFab.v1', DRAG_PX = 6, EDGE = 8;
  function clampFab(x, y, w, h, vw, vh) {
    return {x: Math.min(Math.max(EDGE, x), Math.max(EDGE, vw - w - EDGE)), y: Math.min(Math.max(EDGE, y), Math.max(EDGE, vh - h - EDGE))};
  }
  function readFabSpot() {
    try { const v = JSON.parse(localStorage.getItem(FAB_KEY) || 'null'); return v && Number.isFinite(v.rx) && Number.isFinite(v.ry) ? v : null; } catch { return null; }
  }
  function placeFab(fab, spot) {
    if (!spot) { fab.style.left = fab.style.top = ''; fab.style.right = fab.style.bottom = ''; return; }
    const r = fab.getBoundingClientRect(), p = clampFab(spot.rx * innerWidth, spot.ry * innerHeight, r.width, r.height, innerWidth, innerHeight);
    Object.assign(fab.style, {left: p.x + 'px', top: p.y + 'px', right: 'auto', bottom: 'auto'});
  }
  function makeDraggable(fab) {
    if (fab.__kcDrag || typeof fab.addEventListener !== 'function') return;
    fab.__kcDrag = true;
    let start = null, moved = false;
    fab.addEventListener('dragstart', e => e.preventDefault());  // 이미지 기본 끌기(잔상) 막기
    let frame = 0, next = null;
    const paint = () => { frame = 0; if (next) Object.assign(fab.style, {left: next.x + 'px', top: next.y + 'px', right: 'auto', bottom: 'auto'}); };
    fab.addEventListener('pointerdown', e => {
      if (e.button !== 0) return;
      const r = fab.getBoundingClientRect();
      start = {x: e.clientX, y: e.clientY, left: r.left, top: r.top, w: r.width, h: r.height}; moved = false;
      try { fab.setPointerCapture(e.pointerId); } catch { /* 캡처가 안 돼도 창 이벤트로 따라간다 */ }
    });
    addEventListener('pointermove', e => {
      if (!start) return;
      const dx = e.clientX - start.x, dy = e.clientY - start.y;
      if (!moved && Math.hypot(dx, dy) < DRAG_PX) return;
      if (!moved) { moved = true; fab.classList.add('is-dragging'); }
      next = clampFab(start.left + dx, start.top + dy, start.w, start.h, innerWidth, innerHeight);
      if (!frame) frame = requestAnimationFrame(paint);  // 화면 갱신 한 번에 한 번만 옮긴다
    });
    const finish = () => {
      if (!start) return;
      if (frame) { cancelAnimationFrame(frame); paint(); }
      if (moved) {
        const r = fab.getBoundingClientRect();
        try { localStorage.setItem(FAB_KEY, JSON.stringify({rx: r.left / innerWidth, ry: r.top / innerHeight})); } catch { /* 저장이 막혀도 이번 화면에서는 옮긴 자리를 쓴다 */ }
        // 끌기를 끝낸 뒤 바로 오는 click은 챗봇을 열지 않는다
        fab.addEventListener('click', e => { e.stopImmediatePropagation(); e.preventDefault(); }, {capture: true, once: true});
      }
      fab.classList.remove('is-dragging'); start = null; next = null;
    };
    addEventListener('pointerup', finish);
    addEventListener('pointercancel', finish);
    addEventListener('resize', () => placeFab(fab, readFabSpot()));
    requestAnimationFrame(() => placeFab(fab, readFabSpot()));
  }
  function syncLauncher() {
    const fab = document.querySelector('.kc-fab');
    if (!fab) return;
    const isOpen = anyOpen();
    fab.setAttribute('aria-expanded', String(isOpen));
    fab.classList.toggle('is-open', isOpen);
    // 콕이를 옮겼으면 대화창도 콕이가 있는 쪽(왼쪽/오른쪽, 위/아래)에서 연다. 좁은 화면은 전체 화면이라 그대로
    if (isOpen && dialog && fab.style.left && innerWidth > 700) {
      const r = fab.getBoundingClientRect(), left = r.left + r.width / 2 < innerWidth / 2, top = r.top + r.height / 2 < innerHeight / 2;
      Object.assign(dialog.style, {left: left ? Math.round(r.left) + 'px' : 'auto', right: left ? 'auto' : Math.round(innerWidth - r.right) + 'px',
        top: top ? Math.round(r.bottom + 8) + 'px' : 'auto', bottom: top ? 'auto' : Math.round(innerHeight - r.top + 8) + 'px'});
      const h = dialog.getBoundingClientRect();
      if (h.top < 8 || h.bottom > innerHeight - 8) {
        // 위아래 자리가 모자라면 콕이를 가리지 않게 옆에 세운다
        Object.assign(dialog.style, {top: '8px', bottom: 'auto', left: left ? Math.round(r.right + 8) + 'px' : 'auto',
          right: left ? 'auto' : Math.round(innerWidth - r.left + 8) + 'px'});
      }
    } else if (dialog) Object.assign(dialog.style, {left: '', right: '', top: '', bottom: ''});
    fab.setAttribute('aria-label', isOpen ? `${TEXT.title} 창 닫기` : `${TEXT.title} 창 열기`);
  }
  function enhance(root, screen) {
    const report = isReportScreen(screen?.n) ? window.COMPICKDataInternals?.current?.() : null;
    launcherReport = companyKey(report) ? report : null;
    let fab = document.querySelector('.kc-fab');
    if (!fab) { fab = launcher(); document.body.append(fab); makeDraggable(fab); }
    fab.setAttribute('data-kc-key', companyKey(launcherReport) || '');
    syncLauncher();
  }
  function install() {
    const data = window.COMPICKData;
    if (!data || data.__kcWrapped) return;
    const base = data.enhance;
    data.enhance = function (root, screen, ctx) { base.call(this, root, screen, ctx); enhance(root, screen); };
    data.__kcWrapped = true;
    window.COMPICK?.render?.();
  }
  const CORE = {MAX_QUESTION, HISTORY_LIMIT, TEXT, EXAMPLES, isReportScreen, companyKey, examplesFor, validateQuestion,
    trimHistory, safeUrl, normalizeResponse, splitAnswer, remainingText, isNotReady, renderAssistant, renderUser, renderError, launcher, clampFab, AUTO_KEY};
  window.COMPICKKokkiChatCore = CORE;
  if (typeof document === 'undefined' || typeof window.addEventListener !== 'function') return;
  window.addEventListener('compick:account', () => { threads.clear(); if (dialog) draw(false); });
  install();
  document.addEventListener('DOMContentLoaded', install);
  window.COMPICKKokkiChat = {open, close, enhance};
})();
