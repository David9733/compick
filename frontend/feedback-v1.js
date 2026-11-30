/* 2026-10-28 강사 피드백 반영 (v1)
   - 내 점수표: 가중치 %보다 '기준별 점수'가 먼저 보이게 (토익 성적표처럼 영역별 점수)
   - 기업 비교: 두 회사의 기준별 점수, 총점 차이, 결론 한 문장
   - 어색한 문구 정리, 출퇴근 점수 근거 표기
   data-bridge.js가 만든 화면 위에 덧붙이기만 하고, 계산식(scoring.js)은 바꾸지 않는다. */
(() => {
  const I = () => window.COMPICKDataInternals;
  const NAMES = ['회사', '고용', '급여', '출퇴근'];
  const LONG = ['회사 및 사업 현황', '고용 안정 및 채용 조건', '급여 및 복리후생', '근무지 및 출퇴근'];
  const MEANING = [
    '공시 재무 7개 지표, 기준점 거리와 핀테크 34곳 안 위치',
    '정규직 비율·평균근속·국민연금 상실률(비중 0.2/0.4/0.4), 핀테크 34곳 안 위치',
    '직원 1인 평균급여, 핀테크 34곳 안 위치 (신입 연봉 아님)',
    '대중교통 편도 30분 이하 만점, 90분 이상 0점'
  ];
  const ICONS = [
    // 건물
    'M4 21V5l7-3v19M11 21V9l9 3v9M2 21h20M7 8h1M7 12h1M7 16h1M14 14h1M17 14h1M14 17h1M17 17h1',
    // 방패(안정)
    'M12 3l7 3v5c0 4.5-3 8.2-7 10-4-1.8-7-5.5-7-10V6l7-3zM9 12l2 2 4-4',
    // 원화 동전
    'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM7.5 8l2 8 2.5-6 2.5 6 2-8M7 11h10M7 13.5h10',
    // 지하철
    'M7 4h10a2 2 0 0 1 2 2v9a3 3 0 0 1-3 3H8a3 3 0 0 1-3-3V6a2 2 0 0 1 2-2zM5 11h14M8.5 15h.01M15.5 15h.01M8 18l-2 3M16 18l2 3'
  ];
  const SOURCE = '출퇴근 근거: 배호중·양은모(2023), 20분 미만 대비 90분 이상 이직의향 약 2배 / 전국 평균 편도 30.8분(2020 인구주택총조사)';

  function icon(i, size = 18) {
    const ns = 'http://www.w3.org/2000/svg', s = document.createElementNS(ns, 'svg'), p = document.createElementNS(ns, 'path');
    s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('width', size); s.setAttribute('height', size); s.setAttribute('aria-hidden', 'true');
    p.setAttribute('d', ICONS[i]); p.setAttribute('fill', 'none'); p.setAttribute('stroke', 'currentColor');
    p.setAttribute('stroke-width', '1.7'); p.setAttribute('stroke-linecap', 'round'); p.setAttribute('stroke-linejoin', 'round');
    s.append(p); return s;
  }
  const e = (tag, cls, text) => I().el(tag, cls, text);
  // 받침 여부로 조사 고르기 (이/가, 은/는, 을/를)
  const josa = (w, a, b) => { const c = (w || '').trim().slice(-1).charCodeAt(0); const has = c >= 0xac00 && c <= 0xd7a3 ? (c - 0xac00) % 28 > 0 : /[a-z0-9]$/i.test(w) ? !/[aeiouy]$/i.test(w) : true; return w + (has ? a : b); };
  // 콕이: 캐릭터 시트에서 잘라 낸 표정·소품 (illustrations/kokki)
  const kokki = (name, cls = '', alt = '') => { const img = document.createElement('img'); img.src = 'illustrations/kokki/kokki-' + name + '.png'; img.className = 'fb-kokki ' + cls; img.alt = alt; if (!alt) img.setAttribute('aria-hidden', 'true'); img.decoding = 'async'; return img; };
  const fmtScore = v => (typeof v === 'number' && Number.isFinite(v)) ? Math.round(v) : null;

  const finite = v => typeof v === 'number' && Number.isFinite(v);
  // 개인 점수의 계산 결과를 설명한다. 원점수·유효 비중은 scoring.personal의 값을 그대로 사용한다.
  function contributions(p, importance) {
    return NAMES.map((name, i) => {
      const value = p.values[i], weight = p.weights[i], off = !(Number(importance[i]) > 0);
      const included = !off && finite(value) && value >= 0 && value <= 100 && finite(weight) && weight > 0;
      return { name, value, weight, status: off ? 'off' : included ? 'included' : 'excluded',
        contribution: included ? value * weight : null };
    });
  }
  // 2026-10-30 승연: 점수만 보면 '그래서 급여가 얼마인데, 출퇴근 몇 분인데'를 알 수 없다. 칩마다 실제 값을 크게, 기여 점수는 작게.
  const wonText = v => { if (!finite(v)) return null; const man = Math.round(v / 1e4), eok = Math.floor(man / 1e4), rest = man % 1e4;
    return eok ? eok + '억' + (rest ? ' ' + rest.toLocaleString('ko-KR') + '만원' : '원') : man.toLocaleString('ko-KR') + '만원'; };
  // [작은 이름, 큰 값]. 한 줄에 들어가게 나눠 보인다. 값이 없으면 값 자리에 null
  function fact(report, i) {
    const c = report.card || {};
    // 2026-10-31: 저축은행은 영업이익률·근속·급여 공시가 없다. 회사 칸은 ROA, 고용 칸은 직원 수(중앙회 공시)를 보여 준다
    if (report.kind === 'finance' && i < 3) {
      if (i === 0) return ['ROA', finite(c.sb_roa) ? c.sb_roa.toFixed(2) + '%' : null];
      if (i === 1) return ['직원 수', finite(c.sb_staff_total) ? Math.round(c.sb_staff_total).toLocaleString('ko-KR') + '명' : null];
      // 2026-11-02 결측 검증 U8: 저축은행은 공시 평균급여 대신 국민연금 기준 추정 연봉을 보인다
      const est = report.employment_reference?.pay?.estimate_manwon;
      return ['추정 연봉', finite(est) ? Math.round(est).toLocaleString('ko-KR') + '만원' : null];
    }
    if (i === 0) { const m = I().latest?.(report)?.op_margin; return ['영업이익률', m?.display_text && m.display_text !== '확인 안 됨' ? m.display_text : null]; }
    if (i === 1) return ['평균 근속', finite(c.avg_tenure_years) ? c.avg_tenure_years.toFixed(1) + '년' : null];
    // 좁은 칩에서도 한 줄에 들어가게 1억 이상은 '1.26억원'처럼 짧게(자세한 금액은 칩 설명·보고서에)
    if (i === 2) return ['평균 급여', finite(c.avg_salary) && c.avg_salary >= 1e8 ? (c.avg_salary / 1e8).toFixed(2) + '억원' : wonText(c.avg_salary)];
    const trip = window.COMPICKCommute?.result(report);
    return finite(trip?.minutes) ? [(trip.travel_mode === 'car' ? '자차' : '대중교통') + ' 편도', trip.minutes + '분'] : ['편도 시간', '출발지 미입력'];
  }
  // 네 칩의 주 숫자는 실제 값, 그 아래 작은 글씨가 개인 총점에 더해지는 점수다. 원점수·반영 비중은 아래 근거에 남긴다.
  function chips(report, p, importance) {
    const group = e('div', 'fb-contribution-group'), box = e('div', 'fb-chips'), lines = [], items = contributions(p, importance);
    group.append(e('p', 'fb-contribution-heading', '기준별 실제 값과 내 점수 기여'));
    items.forEach((item, i) => {
      const included = item.status === 'included', off = item.status === 'off';
      const display = off ? '반영 안 함' : included ? item.contribution.toFixed(2) + '점' : report.kind === 'finance' && (i === 1 || i === 2) ? '자료 없음' : '계산 제외';
      const chip = e('div', 'fb-chip' + (!included ? ' is-missing' : '') + (off ? ' is-off' : ''));
      lines.push(LONG[i] + ': ' + display + (included ? ' (기준점수 ' + item.value.toFixed(2) + '점 × 유효 비중 ' + (item.weight * 100).toFixed(2) + '%)' : off ? ' (중요도 0)' : ' (기준점수 확인 안 됨)'));
      const [factName, factValue] = fact(report, i);
      const top = e('div', 'fb-chip-top');
      top.append(icon(i, 14), e('span', 'fb-chip-name', NAMES[i]), e('span', 'fb-chip-fact-label', factName));
      // 출발지가 없으면 값 대신 '미입력'(좁은 칩에서도 한 줄). 설명은 칩 아래 '출퇴근 미입력' 안내가 맡는다
      const shown = factValue === '출발지 미입력' ? '미입력' : factValue;
      const val = e('strong', 'fb-chip-fact' + (shown && shown.length > 7 ? ' is-long' : '') + (factValue && factValue !== '출발지 미입력' ? '' : ' is-none'), shown || '확인 안 됨');
      const pts = e('small', 'fb-chip-points', display);
      chip.setAttribute('aria-label', NAMES[i] + ' ' + factName + ' ' + (factValue || '확인 안 됨') + ', 내 점수 기여 ' + display);
      const track = e('div', 'fb-chip-track'), bar = e('div', 'fb-chip-bar');
      track.setAttribute('aria-hidden', 'true');
      if (included) { bar.style.width = item.contribution + '%'; track.append(bar); }
      chip.append(top, val, pts, track); box.append(chip);
    });
    box.title = lines.join('\n');
    const basis = e('details', 'fb-contribution-basis'); basis.append(e('summary', '', '기준점수·반영 비중 보기'));
    const rows = e('div', 'fb-contribution-rows');
    items.forEach((item, i) => {
      const row = e('div', 'fb-contribution-row');
      const raw = finite(item.value) ? item.value.toFixed(2) + '점' : '확인 안 됨';
      const equation = item.status === 'included' ? raw + ' × ' + (item.weight * 100).toFixed(2) + '% = ' + item.contribution.toFixed(2) + '점'
        : item.status === 'off' ? '기준점수 ' + raw + ' · 중요도 0으로 반영 안 함' : '기준점수 ' + raw + ' · 계산에서 제외';
      row.append(e('strong', '', NAMES[i]), e('span', '', equation)); rows.append(row);
    });
    basis.append(rows, e('p', 'fb-contribution-method', '확인하지 못한 기준은 제외하고, 남은 기준의 중요도 합으로 비중을 다시 나눠요. 기준점수가 실제 0점이면 계산에 포함돼요.'));
    group.append(box, basis, e('p', 'fb-contribution-rounding', '기여는 소수 둘째 자리까지, 내 점수는 첫째 자리까지 표시해 합계가 조금 다를 수 있어요. 계산은 반올림 전 값을 사용해요.'));
    return group;
  }

  function coverageText(p) {
    if (p.score == null) return '점수에 쓸 자료가 없어요';
    if (!p.partial) return p.used.length + '개 기준 모두 계산';
    return p.missing.map(n => (I().missingNames[n] || n) + (n === '근무지·출퇴근' ? ' 미입력' : ' 자료 없음')).join(', ') + ' · 나머지 ' + p.used.length + '개 기준으로 계산';
  }

  // 내가 무엇을 중요하게 보는 사람인지 한 문장
  const rich = (node, t) => { String(t).split('**').forEach((part, i) => { if (!part) return; if (i % 2) { const b = document.createElement('b'); b.textContent = part; node.append(b); } else node.append(part); }); return node; };
  function persona(importance) {
    const max = Math.max(...importance);
    if (!max) return '아직 중요도를 고르지 않았어요.';
    const top = importance.map((w, i) => w === max ? i : -1).filter(i => i >= 0);
    if (top.length === 4) return '네 가지 기준을 고르게 보는 분이에요.';
    const list = top.map(i => LONG[i]).join(', ');
    // 2026-10-29 팀 피드백: 중요도 항목은 굵게(**…**, rich()가 b로 바꾼다)
    return '**' + list + '**' + josa(list, '을', '를').slice(list.length) + (top.length > 1 ? ' 함께' : '') + ' 가장 중요하게 보는 분이에요.';
  }

  function scorecard(root) {
    const scored = I().find(root, 'Scored criteria');
    if (!scored || scored.dataset.fbDone) return;
    scored.dataset.fbDone = '1';
    root.classList.add('fb-scorecard');
    const importance = I().weights(), total = importance.reduce((a, b) => a + b, 0);
    // 제목·설명
    [...scored.querySelectorAll('.text')].forEach(n => {
      if (n.textContent.includes('점수에 반영하는 기준')) n.textContent = '내가 고른 중요도';
      if (n.textContent.includes('적합도 =')) n.textContent = '내 적합도 = 기준별 점수를 내 중요도 비중으로 평균한 값';
    });
    const lead = e('p', 'fb-persona'); lead.append(kokki('happy', 'fb-kokki-inline'), rich(e('span', ''), persona(importance)));
    const firstRow = scored.querySelector('[data-name="Quantitative criterion 0"]');
    if (firstRow) scored.insertBefore(lead, firstRow);
    // 기준 행: 아이콘, 중요도 점, 의미 한 줄
    scored.querySelectorAll('[data-name^="Quantitative criterion "]').forEach(row => {
      const i = Number(row.dataset.name.slice(-1)); if (!(i >= 0 && i < 4)) return;
      row.classList.add('fb-criterion');
      const value = row.querySelector('[data-name="Criterion value"]');
      if (value && value.firstElementChild) {
        const name = value.firstElementChild;
        name.classList.add('fb-criterion-name'); name.prepend(icon(i, 16));
        const pct = value.lastElementChild;
        if (pct && pct !== name) pct.textContent = '중요도 ' + importance[i] + '/5 · 비중 ' + (total ? Math.round(importance[i] / total * 100) : 0) + '%';
      }
      row.append(e('p', 'fb-criterion-meaning', MEANING[i]));
    });
    // 출퇴근 근거
    const rule = scored.querySelector('.cm-summary-rule');
    if (rule) rule.after(e('small', 'fb-source', SOURCE));
    // 기업별 결과: 상위 5곳, 기준별 점수 칩
    const panel = root.querySelector('.cp-score-results');
    if (!panel) return;
    // 2026-11-02 승연: TOP 3에도 기업 탐색과 같은 업종 선택(전체·금융서비스 및 IT·저축은행)을 둔다. 값은 dbExplorerKind를 같이 쓴다
    // 업종 목록은 기업 탐색과 같은 kindOptions(회사가 있는 업종만, 회사 수 포함)
    const kinds = I().kindOptions();
    // 2026-11-03 승연: '전체'는 없앤다. 처음은 첫 업종이고, 같은 업종 안에서만 순위를 매긴다
    const kind = kinds.some(([k]) => k === I().state().dbExplorerKind) ? I().state().dbExplorerKind : kinds[0]?.[0];
    const [, kindLabel, pool] = kinds.find(([k]) => k === kind) || [kind, '', []];
    // 2026-11-02 승연: TOP 3에는 순위가 있는 회사만(부분 점수·빠진 기준이 있는 회사는 순위 제외)
    const all = window.COMPICKScoring.rank(pool.map(r => ({ r, p: I().personal(r) }))).filter(x => x.rank);
    panel.replaceChildren();
    // 2026-11-02 승연: TOP 3도 기업 탐색 '전체'와 같은 핀테크+저축은행 전체 순위로 둔다(분류별로 나누지 않음)
    // 업종 고르기는 기업 탐색과 같은 단추(kindPicker). 처음은 '전체'
    const picker = I().kindPicker(kind, k => { const st = I().state(); st.dbExplorerKind = k; st.dbPage = 0; I().redraw(); });
    const top = e('div', 'fb-top-head'); top.append(e('h2', '', '내 기준으로 본 기업 TOP 3'), picker);
    panel.append(top, e('p', 'fb-top-scope', kindLabel + ' 안 순위 · 업종마다 점수 기준이 달라요'),
      e('p', 'cp-muted', '회사·고용·급여 점수(0~100)를 내 중요도로 평균한 값이 오른쪽 총점이에요.'));
    if (!all.length) {
      // 2026-10-30 테스터 A: 출퇴근만 고르고 출발지가 없을 때도 '중요도를 고르라'고 나왔다
      const w = I().weights(), onlyCommute = w.slice(0, 3).every(v => !Number(v)) && Number(w[3]) > 0;
      panel.append(e('p', '', onlyCommute ? '출퇴근만 골랐어요. 출발지를 넣으면 출퇴근 점수로 순위를 볼 수 있어요.' : '중요도를 하나 이상 골라 주세요.'));
    }
    all.slice(0, 3).forEach(({ r, p }, i) => {
      const line = e('div', 'cp-score-result fb-result');
      const head = e('div', 'fb-result-head');
      const rank = e('span', 'cp-score-rank', String(i + 1).padStart(2, '0'));
      const name = I().button(I().publicName(r), () => I().select(r));
      name.classList.add('tf-company-report');
      name.setAttribute('aria-label', I().publicName(r) + ' 기업 보고서 열기');
      name.title = '기업 보고서 열기';
      const total = e('div', 'fb-total-block'); total.append(e('small', 'fb-total-label', '내 점수'), e('strong', 'fb-result-total', p.score.toFixed(1) + '점'));
      head.append(rank, name, total);
      const note = e('small', 'cp-muted fb-result-note', coverageText(p));
      const trip = window.COMPICKCommute?.result(r);
      if (trip?.score != null) note.textContent += ' · ' + (trip.travel_mode === 'car' ? '자차' : '대중교통') + ' 편도 ' + trip.minutes + '분';
      line.append(head, chips(r, p, importance), note);
      panel.append(line);
    });
    if (all.length > 3) panel.append(I().button(kindLabel + ' 전체 순위 보기 →', () => {
      const s = I().state(); s.dbExplorerKind = kind; s.dbFavoritesOnly = false; s.dbQuery = ''; s.dbPage = 0; I().navigate('90:337');
    }));
  }

  // 두 회사 비교: 기준별 점수 + 결론 한 문장
  function compare(root) {
    const body = root.querySelector('.cp-compare-body');
    if (!body || body.dataset.fbDone) return;
    const picked = (I().state().dbCompare || []).map(x => (I().reports(x.kind) || []).find(r => r.card.corp_code === x.code)).filter(Boolean);
    if (picked.length !== 2) return;
    body.dataset.fbDone = '1';
    const importance = I().weights();
    const [a, b] = picked;
    // 2026-10-31 저축은행도 핀테크와 같은 내 점수(저축은행 점수를 회사·사업 점수로)로 비교한다
    const pa = I().personal(a), pb = I().personal(b);
    const box = e('section', 'fb-compare');
    const names = [I().publicName(a), I().publicName(b)];
    // 결론
    let verdict;
    if (pa.score == null || pb.score == null) verdict = '한쪽 회사의 점수 자료가 부족해 점수로는 비교하지 않았어요.';
    else {
      const diff = pa.score - pb.score, win = diff >= 0 ? 0 : 1;
      // 자료 반영 범위가 다를 때에도 각 회사의 실제 유효 비중으로 계산한 기여 차이를 설명한다.
      const ca = contributions(pa, importance), cb = contributions(pb, importance);
      // 2026-11-02 결측 검증 U3: 한쪽이라도 값이 없는 기준은 0으로 보지 않고 차이 설명에서 뺀다(총점은 그대로)
      const contrib = ca.map((v, i) => v.contribution != null && cb[i].contribution != null ? v.contribution - cb[i].contribution : null);
      const sign = win === 0 ? 1 : -1;
      const both = contrib.map((c, i) => ({ c: c == null ? null : c * sign, i })).filter(x => x.c != null);
      const best = both.slice().sort((x, y) => y.c - x.c)[0];
      const against = both.slice().sort((x, y) => x.c - y.c)[0];
      const oneSided = contrib.some((c, i) => c == null && (ca[i].contribution != null || cb[i].contribution != null));
      if (Math.abs(diff) < 1) verdict = '내 기준으로는 두 회사의 점수가 거의 같아요(차이 ' + Math.abs(diff).toFixed(1) + '점).';
      else {
        verdict = '내 기준 점수는 ' + josa(names[win], '이', '가') + ' ' + Math.abs(diff).toFixed(1) + '점 더 높아요.' + (best && best.c > 0 ? ' 두 회사 모두 자료가 있는 기준 중에서는 ' + LONG[best.i] + '에서 차이가 가장 컸어요.' : '');
        if (against && against.c < 0) verdict += ' ' + LONG[against.i] + '의 총점 기여는 ' + josa(names[1 - win], '이', '가') + ' 더 높아요.';
      }
      if (pa.partial || pb.partial) verdict += ' 확인 안 된 기준은 빼고 계산했어요' + (oneSided ? '(한쪽에만 있는 기준은 차이 설명에서 뺐어요).' : '.');
    }
    const calm = /같아요|결론을 내리지|비교 보류|기준이 달라요/.test(verdict);
    // 2026-10-31 핀테크와 저축은행을 함께 볼 때는 회사·사업 점수의 기준이 다르다는 점만 한 줄 덧붙인다
    if (a.kind !== b.kind) verdict += ' 회사·사업 점수 기준이 달라요(핀테크=회사 점수, 저축은행=저축은행 점수).';
    const vrow = e('div', 'fb-verdict-row'); vrow.append(kokki(calm ? 'curious' : 'proud', 'fb-kokki-verdict'), e('p', 'fb-verdict', verdict)); box.append(vrow);
    // 기준별 점수 표
    const grid = e('div', 'fb-compare-grid');
    [[a, pa], [b, pb]].forEach(([r, p], k) => {
      const card = e('div', 'fb-compare-card');
      const top = e('div', 'fb-compare-top'), id = e('div', 'fb-compare-id');
      const logo = I().logo?.(r); if (logo) { logo.classList.add('fb-compare-logo'); logo.alt = ''; id.append(logo); }
      id.append(e('strong', '', names[k])); top.append(id);
      const scoreText = p.score == null ? '점수 없음' : p.score.toFixed(1) + '점';
      // 2026-10-31 저축은행도 '내 점수'·기준별 칩·반영 범위를 핀테크와 같은 모양으로 보인다
      const total = e('div', 'fb-total-block'); total.append(e('small', 'fb-total-label', '내 점수'), e('span', 'fb-compare-total', scoreText)); top.append(total);
      card.append(top);
      const held = r.kind === 'finance' && (r.card.bank_score_status === 'withheld' || !Number.isFinite(r.card.bank_score));
      const why = held ? ' · 저축은행 점수 비교 보류' + (r.card.bank_score_status_text ? ': ' + r.card.bank_score_status_text : '')
        // 2026-11-02 결측 검증 U1: 핀테크 회사 점수 보류 이유 안내(지표 하나라도 없으면 보류, 재가중 안 함)
        : r.kind === 'general' && !Number.isFinite(r.card.company_score) ? ' · 회사 점수 보류: 점수 지표 7개 중 확인 안 된 값이 있어요(기업 상세의 \'확인 안 됨\'·\'계산 불가\' 항목)' : '';
      card.append(chips(r, p, importance), e('small', 'cp-muted', coverageText(p) + why));
      grid.append(card);
    });
    box.append(grid);
    // 규모 차이 안내
    const ra = a.card.revenue ?? null, rb = b.card.revenue ?? null;
    const rev = r => { const t = (r.trend || []).find(x => x.metric_key === 'revenue' && x.fiscal_year === r.card.fiscal_year); return t?.value ?? null; };
    const va = ra ?? rev(a), vb = rb ?? rev(b);
    // 2026-10-31 안내 한 줄로 통일: 저축은행은 저축은행 점수를 회사·사업 점수로 쓴다
    const scoreHint = '회사 점수는 핀테크는 기준점 거리와 핀테크 34곳 안 위치를, 저축은행은 같은 해 저축은행 안 위치(저축은행 점수)를 반영해요. 고용·급여 점수는 핀테크는 34곳 안 위치, 저축은행은 고용 참고점수(H4)와 국민연금 기준 추정 연봉의 79곳 안 위치예요(자료가 없는 은행은 그 기준만 빼고 계산해요). 출퇴근 점수는 편도 소요시간으로 계산해요.';
    if (a.kind === 'general' && b.kind === 'general' && va && vb && Math.max(va, vb) / Math.min(va, vb) >= 3)
      box.append(e('p', 'fb-hint', '매출 규모가 ' + Math.round(Math.max(va, vb) / Math.min(va, vb)) + '배 차이 나요. 금액보다 영업이익률·부채비율 같은 비율로 비교하세요. ' + scoreHint));
    else box.append(e('p', 'fb-hint', scoreHint));
    // 지표 행: 뜻 한 줄 + 유리한 쪽 표시 (비율 지표만, 금액은 규모라 판정하지 않음)
    const RULES = { '영업이익률': ['high', '높을수록 본업에서 남기는 돈이 많아요'], '부채비율': ['low', '낮을수록 빚 부담이 적어요'],
      '매출액': [null, '본업으로 벌어들인 총금액으로, 회사 규모를 나타내요'] };
    body.querySelectorAll('.cp-comparison-table tbody tr').forEach(tr => {
      const th = tr.querySelector('th.cp-matrix-label'), cells = tr.querySelectorAll('td.cp-matrix-value');
      const rule = th && RULES[th.textContent.trim()];
      if (!rule) return;
      th.append(e('small', 'fb-row-hint', rule[1]));
      if (!rule[0] || cells.length !== 2) return;
      const num = td => parseFloat(td.textContent.replace(/[^0-9.\-]/g, ''));
      const [x, y] = [num(cells[0]), num(cells[1])];
      if (!Number.isFinite(x) || !Number.isFinite(y) || x === y) return;
      const win = (rule[0] === 'high' ? x > y : x < y) ? 0 : 1;
      cells[win].classList.add('fb-better'); cells[win].prepend(e('span', 'fb-better-tag', rule[0] === 'high' ? '더 높음' : '더 낮음'));
    });
    // 업종이 다르면 점수 해석 주의
    if (a.kind === 'general' && b.kind === 'general' && a.card.industry_name && a.card.industry_name !== b.card.industry_name)
      box.insertBefore(e('p', 'fb-warn', '두 회사는 업종이 달라요(' + a.card.industry_name + ' / ' + b.card.industry_name + '). 점수는 둘 다 핀테크 34곳 기준이에요.'), box.children[1] || null);
    root.querySelectorAll('[data-name*="팀 SVG 로고"] img, [data-name*="팀 SVG 로고"] svg').forEach(n => n.style.display = 'none');
    // 공시값 표는 핵심 지표만 먼저 보이고 나머지는 펼쳐 보기 (한 화면에 맞추기)
    const table = body.querySelector('.cp-comparison-table tbody');
    if (table && a.kind === 'general' && b.kind === 'general') {
      let inKey = false; const extra = [];
      [...table.children].forEach(tr => {
        if (tr.classList.contains('cp-matrix-group')) inKey = ['수익성', '재무구조'].includes(tr.textContent.trim());  // 2026-10-30 점수 영역 이름으로 분류
        if (!inKey) extra.push(tr);
      });
      if (extra.length) {
        const open = !!I().state().fbCompareOpen;
        extra.forEach(tr => tr.hidden = !open);
        const wrap = body.querySelector('.cp-comparison-matrix');
        const more = I().button(open ? '공시값 접기' : '공시값 전체 보기 (성장성, 현금흐름, 재무 규모)', () => {
          I().state().fbCompareOpen = !open; I().redraw();
        });
        more.classList.add('cp-more-button');
        more.setAttribute('aria-expanded', String(open));
        wrap?.after(more);
      }
    }
    const toolbar = body.querySelector('.cp-comparison-toolbar');
    (toolbar ? toolbar.after(box) : body.prepend(box));
  }


  // 기업 탐색: 행마다 4개 기준 점수 미니 막대
  function explorer(root) {
    const importance = I().weights();
    root.querySelectorAll('.cp-company-row[data-corp-code]').forEach(row => {
      if (row.querySelector('.fb-mini')) return;
      const r = I().reports('all').find(x => x.card.corp_code === row.dataset.corpCode);
      if (!r) return;  // 2026-10-31 저축은행도 막대를 보인다(고용·급여는 '–')
      const p = I().personal(r), box = e('div', 'fb-mini');
      p.values.forEach((v, i) => {
        const s = fmtScore(v), item = e('span', 'fb-mini-item' + (s == null ? ' is-missing' : '') + (!importance[i] ? ' is-off' : ''));
        item.title = LONG[i] + (s == null ? ' 점수 없음' : ' ' + s + '점');
        const bar = e('i', 'fb-mini-bar'), fill = e('b'); fill.style.width = (s || 0) + '%'; bar.append(fill);
        item.append(e('em', '', NAMES[i]), bar, e('strong', '', s == null ? '–' : String(s)));
        box.append(item);
      });
      const identity = row.querySelector('[data-name="Company identity"]');
      (identity || row).append(box);
    });
  }

  // 내 점수표: '미입력' 반복 대신 배너 한 줄, 왼쪽 슬로건 카드는 다음 행동 카드로
  function scorecardExtras(root) {
    const panel = root.querySelector('.cp-score-results');
    const anyMissingCommute = I().reports('general').some(r => I().personal(r).missing.includes('근무지·출퇴근'));
    // 계산된 기업이 하나도 없으면(출퇴근만 고르고 출발지 없음) '나머지 기준으로 계산했다'는 배너는 맞지 않는다
    const anyScored = I().reports('general').some(r => I().personal(r).score != null);
    if (panel && anyMissingCommute && anyScored && !panel.querySelector('.fb-banner')) {
      panel.querySelectorAll('.fb-result-note').forEach(n => { if (/출퇴근 미입력/.test(n.textContent)) n.remove(); });
      const banner = e('p', 'fb-banner'); banner.append(kokki('map', 'fb-kokki-icon'), e('span', '', '출퇴근을 아직 입력하지 않아 나머지 기준으로만 계산했어요. 거주지를 넣으면 출퇴근 점수까지 반영돼요.'));
      panel.insertBefore(banner, panel.children[2] || null);
    }
    const slogan = [...root.querySelectorAll('[data-name]')].find(n => n.dataset.name !== 'Scored criteria' && /하나의 점수표/.test(n.textContent) && n.querySelector('[data-name]') && n.textContent.length < 120);
    if (slogan && !slogan.dataset.fbAction) {
      slogan.dataset.fbAction = '1';
      const card = e('div', 'fb-action-card');
      const head = e('div', 'fb-action-head'); head.append(e('strong', '', '면접이 겹친 두 회사, 바로 비교해 보세요'), kokki('point', 'fb-kokki-point'));
      card.append(head,
        e('p', '', '기업 탐색에서 하트로 두 회사를 담으면 내 기준 점수로 어느 쪽이 나은지 한 문장으로 알려 드려요.'),
        I().button('두 회사 고르러 가기 →', () => I().navigate('90:337'), true),
        I().button('중요도 다시 고르기', () => I().navigate('92:3173')));
      slogan.replaceChildren(card); slogan.style.height = 'auto';
    }
  }


  function kokkiPlaces(root, screen) {
    const n = screen.n;
    if (/ · 내 기준 [1-4] · /.test(n)) {
      const title = I().find(root, 'Page title');
      if (title && !title.querySelector('.fb-kokki')) { title.style.position = 'relative'; title.append(kokki('focus', 'fb-kokki-title')); }
    }
    if (n.includes('기업 탐색')) {
      const empty = root.querySelector('.cp-list-empty');
      if (empty && !empty.querySelector('.fb-kokki')) empty.prepend(kokki('curious', 'fb-kokki-empty'));
    }
    if (n.includes(' · 기업 보고서')) {
      [...root.querySelectorAll('[data-name]')].filter(x => x.children.length === 0 && x.textContent.trim() === '기업 분석 보고서').slice(0, 1)
        .forEach(t => { const host = t.parentElement; if (host && !host.querySelector('.fb-kokki')) host.prepend(kokki('report', 'fb-kokki-icon')); });
    }
    if (/뉴스/.test(n)) {
      const title = I().find(root, 'Page title');
      if (title && !title.querySelector('.fb-kokki')) { title.style.position = 'relative'; title.append(kokki('news', 'fb-kokki-title')); }
    }
  }

  function chrome(root, screen) {
    // 홈·첫 단계에서는 떠 있는 '← 이전' 숨김
    if (/ · 홈|내 기준 1 · /.test(screen.n)) document.querySelectorAll('.floating-back,[data-floating-back],.cp-back-floating').forEach(n => n.style.display = 'none');
    [...document.querySelectorAll('button')].filter(b => b.textContent.trim() === '← 이전' && getComputedStyle(b).position === 'fixed').forEach(b => b.style.display = / · 홈|내 기준 1 · /.test(screen.n) ? 'none' : '');
  }

  // 남아 있는 어색한 문구 정리 (화면 전체)
  const COPY = [
    ['선택한 기준 모두 반영', '4개 기준 모두 계산'],
    ['대중교통 / 출발 시각 미반영', '대중교통 · 평균 소요시간 기준'],
    ['출발 시각 미반영', '평균 소요시간 기준'],
    ['시간 미반영으로 표시합니다', '평균 소요시간으로 계산합니다'],
    ['점수에 반영하는 기준', '내가 고른 중요도'],
    ['적합도 점수에 반영', '내 점수에 들어가는 기준'],
    ['나에게 맞는 회사, 콕!', '면접 겹친 두 회사, 내 기준으로 콕!'],
    ['같은 항목, 같은 기준으로 공시값을 확인하세요.', '내 기준 점수로 먼저 보고, 아래에서 공시값을 확인하세요.']
  ];
  function tidy(root) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT); let n;
    while ((n = walker.nextNode())) {
      let t = n.nodeValue, o = t;
      for (const [a, b] of COPY) if (t.includes(a)) t = t.split(a).join(b);
      t = t.replace(/참고 점수, 반영 범위 (\d+)%, 제외: ([^\n]+)/, (m, pct, ex) => ex + ' 미입력 · 나머지 기준으로 계산');
      if (t !== o) n.nodeValue = t;
    }
  }

  // 성향 분석 메뉴 숨김 (2026-10-28 결정: 이번 MVP에서 제외)
  function hideAssessment(root) {
    root.querySelectorAll('[data-name^="Navigation item"]').forEach(n => { if (n.textContent.trim() === '성향 분석') n.style.display = 'none'; });
    root.querySelectorAll('a,button,[role="button"]').forEach(n => { if (n.textContent.trim() === '성향 분석') n.style.display = 'none'; });
  }

  function install() {
    const data = window.COMPICKData;
    if (!data || data.__fbWrapped) return !!data;
    const base = data.enhance;
    data.enhance = function (root, screen, ctx) {
      base.call(this, root, screen, ctx);
      try {
        const n = screen.n;
        if (n.includes('개인 점수표')) { scorecard(root); scorecardExtras(root); }
        else if (n.includes('기업 탐색')) explorer(root);
        else if (n.includes('비교함') || n.includes('기업 비교 분석')) compare(root);
        hideAssessment(root); tidy(root); chrome(root, screen); kokkiPlaces(root, screen);
      } catch (err) { console.warn('[feedback-v1]', err); }
    };
    data.__fbWrapped = true; return true;
  }
  if (!install()) document.addEventListener('DOMContentLoaded', install);
  window.COMPICKFeedback = { tidy, persona, chips, coverageText };  // chips: design-polish.js가 기업 상세 머리에 재사용
})();
