/* 금융 분석 작업공간. 원값·비교집단·점수 변화를 분리하며 원래 점수는 바꾸지 않는다. */
(() => {
  'use strict';
  const NS = 'http://www.w3.org/2000/svg';
  // 2026-10-30 승연: 탭 이름에 업종을 넣지 않는다. 위에서 업종을 고르고 아래 탭은 그 업종의 분석 주제만 보인다.
  // 업종을 늘릴 때는 SECTORS에 한 항목(자료 목록·이름 규칙·분석 주제)을 더하고 PANELS에 그리는 함수를 붙인다.
  const SECTORS = [
    { key: 'general', label: '핀테크·금융IT', pick: '기업', source: 'DART 공시', rows: () => companies(), name: c => c.name, analyses: [['general', '이익과 현금'], ['business', '기업 변화']] },
    { key: 'finance', label: '저축은행', pick: '저축은행', source: 'FISIS 공시', rows: () => banks(), name: b => bankName(b), analyses: [['finance', '금리차와 대손'], ['change', '점수 변화']] },
  ];
  const AREAS = [['profitability', '수익성'], ['asset_quality', '자산건전성'], ['capital', '자본적정성'], ['liquidity', '유동성']];
  const state = { tab: 'general', general: '', finance: '', year: 2025, scatterScope: 'all' };
  let data = null, signature = '', modal = null, returnFocus = null, resizeTimer = null;
  const valid = v => typeof v === 'number' && Number.isFinite(v);
  const format = (v, digits = 2) => valid(v) ? v.toLocaleString('ko-KR', { minimumFractionDigits: digits, maximumFractionDigits: digits }) : '확인 안 됨';
  const signed = (v, digits = 2) => valid(v) ? (v > 0 ? '+' : '') + format(v, digits) : '확인 안 됨';
  const suffix = (v, unit = '%') => valid(v) ? format(v) + unit : '확인 안 됨';
  const bankName = b => b.name.endsWith('저축은행') ? b.name : b.name + '저축은행';
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
  const button = (text, fn, cls = '') => { const n = el('button', cls, text); n.type = 'button'; n.addEventListener('click', fn); return n; };
  const svg = (tag, attrs = {}, text) => { const n = document.createElementNS(NS, tag); Object.entries(attrs).forEach(([k, v]) => n.setAttribute(k, v)); if (text !== undefined) n.textContent = text; return n; };
  const eligible = r => !!r && r.status === 'scored' && valid(r.score);
  const companies = () => data?.general?.companies || [];
  const banks = () => data?.finance?.banks || [];
  const sectorOf = tab => SECTORS.find(x => x.analyses.some(([key]) => key === tab)) || SECTORS[0];
  const sector = () => sectorOf(state.tab);
  const isGeneral = () => sector().key === 'general';
  const years = () => data?.[sector().key]?.years || [2023, 2024, 2025];
  const selected = () => sector().rows().find(c => c.code === state[sector().key]);
  const rowAt = (c, year = state.year) => c?.years?.find(r => r.year === year) || null;
  const bench = year => data?.finance?.benchmarks?.[String(year)] || {};
  function scatterGroup() {
    const current = companies().find(c => c.code === state.general);
    return state.scatterScope === 'industry' && current?.industry ? companies().filter(c => c.industry === current.industry) : companies();
  }
  function safeLink(label, url) {
    const a = el('a', 'fa-source-link', label);
    try { const u = new URL(url); if (u.protocol === 'https:') { a.href = u.href; a.target = '_blank'; a.rel = 'noopener noreferrer'; } } catch { /* 출처 주소가 없으면 이름만 표시 */ }
    return a;
  }
  function card(title, note) {
    const box = el('section', 'fa-card'); box.append(el('h3', '', title)); if (note) box.append(el('p', 'fa-muted', note)); return box;
  }
  function table(headers, rows, caption) {
    const wrap = el('div', 'fa-table-wrap'), t = el('table', 'fa-table');
    if (caption) t.append(el('caption', '', caption));
    const head = el('thead'), tr = el('tr');
    headers.forEach(h => { const th = el('th', '', String(h)); th.scope = 'col'; tr.append(th); }); head.append(tr);
    const body = el('tbody');
    rows.forEach(row => { const line = el('tr'); row.forEach((v, i) => { const c = el(i ? 'td' : 'th', '', v == null ? '확인 안 됨' : String(v)); if (!i) c.scope = 'row'; line.append(c); }); body.append(line); });
    t.append(head, body); wrap.append(t); return wrap;
  }
  function sourceBlock(c, explanation) {
    const box = el('details', 'fa-method'), summary = el('summary', '', '계산식·자료 범위·출처'); box.append(summary);
    explanation.forEach(t => box.append(el('p', '', t)));
    const section = sector().key, version = data?.database_versions?.[section], stamp = data?.source_snapshot_at?.[section];
    if (version || stamp) box.append(el('p', '', `DB 패키지 ${version || '버전 확인 안 됨'}${stamp ? ' · 패키지 기록 시점 ' + stamp : ''}. 원문 수집 시각이나 실시간 갱신 시각과는 달라요.`));
    const links = el('div', 'fa-sources');
    (c?.years || []).forEach(r => {
      if (state.tab === 'business' && r.metric_sources) {
        const grouped = new Map(), labels = {revenue:'매출',op_income:'영업이익',net_income:'순이익',total_assets:'자산',total_liabilities:'부채',total_equity:'자본'};
        Object.entries(labels).forEach(([key,label]) => {const source=r.metric_sources[key];if(source?.source_url){const group=grouped.get(source.source_url)||[];group.push(label);grouped.set(source.source_url,group);}});
        if(grouped.size){grouped.forEach((labels,url)=>links.append(safeLink(r.year+'년 · '+labels.join('·'),url)));return;}
      }
      links.append(safeLink(r.year + '년 값 · ' + (r.source_scope === 'company_report' && r.source_report_year ? r.source_report_year + '년 사업보고서 비교정보' : r.source_name || sector().source), r.source_url));
    });
    box.append(links); return box;
  }
  function controls(panel) {
    const sec = sector(), box = el('div', 'fa-controls'), group = sec.rows();
    if (!group.length) return;
    const key = sec.key;
    if (!group.some(c => c.code === state[key])) state[key] = group[0].code;
    if (!years().includes(state.year)) state.year = years().at(-1);
    const choose = el('label', 'fa-control', sec.pick + ' 선택');
    const select = el('select'); select.id = 'fa-company'; select.setAttribute('aria-label', `분석할 ${sec.label} ${sec.pick}`);
    group.forEach(c => { const o = el('option', '', sec.name(c)); o.value = c.code; select.append(o); });
    select.value = state[key]; select.addEventListener('change', () => { state[key] = select.value; drawPanel('fa-company'); }); choose.append(select);
    const period = el('label', 'fa-control', '기준 연도'), y = el('select'); y.id = 'fa-year'; y.setAttribute('aria-label', '분석 기준 연도');
    years().forEach(year => { const o = el('option', '', year + '년'); o.value = year; y.append(o); });
    y.value = state.year; y.addEventListener('change', () => { state.year = Number(y.value); drawPanel('fa-year'); }); period.append(y);
    box.append(choose, period);
    if (state.tab === 'general') {
      box.className += ' fa-controls-general';
      const scopeLabel = el('label', 'fa-control fa-scope-control', '산점도 비교 범위'), scope = el('select'); scope.id = 'fa-scope'; scope.setAttribute('aria-label', '산점도 비교 범위');
      const industry = companies().find(c => c.code === state.general)?.industry, sameIndustry = industry ? companies().filter(c => c.industry === industry).length : 0;
      const all = el('option', '', `전체 ${companies().length}곳`); all.value = 'all';
      const same = el('option', '', industry ? `같은 업종: ${industry} (${sameIndustry}곳)` : '선택 기업 업종 확인 안 됨'); same.value = 'industry'; same.disabled = !industry;
      scope.append(all, same); if (!industry) state.scatterScope = 'all'; scope.value = state.scatterScope;
      scope.addEventListener('change', () => { state.scatterScope = scope.value; drawPanel('fa-scope'); }); scopeLabel.append(scope); box.append(scopeLabel);
    }
    panel.append(box);
  }
  function extent(values) {
    const known = values.filter(valid); let min = Math.min(0, ...known), max = Math.max(0, ...known);
    const padding = Math.max((max - min) * .12, 1); return [min - padding, max + padding];
  }
  // 2026-10-30 승연: 4곳처럼 적을 때 백분위로 자르면 선택 기업이 축 밖 화살표로만 남았다.
  // 기업이 PERCENTILE_MIN_COUNT곳 미만이면 모두 보이게 잡고, 선택 기업 값(keep)은 항상 축 안에 둔다.
  const PERCENTILE_MIN_COUNT = 10;
  function percentileExtent(values, keep) {
    const sorted = values.filter(valid).sort((a, b) => a - b);
    if (!sorted.length) return [-1, 1];
    const quantile = p => { const index = (sorted.length - 1) * p, lo = Math.floor(index); return sorted[lo] + (sorted[Math.ceil(index)] - sorted[lo]) * (index - lo); };
    const all = sorted.length < PERCENTILE_MIN_COUNT;
    const lo = Math.min(all ? sorted[0] : quantile(.05), valid(keep) ? keep : Infinity), hi = Math.max(all ? sorted.at(-1) : quantile(.95), valid(keep) ? keep : -Infinity);
    const padding = hi > lo ? (hi - lo) * .1 : Math.max(Math.abs(lo) * .1, 1);
    return [lo - padding, hi + padding];
  }
  function niceTicks([lo, hi]) {
    const raw = (hi - lo) / 5, power = 10 ** Math.floor(Math.log10(raw));
    const step = [1, 2, 5, 10].find(n => n * power >= raw) * power;
    const digits = Math.max(0, -Math.floor(Math.log10(step))), values = [];
    for (let i = Math.ceil(lo / step); i <= Math.floor(hi / step); i++) values.push(Number((i * step).toFixed(digits)));
    return { values, digits };
  }
  function chartFrame(label, xv, yv, { compact = false, percentile = false, tickDigits, keep = [], equal = false } = {}) {
    const W = window.innerWidth < 700 ? 320 : compact ? 430 : 640, H = W < 400 ? 290 : compact ? 270 : 320, pad = { l: 57, r: 20, t: 24, b: 49 };
    const plot = svg('svg', { viewBox: `0 0 ${W} ${H}`, class: 'fa-chart', 'aria-label': label, role: 'group' });
    plot.append(svg('title', {}, label));
    const domain = percentile ? percentileExtent : extent;
    const xd = domain(xv, keep[0]), yd = domain(yv, keep[1]);
    // 2026-10-30 피드백: 산점도에서 가로 50과 세로 50의 길이가 달랐다. 두 축의 1단위 길이를 같게 넓힌다
    if (equal) {
      const w = W - pad.l - pad.r, h = H - pad.t - pad.b, u = Math.max((xd[1] - xd[0]) / w, (yd[1] - yd[0]) / h);
      [[xd, w], [yd, h]].forEach(([d, len]) => { const mid = (d[0] + d[1]) / 2, half = u * len / 2; d[0] = mid - half; d[1] = mid + half; });
    }
    const x = v => pad.l + (v - xd[0]) / (xd[1] - xd[0]) * (W - pad.l - pad.r), y = v => H - pad.b - (v - yd[0]) / (yd[1] - yd[0]) * (H - pad.t - pad.b);
    const yt = niceTicks(yd);
    for (const value of yt.values) {
      const py = y(value);
      plot.append(svg('line', { x1: pad.l, x2: W - pad.r, y1: py, y2: py, class: 'fa-gridline' }), svg('text', { x: pad.l - 8, y: py + 4, 'text-anchor': 'end', class: 'fa-chart-tick' }, format(value, tickDigits ?? yt.digits)));
    }
    if (yd[0] <= 0 && yd[1] >= 0) plot.append(svg('line', { x1: pad.l, x2: W - pad.r, y1: y(0), y2: y(0), class: 'fa-zero' }));
    return { plot, W, H, pad, x, y, xd, yd };
  }
  function scatter() {
    const group = scatterGroup(), industry = selected()?.industry;
    const rows = group.map(c => ({ c, r: rowAt(c) })).filter(({ r }) => r && valid(r.net_margin) && valid(r.cash_margin));
    const scopeName = state.scatterScope === 'industry' && industry ? `선택 기업 업종 ‘${industry}’ ${group.length}곳` : `핀테크·금융IT ${companies().length}곳`;
    const out = card('이익과 현금이 함께 움직이나요?', `${state.year}년 · ${scopeName} 중 두 비율을 모두 확인한 ${rows.length}곳. 점을 누르거나 기업 선택에서 바꿔 보세요.`);
    if (!rows.length) { out.append(el('p', 'fa-empty', '이 연도에 두 비율을 모두 계산할 자료가 없어요.')); return out; }
    const { plot, W, H, pad, x, y, xd, yd } = chartFrame('핀테크 순이익률과 영업현금흐름률 산점도. 각 점은 기업 선택 버튼입니다.', rows.map(x => x.r.net_margin), rows.map(x => x.r.cash_margin), { percentile: true, equal: true, keep: (sel => sel ? [sel.r.net_margin, sel.r.cash_margin] : [])(rows.find(x => x.c.code === state.general)) });
    if (xd[0] <= 0 && xd[1] >= 0) plot.append(svg('line', { x1: x(0), x2: x(0), y1: pad.t, y2: H - pad.b, class: 'fa-zero' }));
    const xt = niceTicks(xd);
    for (const v of xt.values) plot.append(svg('text', { x: x(v), y: H - pad.b + 22, 'text-anchor': 'middle', class: 'fa-chart-tick' }, format(v, xt.digits)));
    plot.append(svg('text', { x: W - pad.r, y: H - 6, 'text-anchor': 'end', class: 'fa-chart-label' }, '순이익률 (%)'), svg('text', { x: pad.l, y: 14, class: 'fa-chart-label' }, '영업현금흐름률 (%)'));
    let outside = 0;
    rows.sort((a, b) => Number(a.c.code === state.general) - Number(b.c.code === state.general)).forEach(({ c, r }) => {
      const clippedX = r.net_margin < xd[0] || r.net_margin > xd[1], clippedY = r.cash_margin < yd[0] || r.cash_margin > yd[1], clipped = clippedX || clippedY;
      const px = x(Math.max(xd[0], Math.min(xd[1], r.net_margin))), py = y(Math.max(yd[0], Math.min(yd[1], r.cash_margin)));
      if (clipped) outside++;
      const dot = svg(clipped ? 'text' : 'circle', { ...(clipped ? { x: px, y: py, 'text-anchor': 'middle', 'dominant-baseline': 'central', ...(!clippedX ? { transform: `rotate(${r.cash_margin > yd[1] ? -90 : 90} ${px} ${py})` } : {}) } : { cx: px, cy: py, r: c.code === state.general ? 7 : 4.5 }), class: 'fa-scatter-point' + (clipped ? ' fa-scatter-edge' : '') + (c.code === state.general ? ' is-selected' : ''), tabindex: '0', role: 'button', 'aria-label': `${c.name}, 순이익률 ${format(r.net_margin)}%, 영업현금흐름률 ${format(r.cash_margin)}%${clipped ? ', 축 밖, 원값은 아래 표에서 확인' : ''}`, 'data-fa-code': c.code, 'aria-pressed': String(c.code === state.general) }, clipped ? (r.net_margin < xd[0] ? '◂' : '▸') : undefined);
      tipFor(dot, `${c.name} · 순이익률 ${format(r.net_margin)}% · 영업현금흐름률 ${format(r.cash_margin)}%`);
      const pick = () => { state.general = c.code; drawPanel(null, c.code); };
      dot.addEventListener('click', pick); dot.addEventListener('keydown', ev => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); pick(); } }); plot.append(dot);
      // 기업이 적으면 어느 점이 어느 회사인지 바로 보이게 이름을 붙인다
      if (rows.length < PERCENTILE_MIN_COUNT && !clipped) { const right = px > W * .7; plot.append(svg('text', { x: px + (right ? -11 : 11), y: py + 4, 'text-anchor': right ? 'end' : 'start', class: 'fa-chart-tick fa-point-name' + (c.code === state.general ? ' is-selected' : ''), 'aria-hidden': 'true' }, c.name)); }
    });
    out.append(plot);
    if (outside) out.append(el('p', 'fa-chart-help fa-axis-note', `축 밖 ${outside}곳, 아래 표에서 확인`));
    out.append(el('p', 'fa-chart-help fa-formula-line', '순이익률 = 순이익 ÷ 매출액 · 영업현금흐름률 = 영업활동현금흐름 ÷ 매출액 · 가로·세로 눈금 간격이 같아요.'));
    out.append(el('p', 'fa-chart-help', (rows.length < PERCENTILE_MIN_COUNT ? '모든 기업이 보이게 축을 잡았어요. ' : '축은 각 비율의 5~95백분위 범위에 10% 여백을 더했어요(선택 기업은 항상 축 안). 축 밖 기업은 가장자리의 ◂·▸로 표시해요. ') + (state.scatterScope === 'industry' ? '같은 업종 필터는 우리 핀테크·금융IT 목록 안에서만 고르며, 전체 업종을 대표하지 않아요. ' : '사업모델과 규모가 다른 핀테크·금융IT 묶음이며, 동일 업종의 대표값은 아니에요. ') + '비교 범위는 이 산점도와 아래 산점도 표에만 적용돼요. 기존 점수·은행 비교집단은 바뀌지 않아요. 미래 실적이나 채용을 예측하지 않아요.'));
    const alternatives = el('details', 'fa-method'); alternatives.append(el('summary', '', '산점도 값 전체를 표로 보기'), table(['기업', '순이익률 (%)', '영업현금흐름률 (%)'], rows.map(({ c, r }) => [c.name, format(r.net_margin), format(r.cash_margin)]), `${state.year}년 산점도 데이터`)); out.append(alternatives); return out;
  }
  function lines(title, c, series, unit, note) {
    const box = card(title, note), allYears = years(), vals = series.flatMap(s => allYears.map(year => s.value(rowAt(c, year), year)));
    if (!vals.some(valid)) { box.append(el('p', 'fa-empty', '이 차트를 그릴 값이 없어요.')); return box; }
    const { plot, W, H, pad, y } = chartFrame(title + ' (' + unit + '). 아래 표에서도 같은 값을 확인할 수 있습니다.', allYears, vals, { compact: state.tab === 'finance' });
    const x = year => pad.l + allYears.indexOf(year) * (W - pad.l - pad.r) / Math.max(1, allYears.length - 1);
    allYears.forEach(year => plot.append(svg('text', { x: x(year), y: H - pad.b + 24, 'text-anchor': 'middle', class: 'fa-chart-tick' }, String(year))));
    series.forEach(s => {
      let segment = [];
      const flush = () => { if (segment.length > 1) plot.append(svg('polyline', { points: segment.join(' '), fill: 'none', stroke: s.color, 'stroke-width': 2.5, ...(s.dashed ? { 'stroke-dasharray': '6 5' } : {}) })); segment = []; };
      allYears.forEach(year => { const v = s.value(rowAt(c, year), year); if (!valid(v)) { flush(); return; } segment.push(x(year) + ',' + y(v)); }); flush();
      allYears.forEach(year => {
        const v = s.value(rowAt(c, year), year); if (!valid(v)) return;
        const text = `${year}년 · ${s.label} ${format(v)}${unit}`;
        const dot = svg('circle', { cx: x(year), cy: y(v), r: year === state.year && !s.dashed ? 5 : 3.5, fill: s.color, 'pointer-events': 'none' });
        const hit = svg('circle', { cx: x(year), cy: y(v), r: 12, fill: 'transparent', class: 'fa-hit', tabindex: '0', 'aria-label': text });
        tipFor(hit, text); plot.append(dot, hit);
      });
    });
    const legend = el('div', 'fa-legend'); series.forEach(s => { const item = el('span', '', s.label), mark = el('i'); mark.style.background = s.color; if (s.dashed) mark.className = 'is-dashed'; item.prepend(mark); legend.append(item); });
    box.append(plot, legend); return box;
  }
  // 2026-10-30 피드백: 그래프 점에 마우스를 올리거나 키보드로 고르면 값이 뜬다(창 안 하나의 말풍선)
  function tipFor(node, text) {
    const show = ev => {
      const tip = modal?.querySelector('.fa-tip'); if (!tip) return;
      tip.textContent = text; tip.hidden = false;
      const box = modal.getBoundingClientRect(), r = node.getBoundingClientRect();
      const s = box.width / (modal.offsetWidth || box.width) || 1;
      const cx = ev?.clientX ?? (r.left + r.width / 2), cy = ev?.clientY ?? r.top;
      tip.style.left = Math.max(8, Math.min((cx - box.left) / s + 12, modal.clientWidth - tip.offsetWidth - 8)) + 'px';
      tip.style.top = ((cy - box.top) / s + modal.scrollTop - tip.offsetHeight - 10) + 'px';
    };
    const hide = () => { const tip = modal?.querySelector('.fa-tip'); if (tip) tip.hidden = true; };
    node.addEventListener('pointerenter', show); node.addEventListener('pointermove', show); node.addEventListener('pointerleave', hide);
    node.addEventListener('focus', () => show()); node.addEventListener('blur', hide);
  }
  function stat(label, value, note) { const box = el('div', 'fa-stat'); box.append(el('span', '', label), el('strong', '', value)); if (note) box.append(el('small', '', note)); return box; }
  function generalPanel(panel) {
    const c = selected(), r = rowAt(c); if (!c) return;
    panel.append(scatter());
    const selectedCard = card(c.name + ' · ' + state.year + '년', c.industry || '핀테크·금융IT');
    const stats = el('div', 'fa-stats'); stats.append(stat('순이익률', suffix(r?.net_margin)), stat('영업현금흐름률', suffix(r?.cash_margin)), stat('현금·이익 차이 / 매출', valid(r?.gap_margin) ? signed(r.gap_margin) + '%' : '확인 안 됨', '영업현금흐름 − 순이익'));
    selectedCard.append(stats);
    if (!r || !valid(r.net_margin) || !valid(r.cash_margin)) selectedCard.append(el('p', 'fa-notice', r?.status_text || '매출액과 두 금액을 확인할 수 없어 비율을 계산하지 않았어요.'));
    if (valid(r?.net_income) && valid(r?.operating_cf) && r.net_income > 0 && r.operating_cf < 0) selectedCard.append(el('p', 'fa-notice', '순이익은 플러스인데 영업활동현금흐름은 마이너스예요. 원인은 공시 주석에 있어요.'));
    selectedCard.append(el('p', 'fa-muted', '플러스면 순이익보다 영업현금흐름이 많다는 뜻이에요. 차이는 주로 외상·재고·감가상각 같은 항목에서 생겨요.'));
    panel.append(selectedCard, lines(c.name + '의 3개년 흐름', c, [{ label: '순이익률', color: '#235e70', value: r => r?.net_margin }, { label: '영업현금흐름률', color: '#b17700', value: r => r?.cash_margin }], '%', '값이 없는 해는 선을 잇지 않아요. 금액이 아니라 매출액 대비 비율이에요.'));
    const tableCard = card('원값과 계산값', '금액은 억원으로 표시해요. 원자료의 값과 결측 상태를 그대로 구분했어요.');
    const ys = years();
    tableCard.append(table(['항목', ...ys.map(y => y + '년')], [
      ['매출액 (억원)', ...ys.map(y => { const v = rowAt(c, y)?.revenue; return valid(v) ? format(v / 1e8, 1) : '확인 안 됨'; })],
      ['영업이익 (억원)', ...ys.map(y => { const v = rowAt(c, y)?.op_income; return valid(v) ? format(v / 1e8, 1) : '확인 안 됨'; })],
      ['순이익 (억원)', ...ys.map(y => { const v = rowAt(c, y)?.net_income; return valid(v) ? format(v / 1e8, 1) : '확인 안 됨'; })],
      ['영업현금흐름 (억원)', ...ys.map(y => { const v = rowAt(c, y)?.operating_cf; return valid(v) ? format(v / 1e8, 1) : '확인 안 됨'; })],
      ['현금·이익 차이 (억원)', ...ys.map(y => { const v = rowAt(c, y)?.gap; return valid(v) ? signed(v / 1e8, 1) : '확인 안 됨'; })],
      ['순이익률 (%)', ...ys.map(y => format(rowAt(c, y)?.net_margin))], ['영업현금흐름률 (%)', ...ys.map(y => format(rowAt(c, y)?.cash_margin))],
      ['현금·이익 차이 / 매출 (%)', ...ys.map(y => signed(rowAt(c, y)?.gap_margin))]
    ], c.name + '의 공시·계산값'));
    panel.append(tableCard, sourceBlock(c, ['순이익률 = 순이익 ÷ 매출액 × 100. 영업현금흐름률 = 영업활동현금흐름 ÷ 매출액 × 100.', '현금·이익 차이 = 영업활동현금흐름 − 순이익. 매출 보정 차이 = 이 차이 ÷ 매출액 × 100.', '매출액이 0 이하이거나 필요한 값이 없으면 비율은 계산하지 않아요. 0원·0%로 바꾸지 않아요.', '2023~2025년 DART 별도재무제표, 핀테크·금융IT 34곳 기준이에요.']));
  }
  function money(value, sign = false) { return valid(value) ? (sign ? signed(value / 1e8, 1) : format(value / 1e8, 1)) + '억원' : '확인 안 됨'; }
  function waterfall(labels, values, caption) {
    const cumulative = [values[0], values[0] + values[1], values[0] + values[1] + values[2], values[3]];
    const chart = chartFrame(caption + '. 아래 표에서도 같은 금액을 확인할 수 있습니다.', [], [...values, ...cumulative].map(v => v / 1e8), { tickDigits: 1 });
    const {plot,W,H,pad,y} = chart, step = (W-pad.l-pad.r)/4, width = step*.56;
    plot.setAttribute('class','fa-chart fa-waterfall');
    values.forEach((value,i) => {
      const total = i === 0 || i === 3, before = total ? 0 : cumulative[i-1], after = total ? value : cumulative[i];
      const x = pad.l+step*(i+.5), start = y(before/1e8), end = y(after/1e8);
      const mark = svg('rect',{x:x-width/2,y:Math.min(start,end),width,height:Math.max(1,Math.abs(start-end)),rx:3,fill:total?'#476b79':value>=0?'#2b7d80':'#b38342'});
      mark.append(svg('title',{},labels[i]+' '+money(value,!total)));plot.append(mark);
      plot.append(svg('text',{x,y:Math.min(H-pad.b-5,Math.max(pad.t+10,(!total&&value<0?Math.max(start,end)+16:Math.min(start,end)-8))),'text-anchor':'middle',class:'fa-waterfall-amount'},money(value,!total)));
      if(i<3)plot.append(svg('line',{x1:x+width/2,x2:x+step-width/2,y1:y(cumulative[i]/1e8),y2:y(cumulative[i]/1e8),stroke:'#9ca5a6','stroke-dasharray':'3 3'}));
      plot.append(svg('text',{x,y:H-pad.b+23,'text-anchor':'middle',class:'fa-chart-tick'},labels[i]));
    });
    plot.append(svg('text',{x:pad.l,y:14,class:'fa-chart-label'},'억원'));
    return plot;
  }
  function businessPanel(panel) {
    const c=selected(), r=rowAt(c);if(!c)return;
    const intro=card(c.name+' · '+state.year+'년 기업 변화','작년보다 무엇이 바뀌었는지 공시 금액으로 나눠 봐요. 점수에는 영향이 없어요.');
    intro.className+=' fa-business-intro';panel.append(intro);
    const operating=card('영업이익 변화는 어떻게 나뉘나요?','매출 규모와 영업이익률의 변화를 두 부분으로 나눈 산술 분해예요.');
    operating.className+=' fa-operating-change';
    const change=r?.operating_change;
    if(change){
      const stats=el('div','fa-stats');stats.append(stat(change.previous_year+'년 영업이익',money(change.previous_op_income)),stat(state.year+'년 영업이익',money(change.current_op_income)),stat('영업이익 변화',money(change.delta,true)));operating.append(stats);
      operating.append(waterfall(['전년 이익','매출 규모','이익률','당년 이익'],[change.previous_op_income,change.revenue_effect,change.margin_effect,change.current_op_income],'영업이익 변화의 매출 규모·이익률 분해'));
      operating.append(table(['변화의 구성','금액 (억원)'],[['매출 규모 변화 효과',signed(change.revenue_effect/1e8,1)],['이익률 변화 효과',signed(change.margin_effect/1e8,1)],['영업이익 변화 합계',signed(change.delta/1e8,1)]],change.previous_year+'→'+state.year+'년 영업이익 변화'));
      operating.append(el('p','fa-chart-help','매출 규모 효과와 이익률 효과의 합은 영업이익 변화예요. 가격·판매량·원가 중 실제 원인이 무엇인지는 이 계산만으로 구분하지 않아요.'));
    }else operating.append(el('p','fa-notice',r?.operating_change_status_text||'연속된 두 연도의 매출과 영업이익을 확인할 수 없어 분해하지 않았어요.'));
    panel.append(operating);
    const gap=card('순이익과 본업 이익은 얼마나 다른가요?','영업이익은 본업의 손익이고, 순이익은 그 밖의 손익과 법인세 등도 반영한 결과예요.');gap.className+=' fa-profit-gap';
    const stats=el('div','fa-stats');stats.append(stat('영업이익',money(r?.op_income)),stat('순이익',money(r?.net_income)),stat('순이익 − 영업이익',money(r?.profit_gap,true),valid(r?.profit_gap_margin)?'매출 대비 '+signed(r.profit_gap_margin)+'%':'매출 대비 비율 확인 안 됨'));gap.append(stats);
    gap.append(table(['항목',...years().map(y=>y+'년')],[['영업이익 (억원)',...years().map(y=>valid(rowAt(c,y)?.op_income)?format(rowAt(c,y).op_income/1e8,1):'확인 안 됨')],['순이익 (억원)',...years().map(y=>valid(rowAt(c,y)?.net_income)?format(rowAt(c,y).net_income/1e8,1):'확인 안 됨')],['두 이익의 차이 (억원)',...years().map(y=>valid(rowAt(c,y)?.profit_gap)?signed(rowAt(c,y).profit_gap/1e8,1):'확인 안 됨')]],c.name+'의 3개년 이익 비교'));
    gap.append(el('p','fa-chart-help','이 차이가 모두 일회성 이익은 아니에요. 세부 항목은 공시 주석에 있어요.'));panel.append(gap);
    const balance=card('자산 변화와 부채·자본은 어떻게 연결되나요?','자산 = 부채 + 자본이라는 회계 등식으로 두 연도의 변화를 연결해요.');balance.className+=' fa-balance-change';
    const bridge=r?.balance_change;
    if(bridge){
      const previous=rowAt(c,bridge.previous_year), statistics=el('div','fa-stats');statistics.append(stat('자산 변화',money(bridge.delta_assets,true)),stat('부채 변화',money(bridge.delta_liabilities,true)),stat('자본 변화',money(bridge.delta_equity,true)));balance.append(statistics);
      if(valid(previous?.total_assets)&&valid(r?.total_assets))balance.append(waterfall(['전년 자산','부채 변화','자본 변화','당년 자산'],[previous.total_assets,bridge.delta_liabilities,bridge.delta_equity,r.total_assets],'자산 변화와 부채·자본 변화의 연결'));
      balance.append(table(['항목',bridge.previous_year+'년',state.year+'년','변화'],[['자산 (억원)',valid(previous?.total_assets)?format(previous.total_assets/1e8,1):'확인 안 됨',format(r.total_assets/1e8,1),signed(bridge.delta_assets/1e8,1)],['부채 (억원)',valid(previous?.total_liabilities)?format(previous.total_liabilities/1e8,1):'확인 안 됨',format(r.total_liabilities/1e8,1),signed(bridge.delta_liabilities/1e8,1)],['자본 (억원)',valid(previous?.total_equity)?format(previous.total_equity/1e8,1):'확인 안 됨',format(r.total_equity/1e8,1),signed(bridge.delta_equity/1e8,1)]],bridge.previous_year+'→'+state.year+'년 재무상태 변화'));
    }else balance.append(el('p','fa-notice',r?.balance_change_status_text||'연속된 두 연도의 금액·자료 범위·회계 등식이 확인될 때 변화를 연결해요.'));
    balance.append(el('p','fa-chart-help','부채 증가 전체가 차입금 유입이거나 자본 증가 전체가 이익 누적이라는 뜻은 아니에요. 결제사 정산금처럼 업종 특성이 섞일 수 있어요.'));panel.append(balance);
    panel.append(sourceBlock(c,[
      '순이익과 영업이익의 차이 = 당기순이익 − 영업이익. 매출 대비 차이 = 차이 ÷ 매출액 × 100. 매출액이 0 이하이면 비율은 계산하지 않아요.',
      '영업이익률 m = 영업이익 ÷ 매출액. 매출 규모 효과 = (전년 m + 당년 m) ÷ 2 × 매출액 변화. 이익률 효과 = (전년 매출 + 당년 매출) ÷ 2 × m의 변화. 두 효과의 합은 영업이익 변화와 같아요.',
      '자산 변화 = 부채 변화 + 자본 변화. 두 연도의 자산·부채·자본 원값과 회계 등식이 맞고 자료 범위가 같을 때만 표시해요.',
      '2023~2025년 별도재무제표 비교정보를 사용해요. 전년 대비 변화는 2024·2025년에 확인할 수 있어요. 미확인 값은 0으로 채우지 않으며 표의 반올림된 금액 합은 소수점 끝자리에서 차이 날 수 있어요.'
    ]));
  }
  function withheldText(reason, fallback) {
    const text = (reason || fallback).replace(/^(?:점수\s*)?비교 보류\s*[:：·,.。]?\s*/, '').trim();
    return text ? '비교 보류: ' + text + (/[.!?。！？]$/.test(text) ? '' : '.') : '비교 보류.';
  }
  function financePanel(panel) {
    const c = selected(), r = rowAt(c); if (!c) return;
    const title = card(bankName(c) + ' · 이자와 대손을 나눠 보기', '금리차와 대손비용률은 다른 지표예요. 대손비용률이 한 해 동안 쓴 비용이라면, 고정이하여신비율은 연말에 남아 있는 부실여신의 규모예요.');
    const stats = el('div', 'fa-stats'); stats.append(stat('운용·조달 금리차', suffix(r?.spread, '%p'), state.year + '년 · 팀 계산값'), stat('대손비용률', suffix(r?.credit_cost), '한 해 비용 · 평균 대출금 대비'), stat('고정이하여신비율', suffix(r?.npl), '연말 잔액 · 결산공시'), stat('ROA 원값', suffix(r?.roa), '같은 해 공시값')); title.append(stats);
    if (r && !eligible(r)) title.append(el('p', 'fa-notice', withheldText(r.status_text, '점수 산정 대상이 아니에요.') + ' 개별 원값은 그대로 볼 수 있어요.'));
    panel.append(title);
    const grid = el('div', 'fa-chart-grid');
    grid.append(lines('운용·조달 금리차', c, [{ label: bankName(c), color: '#235e70', value: r => r?.spread }, { label: '같은 해 점수 대상 중앙값', color: '#8b877e', dashed: true, value: (_r, y) => bench(y).spread_median }], '%p', '대출금이자수익률 − 예수금이자비용률. 서로 다른 두 분모를 사용한 팀 계산 참고지표예요.'),
      lines('대손비용률', c, [{ label: bankName(c), color: '#b17700', value: r => r?.credit_cost }, { label: '같은 해 점수 대상 중앙값', color: '#8b877e', dashed: true, value: (_r, y) => bench(y).credit_cost_median }], '%', '대손상각비에서 대손충당금환입을 뺀 누계를 평균 대출금으로 나눈 비율이에요.'),
      lines('고정이하여신비율', c, [{ label: bankName(c), color: '#8a3b5c', value: r => r?.npl }, { label: '같은 해 점수 대상 중앙값', color: '#8b877e', dashed: true, value: (_r, y) => bench(y).npl_median }], '%', '3개월 이상 연체 등 회수가 불확실한 여신(고정·회수의문·추정손실)이 전체 여신에서 차지하는 비중이에요. 연말 기준 잔액이에요.'));
    panel.append(grid);
    const ys = years(), details = card('3개년 값과 비교집단', '각 연도의 점수 산정 은행 중 해당 값이 있는 은행을 비교해요. 개별 값은 79곳을 고를 수 있어요.');
    details.append(table(['항목', ...ys.map(y => y + '년')], [
      ['금리차 (%p)', ...ys.map(y => format(rowAt(c, y)?.spread))], ['업권 중앙값 (%p)', ...ys.map(y => format(bench(y).spread_median))], ['금리차 비교 수 (곳)', ...ys.map(y => String(bench(y).spread_n ?? '확인 안 됨'))],
      ['대손비용률 (%)', ...ys.map(y => format(rowAt(c, y)?.credit_cost))], ['업권 중앙값 (%)', ...ys.map(y => format(bench(y).credit_cost_median))], ['대손 비교 수 (곳)', ...ys.map(y => String(bench(y).credit_cost_n ?? '확인 안 됨'))],
      ['고정이하여신비율 (%)', ...ys.map(y => format(rowAt(c, y)?.npl))], ['업권 중앙값 (%)', ...ys.map(y => format(bench(y).npl_median))],
      ['ROA (%)', ...ys.map(y => format(rowAt(c, y)?.roa))]
    ], bankName(c) + '의 지표 및 중앙값'));
    panel.append(details, sourceBlock(c, ['운용·조달 금리차 = 대출금이자 누계 ÷ 전·당년말 평균 대출금 × 100 − 예수금이자 누계 ÷ 전·당년말 평균 예수금 × 100.', '대손비용률 = (대손상각비 − 대손충당금환입) 누계 ÷ 전·당년말 평균 대출금 × 100.', '출처: FISIS SE006 A13·B11·B3G0·A24D0의 연간 12월 누계, SE003 A33 대출금, SE004 A111 예수금. 평균은 전년말과 당년말의 평균이에요.', '고정이하여신비율 = 고정이하여신 ÷ 총여신 × 100. 저축은행중앙회 결산공시의 연말 값이에요(금리차·대손비용률과 출처가 달라요).', '금리차는 공식 공시 수익성 지표가 아니라 팀 계산 참고지표예요. 조달 쪽 분모는 평균 예수금, 운용·대손 쪽은 평균 대출금으로 달라요. 두 지표를 차감해 실제 이익률로 해석하지 않아요.', '뉴스나 채용 전망을 이 숫자만으로 판단하지 않아요. 비교집단은 연도별 점수 대상이며, 비교 보류 은행은 중앙값에서 제외해요.']));
  }
  function changePanel(panel) {
    const c = selected(), r = rowAt(c); if (!c) return;
    const change = r?.change, previous = change ? rowAt(c, change.previous_year) : null;
    const top = card(bankName(c) + ' · 점수 변화의 구성', '기존 저축은행 점수의 영역별 변화를 고정 비중으로 나눠 본 계산이에요. 새 점수나 미래 점수를 만들지 않아요.');
    if (!eligible(r)) {
      top.append(el('p', 'fa-notice', withheldText(r?.status_text, '선택한 연도의 점수 자료가 없어요.'))); panel.append(top);
    } else if (!change || !eligible(previous)) {
      top.append(stat('선택 연도 점수', suffix(r.score, '점')), el('p', 'fa-notice', '이전 연도의 비교 가능한 점수가 없어 점수 변화를 계산하지 않았어요.')); panel.append(top);
    } else {
      const stats = el('div', 'fa-stats'); stats.append(stat(change.previous_year + '년 점수', suffix(previous.score, '점')), stat(state.year + '년 점수', suffix(r.score, '점')), stat('점수 차이', signed(change.delta) + '점')); top.append(stats); panel.append(top);
      const breakdown = card('어느 영역이 점수 차이에 반영됐나요?', '각 영역의 점수 차이 × 기존 고정 비중. 막대의 방향은 점수 기여의 부호를 나타내요.');
      const contributions = change.contributions || [], max = Math.max(1, ...contributions.map(x => valid(x.contribution) ? Math.abs(x.contribution) : 0));
      const bars = el('div', 'fa-contributions'); bars.setAttribute('role', 'img'); bars.setAttribute('aria-label', contributions.map(x => `${x.label} ${signed(x.contribution)}점`).join(', '));
      contributions.forEach(a => {
        const line = el('div', 'fa-contribution'), label = el('span', 'fa-contribution-label', a.label), track = el('div', 'fa-contribution-track');
        const mark = el('i', valid(a.contribution) && a.contribution < 0 ? 'is-negative' : 'is-positive');
        if (valid(a.contribution)) { const width = Math.abs(a.contribution) / max * 48; mark.style.width = width + '%'; mark.style.left = (a.contribution < 0 ? 50 - width : 50) + '%'; track.append(mark); }
        line.append(label, track, el('strong', '', valid(a.contribution) ? signed(a.contribution) + '점' : '확인 안 됨')); bars.append(line);
      });
      breakdown.append(bars, el('p', 'fa-chart-help fa-rounding-note', '반올림으로 영역 기여 합과 점수 차이가 0.01점 다를 수 있어요.'), table(['영역', change.previous_year + '년', state.year + '년', '기여 (점)'], contributions.map(a => [a.label + ' (' + format(valid(a.weight) && a.weight <= 1 ? a.weight * 100 : a.weight, 0) + '%)', format(a.previous), format(a.current), signed(a.contribution)]), '영역별 점수 변화와 가중 기여'));
      panel.append(breakdown);
    }
    const prevYear = change?.previous_year || state.year - 1, prev = rowAt(c, prevYear), nowBench = bench(state.year), beforeBench = bench(prevYear);
    const real = card('원수치와 업권 내 위치는 달라요', '점수가 올라도 ROA 원값은 내려갈 수 있어요. 매년의 비교집단 안 위치와 실제 비율을 함께 확인하세요.');
    real.append(table(['항목', prevYear + '년', state.year + '년', '변화'], [
      ['ROA 원값 (%)', format(prev?.roa), format(r?.roa), valid(prev?.roa) && valid(r?.roa) ? signed(r.roa - prev.roa) + '%p' : '확인 안 됨'],
      ['업권 중앙값 (%)', format(beforeBench.roa_median), format(nowBench.roa_median), valid(beforeBench.roa_median) && valid(nowBench.roa_median) ? signed(nowBench.roa_median - beforeBench.roa_median) + '%p' : '확인 안 됨'],
      ['ROA 백분위 (0~100)', !prev ? '자료 없음' : eligible(prev) ? format(prev.roa_percentile) : '비교 보류', !r ? '자료 없음' : eligible(r) ? format(r.roa_percentile) : '비교 보류', eligible(prev) && eligible(r) && valid(prev.roa_percentile) && valid(r.roa_percentile) ? signed(r.roa_percentile - prev.roa_percentile) + '점' : '계산하지 않음'],
      ['비교 수 (곳)', String(beforeBench.roa_n ?? '확인 안 됨'), String(nowBench.roa_n ?? '확인 안 됨'), '연도별 집단']
    ], 'ROA 원값·중앙값·백분위의 변화'));
    panel.append(real, sourceBlock(c, ['전체 점수 = 수익성 15% + 자산건전성 40% + 자본적정성 30% + 유동성 15%의 영역 점수 가중합.', '변화 기여 = (선택 연도 영역 점수 − 이전 연도 영역 점수) × 해당 영역 비중. 반올림 전 기여 합은 전체 점수 차이와 같아요.', '백분위는 같은 해 점수 대상 안 상대 위치예요. 서로 다른 연도의 점수 차이를 실적의 절대 개선이나 원인으로 해석하지 않아요.', '비교 보류 은행이나 비교 가능한 이전 연도가 없는 경우 점수 변화는 계산하지 않아요. ROA 등 개별 원값은 결측과 구분해 표시해요.']));
  }
  const PANELS = { general: generalPanel, business: businessPanel, finance: financePanel, change: changePanel };
  function drawPanel(focusId, pointCode) {
    if (!modal?.open) return;
    drawSectorNav();
    const panel = modal.querySelector('.fa-panel'); panel.replaceChildren(); panel.id = 'fa-analysis-panel'; panel.setAttribute('aria-labelledby', 'fa-tab-' + state.tab);
    if (!data) { panel.append(el('p', 'fa-empty', '분석 자료를 불러오고 있어요. 잠시 후 다시 열어 주세요.')); return; }
    const group = sector().rows();
    if (!group.length) { panel.append(el('p', 'fa-notice', sector().label + ' 분석 자료를 불러오지 못했어요. 연결된 기업 DB와 패키지 상태를 확인한 뒤 다시 열어 주세요.')); return; }
    controls(panel);
    PANELS[state.tab](panel);
    if (focusId) modal.querySelector('#' + focusId)?.focus({ preventScroll: true });
    if (pointCode) [...modal.querySelectorAll('[data-fa-code]')].find(n => n.dataset.faCode === pointCode)?.focus({ preventScroll: true });
  }
  // 선택한 기업의 데이터 종류에 맞는 분석 주제만 표시한다.
  // 데이터·산식·참조집단은 기존 sector() 구분을 그대로 유지한다.
  function drawSectorNav() {
    const tabs = modal.querySelector('.fa-tabs'), sec = sector();
    const list = sec.analyses;
    tabs.replaceChildren(...list.map(([key, label], i) => {
      const b = button(label, () => { state.tab = key; drawPanel(); }, 'fa-tab'); b.id = 'fa-tab-' + key; b.dataset.tab = key; b.setAttribute('role', 'tab');
      const active = key === state.tab; b.setAttribute('aria-selected', String(active)); b.tabIndex = active ? 0 : -1; b.setAttribute('aria-controls', 'fa-analysis-panel');
      b.addEventListener('keydown', ev => { const keys = ['ArrowLeft', 'ArrowRight', 'Home', 'End']; if (!keys.includes(ev.key)) return; ev.preventDefault(); const next = ev.key === 'Home' ? 0 : ev.key === 'End' ? list.length - 1 : (i + (ev.key === 'ArrowRight' ? 1 : -1) + list.length) % list.length; state.tab = list[next][0]; drawPanel('fa-tab-' + state.tab); });
      return b;
    }));
    tabs.setAttribute('aria-label', sec.label + ' 분석 주제');
  }
  function open(kind, code) {
    const sec = SECTORS.find(x => x.key === kind) || SECTORS[0];
    state.tab = sec.analyses[0][0];
    if (sec.rows().some(c => c.code === code)) state[sec.key] = code;
    if (modal?.open) { drawPanel(); modal.querySelector('[aria-selected="true"]')?.focus(); return; }
    returnFocus = document.activeElement;
    modal = el('dialog', 'fa-dialog'); modal.setAttribute('aria-labelledby', 'fa-title');
    const heading = el('header', 'fa-dialog-header'), copy = el('div'); copy.append(el('p', 'fa-eyebrow', 'COMPICK · FINANCIAL DATA'), el('h2', '', '금융 데이터 분석')); copy.querySelector('h2').id = 'fa-title';
    const close = button('닫기 ×', () => modal.close(), 'fa-close'); close.setAttribute('aria-label', '금융 데이터 분석 닫기'); heading.append(copy, close);
    const intro = el('p', 'fa-intro', '공시 원값, 업권 중앙값, 점수 변화를 따로 봐요.');
    const learn = button('용어 카드로 배우기', () => window.COMPICKKokkiQuiz?.open('cards'), 'kq-analysis-link');
    learn.setAttribute('aria-haspopup', 'dialog'); intro.append(' ', learn);
    const tabs = el('div', 'fa-tabs'); tabs.setAttribute('role', 'tablist');
    const panel = el('div', 'fa-panel'); panel.setAttribute('role', 'tabpanel');
    const footer = el('footer', 'fa-dialog-footer', '값이 없는 칸은 0으로 채우지 않았어요.');
    const tip = el('div', 'fa-tip'); tip.hidden = true; tip.setAttribute('role', 'tooltip');
    modal.append(heading, intro, tabs, panel, footer, tip);
    modal.addEventListener('click', ev => { if (ev.target !== modal) return; const r = modal.getBoundingClientRect(); if (ev.clientX < r.left || ev.clientX > r.right || ev.clientY < r.top || ev.clientY > r.bottom) modal.close(); });
    modal.addEventListener('keydown', ev => {
      if (ev.key !== 'Tab') return;
      const focusable = [...modal.querySelectorAll('button, [href], input, select, textarea, summary, [tabindex]')].filter(n => n.tabIndex >= 0 && !n.disabled && n.getClientRects().length);
      const first = focusable[0], last = focusable.at(-1), active = document.activeElement;
      if (!first) { ev.preventDefault(); modal.focus(); return; }
      if (ev.shiftKey ? active === first || !focusable.includes(active) : active === last || !focusable.includes(active)) {
        ev.preventDefault(); (ev.shiftKey ? last : first).focus();
      }
    });
    modal.addEventListener('close', () => { const old = modal; modal = null; old.remove(); const target = returnFocus?.isConnected ? returnFocus : document.querySelector('.fa-entry'); target?.focus({ preventScroll: true }); });
    // 2026-10-30: 마지막 요소 판정만으로는 숨은 링크 때문에 포커스가 창 밖(iframe 밖)으로 빠졌다.
    // 창 앞뒤에 보이지 않는 경계를 두고, 경계에 닿으면 반대쪽 끝으로 돌려보낸다.
    const realFocusable = () => [...modal.querySelectorAll('button, [href], input, select, textarea, summary, [tabindex]')]
      .filter(n => !n.classList.contains('fa-focus-guard') && n.tabIndex >= 0 && !n.disabled && n.getClientRects().length);
    const guard = toFirst => { const g = document.createElement('span'); g.className = 'fa-focus-guard'; g.tabIndex = 0; g.setAttribute('aria-hidden', 'true');
      g.addEventListener('focus', () => { const list = realFocusable(); (toFirst ? list[0] : list.at(-1))?.focus(); }); return g; };
    modal.prepend(guard(false)); modal.append(guard(true));
    document.body.append(modal); modal.showModal(); drawPanel(); close.focus();
  }
  function enhance(root, screen) {
    const name = screen?.n || ''; // 2026-10-29 승연: 탐색 화면에서는 뺀다(고른 회사가 없어 주 버튼처럼만 보였다). 상세·비교·보고서에만 둔다
    if (!/기업 보고서|기업 분석 보고서|비교함|기업 비교 분석/.test(name) || root.querySelector('.fa-entry')) return;
    const anchor = root.querySelector('.cp-comparison-toolbar,.cr-toolbar,.fr-toolbar,[data-name="Page title"],.report-company-header,[data-name="Report header"]') || root.querySelector('[data-name="Report actions"]') || root.querySelector('[data-name="Report identity"]');
    if (!anchor) return;
    const entry = button('금융 데이터 분석 ↗', () => {
      const internals = window.COMPICKDataInternals, userState = internals?.state?.() || {}, current = internals?.current?.();
      let kind = current?.kind || 'general', code = current?.card?.corp_code;
      if (/기업 탐색/.test(name)) { kind = userState.dbExplorerKind === 'finance' ? 'finance' : 'general'; const parts = String(userState.dbExplorerSelected || '').split(':'); if (parts[0] === kind) code = parts[1]; }
      else if (/비교함|기업 비교 분석/.test(name) && userState.dbCompare?.length) { kind = userState.dbCompare[0].kind; code = userState.dbCompare[0].code; }
      open(kind, code);
    }, 'fa-entry');
    entry.setAttribute('aria-haspopup', 'dialog');
    // 기존 절대 배치의 높이를 늘리지 않고 상단 도구 안에 넣는다.
    anchor.append(entry);
  }
  window.addEventListener('resize', () => { if (!modal?.open) return; clearTimeout(resizeTimer); resizeTimer = setTimeout(() => drawPanel(), 80); });
  window.COMPICKFinancialAnalysis = {
    receive(args) { const incoming = args?.data_snapshot?.financial_analysis; if (!incoming) return false; const next = JSON.stringify(incoming); if (next === signature) return false; signature = next; data = incoming; if (modal?.open) drawPanel(); return true; },
    enhance, open
  };
})();
