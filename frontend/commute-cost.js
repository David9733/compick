/* 월 통근비 참고 정보. 출퇴근 시간·적합도와 분리해 브라우저에서만 계산한다. */
(function (root) {
  'use strict';
  const KEY = 'compick-private-commute-cost-v1';
  const LABELS = {days: '월 출근일', fare: '편도 교통요금', distance_km: '편도 주행거리', efficiency: '차량 연비', fuelPrice: '유가', parking: '월 주차비'};
  const INTRO = '월 출근일과 이동 비용을 입력하면 기업별 예상 월 통근비를 확인할 수 있어요.';
  const ASSUMPTION = '출근 경로를 왕복 동일하게 가정한 예상 비용이며, 통행료·교통 할인 및 환급·차량 유지비는 포함하지 않아요.';
  const empty = () => ({version: 1, common: {days: '22', efficiency: '', fuelPrice: ''}, overrides: {}});
  const own = (obj, key) => Object.prototype.hasOwnProperty.call(obj || {}, key);
  function number(value) {
    if (value == null || (typeof value === 'string' && !value.trim())) return {kind: 'missing', value: null};
    if (typeof value !== 'number' && (typeof value !== 'string' || !/^(?:\d+(?:\.\d*)?|\.\d+)$/.test(value.trim()))) return {kind: 'invalid', value: null};
    const n = Number(value);
    return Number.isFinite(n) && n >= 0 ? {kind: 'valid', value: n} : {kind: 'invalid', value: null};
  }
  function validateValue(field, value) {
    const p = number(value);
    if (p.kind === 'valid' && field === 'days' && (!Number.isInteger(p.value) || p.value > 31)) return {...p, kind: 'invalid'};
    if (p.kind === 'valid' && field === 'efficiency' && p.value <= 0) return {...p, kind: 'invalid'};
    return p;
  }
  function calculate(input = {}) {
    if (input.pending) return {status: 'pending', total: null, missing: [], errors: {}};
    const fields = input.mode === 'car' ? ['days', 'distance_km', 'efficiency', 'fuelPrice', 'parking'] : ['days', 'fare'];
    const parsed = Object.fromEntries(fields.map(k => [k, validateValue(k, input[k])])), errors = {}, missing = [];
    const zeroDays = parsed.days.kind === 'valid' && parsed.days.value === 0;
    for (const k of fields) {
      const p = parsed[k];
      if (p.kind === 'invalid') errors[k] = k === 'days' ? '0~31일의 정수를 입력해 주세요.' : k === 'efficiency' ? '0보다 큰 유한한 숫자를 입력해 주세요.' : '0 이상의 유한한 숫자를 입력해 주세요.';
      // 0일에는 운행하지 않는다. 입력된 잘못된 숫자는 여전히 거부하고, 정액 주차비는 별도로 계산한다.
      if (p.kind === 'missing' && !(zeroDays && ['fare', 'distance_km', 'efficiency', 'fuelPrice'].includes(k))) missing.push(LABELS[k]);
    }
    if (Object.keys(errors).length) return {status: 'invalid', total: null, errors, missing};
    if (missing.length) return {status: 'missing', total: null, errors, missing};
    const v = Object.fromEntries(Object.entries(parsed).map(([k, p]) => [k, p.value]));
    const monthlyDistance = input.mode === 'car' ? (zeroDays ? 0 : v.distance_km * 2 * v.days) : null;
    const fuel = input.mode === 'car' ? (zeroDays ? 0 : monthlyDistance / v.efficiency * v.fuelPrice) : null;
    const transit = input.mode !== 'car' ? (zeroDays ? 0 : v.fare * 2 * v.days) : null;
    const total = input.mode === 'car' ? fuel + v.parking : transit;
    if (![total, ...(input.mode === 'car' ? [monthlyDistance, fuel] : [])].every(Number.isFinite)) return {status: 'invalid', total: null, errors: {calculation: '입력값이 계산 가능한 범위를 넘었어요.'}, missing: []};
    return {status: 'complete', total, fuel, transit, monthlyDistance, parking: input.mode === 'car' ? v.parking : null, days: v.days, errors, missing, values: v};
  }
  function compareCosts(a, b) {
    if (a?.status !== 'complete' || b?.status !== 'complete') return {status: a?.status === 'pending' || b?.status === 'pending' ? 'pending' : 'missing', difference: null};
    return {status: 'complete', difference: Math.abs(a.total - b.total), cheaper: a.total === b.total ? null : a.total < b.total ? 0 : 1};
  }
  function storageKey(owner) { return owner == null ? KEY : KEY + ':account:' + encodeURIComponent(String(owner)); }
  function entryKey(item) { return JSON.stringify([String(item.key), item.mode === 'car' ? 'car' : 'transit', String(item.routeKey || '')]); }
  function createStore(storage, initialOwner = null) {
    let owner = initialOwner == null ? null : String(initialOwner), data = empty(), warning = '';
    function load() {
      data = empty(); warning = '';
      try {
        const raw = JSON.parse(storage.getItem(storageKey(owner)) || 'null');
        if (!raw || raw.version !== 1) return;
        for (const k of ['days', 'efficiency', 'fuelPrice']) if (own(raw.common, k) && ['string', 'number'].includes(typeof raw.common[k])) data.common[k] = String(raw.common[k]).slice(0, 64);
        for (const [id, value] of Object.entries(raw.overrides || {}).slice(-1000)) {
          if (!value || typeof value !== 'object' || id.length > 4000) continue;
          const entry = {};
          for (const k of ['fare', 'distance_km', 'parking']) if (own(value, k) && ['string', 'number'].includes(typeof value[k])) entry[k] = String(value[k]).slice(0, 64);
          if (Object.keys(entry).length) Object.defineProperty(data.overrides, id, {value: entry, enumerable: true, writable: true, configurable: true});
        }
      } catch { warning = '저장된 비용 설정을 읽지 못했어요. 입력값을 다시 확인해 주세요.'; }
    }
    function save() { try { storage.setItem(storageKey(owner), JSON.stringify(data)); warning = ''; } catch { warning = '브라우저 저장 공간을 확인해 주세요. 새로고침 후 복원이 제한됩니다.'; } }
    load();
    return {
      get owner() { return owner; }, get data() { return data; }, get warning() { return warning; }, load,
      switchOwner(next) { const id = next == null ? null : String(next); if (id === owner) return false; owner = id; load(); return true; },
      setCommon(field, value) { if (!own(data.common, field)) return; data.common[field] = String(value).slice(0, 64); save(); },
      setOverride(item, field, value) { if (!['fare', 'distance_km', 'parking'].includes(field)) return; const id = entryKey(item); if (!own(data.overrides, id)) Object.defineProperty(data.overrides, id, {value: {}, enumerable: true, writable: true, configurable: true}); data.overrides[id][field] = String(value).slice(0, 64); save(); },
      resetOverride(item, field) { const v = data.overrides[entryKey(item)]; if (!v) return; delete v[field]; if (!Object.keys(v).length) delete data.overrides[entryKey(item)]; save(); }
    };
  }
  function resolvedItem(item, data) {
    const entry = own(data.overrides, entryKey(item)) ? data.overrides[entryKey(item)] : {};
    const effective = {}, sources = {};
    for (const k of ['fare', 'distance_km']) {
      const automatic = number(item.route?.[k]);
      effective[k] = own(entry, k) ? entry[k] : automatic.kind === 'valid' ? automatic.value : '';
      sources[k] = own(entry, k) ? 'manual' : automatic.kind === 'valid' ? 'auto' : 'unknown';
    }
    effective.parking = entry.parking ?? '';
    return {input: {...data.common, ...effective, mode: item.mode, pending: !!item.pending}, sources, entry};
  }
  const core = {calculate, compareCosts, validateValue, createStore, resolvedItem, storageKey, entryKey, INTRO, ASSUMPTION};
  if (typeof module !== 'undefined' && module.exports) module.exports = core;
  if (!root?.document) return;

  const document = root.document, hosts = new Map(), accountId = () => root.COMPICKLive?.account?.id == null ? null : String(root.COMPICKLive.account.id);
  let storage;
  try { storage = root.localStorage; } catch { storage = {getItem: () => null, setItem: () => { throw new Error('unavailable'); }}; }
  const store = createStore(storage, accountId());
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
  const money = n => Math.round(n).toLocaleString('ko-KR') + '원';
  const fmt = n => Number(n).toLocaleString('ko-KR', {maximumFractionDigits: 4});
  const modeLabel = m => m === 'car' ? '자차' : '대중교통';
  const sourceLabel = s => s === 'manual' ? '직접 입력' : s === 'auto' ? '자동 조회값' : '미확인';
  function ensureOwner() { return store.switchOwner(accountId()); }
  function freshItems(items) { return items.map(item => root.COMPICKCommute?.costContext?.(item.key) || item); }
  function signature(view) { return JSON.stringify([view.comparison, view.items.map(i => [i.key, i.mode, i.routeKey]), !view.items.length ? root.COMPICKCommute?.travelMode : null]); }
  function bindInput(view, parent, field, item = null, placeholder = '') {
    const label = el('label', 'cc-field'), title = el('span', 'cc-field-label', LABELS[field] + ({days: ' (일)', fare: ' (원)', distance_km: ' (km)', efficiency: ' (km/L)', fuelPrice: ' (원/L)', parking: ' (원/월)'}[field] || ''));
    const box = el('input'); box.type = 'number'; box.inputMode = field === 'days' ? 'numeric' : 'decimal'; box.min = field === 'efficiency' ? '0.0000001' : '0'; box.step = field === 'days' ? '1' : 'any'; if (field === 'days') box.max = '31';
    box.placeholder = placeholder; box.autocomplete = 'off'; box.setAttribute('aria-label', (item ? item.name + ' ' : '') + title.textContent); box.dataset.costField = field; if (item) box.dataset.costCompany = item.key;
    const error = el('small', 'cc-field-error'); error.id = 'cc-error-' + (++inputCounter); box.setAttribute('aria-describedby', error.id);
    const binding = {input: box, error, field, itemKey: item?.key, source: null, reset: null};
    box.addEventListener('input', () => {
      if (ensureOwner()) { rebuildAll(); return; }
      const current = item && view.items.find(i => i.key === item.key);
      if (item && (!current || current.routeKey !== item.routeKey || current.mode !== item.mode)) return;
      const value = box.validity?.badInput ? '__invalid__' : box.value;
      if (current) store.setOverride(current, field, value); else store.setCommon(field, value);
      updateAll();
    });
    label.append(title, box);
    if (item && ['fare', 'distance_km'].includes(field)) {
      const meta = el('span', 'cc-field-meta'), source = el('small', 'cc-source'), reset = el('button', 'cc-auto-reset', '자동 조회값 사용'); reset.type = 'button'; reset.setAttribute('aria-label', item.name + ' ' + LABELS[field] + ' 자동 조회값 사용');
      reset.addEventListener('click', () => { if (ensureOwner()) { rebuildAll(); return; } const current = view.items.find(i => i.key === item.key); if (!current || current.routeKey !== item.routeKey || current.mode !== item.mode) return; store.resetOverride(current, field); updateAll(); });
      meta.append(source, reset); label.append(meta); binding.source = source; binding.reset = reset;
    }
    if (field === 'parking') label.append(el('small', 'cc-help', '주차비가 없으면 0을 입력해 주세요.'));
    if (field === 'fuelPrice') label.append(el('small', 'cc-help', '직접 확인한 유가를 입력해 주세요. 예시는 시세가 아니에요.'));
    label.append(error); view.bindings.push(binding); parent.append(label);
  }
  let inputCounter = 0;
  // 2026-10-30 승연: 입력칸 여러 개 대신 출퇴근 결과 아래 한 줄로 '월 예상 통근비'만 보여 준다.
  // 대중교통은 카카오 경로 요금, 자차는 경로 거리에 아래 가정(연비·유가)을 곱한다. 점수에는 넣지 않는다.
  // 연비는 계산용 가정값이다. 유가는 2026-11-02부터 오피넷 전국 평균 휘발유 가격(서버 backend/fuel_price.py가 하루 1번 받음)을 쓰고,
  // 받은 값이 한 번도 없을 때만 1,700원 가정값을 쓴다. 어느 쪽인지 화면 문구에 밝힌다.
  const DEFAULT_DAYS = 22, CAR_KM_PER_L = 12, FUEL_WON_PER_L = 1700;
  function fuel() {
    const f = root.COMPICKCommute?.fuel;
    if (f && typeof f.price === 'number' && Number.isFinite(f.price) && f.price > 0) return {price: Math.round(f.price), date: f.trade_date || '', live: true};
    return {price: FUEL_WON_PER_L, date: '', live: false};
  }
  function fuelNote(f) {
    if (!f.live) return `휘발유 ${fmt(f.price)}원/L 계산용 가정값`;
    const m = /^\d{4}-(\d{2})-(\d{2})$/.exec(f.date), day = m ? ` ${Number(m[1])}월 ${Number(m[2])}일 기준` : '';
    return `휘발유 ${fmt(f.price)}원/L(오피넷 전국 평균${day})`;
  }
  function build(view) {
    const section = el('section', 'cc-compact'); section.setAttribute('aria-label', '월 예상 통근비');
    view.lines = view.items.map(item => { const line = el('p', 'cc-line'); line.setAttribute('aria-live', 'polite'); section.append(line); return {item, line}; });
    view.note = el('small', 'cc-note'); section.append(view.note);
    view.bindings = []; view.outputs = []; view.root = section; view.sig = signature(view);
    view.host.replaceChildren(section); updateView(view);
  }
  function amountRow(list, title, value, strong = false) { const row = el('div', strong ? 'cc-amount cc-total' : 'cc-amount'); row.append(el('span', '', title), el(strong ? 'strong' : 'span', '', value)); list.append(row); }
  function renderResult(node, item, effective, result) {
    node.replaceChildren();
    const time = validateValue('minutes', item.route?.minutes); node.append(el('p', 'cc-time', '편도 소요시간 ' + (time.kind === 'valid' ? fmt(time.value) + '분' : item.pending ? '계산 중' : '미확인')));
    if (result.status !== 'complete') {
      node.append(el('strong', 'cc-incomplete', result.status === 'pending' ? '계산 중' : '미확인 · 계산에 필요한 정보 입력'));
      const problems = [...result.missing, ...Object.keys(result.errors).map(k => LABELS[k] || '계산값')];
      if (problems.length) node.append(el('p', 'cc-help', '확인할 항목: ' + [...new Set(problems)].join(', ')));
      if (result.errors.calculation) node.append(el('p', 'cc-field-error', result.errors.calculation));
      return;
    }
    const amounts = el('div', 'cc-amounts');
    if (item.mode === 'car') {
      amountRow(amounts, '편도 주행거리', result.values.distance_km == null ? '미확인' : fmt(result.values.distance_km) + 'km');
      amountRow(amounts, '월 주행거리', fmt(result.monthlyDistance) + 'km');
      amountRow(amounts, '월 주유비', money(result.fuel)); amountRow(amounts, '월 주차비', money(result.parking)); amountRow(amounts, '예상 월 자차 통근비', money(result.total), true);
      node.append(amounts, el('p', 'cc-formula', '월 ' + result.days + '일 · 연비 ' + (result.values.efficiency == null ? '미입력' : fmt(result.values.efficiency) + 'km/L') + ' · 유가 ' + (result.values.fuelPrice == null ? '미입력' : fmt(result.values.fuelPrice) + '원/L')));
      if (result.days === 0) node.append(el('p', 'cc-help', '출근일이 0일이라 주유비는 0원이며, 월 정액 주차비는 유지해요.'));
    } else {
      amountRow(amounts, '예상 월 교통비', money(result.total), true);
      node.append(amounts, el('p', 'cc-formula', result.days === 0 && result.values.fare == null ? '월 0일 출근: 교통비 0원' : '편도 ' + fmt(result.values.fare) + '원 × 왕복 2회 × 월 ' + result.days + '일'));
    }
  }
  function updateView(view) {
    if (!view.lines) return;
    view.lines.forEach((l, i) => { if (view.items[i]) l.item = view.items[i]; });  // 경로 조회 결과가 바뀌면 새 값으로 계산
    const results = view.lines.map(({item, line}) => {
      const auto = resolvedItem(item, store.data).input;
      const input = {...auto, days: String(DEFAULT_DAYS), efficiency: String(CAR_KM_PER_L), fuelPrice: String(fuel().price), parking: auto.parking === '' ? '0' : auto.parking};
      const result = calculate(input), prefix = view.lines.length > 1 ? item.name + ' · ' : '';
      line.replaceChildren();
      if (result.status === 'complete') {
        line.append(el('span', '', prefix + '월 예상 ' + (item.mode === 'car' ? '주유비' : '교통비') + ' '), el('strong', '', '약 ' + money(Math.round(result.total / 100) * 100)));
        line.append(el('span', 'cc-why', item.mode === 'car' ? ` (편도 ${fmt(result.values.distance_km)}km × 왕복 × ${DEFAULT_DAYS}일)` : ` (편도 ${fmt(result.values.fare)}원 × 왕복 × ${DEFAULT_DAYS}일)`));
      } else line.append(el('span', '', prefix + (result.status === 'pending' ? '월 예상 통근비 계산 중…' : '월 예상 통근비: 경로 요금 정보가 없어 계산하지 않았어요.')));
      return {item, result};
    });
    // 2026-10-30 승연: 출발지가 없어 경로 자체가 없으면 '출발지를 넣으면 계산돼요' 안내와 겹치므로 줄을 숨긴다
    let shown = 0;
    results.forEach(({item, result}, i) => {
      const r = item.route || {}, noRoute = r.fare == null && r.distance_km == null && r.minutes == null;
      const hide = noRoute && !item.pending && result.status !== 'complete' && result.status !== 'pending';
      view.lines[i].line.hidden = hide; if (!hide) shown++;
    });
    if (view.root) view.root.hidden = shown === 0;
    const car = results.some(r => r.item.mode === 'car' && r.result.status === 'complete');
    view.note.textContent = `월 ${DEFAULT_DAYS}일 출근, 왕복 같은 경로 기준` + (car ? `, 연비 ${CAR_KM_PER_L}km/L(공식 평균이 아닌 계산용 가정값)·${fuelNote(fuel())}. 실제 주유비는 차량과 주행 환경에 따라 달라질 수 있어요(통행료·주차비 제외)` : '') + '. 점수에는 반영하지 않아요.';
  }
  function prune() { for (const [host] of hosts) if (host.isConnected === false) hosts.delete(host); }
  function updateAll() { prune(); for (const view of hosts.values()) updateView(view); }
  function rebuildAll() { prune(); for (const view of hosts.values()) { view.items = freshItems(view.items); build(view); } }
  function mount(host, options = {}) {
    if (!host) return;
    const switched = ensureOwner(); prune();
    const items = (options.items || []).slice(0, 2).map(i => ({...i, mode: i.mode === 'car' ? 'car' : 'transit'}));
    let view = hosts.get(host);
    if (!view) { view = {host, items, comparison: !!options.comparison}; hosts.set(host, view); build(view); }
    else { view.items = items; view.comparison = !!options.comparison; if (switched || view.sig !== signature(view) || !host.contains(view.root)) build(view); else updateView(view); }
    if (switched) rebuildAll();
  }
  function refresh() {
    const switched = ensureOwner(); prune();
    for (const view of hosts.values()) { view.items = freshItems(view.items); if (switched || view.sig !== signature(view) || !view.host.contains(view.root)) build(view); else updateView(view); }
  }
  root.addEventListener('compick:account', refresh);
  root.addEventListener('storage', ev => { if (ev.key === storageKey(store.owner)) { store.load(); rebuildAll(); } });
  root.COMPICKCommuteCosts = {...core, mount, refresh};
})(typeof window === 'undefined' ? globalThis : window);
