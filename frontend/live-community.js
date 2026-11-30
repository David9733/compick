/* 로그인 + 커뮤니티 (2026-10-29 v1)
 * 서버(community_service.py)와 server_request / server_response 로 주고받는다.
 * 비밀번호는 요청에만 실리고, 화면 상태(sessionStorage)에는 저장하지 않는다.
 * 2026-10-29: 새로고침하면 Streamlit 세션이 새로 열려 로그인이 풀리던 문제. 로그인할 때 받은 기기별 토큰을
 * localStorage에 두고, 새 세션이 열리면 한 번 resume으로 다시 로그인한다(30일). 로그아웃하면 토큰을 지운다.
 * 2026-10-29 v4: 서버 요청 통로(COMPICK.requestServer)는 한 번에 하나만 실어 보낸다. 겹쳐 보내면 앞 요청이 덮여서
 * 사라지므로 request()가 줄을 세워 하나씩 보낸다. 알림(종 아이콘, 30초마다 확인)과 글쓰기 기업 자동완성 추가.
 */
(() => {
  'use strict';
  const CATS = [['all', '전체'], ['question', '질문, 고민'], ['info', '정보 공유'], ['interview', '면접 후기'], ['study', '스터디']];
  const CAT_LABEL = Object.fromEntries(CATS);
  const pending = {};
  let account = null;
  let accountKnown = false;
  let modal = null;          // {mode:'login'|'signup'|'home', error, busy, values}
  let menuOpen = false;
  const board = {
    view: 'list', category: 'all', query: '', sort: 'latest', page: 1,
    list: null, post: null, comments: [], loading: false, error: '',
    draft: {category: 'question', title: '', body: '', company: ''},
    commentDraft: '', replyTo: null, replyDraft: '', busy: false, confirmDelete: null, loadedKey: ''
  };
  let host = null;
  const REMEMBER_KEY = 'compick.remember.v1';
  let resumeTries = 0, resumeBusy = false;
  const RESUME_MAX = 4, RESUME_DELAY_MS = 900;
  const remembered = () => { try { return localStorage.getItem(REMEMBER_KEY); } catch (e) { return null; } };
  const remember = t => { try { if (t) localStorage.setItem(REMEMBER_KEY, t); else localStorage.removeItem(REMEMBER_KEY); } catch (e) { /* 저장 불가 브라우저: 이 세션만 로그인 */ } };
  const withoutToken = data => { if (!data || typeof data !== 'object') return data; const {remember: token, ...rest} = data; if (token) { remember(token); resumeTries = 0; } return rest; };
  function tryResume() {
    // 첫 화면이 열릴 때는 다른 요청(상태 저장 등)과 겹쳐 응답이 묻힐 수 있어, 잠깐 뒤에 보내고 늦으면 몇 번 다시 보낸다
    if (account || resumeBusy || resumeTries >= RESUME_MAX) return;
    const token = remembered();
    if (!token) return;
    if (!window.COMPICK?.requestServer) { setTimeout(tryResume, RESUME_DELAY_MS); return; }
    resumeTries++; resumeBusy = true;
    request('resume', {remember: token}, res => {
      resumeBusy = false;
      if (res.ok && res.data) { account = res.data; accountKnown = true; refreshAll(); return; }
      if (res.error && /만료|다시 로그인/.test(res.error)) { remember(null); return; }   // 만료·무효 토큰만 지운다
      setTimeout(tryResume, RESUME_DELAY_MS);
    });
  }


  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
  const btn = (text, cls, onClick, type = 'button') => { const b = el('button', cls, text); b.type = type; if (onClick) b.addEventListener('click', e => { e.preventDefault(); e.stopPropagation(); onClick(e); }); return b; };
  const stop = n => { ['keydown', 'keyup', 'keypress', 'pointerdown', 'mousedown', 'click', 'wheel'].forEach(t => n.addEventListener(t, e => e.stopPropagation())); return n; };

  /* ---------- 서버 요청 (한 번에 하나씩) ---------- */
  const outbox = [];
  let inFlight = false;
  const REQUEST_TIMEOUT_MS = 20000;
  // 챗봇 답변(Claude 호출)은 20초를 넘길 수 있어 따로 둔다.
  const ACTION_TIMEOUT_MS = {rag_ask: 75000};
  function request(action, params, done) {
    if (!window.COMPICK?.requestServer) { done({ok: false, error: '실행 패키지(Streamlit)에서만 쓸 수 있어요.'}); return; }
    outbox.push({action, params, done});
    pump();
  }
  function pump() {
    if (inFlight || !outbox.length) return;
    const {action, params, done} = outbox.shift();
    if (!window.COMPICK?.requestServer) { done({ok: false, error: '실행 패키지(Streamlit)에서만 쓸 수 있어요.'}); pump(); return; }
    inFlight = true;
    const token = 'lv' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
    const finish = res => { clearTimeout(timer); inFlight = false; try { done(res); } finally { pump(); } };
    const timer = setTimeout(() => { if (pending[token]) { delete pending[token]; finish({ok: false, error: '응답이 늦어요. 잠시 후 다시 시도해 주세요.'}); } }, ACTION_TIMEOUT_MS[action] || REQUEST_TIMEOUT_MS);
    pending[token] = finish;
    window.COMPICK.requestServer({token, action, ...params});
  }
  const requestIdle = () => !inFlight && !outbox.length;

  function receive(args) {
    let changed = false;
    if (args && 'account' in args) {
      const next = args.account || null;
      if (JSON.stringify(next) !== JSON.stringify(account) || !accountKnown) { account = next; accountKnown = true; changed = true; window.dispatchEvent(new CustomEvent('compick:account', {detail: account})); }
      if (!account) setTimeout(tryResume, RESUME_DELAY_MS);
      if (changed) syncNotesUser();
    }
    const r = args?.server_response;
    if (r && pending[r.token]) { const cb = pending[r.token]; delete pending[r.token]; cb(r); }
    return changed;
  }

  /* ---------- 로그인 버튼 (상단 메뉴) ---------- */
  function navButton(root, screen) {
    const nav = root.querySelector(':scope > [data-name="Global navigation"]');
    if (!nav) return;
    const mobile = screen.n.startsWith('M');
    const wrap = stop(el('div', 'lv-account' + (mobile ? ' lv-account-m' : '')));
    if (account) {
      wrap.append(bellButton(wrap));
      const b = btn('', 'lv-account-btn lv-account-in', () => { menuOpen = !menuOpen; notes.open = false; drawNotes(wrap); drawMenu(wrap); });
      // 긴 닉네임이 위 메뉴('재무 교실')와 겹치지 않게 이름은 말줄임 칸에 넣는다 (2026-10-30 테스터 A)
      if (!mobile) { b.append(el('span', 'lv-account-name', account.nickname), el('span', 'lv-account-sir', '님')); b.title = account.nickname + ' 님'; }
      b.setAttribute('aria-haspopup', 'menu'); b.setAttribute('aria-expanded', String(menuOpen));
      b.setAttribute('aria-label', account.nickname + ' 님 계정 메뉴');
      b.prepend(personIcon());
      wrap.append(b);
      drawMenu(wrap);
      drawNotes(wrap);
    } else {
      const b = btn(mobile ? '로그인' : '로그인', 'lv-account-btn', () => openModal('login'));
      wrap.append(b);
    }
    nav.append(wrap);
  }
  function drawMenu(wrap) {
    wrap.querySelector('.lv-menu')?.remove();
    wrap.querySelector('.lv-account-btn')?.setAttribute('aria-expanded', String(menuOpen));
    if (!menuOpen || !account) return;
    const m = el('div', 'lv-menu'); m.setAttribute('role', 'menu');
    m.append(el('div', 'lv-menu-name', account.nickname + ' 님'), el('div', 'lv-menu-id', '@' + account.username));
    const home = el('div', 'lv-menu-home');
    home.append(el('span', 'lv-menu-label', '출퇴근 출발지'), el('strong', '', account.home_area || '아직 없어요'));
    m.append(home);
    m.append(btn('출발지 바꾸기', 'lv-menu-item', () => { menuOpen = false; openModal('home'); }));
    m.append(btn('비밀번호 바꾸기', 'lv-menu-item', () => { menuOpen = false; openModal('password'); }));
    m.append(btn('복구 코드 새로 받기', 'lv-menu-item', () => { menuOpen = false; openModal('recovery'); }));
    m.append(btn('로그아웃', 'lv-menu-item', () => {
      menuOpen = false;
      request('logout', {remember: remembered()}, res => { if (res.ok) { remember(null); account = null; refreshAll(); } });
    }));
    wrap.append(m);
  }
  function personIcon() {
    const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('width', '18'); s.setAttribute('height', '18'); s.setAttribute('aria-hidden', 'true');
    const p = document.createElementNS(s.namespaceURI, 'path');
    p.setAttribute('d', 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm0 2c-4 0-7 2-7 4.5V20h14v-1.5C19 16 16 14 12 14Z');
    p.setAttribute('fill', 'currentColor'); s.append(p); return s;
  }
  document.addEventListener('pointerdown', e => {
    if (menuOpen && !e.target.closest?.('.lv-account')) { menuOpen = false; document.querySelectorAll('.lv-account').forEach(drawMenu); }
    if (notes.open && !e.target.closest?.('.lv-account')) { notes.open = false; drawAllNotes(); }
  });

  /* ---------- 알림 (종 아이콘) ---------- */
  const NOTES_POLL_MS = 30000;
  const emptyNotes = () => ({items: [], unread: 0, open: false, loaded: false, error: ''});
  let notes = emptyNotes(), notesUser = null, notesBusy = false;
  function syncNotesUser() {
    const id = account?.id ?? null;
    if (id === notesUser) return;
    notesUser = id; notes = emptyNotes(); drawAllNotes();
    if (id != null) loadNotes();
  }
  function applyNotes(data) {
    if (!data || !Array.isArray(data.items)) return;
    notes = {...notes, items: data.items, unread: Number(data.unread) || 0, loaded: true, error: ''};
    drawAllNotes();
  }
  function loadNotes() {
    if (!account || notesBusy) return;
    notesBusy = true;
    const uid = account.id;
    request('notifications_list', {}, res => {
      notesBusy = false;
      if (account?.id !== uid) return;
      if (res.ok) applyNotes(res.data);
      else if (notes.open) { notes = {...notes, error: res.error || '알림을 불러오지 못했어요.'}; drawAllNotes(); }
    });
  }
  function pollNotes() {
    // 다른 요청을 기다리게 하지 않도록, 통로가 비어 있고 화면이 보일 때만 확인한다
    if (!account || document.hidden || !requestIdle()) return;
    loadNotes();
  }
  setInterval(pollNotes, NOTES_POLL_MS);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) pollNotes(); });

  function bellButton(wrap) {
    const b = btn('', 'lv-bell', () => {
      menuOpen = false; drawMenu(wrap);
      notes = {...notes, open: !notes.open};
      drawAllNotes();
      if (notes.open) { loadNotes(); requestAnimationFrame(() => wrap.querySelector('.lv-notes-item, .lv-notes-all')?.focus({preventScroll: true})); }
    });
    b.setAttribute('aria-haspopup', 'true');
    b.append(bellIcon(), el('span', 'lv-bell-badge'));
    return b;
  }
  function bellIcon() {
    const ns = 'http://www.w3.org/2000/svg', s = document.createElementNS(ns, 'svg');
    s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('width', '20'); s.setAttribute('height', '20'); s.setAttribute('aria-hidden', 'true'); s.setAttribute('focusable', 'false');
    const p = document.createElementNS(ns, 'path');
    p.setAttribute('d', 'M6 9.5a6 6 0 0 1 12 0c0 4.5 1.6 6.3 2.3 7a.6.6 0 0 1-.4 1H4.1a.6.6 0 0 1-.4-1C4.4 15.8 6 14 6 9.5ZM9.8 20.2a2.4 2.4 0 0 0 4.4 0');
    p.setAttribute('fill', 'none'); p.setAttribute('stroke', 'currentColor'); p.setAttribute('stroke-width', '1.8'); p.setAttribute('stroke-linecap', 'round'); p.setAttribute('stroke-linejoin', 'round');
    s.append(p); return s;
  }
  function drawAllNotes() { document.querySelectorAll('.lv-account').forEach(drawNotes); }
  function noteText(n) { return n.kind === 'reply' ? `${n.actor}님이 내 댓글에 답글을 남겼어요` : `${n.actor}님이 내 글에 댓글을 남겼어요`; }
  function drawNotes(wrap) {
    const bell = wrap.querySelector('.lv-bell');
    wrap.querySelector('.lv-notes')?.remove();
    if (!bell) return;
    const n = notes.unread;
    const badge = bell.querySelector('.lv-bell-badge');
    badge.textContent = n > 99 ? '99+' : String(n);
    badge.hidden = n < 1;
    bell.setAttribute('aria-label', n ? `알림, 안 읽은 알림 ${n}개` : '알림');
    bell.setAttribute('aria-expanded', String(notes.open));
    if (!notes.open || !account) return;
    const panel = el('div', 'lv-notes'); panel.setAttribute('role', 'region'); panel.setAttribute('aria-label', '알림');
    const top = el('div', 'lv-notes-head');
    top.append(el('strong', '', '알림'));
    const all = btn('모두 읽음', 'lv-link lv-notes-all', () => markRead({all: true}));
    all.disabled = !n; top.append(all);
    panel.append(top);
    if (notes.error) panel.append(el('p', 'lv-notes-empty', notes.error));
    else if (!notes.loaded) panel.append(el('p', 'lv-notes-empty', '불러오는 중이에요.'));
    else if (!notes.items.length) panel.append(el('p', 'lv-notes-empty', '아직 알림이 없어요. 내 글에 댓글이 달리면 여기서 알려 드려요.'));
    else {
      const list = el('ul', 'lv-notes-list');
      notes.items.forEach(item => {
        const li = el('li');
        const b = btn('', 'lv-notes-item' + (item.read ? '' : ' unread'), () => openNote(item));
        b.append(el('span', 'lv-notes-text', noteText(item)), el('span', 'lv-notes-sub', `${item.post_title} · ${when(item.created_at)}`));
        if (!item.read) b.setAttribute('aria-label', '안 읽음, ' + noteText(item) + ', ' + item.post_title);
        li.append(b); list.append(li);
      });
      panel.append(list);
    }
    panel.addEventListener('keydown', e => { if (e.key === 'Escape') { notes = {...notes, open: false}; drawAllNotes(); wrap.querySelector('.lv-bell')?.focus(); } });
    wrap.append(panel);
  }
  function markRead(params) {
    request('notifications_read', params, res => { if (res.ok) applyNotes(res.data); else showToast(res.error || '처리하지 못했어요.'); });
  }
  function openNote(item) {
    notes = {...notes, open: false};
    if (!item.read) {
      // 화면에서 먼저 읽음으로 바꾸고, 서버 응답이 오면 그 값으로 맞춘다
      notes = {...notes, items: notes.items.map(x => x.id === item.id ? {...x, read: true} : x), unread: Math.max(0, notes.unread - 1)};
      markRead({id: item.id});
    }
    drawAllNotes();
    goToPost(item.post_id);
  }
  function goToPost(postId) {
    if (host?.isConnected) { openPost(postId); return; }
    const C = window.COMPICK;
    const current = C?.model?.screens?.find(s => s.id === C.screenId);
    const prefix = current?.n?.startsWith('M') ? 'M' : 'D';
    const target = C?.model?.screens?.find(s => s.n === prefix + ' · 커뮤니티 · 목록');
    if (!target) return;
    board.pendingOpen = postId;
    C.go(target.id);
    C.save?.();
    if (!host?.isConnected) C.render?.();
  }

  /* ---------- 로그인·회원가입 창 ---------- */
  function openModal(mode, after) { modal = {mode, error: '', busy: false, values: {}, after}; drawModal(); }
  function closeModal() { modal = null; drawModal(); }
  function drawModal() {
    document.querySelector('.lv-modal-back')?.remove();
    if (!modal) return;
    const back = el('div', 'lv-modal-back');
    back.addEventListener('pointerdown', e => { if (e.target === back && !modal.busy) closeModal(); });
    const box = el('div', 'lv-modal'); box.setAttribute('role', 'dialog'); box.setAttribute('aria-modal', 'true');
    // 2026-11-03 비밀번호 찾기: reset(아이디+복구 코드), password(바꾸기), recovery(새 복구 코드), code(코드 보여 주기)
    if (modal.mode === 'code') { drawCodeModal(back); return; }
    const titles = {login: '로그인', signup: '회원가입', home: '출퇴근 출발지', reset: '비밀번호 찾기', password: '비밀번호 바꾸기', recovery: '복구 코드 새로 받기'};
    const title = el('h2', 'lv-modal-title', titles[modal.mode]); title.id = 'lv-modal-title'; box.setAttribute('aria-labelledby', title.id);
    const close = btn('닫기', 'lv-modal-close', () => { if (!modal.busy) closeModal(); }); close.setAttribute('aria-label', '창 닫기'); close.textContent = '×';
    box.append(close, title);
    const sub = {login: '글쓰기, 공감, 댓글은 로그인한 뒤에 할 수 있어요.', signup: '아이디와 비밀번호만 있으면 바로 시작해요.', home: '출퇴근 점수를 계산할 때 쓸 출발지예요. 주소나 건물·역 이름을 적어 주세요. 동·호수는 저장하지 않아요.',
      reset: '가입할 때 받은 복구 코드로 새 비밀번호를 정해요. 이메일은 받지 않아서 복구 코드로 본인을 확인해요.',
      password: '지금 비밀번호를 확인한 뒤 바꿔요. 다른 기기의 로그인은 풀려요.',
      recovery: '지금 비밀번호를 확인하면 새 복구 코드를 드려요. 예전 코드는 더 쓸 수 없어요.'}[modal.mode];
    box.append(el('p', 'lv-modal-sub', sub));
    const form = el('form', 'lv-form'); form.noValidate = true;
    const field = (name, label, type, attrs = {}) => {
      const wrap = el('label', 'lv-field'); wrap.append(el('span', 'lv-field-label', label));
      const input = el('input', 'lv-input'); input.type = type; input.name = name; input.value = modal.values[name] ?? attrs.value ?? '';
      Object.entries(attrs).forEach(([k, v]) => { if (k !== 'value' && k !== 'hint') input.setAttribute(k, v); });
      input.addEventListener('input', () => { modal.values[name] = input.value; });
      if (type === 'password') {
        // 2026-10-29: 눈 모양 버튼으로 비밀번호 보기/숨기기
        const box = el('span', 'lv-pw-box'); box.append(input);
        const eye = btn('', 'lv-pw-eye', () => {
          const show = input.type === 'password';
          input.type = show ? 'text' : 'password';
          eye.setAttribute('aria-pressed', String(show)); eye.setAttribute('aria-label', show ? label + ' 숨기기' : label + ' 보기');
          eye.replaceChildren(eyeIcon(show)); input.focus();
        });
        eye.setAttribute('aria-pressed', 'false'); eye.setAttribute('aria-label', label + ' 보기'); eye.append(eyeIcon(false));
        box.append(eye); wrap.append(box);
      } else wrap.append(input);
      if (attrs.hint) { const hint = el('span', 'lv-field-hint', attrs.hint); hint.id = 'lv-hint-' + name; input.setAttribute('aria-describedby', hint.id); wrap.append(hint); }
      form.append(wrap); return input;
    };
    const newPasswordFields = () => {
      const pw = field('new_password', '새 비밀번호', 'password', {autocomplete: 'new-password', maxlength: '64', hint: '영문과 숫자를 섞어 8자 이상'});
      const pw2 = field('new_password_confirm', '새 비밀번호 확인', 'password', {autocomplete: 'new-password', maxlength: '64', hint: '같은 비밀번호를 한 번 더 입력해 주세요.'});
      const match = () => { const hint = form.querySelector('#lv-hint-new_password_confirm'); if (!hint) return; const same = pw2.value && pw2.value === pw.value;
        hint.textContent = !pw2.value ? '같은 비밀번호를 한 번 더 입력해 주세요.' : same ? '비밀번호가 같아요.' : '비밀번호가 서로 달라요.'; hint.classList.toggle('lv-ok', !!same); hint.classList.toggle('lv-bad', !!pw2.value && !same); };
      pw.addEventListener('input', match); pw2.addEventListener('input', match); match();
    };
    let first;
    if (modal.mode === 'login') {
      first = field('username', '아이디', 'text', {autocomplete: 'username', autocapitalize: 'none', spellcheck: 'false', maxlength: '20'});
      field('password', '비밀번호', 'password', {autocomplete: 'current-password', maxlength: '64'});
    } else if (modal.mode === 'signup') {
      first = field('username', '아이디', 'text', {autocomplete: 'username', autocapitalize: 'none', spellcheck: 'false', maxlength: '20', hint: '영문 소문자, 숫자, 밑줄(_) 4~20자'});
      const pw = field('password', '비밀번호', 'password', {autocomplete: 'new-password', maxlength: '64', hint: '영문과 숫자를 섞어 8자 이상'});
      const pw2 = field('password_confirm', '비밀번호 확인', 'password', {autocomplete: 'new-password', maxlength: '64', hint: '같은 비밀번호를 한 번 더 입력해 주세요.'});
      const match = () => {
        const hint = form.querySelector('#lv-hint-password_confirm');
        if (!hint) return;
        const same = pw2.value && pw2.value === pw.value;
        hint.textContent = !pw2.value ? '같은 비밀번호를 한 번 더 입력해 주세요.' : same ? '비밀번호가 같아요.' : '비밀번호가 서로 달라요.';
        hint.classList.toggle('lv-ok', !!same); hint.classList.toggle('lv-bad', !!pw2.value && !same);
      };
      pw.addEventListener('input', match); pw2.addEventListener('input', match); match();
      field('nickname', '닉네임', 'text', {autocomplete: 'nickname', maxlength: '12', hint: '커뮤니티에 보이는 이름이에요. 2~12자'});
      field('home_area', '출퇴근 출발지 (선택)', 'text', {maxlength: '80', placeholder: '예: 서울 마포구 월드컵북로 396, 강남역', hint: '주소나 건물·역 이름을 적어 주세요. 동·호수는 저장하지 않아요.'});
    } else if (modal.mode === 'reset') {
      first = field('username', '아이디', 'text', {autocomplete: 'username', autocapitalize: 'none', spellcheck: 'false', maxlength: '20'});
      field('recovery_code', '복구 코드', 'text', {autocomplete: 'off', autocapitalize: 'characters', spellcheck: 'false', maxlength: '24', placeholder: 'ABCD-EFGH-JKMN-PQRS', hint: '가입할 때 받은 16자리 코드예요. 하이픈(-)은 빼고 적어도 돼요.'});
      newPasswordFields();
    } else if (modal.mode === 'password' || modal.mode === 'recovery') {
      first = field('current_password', '지금 비밀번호', 'password', {autocomplete: 'current-password', maxlength: '64'});
      if (modal.mode === 'password') newPasswordFields();
    } else {
      first = field('home_area', '출발지', 'text', {maxlength: '80', placeholder: '예: 서울 마포구 월드컵북로 396, 강남역', value: account?.home_area || '', hint: '비워 두고 저장하면 지워져요.'});
    }
    if (modal.error) { const err = el('p', 'lv-error', modal.error); err.setAttribute('role', 'alert'); form.append(err); }
    const submitText = {login: '로그인', signup: '가입하고 시작하기', home: '출발지 저장', reset: '새 비밀번호로 바꾸기', password: '비밀번호 바꾸기', recovery: '새 복구 코드 받기'}[modal.mode];
    const submit = btn(modal.busy ? '처리 중…' : submitText, 'lv-primary lv-wide', null, 'submit'); submit.disabled = modal.busy;
    form.append(submit);
    form.addEventListener('submit', e => {
      e.preventDefault(); e.stopPropagation();
      if (modal.busy) return;
      const v = Object.fromEntries([...form.querySelectorAll('input')].map(i => [i.name, /password/.test(i.name) ? i.value : i.value.trim()]));
      const local = check(modal.mode, v);
      if (local) { modal.error = local; drawModal(); return; }
      delete v.password_confirm; delete v.new_password_confirm;   // 확인 칸은 화면에서만 비교하고 서버로 보내지 않는다
      modal.busy = true; modal.error = ''; drawModal();
      const action = {home: 'update_home', reset: 'reset_password', password: 'change_password', recovery: 'new_recovery'}[modal.mode] || modal.mode;
      request(action, v, res => {
        if (!modal) return;
        modal.busy = false;
        if (!res.ok) { modal.error = res.error || '처리하지 못했어요.'; ['password', 'password_confirm', 'current_password', 'new_password', 'new_password_confirm'].forEach(k => { modal.values[k] = ''; }); drawModal(); return; }
        const code = res.data?.recovery_code, after = modal.after;
        if (action === 'change_password') { withoutToken(res.data); closeModal(); showToast('비밀번호를 바꿨어요. 다른 기기에 저장된 로그인은 풀렸어요.'); return; }
        if (action === 'new_recovery') { closeModal(); if (code) showCode(code, '새 복구 코드예요'); else showToast('복구 코드를 받지 못했어요. 다시 시도해 주세요.'); return; }
        const {recovery_code: _, ...rest} = withoutToken(res.data) || {};
        account = Object.keys(rest).length ? rest : account; closeModal(); refreshAll();
        // 가입·비밀번호 찾기 뒤에는 복구 코드를 한 번 보여 준다(다시 볼 수 없음). 확인을 누르면 원래 하려던 일을 이어 간다
        if (code) { showCode(code, action === 'signup' ? '가입했어요. 복구 코드를 보관해 주세요' : '새 비밀번호로 바꿨어요. 새 복구 코드를 보관해 주세요', after); return; }
        after?.();
        // 출발지 변경은 compick:account로 출퇴근 계산에 전해진다(commute.js switchAccount가 같은 계정의 출발지 변경을 처리)
        if (action === 'update_home') window.dispatchEvent(new CustomEvent('compick:account', {detail: account}));
      });
    });
    box.append(form);
    if (modal.mode === 'login' || modal.mode === 'signup') {
      const swap = el('p', 'lv-swap');
      swap.append(el('span', '', modal.mode === 'login' ? '처음이신가요?' : '이미 계정이 있나요?'));
      swap.append(btn(modal.mode === 'login' ? '회원가입' : '로그인', 'lv-link', () => { const after = modal.after; openModal(modal.mode === 'login' ? 'signup' : 'login', after); }));
      box.append(swap);
      if (modal.mode === 'login') { const forgot = el('p', 'lv-swap'); forgot.append(btn('비밀번호를 잊었어요', 'lv-link', () => { const after = modal.after; openModal('reset', after); })); box.append(forgot); }
    } else if (modal.mode === 'reset') {
      const swap = el('p', 'lv-swap'); swap.append(el('span', '', '복구 코드가 없나요? 새로 가입하거나 운영팀에 문의해 주세요.')); swap.append(btn('로그인', 'lv-link', () => openModal('login', modal.after))); box.append(swap);
    }
    back.append(box); stop(back);
    back.addEventListener('keydown', e => { if (e.key === 'Escape' && !modal?.busy) closeModal(); });
    document.body.append(back);
    requestAnimationFrame(() => { const target = modal?.error ? form.querySelector('input[name="password"]') || first : first; if (target && !modal?.busy) target.focus({preventScroll: true}); });
  }
  function showCode(code, heading, after) { modal = {mode: 'code', code, heading, after, error: '', busy: false, values: {}}; drawModal(); }
  function drawCodeModal(back) {
    const box = el('div', 'lv-modal lv-code-modal'); box.setAttribute('role', 'dialog'); box.setAttribute('aria-modal', 'true');
    const title = el('h2', 'lv-modal-title', modal.heading || '복구 코드'); title.id = 'lv-modal-title'; box.setAttribute('aria-labelledby', title.id);
    box.append(title, el('p', 'lv-modal-sub', '비밀번호를 잊었을 때 이 코드로 새 비밀번호를 정해요. 이 화면을 닫으면 다시 볼 수 없으니 메모하거나 캡처해 두세요.'));
    const codeBox = el('p', 'lv-code', modal.code); codeBox.setAttribute('aria-label', '복구 코드 ' + modal.code.split('').join(' '));
    const copy = btn('코드 복사', 'lv-ghost lv-wide', () => {
      const done = ok => { copy.textContent = ok ? '복사했어요' : '복사하지 못했어요. 직접 적어 주세요'; };
      try { navigator.clipboard.writeText(modal.code).then(() => done(true), () => done(false)); } catch (e) { done(false); }
    });
    const ok = btn('보관했어요', 'lv-primary lv-wide', () => { const after = modal.after; closeModal(); after?.(); });
    box.append(codeBox, copy, ok);
    back.append(box); stop(back); document.body.append(back);
    requestAnimationFrame(() => copy.focus({preventScroll: true}));
  }
  function check(mode, v) {
    if (mode === 'home') return '';
    const strong = p => p.length >= 8 && /[A-Za-z]/.test(p) && /\d/.test(p);
    if (mode === 'reset') {
      if (!v.username) return '아이디를 입력해 주세요.';
      if (v.recovery_code.replace(/[^0-9A-Za-z]/g, '').length !== 16) return '복구 코드 16자리를 입력해 주세요.';
    }
    if (mode === 'password' || mode === 'recovery') { if (!v.current_password) return '지금 비밀번호를 입력해 주세요.'; }
    if (mode === 'reset' || mode === 'password') {
      if (!strong(v.new_password)) return '새 비밀번호는 영문과 숫자를 섞어 8자 이상이어야 해요.';
      if (v.new_password !== v.new_password_confirm) return '새 비밀번호 확인이 서로 달라요.';
      return '';
    }
    if (mode === 'recovery') return '';
    if (!v.username) return '아이디를 입력해 주세요.';
    if (!v.password) return '비밀번호를 입력해 주세요.';
    if (mode === 'signup') {
      if (!/^[a-z0-9_]{4,20}$/.test(v.username)) return '아이디는 영문 소문자, 숫자, 밑줄(_)로 4~20자예요.';
      if (v.password.length < 8 || !/[A-Za-z]/.test(v.password) || !/\d/.test(v.password)) return '비밀번호는 영문과 숫자를 섞어 8자 이상이어야 해요.';
      if (v.password !== v.password_confirm) return '비밀번호 확인이 비밀번호와 달라요.';
      if (v.nickname.length < 2) return '닉네임을 2자 이상 입력해 주세요.';
    }
    return '';
  }
  // 눈 아이콘 (보는 중이면 사선이 그어진 눈)
  function eyeIcon(open) {
    const ns = 'http://www.w3.org/2000/svg', svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24'); svg.setAttribute('width', '18'); svg.setAttribute('height', '18'); svg.setAttribute('aria-hidden', 'true'); svg.setAttribute('focusable', 'false');
    const path = (d) => { const n = document.createElementNS(ns, 'path'); n.setAttribute('d', d); n.setAttribute('fill', 'none'); n.setAttribute('stroke', 'currentColor'); n.setAttribute('stroke-width', '1.8'); n.setAttribute('stroke-linecap', 'round'); n.setAttribute('stroke-linejoin', 'round'); svg.append(n); };
    path('M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z'); path('M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z');
    if (open) path('M4 4l16 16');
    return svg;
  }
  function needLogin(after) { if (account) return false; openModal('login', after); return true; }

  /* ---------- 커뮤니티 ---------- */
  function listKey() { return [board.category, board.query, board.sort, board.page].join('|'); }
  function loadList(force) {
    const key = listKey();
    if (!force && board.loadedKey === key && board.list) return;
    board.loading = true; board.error = ''; board.loadedKey = key; draw();
    request('list_posts', {category: board.category, query: board.query, sort: board.sort, page: board.page}, res => {
      if (board.loadedKey !== key) return;
      board.loading = false;
      if (res.ok) board.list = res.data; else board.error = res.error || '글 목록을 불러오지 못했어요.';
      draw();
    });
  }
  function openPost(id) {
    board.view = 'detail'; board.post = null; board.comments = []; board.loading = true; board.error = ''; board.replyTo = null; board.confirmDelete = null; draw(); scrollTop();
    request('get_post', {post_id: id}, res => {
      board.loading = false;
      if (res.ok) { board.post = res.data.post; board.comments = res.data.comments || []; } else board.error = res.error || '글을 불러오지 못했어요.';
      draw();
    });
  }
  function backToList(reload) { board.view = 'list'; board.post = null; board.confirmDelete = null; if (reload) board.loadedKey = ''; draw(); loadList(); scrollTop(); }
  function boardScroller() { return host?.closest('.content-scroll') || host?.querySelector('.lv-scroll'); }
  function scrollTop() { boardScroller()?.scrollTo(0, 0); }

  function refreshAll() {
    // 2026-10-29: 회원별 설정 동기화(user-sync.js)가 로그인·로그아웃을 알 수 있게
    window.dispatchEvent(new CustomEvent('compick:account', {detail: account}));
    if (!account) notes = emptyNotes();
    syncNotesUser();
    document.querySelectorAll('.lv-account').forEach(n => n.remove());
    // 계정 정보는 서버 응답마다 다시 온다. 스크롤 중이면 기다렸다가 지금 위치를 지켜 그린다(app.js renderQuietly)
    if (window.COMPICK?.renderQuietly) window.COMPICK.renderQuietly(); else if (window.COMPICK?.render) window.COMPICK.render();
    if (host?.isConnected) { if (board.view === 'list') { board.loadedKey = ''; loadList(true); } else if (board.view === 'detail' && board.post) openPost(board.post.id); else draw(); }
  }

  function mountBoard(root, screen) {
    // 다른 화면에서 커뮤니티로 들어올 때는 목록을 새로 받는다(2026-10-30 테스터 A: 다른 사람이 쓴 새 글이 안 보였다)
    const entering = !host;
    const kids = screen.children || [];
    const navNode = kids.find(n => n.n === 'Global navigation');
    const top = navNode ? navNode.y + navNode.h : 0;
    [...root.children].forEach(c => { const name = c.dataset.name || ''; if (name !== 'Global navigation') c.style.display = 'none'; });
    host = stop(el('section', 'lv-board' + (screen.n.startsWith('M') ? ' lv-m' : '')));
    host.setAttribute('aria-label', '커뮤니티');
    Object.assign(host.style, {position: 'absolute', left: '0px', top: top + 'px', width: screen.w + 'px', height: 'auto'});
    root.append(host);
    if (board.pendingOpen != null) { const id = board.pendingOpen; board.pendingOpen = null; openPost(id); return; }
    draw();
    if (board.view === 'list') loadList(entering);
  }

  function draw() {
    if (!host?.isConnected) return;
    const prevScroll = boardScroller()?.scrollTop || 0;
    const focusName = document.activeElement?.dataset?.lvFocus;
    const caret = document.activeElement?.selectionStart;
    host.replaceChildren();
    const scroll = el('div', 'lv-scroll');
    const inner = el('div', 'lv-inner');
    const main = el('div', 'lv-main');
    if (board.view === 'write') drawWrite(main);
    else if (board.view === 'detail') drawDetail(main);
    else drawList(main);
    const side = drawSide();
    inner.append(main, side);
    scroll.append(inner); host.append(scroll);
    // 2026-10-29 팀 피드백: 목록 화면에서 오른쪽 카드를 첫 글 카드 높이에 맞춘다(넓은 화면만)
    const first = board.view === 'list' && !inner.closest('.lv-m') ? main.querySelector('.lv-list') : null;
    if (first) side.style.marginTop = Math.max(0, first.offsetTop - side.offsetTop) + 'px';
    // 서버 응답·공감·댓글로 내용을 다시 그려도 공용 스크롤 위치를 유지한다.
    const scroller = boardScroller();
    if (scroller) scroller.scrollTop = prevScroll;
    if (focusName) { const n = host.querySelector(`[data-lv-focus="${focusName}"]`); if (n) { n.focus({preventScroll: true}); if (caret != null && n.setSelectionRange) try { n.setSelectionRange(caret, caret); } catch {} } }
  }

  function head(main) {
    const h = el('div', 'lv-head');
    const t = el('div', 'lv-head-text');
    t.append(el('h1', 'lv-title', '함께 준비하는 취업'), el('p', 'lv-sub', '면접이 겹쳤을 때의 고민부터 후기까지, 서로의 경험을 나눠요.'));
    h.append(t);
    main.append(h);
  }
  // 2026-11-02 팀 메모: 글쓰기 버튼을 분류 버튼과 같은 줄에 둔다(분류를 고르고 바로 쓰는 동선)
  const writeButton = () => btn('+ 글쓰기', 'lv-primary lv-write-btn', () => { if (needLogin(() => { board.view = 'write'; draw(); })) return; board.view = 'write'; draw(); scrollTop(); });

  function drawList(main) {
    head(main);
    const chips = el('div', 'lv-chips'); chips.setAttribute('role', 'tablist'); chips.setAttribute('aria-label', '글 분류');
    CATS.forEach(([k, label]) => {
      const c = btn(label, 'lv-chip' + (board.category === k ? ' on' : ''), () => { board.category = k; board.page = 1; loadList(); });
      c.setAttribute('role', 'tab'); c.setAttribute('aria-selected', String(board.category === k)); chips.append(c);
    });
    const chipRow = el('div', 'lv-chips-row'); chipRow.append(chips, writeButton());
    main.append(chipRow);
    const bar = el('form', 'lv-bar');
    const q = el('input', 'lv-input lv-search'); q.type = 'search'; q.placeholder = '기업명, 직무, 궁금한 내용을 찾아보세요'; q.value = board.query; q.setAttribute('aria-label', '글 검색'); q.dataset.lvFocus = 'search'; q.maxLength = 40;
    bar.append(q, btn('검색', 'lv-ghost', null, 'submit'));
    // 기업 이름 추천: 고르면 그 이름으로 바로 찾는다. 제목·내용 검색은 Enter로 그대로 된다.
    attachSuggest(q, {submitOnEnter: true, wrapperClass: 'lv-search-combo', onPick: item => { q.value = item.name; board.query = item.name; board.page = 1; loadList(); }});
    bar.addEventListener('submit', e => { e.preventDefault(); board.query = q.value.trim(); board.page = 1; loadList(); });
    const sort = el('div', 'lv-sort'); sort.setAttribute('role', 'group'); sort.setAttribute('aria-label', '정렬');
    [['latest', '최신순'], ['likes', '공감순']].forEach(([k, label]) => { const b = btn(label, 'lv-sort-btn' + (board.sort === k ? ' on' : ''), () => { board.sort = k; board.page = 1; loadList(); }); b.setAttribute('aria-pressed', String(board.sort === k)); sort.append(b); });
    const row = el('div', 'lv-bar-row'); row.append(bar, sort); main.append(row);

    const listBox = el('div', 'lv-list'); listBox.setAttribute('aria-live', 'polite');
    const data = board.list;
    if (board.error) {
      const e = el('div', 'lv-empty'); e.append(el('p', '', board.error), btn('새로 고침', 'lv-ghost', () => loadList(true))); listBox.append(e);
    } else if (!data && board.loading) {
      for (let i = 0; i < 3; i++) listBox.append(el('div', 'lv-card lv-skeleton'));
    } else if (data && !data.posts.length) {
      const e = el('div', 'lv-empty');
      e.append(el('p', 'lv-empty-title', board.query ? `‘${board.query}’에 맞는 글이 없어요.` : '아직 글이 없어요.'), el('p', '', '첫 글을 남겨 보세요. 비교하던 두 회사 이야기도 좋아요.'));
      listBox.append(e);
    } else if (data) {
      data.posts.forEach(p => listBox.append(card(p)));
    }
    if (board.loading && data) listBox.classList.add('lv-dim');
    main.append(listBox);
    if (data && data.total > data.page_size) main.append(pager(data));
  }
  function card(p) {
    const c = el('article', 'lv-card');
    const open = btn('', 'lv-card-open', () => openPost(p.id)); open.setAttribute('aria-label', p.title + ' 글 열기');
    const meta = el('div', 'lv-meta');
    meta.append(el('span', 'lv-cat', CAT_LABEL[p.category] || p.category));
    if (p.company) meta.append(el('span', 'lv-company', p.company));
    if (p.is_example) meta.append(el('span', 'lv-example', '예시 글'));
    c.append(meta, el('h3', 'lv-card-title', p.title), el('p', 'lv-preview', p.preview));
    const foot = el('div', 'lv-card-foot');
    foot.append(authorLine('span', 'lv-author', p.author, p.created_at));
    const stats = el('span', 'lv-stats');
    stats.append(likeButton(p, true), el('span', 'lv-count', '댓글 ' + p.comments));
    foot.append(stats);
    c.append(foot, open);
    return c;
  }
  function likeButton(p, small) {
    const b = btn('', 'lv-like' + (p.liked ? ' on' : '') + (small ? ' sm' : ''), () => {
      if (needLogin()) return;
      // 2026-10-29 팀 피드백(공감 눌러도 변화 없음): 누르자마자 화면을 바꾸고, 서버 답이 오면 그 값으로 맞춘다
      const set = (likes, liked) => { p.likes = likes; p.liked = liked; if (board.post?.id === p.id) Object.assign(board.post, {likes, liked}); const lp = board.list?.posts?.find(x => x.id === p.id); if (lp) Object.assign(lp, {likes, liked}); };
      const before = [p.likes, p.liked];
      set(p.likes + (p.liked ? -1 : 1), !p.liked); draw();
      request('toggle_like', {post_id: p.id}, res => {
        if (res.ok) set(res.data.likes, res.data.liked);
        else { set(...before); showToast(res.error || '공감을 저장하지 못했어요. 다시 눌러 주세요.'); }
        draw();
      });
    });
    b.setAttribute('aria-pressed', String(!!p.liked)); b.setAttribute('aria-label', '공감 ' + p.likes);
    b.append(heart(p.liked), el('span', '', '공감 ' + p.likes));
    return b;
  }
  // 2026-10-29 팀 피드백: 닉네임이 시간과 같은 회색이라 안 보였다. 닉네임은 굵고 진하게, 시간은 옅게
  function authorLine(tag, cls, name, at) {
    const line = el(tag, cls);
    line.append(el('strong', 'lv-nick', name), el('span', 'lv-when', when(at)));
    return line;
  }
  function commentLikeButton(c) {
    const n = c.likes || 0;
    const b = btn('', 'lv-like sm lv-like-comment' + (c.liked ? ' on' : ''), () => {
      if (needLogin()) return;
      const set = (likes, liked) => { const x = board.comments.find(y => y.id === c.id) || c; Object.assign(x, {likes, liked}); };
      const before = [c.likes || 0, !!c.liked];
      set(before[0] + (before[1] ? -1 : 1), !before[1]); draw();
      request('toggle_comment_like', {comment_id: c.id}, res => {
        if (res.ok) set(res.data.likes, res.data.liked);
        else { set(...before); showToast(res.error || '공감을 저장하지 못했어요. 다시 눌러 주세요.'); }
        draw();
      });
    });
    b.setAttribute('aria-pressed', String(!!c.liked)); b.setAttribute('aria-label', '댓글 공감 ' + n);
    b.append(heart(c.liked), el('span', '', n ? String(n) : '공감'));
    return b;
  }
  function heart(on) {
    if (typeof communityHeart === 'function') return communityHeart(!!on);
    return el('span', '', on ? '♥' : '♡');
  }
  function pager(data) {
    const pages = Math.ceil(data.total / data.page_size);
    const nav = el('nav', 'lv-pager'); nav.setAttribute('aria-label', '페이지');
    const go = p => { board.page = p; loadList(); scrollTop(); };
    const prev = btn('‹ 이전', 'lv-page', () => go(data.page - 1)); prev.disabled = data.page <= 1; nav.append(prev);
    for (let i = 1; i <= pages; i++) { const b = btn(String(i), 'lv-page' + (i === data.page ? ' on' : ''), () => go(i)); if (i === data.page) b.setAttribute('aria-current', 'page'); nav.append(b); }
    const next = btn('다음 ›', 'lv-page', () => go(data.page + 1)); next.disabled = data.page >= pages; nav.append(next);
    return nav;
  }
  function when(s) {
    if (!s) return '';
    const d = new Date(s.replace(' ', 'T'));
    if (isNaN(d)) return s;
    const min = Math.round((Date.now() - d) / 60000);
    if (min < 1) return '방금 전'; if (min < 60) return min + '분 전';
    if (min < 1440) return Math.floor(min / 60) + '시간 전';
    if (min < 10080) return Math.floor(min / 1440) + '일 전';
    return s.slice(0, 10).replace(/-/g, '.');
  }

  function drawDetail(main) {
    main.append(btn('← 목록으로', 'lv-back', () => backToList(true)));
    if (board.loading && !board.post) { main.append(el('div', 'lv-card lv-skeleton lv-tall')); return; }
    if (board.error) { const e = el('div', 'lv-empty'); e.append(el('p', '', board.error)); main.append(e); return; }
    const p = board.post; if (!p) return;
    const art = el('article', 'lv-detail');
    const meta = el('div', 'lv-meta');
    meta.append(el('span', 'lv-cat', CAT_LABEL[p.category] || p.category));
    if (p.company) meta.append(el('span', 'lv-company', p.company));
    if (p.is_example) meta.append(el('span', 'lv-example', '예시 글'));
    art.append(meta, el('h1', 'lv-detail-title', p.title));
    art.append(authorLine('p', 'lv-author', p.author, p.created_at));
    art.append(el('div', 'lv-body', p.body));
    const actions = el('div', 'lv-detail-actions');
    actions.append(likeButton(p));
    if (p.own) {
      if (board.confirmDelete === 'post') {
        const box = el('div', 'lv-confirm'); box.append(el('span', '', '이 글을 지울까요? 댓글도 함께 지워져요.'));
        box.append(btn('지우기', 'lv-danger', () => { board.busy = true; request('delete_post', {post_id: p.id}, res => { board.busy = false; if (res.ok) backToList(true); else { board.error = res.error; draw(); } }); }), btn('취소', 'lv-ghost', () => { board.confirmDelete = null; draw(); }));
        actions.append(box);
      } else actions.append(btn('글 삭제', 'lv-ghost lv-small', () => { board.confirmDelete = 'post'; draw(); }));
    }
    art.append(actions);
    if (p.is_example) art.append(el('p', 'lv-note', '운영팀이 서비스 사용 예시로 올린 글이에요. 실제 사용자 후기가 아니에요.'));
    main.append(art);

    const sec = el('section', 'lv-comments'); sec.setAttribute('aria-label', '댓글');
    sec.append(el('h2', 'lv-h2', '댓글 ' + board.comments.length));
    const tops = board.comments.filter(c => !c.parent_id);
    tops.forEach(c => {
      sec.append(commentItem(c, false));
      board.comments.filter(r => r.parent_id === c.id).forEach(r => sec.append(commentItem(r, true)));
      if (board.replyTo === c.id) sec.append(composeComment(c.id));
    });
    if (!tops.length) sec.append(el('p', 'lv-muted', '첫 댓글을 남겨 보세요.'));
    sec.append(composeComment(null));
    main.append(sec);
  }
  function commentItem(c, reply) {
    const item = el('div', 'lv-comment' + (reply ? ' reply' : '') + (c.own ? ' own' : ''));
    item.append(authorLine('div', 'lv-comment-author', c.author, c.created_at), el('p', 'lv-comment-body', c.body));
    const act = el('div', 'lv-comment-actions');
    act.append(commentLikeButton(c));   // 댓글·대댓글 공감 (2026-10-29 규진 피드백)
    if (!reply) act.append(btn('답글', 'lv-link', () => { if (needLogin()) return; board.replyTo = board.replyTo === c.id ? null : c.id; board.replyDraft = ''; draw(); requestAnimationFrame(() => host?.querySelector('[data-lv-focus="reply"]')?.focus()); }));
    if (c.own) {
      if (board.confirmDelete === 'c' + c.id) act.append(el('span', 'lv-muted', '지울까요?'), btn('지우기', 'lv-link lv-danger-text', () => mutateComment('delete_comment', {comment_id: c.id})), btn('취소', 'lv-link', () => { board.confirmDelete = null; draw(); }));
      else act.append(btn('삭제', 'lv-link', () => { board.confirmDelete = 'c' + c.id; draw(); }));
    }
    item.append(act); return item;
  }
  function composeComment(parentId) {
    const f = el('form', 'lv-compose' + (parentId ? ' reply' : ''));
    const ta = el('textarea', 'lv-input lv-textarea'); ta.rows = parentId ? 2 : 3; ta.maxLength = 1000;
    ta.placeholder = account ? (parentId ? '답글을 입력해 주세요.' : '댓글을 입력해 주세요.') : '로그인하면 댓글을 쓸 수 있어요.';
    ta.setAttribute('aria-label', parentId ? '답글 입력' : '댓글 입력'); ta.dataset.lvFocus = parentId ? 'reply' : 'comment';
    ta.value = parentId ? board.replyDraft : board.commentDraft;
    ta.addEventListener('input', () => { if (parentId) board.replyDraft = ta.value; else board.commentDraft = ta.value; });
    ta.addEventListener('focus', () => { if (!account) { ta.blur(); needLogin(); } });
    const row = el('div', 'lv-compose-row');
    if (parentId) row.append(btn('취소', 'lv-ghost lv-small', () => { board.replyTo = null; draw(); }));
    const s = btn(board.busy ? '등록 중…' : '등록', 'lv-primary lv-small', null, 'submit'); s.disabled = board.busy; row.append(s);
    f.append(ta, row);
    f.addEventListener('submit', e => {
      e.preventDefault(); if (needLogin()) return;
      const body = ta.value.trim(); if (!body) { ta.focus(); return; }
      mutateComment('add_comment', {post_id: board.post.id, body, parent_id: parentId}, () => { if (parentId) { board.replyDraft = ''; board.replyTo = null; } else board.commentDraft = ''; });
    });
    return f;
  }
  function mutateComment(action, params, ok) {
    board.busy = true; draw();
    request(action, params, res => {
      board.busy = false; board.confirmDelete = null;
      if (res.ok) { ok?.(); board.post = res.data.post; board.comments = res.data.comments || []; board.error = ''; loadNotes(); }
      else showToast(res.error || '처리하지 못했어요.');
      draw();
    });
  }

  function drawWrite(main) {
    main.append(btn('← 목록으로', 'lv-back', () => backToList(false)));
    const f = el('form', 'lv-write'); f.noValidate = true;
    f.append(el('h1', 'lv-title', '글쓰기'));
    const d = board.draft;
    const cats = el('div', 'lv-chips'); cats.setAttribute('role', 'radiogroup'); cats.setAttribute('aria-label', '분류');
    CATS.slice(1).forEach(([k, label]) => { const c = btn(label, 'lv-chip' + (d.category === k ? ' on' : ''), () => { d.category = k; draw(); }); c.setAttribute('role', 'radio'); c.setAttribute('aria-checked', String(d.category === k)); cats.append(c); });
    f.append(field('분류', cats));
    f.append(field('관련 기업', companyField(d)));
    const title = el('input', 'lv-input'); title.maxLength = 60; title.placeholder = '제목을 입력해 주세요 (2~60자)'; title.value = d.title; title.dataset.lvFocus = 'title';
    title.addEventListener('input', () => d.title = title.value);
    f.append(field('제목', title));
    const body = el('textarea', 'lv-input lv-textarea lv-body-input'); body.maxLength = 3000; body.rows = 9; body.value = d.body; body.dataset.lvFocus = 'body';
    body.placeholder = '어떤 두 회사를 고민 중인지, 무엇이 궁금한지 적어 주세요.\n연락처, 주민번호 같은 개인정보와 특정인 비방은 올리지 않아요.';
    const count = el('span', 'lv-field-hint', `${d.body.length} / 3000`);
    body.addEventListener('input', () => { d.body = body.value; count.textContent = `${d.body.length} / 3000`; });
    const bodyWrap = field('내용', body); bodyWrap.append(count); f.append(bodyWrap);
    if (board.error) { const e = el('p', 'lv-error', board.error); e.setAttribute('role', 'alert'); f.append(e); }
    const row = el('div', 'lv-compose-row');
    row.append(btn('취소', 'lv-ghost', () => backToList(false)));
    const s = btn(board.busy ? '올리는 중…' : '글 올리기', 'lv-primary', null, 'submit'); s.disabled = board.busy; row.append(s);
    f.append(row);
    f.addEventListener('submit', e => {
      e.preventDefault(); if (needLogin()) return;
      const t = d.title.trim(), b = d.body.trim();
      if (t.length < 2) { board.error = '제목을 2자 이상 입력해 주세요.'; draw(); return; }
      if (b.length < 2) { board.error = '내용을 2자 이상 입력해 주세요.'; draw(); return; }
      board.busy = true; board.error = ''; draw();
      request('create_post', {category: d.category, title: t, body: b, company: d.company.trim()}, res => {
        board.busy = false;
        if (!res.ok) { board.error = res.error || '글을 올리지 못했어요.'; draw(); return; }
        board.draft = {category: 'question', title: '', body: '', company: ''};
        board.loadedKey = '';
        board.view = 'detail'; board.post = res.data.post; board.comments = []; draw(); scrollTop();
      });
    });
    main.append(f);
  }
  /* ---------- 관련 기업 자동완성 ----------
   * 기업 탐색 화면과 같은 회사 목록(COMPICKDataInternals.reports)에서 한 글자부터 찾는다. 목록에 없는 이름도 그대로 쓸 수 있다(서버는 30자까지 자유 입력). */
  const CHOSUNG = 'ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ';
  const SUGGEST_LIMIT = 8;
  const fold = text => String(text || '').toLocaleLowerCase().replace(/\s+/g, '');
  const initials = text => [...fold(text)].map(ch => { const c = ch.charCodeAt(0) - 0xAC00; return c >= 0 && c < 11172 ? CHOSUNG[Math.floor(c / 588)] : ch; }).join('');
  const onlyChosung = q => /^[ㄱ-ㅎ]+$/.test(q);
  function matchCompanies(query, pool, limit = SUGGEST_LIMIT) {
    const q = fold(query);
    if (!q) return [];
    const rank = item => {
      const name = fold(item.name);
      if (name.startsWith(q)) return 0;
      if (name.includes(q)) return 1;
      if (onlyChosung(q)) { const ini = initials(item.name); if (ini.startsWith(q)) return 2; if (ini.includes(q)) return 3; }
      return -1;
    };
    return pool.map(item => ({item, r: rank(item)})).filter(x => x.r >= 0)
      .sort((a, b) => a.r - b.r || a.item.name.localeCompare(b.item.name, 'ko')).slice(0, limit).map(x => x.item);
  }
  let companyPool = null;
  function companies() {
    if (companyPool?.length) return companyPool;
    const I = window.COMPICKDataInternals;
    if (!I?.reports) return [];
    const seen = new Set(), out = [];
    ['general', 'finance'].forEach(kind => (I.reports(kind) || []).forEach(r => {
      const name = I.publicName ? I.publicName(r) : r.card?.name;
      if (name && !seen.has(name)) { seen.add(name); out.push({name, kind}); }
    }));
    companyPool = out;
    return out;
  }
  /* window.COMPICKSuggest.attach(input, options) — 입력칸 아래에 추천 목록을 붙인다 (다른 화면에서도 쓰는 공용 위젯).
   * options: source(검색어) => [{name, kind?, meta?}] 또는 배열 (기본: 회사 목록), onPick(item, input) (기본: 입력칸에 이름 채우기),
   *   limit(기본 8), label(목록 이름, 기본 '일치하는 기업'), submitOnEnter(고른 항목이 없을 때 Enter를 폼에 넘길지, 기본 false),
   *   wrapperClass(입력칸을 감싸는 상자에 더할 클래스). 돌려주는 값: {close(), refresh(), destroy()} */
  let suggestSeq = 0;
  function attachSuggest(input, options = {}) {
    const {limit = SUGGEST_LIMIT, label = '일치하는 기업', submitOnEnter = false, wrapperClass = ''} = options;
    const source = options.source || (q => matchCompanies(q, companies(), limit));
    const onPick = options.onPick || (item => { input.value = item.name; input.dispatchEvent(new Event('input', {bubbles: true})); });
    const box = el('div', 'lv-combo' + (wrapperClass ? ' ' + wrapperClass : ''));
    input.replaceWith(box); box.append(input);
    const id = 'lv-suggest-' + (++suggestSeq);
    const list = el('ul', 'lv-suggest'); list.id = id; list.setAttribute('role', 'listbox'); list.setAttribute('aria-label', label); list.hidden = true;
    input.setAttribute('role', 'combobox'); input.setAttribute('aria-autocomplete', 'list'); input.setAttribute('aria-controls', id); input.setAttribute('aria-expanded', 'false'); input.autocomplete = 'off';
    let matches = [], active = -1, picking = false;
    const close = () => { list.hidden = true; input.setAttribute('aria-expanded', 'false'); input.removeAttribute('aria-activedescendant'); active = -1; };
    const pick = item => { close(); picking = true; try { onPick(item, input); } finally { picking = false; } };
    const highlight = i => {
      active = i;
      [...list.children].forEach((n, k) => { n.setAttribute('aria-selected', String(k === i)); if (k === i) { input.setAttribute('aria-activedescendant', n.id); n.scrollIntoView?.({block: 'nearest'}); } });
    };
    const refresh = () => {
      const q = input.value;
      const found = q.trim() ? (typeof source === 'function' ? source(q) : matchCompanies(q, source, limit)) : [];
      matches = (found || []).slice(0, limit); active = -1; input.removeAttribute('aria-activedescendant'); list.replaceChildren();
      if (!matches.length) { close(); return; }
      matches.forEach((item, i) => {
        const li = el('li', 'lv-suggest-item'); li.id = id + '-' + i; li.setAttribute('role', 'option'); li.setAttribute('aria-selected', 'false');
        const meta = item.meta ?? (item.kind === 'finance' ? '저축은행' : item.kind === 'general' ? '핀테크·금융IT' : '');
        li.append(el('strong', '', item.name)); if (meta) li.append(el('small', '', meta));
        li.addEventListener('pointerdown', e => e.preventDefault());   // 입력칸 포커스를 잃지 않게
        li.addEventListener('click', e => { e.preventDefault(); e.stopPropagation(); pick(item); });
        list.append(li);
      });
      list.hidden = false; input.setAttribute('aria-expanded', 'true');
    };
    const onInput = () => { if (!picking) refresh(); };
    const onFocus = () => { if (input.value.trim()) refresh(); };
    const onKey = e => {
      if (e.isComposing) return;
      if (e.key === 'Escape') { if (!list.hidden) { e.preventDefault(); e.stopPropagation(); close(); } return; }
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        if (list.hidden) refresh();
        if (!matches.length) return;
        const step = e.key === 'ArrowDown' ? 1 : -1;
        highlight(active < 0 ? (step > 0 ? 0 : matches.length - 1) : (active + step + matches.length) % matches.length);
        return;
      }
      if (e.key === 'Enter') {
        if (!list.hidden && active >= 0 && matches[active]) { e.preventDefault(); pick(matches[active]); return; }
        close();
        if (!submitOnEnter) e.preventDefault();
      }
    };
    input.addEventListener('input', onInput); input.addEventListener('focus', onFocus); input.addEventListener('blur', close); input.addEventListener('keydown', onKey);
    box.append(list);
    return {
      close, refresh,
      destroy() { close(); input.removeEventListener('input', onInput); input.removeEventListener('focus', onFocus); input.removeEventListener('blur', close); input.removeEventListener('keydown', onKey); ['role', 'aria-autocomplete', 'aria-controls', 'aria-expanded'].forEach(a => input.removeAttribute(a)); list.remove(); box.replaceWith(input); }
    };
  }
  window.COMPICKSuggest = {attach: attachSuggest, match: matchCompanies, companies};

  function companyField(d) {
    const holder = el('div');
    const input = el('input', 'lv-input'); input.maxLength = 30; input.placeholder = '기업명을 입력하면 찾아 드려요 (선택)'; input.value = d.company; input.dataset.lvFocus = 'company'; input.setAttribute('aria-label', '관련 기업');
    input.addEventListener('input', () => { d.company = input.value; });
    holder.append(input);
    attachSuggest(input);
    return holder.firstChild;
  }

  function field(label, control) { const w = el('div', 'lv-field'); w.append(el('span', 'lv-field-label', label), control); return w; }

  function drawSide() {
    const side = el('aside', 'lv-side');
    const me = el('div', 'lv-side-card');
    if (account) {
      me.append(el('h2', 'lv-h2', account.nickname + ' 님'), el('p', 'lv-muted', '글쓰기, 공감, 댓글을 쓸 수 있어요.'));
      // 2026-10-29 팀 피드백: 커뮤니티에서는 출퇴근 출발지가 필요 없어 뺐다(계정 메뉴에서 바꾼다)
    } else {
      me.append(el('h2', 'lv-h2', '로그인하고 함께해요'), el('p', 'lv-muted', '글은 누구나 읽을 수 있어요. 글쓰기, 공감, 댓글은 로그인이 필요해요.'));
      const r = el('div', 'lv-side-row'); r.append(btn('로그인', 'lv-primary lv-small', () => openModal('login')), btn('회원가입', 'lv-ghost lv-small', () => openModal('signup')));
      me.append(r);
    }
    const rules = el('div', 'lv-side-card lv-rules-card');
    // 콕이가 약속을 안내한다 (2026-10-29 팀 피드백)
    const rulesHead = el('div', 'lv-rules-head'), kokki = el('img', 'lv-rules-kokki');
    kokki.src = 'illustrations/kokki/kokki-point.png'; kokki.alt = ''; kokki.setAttribute('aria-hidden', 'true'); kokki.decoding = 'async';
    const bubble = el('div', 'lv-rules-bubble');
    bubble.append(el('h2', 'lv-h2', '함께 지키는 약속'), el('p', 'lv-muted', '콕이랑 같이 지켜 줘요!'));
    rulesHead.append(kokki, bubble);
    rules.append(rulesHead);
    const ul = el('ul', 'lv-rules');
    ['서로의 경험과 다른 선택을 존중해요.', '공유하는 정보에는 출처를 남겨요.', '개인정보나 비방은 올리지 않아요.'].forEach(t => ul.append(el('li', '', t)));
    rules.append(ul);
    const note = el('div', 'lv-side-note'); note.append(el('strong', '', '경험은 참고하고, 사실은 확인해요.'), el('p', '', '커뮤니티 글은 기업 점수에 반영되지 않아요. 공시 정보는 기업 보고서에서 확인해 주세요.'));
    rules.append(note);
    const worry = el('div', 'lv-side-note lv-side-worry'), worriedKokki = el('img', 'lv-worried-kokki');
    worriedKokki.src = 'illustrations/kokki/kokki-surprise.png'; worriedKokki.alt = '';
    worriedKokki.setAttribute('aria-hidden', 'true'); worriedKokki.decoding = 'async';
    worry.append(worriedKokki, el('p', '', '개인정보나 비방이 올라오면 콕이가 화나요'));
    rules.append(worry);
    side.append(me, rules);
    return side;
  }

  let toastTimer;
  function showToast(text) {
    document.querySelector('.lv-toast')?.remove(); clearTimeout(toastTimer);
    const t = el('div', 'lv-toast', text); t.setAttribute('role', 'status'); document.body.append(t);
    toastTimer = setTimeout(() => t.remove(), 3200);
  }

  /* ---------- 화면에 붙이기 ---------- */
  function install() {
    const data = window.COMPICKData;
    if (!data || data.__lvWrapped) return !!data;
    const base = data.enhance;
    data.enhance = function (root, screen, ctx) {
      base.call(this, root, screen, ctx);
      try {
        navButton(root, screen);
        if (screen.n.includes('커뮤니티')) mountBoard(root, screen); else host = null;
      } catch (err) { console.warn('[live-community]', err); }
    };
    data.__lvWrapped = true; return true;
  }
  if (!install()) document.addEventListener('DOMContentLoaded', install);
  window.COMPICKLive = {receive, get account() { return account; }, openLogin: after => openModal('login', after), openHome: () => openModal('home'), call: request,
    matchCompanies, refreshNotifications: loadNotes, get notifications() { return {items: notes.items, unread: notes.unread}; }};
})();
