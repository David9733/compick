/* 2026-10-29 회원별 설정을 DB(community.sqlite, 스키마 v2)에 저장한다 (승연 요청).
   - 대상: 관심기업(rssFavorites), 비교함(dbCompare), 기준별 중요도 4개, 출퇴근 이동수단, 출발지(역·동 이름 = home_area)
   - 로그인하면: 해당 회원의 DB 값으로 브라우저 설정을 교체한다. 빈 목록도 그대로 복원한다.
     아직 중요도를 저장하지 않은 회원은 앱 기본값을 사용한다. 다른 회원의 브라우저 값은 합치지 않는다.
   - 로그인 중에는: 값이 바뀌면 잠시 뒤 DB에 저장한다. 로그아웃 상태에서는 지금처럼 이 브라우저에만 남는다.
   - 서버 요청 통로가 한 번에 하나라서 요청은 줄을 세워 하나씩 보낸다. */
(() => {
  const KEYS = {company: '회사·사업 현황', employment: '고용 안정·채용 조건', pay: '급여·복리후생', commute: '근무지·출퇴근'};
  const CATEGORIES = ['회사·사업 현황', '고용 안정·채용 조건', '급여·복리후생', '근무지·출퇴근', '조직문화·구성원', '근무 조건·워라밸', '직무·성장 기회'];
  const DEBOUNCE_MS = 700;
  let accountId = null, ready = false, lastSent = '', timer = null, busy = false;
  const queue = [];

  const api = () => window.COMPICK;
  const user = () => window.COMPICKDataInternals?.state() || {};

  function call(action, params) {
    return new Promise(resolve => {
      queue.push({action, params, resolve, owner: accountId});
      pump();
    });
  }
  function pump() {
    if (busy || !queue.length || !window.COMPICKLive?.call) return;
    const {action, params, resolve, owner} = queue.shift();
    if (owner !== accountId) { resolve({ok: false, cancelled: true}); pump(); return; }
    busy = true;
    window.COMPICKLive.call(action, params, res => { busy = false; resolve(res); pump(); });
  }

  function localPrefs() {
    const favorites = (user().rssFavorites || []).map(k => { const [kind, code] = String(k).split(':'); return {kind, code}; })
      .filter(x => x.kind && x.code);
    const compare = (user().dbCompare || []).slice(0, 2).map(x => ({kind: x.kind, code: x.code}));
    const importance = Object.fromEntries(Object.entries(KEYS).map(([k, name]) => [k, Number(api().named('입력값/' + name) || 0)]));
    return {favorites, compare, importance};
  }
  const valid = p => Object.values(p.importance).some(Boolean);
  const snapshot = p => JSON.stringify(p);
  function defaultImportance() {
    const fallback = {company: 4, employment: 3, pay: 5, commute: 2};
    return Object.fromEntries(Object.entries(KEYS).map(([key, name]) => {
      const variable = api()?.model?.variables?.find(v => v.name === '입력값/' + name);
      const value = variable && Number(Object.values(variable.values || {})[0]);
      return [key, Number.isFinite(value) ? value : fallback[key]];
    }));
  }

  function apply(merged) {
    const u = user();
    u.rssFavorites = merged.favorites.map(x => x.kind + ':' + x.code);
    u.dbCompare = merged.compare;
    const now = localPrefs().importance;
    if (Object.keys(KEYS).some(k => now[k] !== merged.importance[k])) {
      const w = CATEGORIES.map(n => Number(api().named('입력값/' + n) || 0));
      Object.entries(KEYS).forEach(([k, name]) => { w[CATEGORIES.indexOf(name)] = merged.importance[k]; });
      api().setImportanceWeights(w);
      api().calculate();
    }
    api().save();
    api().render();
  }

  async function onLogin(id) {
    ready = false;
    // 기억된 계정이 첫 서버 응답에 실리면 앱 모델 초기화보다 이벤트가 먼저 올 수 있다.
    while (id === accountId && !api()?.named) await new Promise(resolve => setTimeout(resolve, 80));
    if (id !== accountId) return;
    const res = await call('prefs_get', {});
    if (id !== accountId || !res.ok) return;
    const db = res.data;
    const merged = {favorites: db.favorites || [], compare: db.compare || [], importance: db.importance || defaultImportance()};
    apply(merged);
    window.COMPICKCommute?.setTravelMode(db.travel_mode || 'transit');
    ready = true;
    await push(true);
  }

  async function push(force = false) {
    if (!ready || accountId == null) return;
    const owner = accountId;
    const p = localPrefs();
    if (!valid(p)) return;
    const s = snapshot(p);
    if (!force && s === lastSent) return;
    const res = await call('prefs_set', p);
    if (res.ok && accountId === owner) lastSent = s;
  }
  function schedule() {
    if (!ready || accountId == null) return;
    clearTimeout(timer);
    timer = setTimeout(() => push(), DEBOUNCE_MS);
  }

  // 로그인·로그아웃
  window.addEventListener('compick:account', ev => {
    const id = ev.detail?.id ?? null;
    if (id === accountId) return;
    clearTimeout(timer); timer = null; lastOrigin = '';
    accountId = id; lastSent = ''; ready = false;
    if (id != null) onLogin(id);
  });

  // 출퇴근: 고른 출발지가 역·동 이름이면 계정의 출발지로, 이동수단은 설정으로 저장
  let lastOrigin = '';
  window.addEventListener('compick:origin', ev => {
    if (!ready || accountId == null || !ev.detail) return;
    const {name, mode} = ev.detail, key = name + '|' + mode;
    if (key === lastOrigin) return;
    lastOrigin = key;
    call('prefs_set', {travel_mode: mode});
    const home = window.COMPICKLive?.account?.home_area;
    if (name && name !== home) call('update_home', {home_area: name}).then(res => {
      // 상세 주소처럼 역·동이 아닌 이름은 서버가 거절한다. 그때는 이 브라우저에만 남는다.
      if (!res.ok) lastOrigin = key;
    });
  });

  // 값이 바뀌는 곳이 여러 군데(하트, 비교함, 중요도 버튼, 프로토타입 동작)라서 저장 호출과 짧은 주기 확인을 함께 쓴다
  function wrapSave() {
    const c = api();
    if (!c || c.__userSyncWrapped) return !!c;
    const base = c.save;
    c.save = function () { const r = base.apply(this, arguments); schedule(); return r; };
    c.__userSyncWrapped = true;
    return true;
  }
  if (!wrapSave()) document.addEventListener('DOMContentLoaded', wrapSave);
  setInterval(() => { wrapSave(); if (ready && accountId != null && snapshot(localPrefs()) !== lastSent) schedule(); }, 2000);
})();
