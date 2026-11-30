/* 2026-10-29 팀 수정 목록 (Streamlit 수정 10/29) 반영. design-polish.js 다음에 로드한다.
   - 내 점수표: 콕이가 말하는 말풍선, 점수 읽는 법(출퇴근 기준·적합도) 상자, 비교함 정리(빈 칸은 담기 버튼, 담긴 칸은 빼기),
     관심기업 이름 줄바꿈(잘림 없음), 콕이는 카드 아래 빈 곳으로, TOP 3 '전체 순위 보기' 버튼은 카드 맨 아래 한 줄
   - 기업 탐색: 행마다 '비교 담기', 왼쪽 점수표 카드의 순위 안내 아래에 비교함
     (2026-10-31 저축은행도 핀테크와 같은 '내 적합도'·중요도 도넛·기준별 막대를 쓴다. 은행 전용 덮어쓰기는 뺐다)
   점수 계산과 데이터는 바꾸지 않는다. 화면이 다시 그려질 때마다 같은 결과가 나오게 한다. */
(() => {
  const I = () => window.COMPICKDataInternals;
  const e = (tag, cls, text) => I().el(tag, cls, text);
  const fmt = v => (typeof v === 'number' && Number.isFinite(v)) ? v.toFixed(1) + '점' : '점수 없음';
  const RULE = { full: 30, half: 60, zero: 90 };

  const findReport = (kind, code) => (I().reports(kind) || []).find(r => r.card.corp_code === code) || null;
  const compared = () => (I().state().dbCompare || []).map(x => findReport(x.kind, x.code)).filter(Boolean).slice(0, 2);
  const isCompared = r => (I().state().dbCompare || []).some(x => x.kind === r.kind && x.code === r.card.corp_code);
  function removeCompare(r) {
    const s = I().state();
    s.dbCompare = (s.dbCompare || []).filter(x => !(x.kind === r.kind && x.code === r.card.corp_code));
    I().redraw();
  }

  // 비교함 상자: 어두운 카드(점수표)와 밝은 카드(기업 탐색)에서 같이 쓴다
  function compareBox(theme) {
    const picked = compared();
    const box = e('section', 'tf-compare tf-compare-' + theme);
    box.setAttribute('aria-label', '비교함');
    const head = e('div', 'tf-compare-head');
    head.append(e('strong', '', '비교함'), e('span', 'tf-compare-count', picked.length + ' / 2'));
    box.append(head);
    for (let i = 0; i < 2; i++) {
      const r = picked[i];
      if (r) {
        const slot = e('div', 'tf-slot');
        const p = I().personal(r);   // 2026-10-31 저축은행도 내 적합도
        const out = e('button', 'tf-slot-remove', '×');
        out.type = 'button';
        out.setAttribute('aria-label', I().publicName(r) + ' 비교함에서 빼기');
        out.title = '비교함에서 빼기';
        out.addEventListener('click', ev => { ev.stopPropagation(); removeCompare(r); });
        slot.append(e('span', 'tf-slot-no', String(i + 1)), e('span', 'tf-slot-name', I().publicName(r)),
          e('span', 'tf-slot-score', fmt(p && p.score)), out);
        box.append(slot);
      } else if (theme === 'light') {
        // 안내는 첫 빈칸에만, 둘째 빈칸은 자리 표시만 (2026-10-29 같은 문장이 두 번 보였다)
        const firstEmpty = i === picked.filter(Boolean).length;
        box.append(e('div', 'tf-slot tf-slot-empty tf-slot-hint', firstEmpty ? (window.innerWidth < 700 ? '아래 목록의 + 비교 버튼으로 담아요' : '오른쪽 목록의 + 비교 버튼으로 담아요') : (i + 1) + '번째 기업'));
      } else {
        const add = I().button('+ 기업 담기', () => { const state = I().state(); state.dbFavoritesOnly = false; state.dbQuery = ''; state.dbPage = 0; state.residenceWorkflowV3 = true; state.explorerAllCategoriesV1 = true; I().navigate('90:337'); });
        add.className = 'tf-slot tf-slot-empty';
        add.setAttribute('aria-label', '비교할 기업 담으러 기업 탐색으로 가기');
        box.append(add);
      }
    }
    if (picked.length === 2) {
      const go = I().button('비교 결과 보기 →', () => I().navigate('92:4558'));
      go.classList.add('tf-compare-go');
      box.append(go);
    }
    return box;
  }

  function favoritesBox() {
    const names = (I().state().rssFavorites || []).map(k => { const [kind, code] = String(k).split(':'); return findReport(kind, code); })
      .filter(Boolean).map(r => I().publicName(r));
    const box = e('div', 'tf-favs');
    box.append(e('span', 'tf-favs-title', '관심기업 ' + names.length + '곳'));
    if (names.length) {
      const list = e('div', 'tf-favs-list');
      names.slice(0, 6).forEach(n => list.append(e('span', 'tf-fav', n)));
      if (names.length > 6) list.append(e('span', 'tf-fav tf-fav-more', '+' + (names.length - 6)));
      box.append(list);
    }
    return box;
  }

  // 출퇴근 이동수단 아이콘: 대중교통은 지하철, 자차는 자동차 (선 아이콘, 점수표 아이콘과 같은 굵기)
  const MODE_PATHS = {
    transit: 'M7 3h10a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3V6a3 3 0 0 1 3-3Z M4 10h16 M8 14h.01 M16 14h.01 M8 17l-2 4 M16 17l2 4',
    car: 'M5 16l1.5-5a2 2 0 0 1 1.9-1.4h7.2a2 2 0 0 1 1.9 1.4L19 16 M4 16h16v3H4z M7.5 19v2 M16.5 19v2 M8 13.5h.01 M16 13.5h.01'
  };
  function modeIcon(mode, size) {
    const ns = 'http://www.w3.org/2000/svg', s = document.createElementNS(ns, 'svg'), p = document.createElementNS(ns, 'path');
    s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('width', size); s.setAttribute('height', size); s.setAttribute('aria-hidden', 'true');
    p.setAttribute('d', MODE_PATHS[mode] || MODE_PATHS.transit); p.setAttribute('fill', 'none'); p.setAttribute('stroke', 'currentColor');
    p.setAttribute('stroke-width', '1.7'); p.setAttribute('stroke-linecap', 'round'); p.setAttribute('stroke-linejoin', 'round');
    s.append(p); return s;
  }

  function scorecard(root) {
    // 콕이 말풍선
    const persona = root.querySelector('.fb-persona');
    if (persona && !persona.classList.contains('tf-say')) persona.classList.add('tf-say');

    // 점수 읽는 법: 흩어진 작은 글씨 두 줄을 한 상자로
    const scored = I().find(root, 'Scored criteria');
    if (scored && !scored.querySelector('.tf-guide')) {
      [...scored.querySelectorAll('.text, small, p')].forEach(n => {
        if (/^(내 )?적합도 =/.test(n.textContent.trim()) || n.classList.contains('cm-summary-rule')) n.classList.add('tf-hidden');
      });
      const commuteMeaning = scored.querySelector('[data-name="Quantitative criterion 3"] .fb-criterion-meaning');
      if (commuteMeaning) commuteMeaning.textContent = '대중교통 편도 시간 (아래 기준)';
      const guide = e('div', 'tf-guide');
      guide.append(e('strong', 'tf-guide-title', '점수 읽는 법'));
      const commute = e('div', 'tf-guide-row');
      const scale = e('div', 'tf-scale');
      scale.setAttribute('role', 'img');
      scale.setAttribute('aria-label', `대중교통 편도 ${RULE.full}분 이하 100점, ${RULE.half}분 50점, ${RULE.zero}분 이상 0점`);
      [[RULE.full + '분 이하', '100점'], [RULE.half + '분', '50점'], [RULE.zero + '분 이상', '0점']].forEach(([t, s]) => {
        const stop = e('span', 'tf-scale-stop'); stop.append(e('b', '', s), e('small', '', t)); scale.append(stop);
      });
      commute.append(e('span', 'tf-guide-label', '출퇴근'), scale);
      const fit = e('div', 'tf-guide-row');
      fit.append(e('span', 'tf-guide-label', '내 적합도'),
        e('p', 'tf-guide-text', '기준별 점수를 내가 고른 중요도만큼 반영해 평균 낸 점수예요. 자료가 없는 기준은 빼고 계산해요.'));
      guide.append(commute, fit);
      const lastRow = scored.querySelector('[data-name="Quantitative criterion 3"]');
      if (lastRow) lastRow.after(guide); else scored.append(guide);
    }

    // 왼쪽 어두운 카드: 비교함 다시 짜기, 콕이는 아래 빈 곳으로
    const card = root.querySelector('.fb-action-card');
    if (card && !card.querySelector('.tf-compare')) {
      card.querySelectorAll('.dp-compare-status').forEach(n => n.remove());
      const button = [...card.querySelectorAll(':scope > button')].pop();
      const holder = e('div', 'tf-card-body');
      holder.append(compareBox('dark'), favoritesBox());
      card.insertBefore(holder, button || null);
      const chick = card.querySelector('.fb-kokki-point');
      if (chick) { chick.classList.add('tf-kokki-bottom'); card.insertBefore(chick, button || null); }
    }

    // TOP 3 아래 '전체 순위 보기'는 카드 맨 아래 한 줄
    const panel = root.querySelector('.cp-score-results');
    if (panel) [...panel.querySelectorAll(':scope > button')].forEach(b => { if (/순위 보기/.test(b.textContent)) b.classList.add('tf-all-ranks'); });
    // 규진 피드백(10/29): 총점은 다른 색, '4개 기준 모두 계산' 문구는 빼고, 출퇴근 칩 아이콘은 이동수단에 맞게
    if (panel) {
      const tm = window.COMPICKCommute && window.COMPICKCommute.travelMode;   // commute.js가 문자열로 둔다
      const mode = (typeof tm === 'function' ? tm() : tm) === 'car' ? 'car' : 'transit';
      panel.querySelectorAll('.fb-result-total').forEach(n => n.classList.add('tf-score-hi'));
      panel.querySelectorAll('.fb-result-note').forEach(n => {
        const t = n.textContent.replace(/^\d+개 기준 모두 계산( · )?/, '').trim();
        if (t !== n.textContent) n.textContent = t;
        n.classList.toggle('tf-hidden', !t);
      });
      panel.querySelectorAll('.fb-chips').forEach(box => {
        const chip = box.children[3], old = chip && chip.querySelector('.fb-chip-top svg');
        if (!old || old.dataset.tfMode === mode) return;
        const svg = modeIcon(mode, 14); svg.dataset.tfMode = mode; old.replaceWith(svg);
        box.title = box.title.replace(/^(자차|대중교통) 기준 /m, '').replace(/^근무지 및 출퇴근/m, (mode === 'car' ? '자차' : '대중교통') + ' 기준 근무지 및 출퇴근');
      });
    }
  }

  function explorer(root) {
    // 행마다 비교 담기 (2026-10-31 저축은행 점수 칸 덮어쓰기는 뺐다: data-bridge의 내 적합도를 그대로 둔다)
    root.querySelectorAll('.cp-company-row[data-corp-code]').forEach(row => {
      const r = (I().reports('all') || []).find(x => x.card.corp_code === row.dataset.corpCode);
      if (!r) return;
      const value = row.querySelector('[data-name="Personal match"]');
      if (!value) return;
      const identity = row.querySelector('[data-name="Company identity"]');
      const nameLine = identity && identity.children[0];
      if (!nameLine || row.querySelector('.tf-row-compare')) return;
      const on = isCompared(r);
      const b = e('button', 'tf-row-compare' + (on ? ' is-on' : ''), on ? '✓ 비교함' : '+ 비교');
      b.type = 'button';
      b.setAttribute('aria-pressed', String(on));
      b.setAttribute('aria-label', I().publicName(r) + (on ? ' 비교함에서 빼기' : ' 비교함에 담기'));
      // 회사 이름 영역이 클릭을 capture 단계에서 먼저 가로채(상세로 이동) 버튼 클릭이 묻혔다(2026-10-29 규진 피드백).
      // 바깥 행에서 capture로 먼저 받아 처리하고 이름 영역까지 가지 않게 막는다
      b._tfToggle = () => { if (on) removeCompare(r); else I().addCompare(r); };
      if (!row.dataset.tfCompareCapture) {
        row.dataset.tfCompareCapture = '1';
        row.addEventListener('click', ev => {
          const hit = ev.target.closest && ev.target.closest('.tf-row-compare');
          if (!hit) return;
          ev.preventDefault(); ev.stopImmediatePropagation();
          hit._tfToggle && hit._tfToggle();
        }, true);
        row.addEventListener('keydown', ev => { if (ev.target.closest && ev.target.closest('.tf-row-compare')) ev.stopPropagation(); }, true);
      }
      nameLine.classList.add('tf-name-line');
      nameLine.append(b);
    });
    // 왼쪽 점수표 카드: 순위 안내 아래에 비교함
    const side = I().find(root, 'My scorecard summary');
    if (side && !side.querySelector('.tf-compare')) {
      side.classList.add('tf-side');
      // 순위 안내 글 상자는 디자인 원본의 고정 높이라 아래가 비어 보인다: 내용만큼만
      [...side.children].filter(n => (n.dataset.name || '').startsWith('선택한 업종')).forEach(n => { n.style.height = 'auto'; n.style.minHeight = '0'; n.style.flex = '0 0 auto'; });
      side.style.justifyContent = 'flex-start';
      side.append(compareBox('light'));
    }
  }


  // 기업 상세: 점수 세부(회사 4축 또는 저축은행 4영역, 순위), 고용 세부, 최근 소식 2건
  // 2026-10-31 저축은행도 핀테크와 같은 길로 그린다. 회사·사업 칸만 저축은행 점수 순위와 영역 점수를 쓴다
  const AXES = [['axis_growth', '성장'], ['axis_profit', '수익'], ['axis_balance', '재무구조'], ['axis_cash', '현금']];
  const BANK_AXES = [['bank_area_profitability', '수익성'], ['bank_area_asset_quality', '자산건전성'], ['bank_area_capital', '자본'], ['bank_area_liquidity', '유동성']];
  const pct = v => (typeof v === 'number' && Number.isFinite(v)) ? (v * 100).toFixed(1) + '%' : null;
  function criterionRankText(card, index) {
    const key = ['company', 'employment', 'pay'][index], label = ['회사', '고용', '급여'][index];
    const rank = card[key + '_rank'], count = card[key + '_rank_n'], text = card[key + '_rank_text'];
    if (Number.isFinite(rank) && Number.isFinite(count) && count > 0) return label + ' 점수 순위 · 비교 가능한 ' + count + '곳 중 ' + rank + '위';
    if (text) return label + (String(text).includes('순위 제외') ? ' 점수 · ' : ' 점수 순위 · ') + text;
    return '';
  }
  function companyScoreBasis(card, bank) {
    const details = e('details', 'tf-company-basis');
    details.append(e('summary', '', bank ? '저축은행 점수 계산 근거' : '회사 점수 계산 근거'),
      e('p', 'tf-company-basis-note', bank ? '수익성·자산건전성·자본·유동성은 저축은행 점수를 이루는 영역 점수예요.' : '성장·수익·재무구조·현금은 회사 점수를 이루는 영역 점수예요.'));
    const axes = e('div', 'tf-axes');
    (bank ? BANK_AXES : AXES).forEach(([k, label]) => {
      const v = card[k], has = typeof v === 'number' && Number.isFinite(v), item = e('span', 'tf-axis' + (!has ? ' is-missing' : ''));
      const bar = e('i', 'tf-axis-bar'); bar.setAttribute('aria-hidden', 'true');
      if (has) { const fill = e('b'); fill.style.width = v + '%'; bar.append(fill); }
      item.append(e('em', '', label), bar, e('strong', '', !has ? '확인 안 됨' : v.toFixed(1)));
      item.title = label + ' ' + (!has ? '자료 없음' : v.toFixed(1) + (bank ? ' / 100 (영역 점수)' : ' / 100 (영역 점수, 50점 = 기준점)')); axes.append(item);
    });
    details.append(axes, e('p', 'tf-company-basis-note', bank ? '저축은행 점수는 수익성15 · 자산건전성40 · 자본30 · 유동성15 비중으로 같은 해 저축은행끼리 비교해요.' : '회사 점수는 7개 재무지표 점수를 고정 배점으로 합산해요. 원지표와 산식은 상세정보에서 확인할 수 있어요.'));
    return details;
  }
  function detail(root) {
    const report = I().current();
    if (!report) return;
    const c = report.card;
    root.querySelectorAll('.report-company-eyebrow').forEach(n => n.remove());
    const rows = [...root.querySelectorAll('.cp-detail-criterion')];
    const bank = report.kind === 'finance';
    // 회사 점수 세부: 4개 영역 E70 점수(50점 = 기준점)와 기준별 순위 (저축은행은 4개 영역 점수와 저축은행 점수 순위)
    rows.forEach((row, i) => {
      if (row.querySelector('.tf-extra') || i > 2) return;
      const extra = e('div', 'tf-extra');
      // 저축은행 회사·사업 칸은 저축은행 점수 순위 (company_rank 같은 필드가 없다)
      const rank = bank ? (i === 0 && c.bank_score_rank_text ? '회사 점수 순위 · ' + c.bank_score_rank_text : '') : criterionRankText(c, i);
      if (rank) extra.append(e('span', 'tf-rank', rank));
      if (i === 0) {
        // 저축은행은 영역 점수가 하나라도 있을 때만 근거를 붙인다
        if (!bank || BANK_AXES.some(([k]) => Number.isFinite(c[k]))) extra.append(companyScoreBasis(c, bank));
      }
      if (i === 1) {
        const bits = [];
        if (c.employment_regular_ratio != null) bits.push('정규직 비율 ' + pct(c.employment_regular_ratio));
        if (c.nps_show_new_rate_12m != null) bits.push('국민연금 신규 취득률 ' + pct(c.nps_show_new_rate_12m));
        if (c.nps_show_net_growth_12m != null) bits.push('12개월 가입자 증감 ' + (c.nps_show_net_growth_12m >= 0 ? '+' : '') + pct(c.nps_show_net_growth_12m));
        if (bits.length) extra.append(e('span', 'tf-facts', bits.join(' · ')));
        if (c.nps_display_note) extra.append(e('span', 'tf-facts tf-note', c.nps_display_note));
        if (c.employment_parts_note) extra.append(e('span', 'tf-facts tf-note', c.employment_parts_note));
        if (c.avg_tenure_note) extra.append(e('span', 'tf-facts tf-note', c.avg_tenure_note));
      }
      if (extra.childNodes.length) row.append(extra);
    });
    // 오른쪽 카드 아래: 이 기업 최근 소식 2건 (뉴스 탭과 같은 자료)
    const action = I().find(root, 'Report actions');
    if (action && !action.querySelector('.tf-news')) {
      const news = window.COMPICKNews;
      const got = news && news.related(report.kind + ':' + c.corp_code);
      // 11/04: 뉴스가 늦게 와도 화면 전체를 다시 그리지 않고 이 칸만 채운다(들어갈 때 깜박임)
      if (!got) { detailNewsWaiting = { action, report, c }; news && news.ensure && news.ensure(); return; }
      detailNewsWaiting = null;
      action.append(detailNewsBox(report, c, got));
    }
  }

  let detailNewsWaiting = null;
  window.COMPICKDetailNews = {
    fill() {
      const wait = detailNewsWaiting;
      if (!wait || !wait.action.isConnected) return false;
      const got = window.COMPICKNews?.related(wait.report.kind + ':' + wait.c.corp_code);
      if (!got) return false;
      detailNewsWaiting = null;
      wait.action.append(detailNewsBox(wait.report, wait.c, got));
      return true;
    },
  };
  function detailNewsBox(report, c, got) {
      const box = e('section', 'tf-news');
      box.append(e('strong', 'tf-news-title', '최근 소식'));
      const items = got.items.slice(0, 2);
      if (!items.length) box.append(e('p', 'tf-news-empty', '최근 30일 동안 제목에 이 기업이 나온 기사가 없어요.'));
      items.forEach(a => {
        const link = document.createElement('a');
        link.className = 'tf-news-link'; link.textContent = a.title; link.target = '_blank'; link.rel = 'noopener noreferrer';
        try { const u = new URL(a.url); if (['https:', 'http:'].includes(u.protocol)) link.href = u.href; } catch (err) { /* 잘못된 주소는 링크 없이 글자만 */ }
        const item = e('div', 'tf-news-item'); item.append(link, e('small', '', a.source + ' · ' + new Date(a.published_at).toLocaleDateString('ko-KR', { month: 'numeric', day: 'numeric' })));
        box.append(item);
      });
      const more = I().button('뉴스 더 보기 →', () => { I().state().rssCompany = report.kind + ':' + c.corp_code; I().navigate('430:96275'); });
      more.classList.add('tf-news-more');
      box.append(more);
      return box;
  }

  // 어절 줄바꿈 마무리 (2026-10-29 승연: 단어 중간에서 끊지 말 것)
  // 1) 괄호 앞뒤는 브라우저가 줄을 나눌 수 있어 '수익(89)', '순위(0~100)예요'가 갈라진다: 보이지 않는 단어 이음표(U+2060)를 넣는다
  const WJ = '\u2060';
  function glueParens(scope) {
    const walker = document.createTreeWalker(scope, NodeFilter.SHOW_TEXT);
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      // 사용자가 쓴 글·댓글·닉네임에는 보이지 않는 문자를 넣지 않는다(복사하면 같이 붙는다, 2026-10-30 테스터 A)
      if (n.parentElement && n.parentElement.closest('.lv-card-title,.lv-detail-title,.lv-body,.lv-preview,.lv-comment-body,.lv-company,.lv-nick,.lv-notes-item,input,textarea,[contenteditable]')) continue;
      const v = n.nodeValue;
      if (v.indexOf('(') < 0 && v.indexOf(')') < 0 && v.indexOf('%') < 0) continue;
      // '58.82%예요'처럼 % 뒤에 붙은 조사도 떨어지지 않게 묶는다 (2026-10-30 퀴즈 창)
      const next = v.replace(/([^\s\u2060])\(/g, '$1' + WJ + '(').replace(/\)([^\s\u2060.,!?·…])/g, ')' + WJ + '$1').replace(/%([가-힣])/g, '%' + WJ + '$1');
      if (next !== v) n.nodeValue = next;
    }
  }
  // 2) 기업 상세 머리의 회사 이름: 칸보다 길면 글자를 줄여 한 줄에 맞춘다
  function fitNames(scope) {
    scope.querySelectorAll('.report-company-name').forEach(el => {
      el.style.whiteSpace = 'nowrap';
      el.style.fontSize = '';
      let size = parseFloat(getComputedStyle(el).fontSize) || 40;
      const box = el.parentElement;
      while (size > 18 && el.scrollWidth > (box ? box.clientWidth : el.clientWidth) + 1) { size -= 2; el.style.fontSize = size + 'px'; }
    });
  }
  let wbQueued = false;
  new MutationObserver(() => {
    if (wbQueued) return;
    wbQueued = true;
    requestAnimationFrame(() => { wbQueued = false; const app = document.getElementById('app'); if (app) { glueParens(app); fitNames(app); } document.querySelectorAll('dialog[open]').forEach(glueParens); });
  }).observe(document.documentElement, {childList: true, subtree: true, characterData: true});
  window.addEventListener('resize', () => { const app = document.getElementById('app'); if (app) fitNames(app); });

  const IMPORTANCE_MAX = 5;
  function install() {
    const data = window.COMPICKData;
    if (!data || data.__tfWrapped) return !!data;
    const base = data.enhance;
    data.enhance = function (root, screen, ctx) {
      base.call(this, root, screen, ctx);
      try {
        const n = screen.n;
        if (n.includes('개인 점수표')) scorecard(root);
        else if (n.includes('기업 탐색')) explorer(root);
        else if (n.includes('기업 보고서')) {
          detail(root);
          // 근무지 주소가 DB에 없는 저축은행만 출퇴근 문구를 바꾼다. 카드 문구를 상세 창과 맞춘다 (2026-10-30 테스터 A)
          // 2026-10-31 은행에도 근무지 주소가 들어와 출퇴근을 계산한다: 주소가 없는 은행에만 남긴다
          const cur = I().current && I().current();
          const noAddress = () => { try { return window.COMPICKCommute?.details?.(cur)?.address === 'DB에 주소 없음'; } catch (err) { return false; } };
          // 다른 문구 치환(design-polish.js)이 나중에 덮어쓰므로 그려진 뒤에 한 번 더 맞춘다
          const fixBank = () => root.querySelectorAll('p, span, div').forEach(node => { if (!node.children.length && node.textContent.trim() === '출발지를 넣으면 계산돼요.') node.textContent = '근무지 주소가 없어 출퇴근은 계산하지 않아요.'; });
          if (cur && cur.kind === 'finance' && noAddress()) { fixBank(); requestAnimationFrame(fixBank); setTimeout(fixBank, 300); }
        }
        const step = n.match(/ · 내 기준 ([1-4]) · /);
        // 2026-10-29 디자이너 리뷰: 중요도 막대가 디자인 원본 폭(57%)에 고정돼 있었다. 고른 중요도(0~5)만큼 채운다
        if (step) root.querySelectorAll('[data-name="Weight bar"]').forEach(bar => {
          const v = Number(I().weights()[step[1] - 1]) || 0; bar.style.width = Math.min(100, v / IMPORTANCE_MAX * 100) + '%';
          // 2026-10-30 테스터 A: 단계 진행 막대로 오해했다. 고른 중요도를 막대 옆에 글로 적는다
          const track = bar.parentElement; if (!track) return;
          let cap = track.parentElement.querySelector('.tf-weight-cap');
          if (!cap) { cap = e('p', 'tf-weight-cap'); track.after(cap); }
          cap.textContent = '고른 중요도 ' + v + ' / ' + IMPORTANCE_MAX;
        });
        // 2026-10-30 테스터 A: 네 기준을 모두 0으로 두고 '내 점수표 보기'를 누르면 아무 반응이 없었다. 이유를 알려 준다
        if (step && step[1] === '4') {
          const go = [...root.querySelectorAll('[data-name="내 점수표 보기 →"]')][0];
          if (go && !go.dataset.tfZeroGuard) {
            go.dataset.tfZeroGuard = '1';
            go.addEventListener('click', ev => {
              if (I().weights().slice(0, 4).some(v => Number(v) > 0)) return;
              ev.preventDefault(); ev.stopImmediatePropagation();
              let note = root.querySelector('.tf-zero-note');
              if (!note) { note = e('p', 'tf-zero-note', '점수를 내려면 네 기준 중 하나 이상을 중요도 1 이상으로 골라 주세요.'); note.setAttribute('role', 'alert'); go.parentElement.after(note); }
            }, true);
          }
        }
      } catch (err) { console.warn('[team-fixes-1029]', err); }
    };
    data.__tfWrapped = true;
    return true;
  }
  if (!install()) document.addEventListener('DOMContentLoaded', install);
})();
