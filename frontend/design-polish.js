/* 2026-10-29 빈 공간 활용 (UI 디자이너 리뷰 별도 제안 1~3, 승연 승인)
   - 내 점수표: 어두운 카드 가운데 빈 곳에 비교함(0/2)과 관심기업 수
   - 기업 상세: 머리 카드 가운데 빈 곳에 기준별 점수 칩 4개
   - 홈: 3단계 카드를 누르면 그 단계 화면으로 이동
   data-bridge.js·feedback-v1.js가 만든 화면에 덧붙이기만 한다. 점수 계산과 문구 규칙은 바꾸지 않는다. */
(() => {
  const I = () => window.COMPICKDataInternals;
  const F = () => window.COMPICKFeedback;
  const e = (tag, cls, text) => I().el(tag, cls, text);
  const fmt = v => (typeof v === 'number' && Number.isFinite(v)) ? v.toFixed(1) + '점' : '점수 없음';

  function findReport(kind, code) {
    return (I().reports(kind) || []).find(r => r.card.corp_code === code) || null;
  }

  // 내 점수표: 비교함 상태
  function compareStatus(root) {
    const card = root.querySelector('.fb-action-card');
    if (!card || card.querySelector('.dp-compare-status')) return;
    const picked = (I().state().dbCompare || []).map(x => findReport(x.kind, x.code)).filter(Boolean).slice(0, 2);
    const favorites = (I().state().rssFavorites || []).length;
    const box = e('section', 'dp-compare-status');
    box.setAttribute('aria-label', '비교함 상태');
    const head = e('div', 'dp-compare-head');
    head.append(e('strong', '', '비교함 ' + picked.length + '/2'), e('span', '', '관심기업 ' + favorites + '곳'));
    box.append(head);
    const favNames = (I().state().rssFavorites || []).map(k => { const [kind, code] = String(k).split(':'); return findReport(kind, code); })
      .filter(Boolean).map(r => I().publicName(r));
    if (favNames.length) {
      const fav = e('p', 'dp-fav-list', '관심기업: ' + favNames.slice(0, 3).join(', ') + (favNames.length > 3 ? ' 외 ' + (favNames.length - 3) + '곳' : ''));
      fav.title = favNames.join(', ');
      box.append(fav);
    }
    for (let i = 0; i < 2; i++) {
      const r = picked[i];
      const slot = e('div', 'dp-compare-slot' + (r ? '' : ' is-empty'));
      if (r) {
        // 2026-10-31 저축은행도 내 점수로 보인다
        const p = I().personal(r);
        slot.append(e('span', 'dp-slot-name', I().publicName(r)), e('span', 'dp-slot-score', fmt(p && p.score)));
      } else {
        slot.append(e('span', 'dp-slot-name', '빈 자리 ' + (i + 1)), e('span', 'dp-slot-score', '기업 탐색에서 담기'));
      }
      box.append(slot);
    }
    if (picked.length === 2) {
      const go = I().button('비교 결과 보기 →', () => I().navigate('92:4558'));
      go.classList.add('dp-compare-go');
      box.append(go);
    } else {
      box.append(e('p', 'dp-compare-hint', '기업 상세에서 「비교에 담기」를 누르면 여기에 쌓여요.'));
    }
    const firstButton = card.querySelector('button');
    card.insertBefore(box, firstButton || null);
  }

  // 내 점수표: 중요도를 이 화면에서 바로 고친다 (2026-10-29 승연: 기준 화면으로 돌아갈 필요 없이)
  const CATEGORIES = ['회사·사업 현황', '고용 안정·채용 조건', '급여·복리후생', '근무지·출퇴근', '조직문화·구성원', '근무 조건·워라밸', '직무·성장 기회'];
  function setImportance(index, value) {
    const api = window.COMPICK;
    const w = CATEGORIES.map(n => Number(api.named('입력값/' + n) || 0));
    w[index] = value;
    if (!w.slice(0, 4).some(Boolean)) return;  // 네 기준이 모두 0이면 점수를 낼 수 없다
    api.setImportanceWeights(w);
    api.calculate();
    api.save();
    api.render();
  }
  function importanceEditors(root) {
    const scored = I().find(root, 'Scored criteria');
    if (!scored) return;
    const importance = I().weights(), total = importance.reduce((x, y) => x + y, 0);
    scored.querySelectorAll('[data-name^="Quantitative criterion "]').forEach(row => {
      const i = Number(row.dataset.name.slice(-1));
      if (!(i >= 0 && i < 4) || row.querySelector('.dp-imp')) return;
      const value = row.querySelector('[data-name="Criterion value"]');
      const pct = value && value.lastElementChild !== value.firstElementChild ? value.lastElementChild : null;
      if (!pct) return;
      const group = e('div', 'dp-imp');
      group.setAttribute('role', 'radiogroup');
      group.setAttribute('aria-label', ['회사 및 사업 현황', '고용 안정 및 채용 조건', '급여 및 복리후생', '근무지 및 출퇴근'][i] + ' 중요도');
      const onlyOne = importance.slice(0, 4).filter(Boolean).length === 1 && importance[i] > 0;
      for (let v = 0; v <= 5; v++) {
        const b = e('button', 'dp-imp-btn', String(v));
        b.type = 'button';
        b.setAttribute('role', 'radio');
        b.setAttribute('aria-checked', String(importance[i] === v));
        b.title = '중요도 ' + v + (v === 0 ? ' (점수에서 빼기)' : '');
        b.setAttribute('aria-label', ['회사 및 사업 현황', '고용 안정 및 채용 조건', '급여 및 복리후생', '근무지 및 출퇴근'][i] + ' 중요도 ' + v);
        if (v === 0 && onlyOne) { b.disabled = true; b.title = '기준을 하나는 남겨야 해요'; }
        b.addEventListener('click', ev => { ev.stopPropagation(); if (importance[i] !== v) setImportance(i, v); });
        group.append(b);
      }
      pct.replaceChildren(group);  // 비중 %는 뺐다 (2026-10-29 팀 피드백: 0~5 버튼만으로 충분)
      pct.classList.add('dp-imp-cell');
    });
    // 같은 일을 하는 버튼(중요도 다시 고르기)은 뺀다
    root.querySelectorAll('.fb-action-card button').forEach(b => { if (b.textContent.trim() === '중요도 다시 고르기') b.remove(); });
  }

  // 기업 상세: 머리 카드에 기준별 점수 칩
  function reportChips(root) {
    const identity = I().find(root, 'Report identity');
    if (!identity || identity.querySelector('.dp-report-chips')) return;
    const report = I().current();
    if (!report || !F() || !F().chips) return;  // 2026-10-31 저축은행도 칩을 보인다
    const p = I().personal(report);
    const wrap = e('div', 'dp-report-chips');
    wrap.append(F().chips(report, p, I().weights()));
    const overall = I().find(identity, 'Overall match');
    identity.insertBefore(wrap, overall || null);
  }

  // 홈: 3단계 카드 이동
  const STEP_TARGETS = { '내 기준을 정하고': () => '92:3173', '맞는 기업을 찾고': () => '90:337',
    '근거까지 확인해요': () => (I().state().dbSelected ? '92:3712' : '90:337') };
  // 홈 애니메이션이 카드를 다시 그려도 유지되도록: 클릭·키보드는 문서에서 위임, 표시는 카드가 나타날 때마다 붙인다
  const STEP_SELECTOR = '[data-name="Three steps"] > .ui-card';
  function decorateSteps(scope) {
    scope.querySelectorAll(STEP_SELECTOR).forEach(card => {
      if (!STEP_TARGETS[card.dataset.name] || card.dataset.dpLink) return;
      card.dataset.dpLink = '1';
      card.classList.add('dp-step-link');
      card.setAttribute('role', 'link');
      card.tabIndex = 0;
      card.setAttribute('aria-label', card.dataset.name + ' 화면으로 이동');
      card.append(e('span', 'dp-step-arrow', '→'));
    });
  }
  function stepTarget(ev) {
    const card = ev.target.closest && ev.target.closest(STEP_SELECTOR);
    return card && STEP_TARGETS[card.dataset.name] ? STEP_TARGETS[card.dataset.name]() : null;
  }
  document.addEventListener('click', ev => { const t = stepTarget(ev); if (t) I().navigate(t); });
  document.addEventListener('keydown', ev => {
    if (ev.key !== 'Enter' && ev.key !== ' ') return;
    const t = stepTarget(ev); if (t) { ev.preventDefault(); I().navigate(t); }
  });
  new MutationObserver(() => decorateSteps(document)).observe(document.documentElement, {childList: true, subtree: true});
  function homeSteps(root) { decorateSteps(root); }

  // 문구 정리 (2026-10-29 승연). 수치 해석과 자료 범위 안내를 유지하고 다시 그릴 때마다 적용한다.
  const FOOTER = '기업 자료는 DART·저축은행중앙회 공시, 뉴스는 Google 뉴스 검색';
  const COPY = new Map([
    // 공통 꼬리말 (뉴스 화면의 '가상 예시, RSS 미연결'은 사실과 달라 바로잡음)
    ['기업과 재무는 공시 DB, 뉴스는 RSS, 커뮤니티는 회원 글', FOOTER],
    ['모든 뉴스와 매체는 화면 검토용 가상 예시입니다. RSS 미연결.', FOOTER],
    // 홈
    ['내가 중요하게 보는 기준으로 관심 기업을 비교해요.', '공시 재무, 고용, 급여, 출퇴근을 내 기준으로 비교해요.'],
    ['4가지 중요도를 순서대로 선택', '중요도 4가지 고르기'],
    ['내 점수표로 정렬, 검색, 비교', '내 점수 순으로 보고 비교함에 담기'],
    ['선택 기업의 지표와 질문을 한눈에', '공시 숫자와 출처까지 확인'],
    // 내 기준 4 (출퇴근)
    ['대중교통 API는 출발 시각을 지정할 수 없어 평균 소요시간으로 계산합니다.', '대중교통은 출발 시각을 고를 수 없어요.'],
    ['대중교통 API는 출발 시각을 지정할 수 없어 시간 미반영으로 표시합니다.', '대중교통은 출발 시각을 고를 수 없어요.'],
    ['선택한 출발 시각의 예상 교통상황으로 계산합니다.', '출발 시각의 예상 교통량으로 계산해요.'],
    ['거주지와 계산 결과는 이 브라우저에 저장되어 새로고침 후에도 유지됩니다.', '이 브라우저에 저장돼요.'],
    ['로그인하면 출발지를 저장해 두고 다음부터 바로 쓸 수 있어요.', '로그인하면 출발지를 저장해 둘 수 있어요.'],
    ['목록에서 정확한 주소를 선택해 주세요.', '목록에서 골라 주세요.'],
    // 내 점수표
    ['기업 탐색에서 하트로 두 회사를 담으면 내 기준 점수로 어느 쪽이 나은지 한 문장으로 알려 드려요.', '두 회사를 비교함에 담으면 어느 쪽이 내 기준에 맞는지 바로 보여 드려요.'],
    ['기업 상세에서 「비교에 담기」를 누르면 여기에 쌓여요.', '기업 상세에서 「비교에 담기」를 누르세요.'],
    ['내 적합도 = 기준별 점수를 내 중요도 비중으로 평균한 값', '적합도 = 기준별 점수를 내 중요도로 가중평균'],
    ['기준별 점수는 같은 업종 안 순위(0~100)예요. 오른쪽 총점은 이 점수들을 내 중요도로 평균한 값이에요.', '고용·급여 점수는 핀테크 34곳 안 위치(0~100)예요.'],
    ['출퇴근을 아직 입력하지 않아 나머지 기준으로만 계산했어요. 거주지를 넣으면 출퇴근 점수까지 반영돼요.', '출퇴근은 빼고 계산했어요. 출발지를 넣으면 반영돼요.'],
    ['거주지를 입력하면 출퇴근 점수도 반영합니다.', '출발지를 넣으면 출퇴근 점수도 반영돼요.'],
    ['대중교통 / 출발 시각 미반영', '대중교통'],
    // 기업 탐색·관심기업
    ['회사 및 사업, 고용, 급여와 출퇴근으로 계산해요. 미확인 항목은 제외하고 비중을 다시 나눠요. 일부 자료만 있으면 참고 점수로 표시해요.', '자료가 없는 기준은 빼고 남은 비중으로 계산해요.'],
    ['저장한 관심기업만 보여드려요. 뉴스 탭에서도 같은 관심기업의 소식을 확인할 수 있어요.', '하트를 누른 기업이에요. 뉴스 탭에서 이 기업들 소식만 따로 볼 수 있어요.'],
    ['선택한 기업 목록에 저장된 관심기업이 없습니다. 하트를 눌러 관심기업을 등록해 주세요.', '아직 관심기업이 없어요. 기업 탐색에서 하트를 눌러 보세요.'],
    // 비교
    ['점수는 같은 업종 안의 상대 위치예요. 좋은 회사 판정이나 입사 추천이 아니에요.', '회사·고용·급여 점수는 핀테크 34곳 안의 위치예요.'],
    // 기업 상세
    ['보고서를 미리보고, 화면 상단에서 PDF 파일로 저장하세요.', '미리 보고 PDF로 저장할 수 있어요.'],
    ['거주지 주소를 선택해 주세요.', '출발지를 넣으면 계산돼요.'],
    ['경고 없음은 안전 확인을 뜻하지 않습니다.', '경고는 수집된 공시 자료와 설정된 기준에 한해 표시돼요.'],
    // 뉴스
    ['등록된 기업의 최신 소식을 언론사 RSS에서 모아 보여드려요.', '언론사 RSS에서 기업 소식을 모았어요.'],
    ['제목, RSS 소개에 기업명이 명시된 기사만 연결합니다. 저축은행은 은행 전체 이름으로 구분합니다.', '제목이나 요약에 기업명이 들어간 기사만 보여요.'],
    ['회사 이름으로 자동 수집한 기사예요. 회사가 기사의 중심이 아닐 수도 있어요.', '기업명으로 자동 분류해서 관련 없는 기사가 섞일 수 있어요.'],
    // 커뮤니티
    ['질문부터 면접 후기까지, 다음 선택의 힌트를 나눠요.', '질문, 면접 후기, 스터디 모집을 올려요.'],
    ['면접이 겹쳤을 때의 고민부터 후기까지, 서로의 경험을 나눠요.', '질문, 면접 후기, 스터디 모집을 올려요.'],
  ]);
  // 다른 문장과 한 덩어리로 들어 있는 문구는 부분만 바꾼다
  const COPY_SUB = [
    ['기업과 재무는 공시 DB, 뉴스는 RSS, 커뮤니티는 회원 글', FOOTER],
    ['모든 뉴스와 매체는 화면 검토용 가상 예시입니다. RSS 미연결.', FOOTER],
    ['경고 없음은 안전 확인을 뜻하지 않습니다.', '경고는 수집된 공시 자료와 설정된 기준에 한해 표시돼요.'],
    ['직원 평균급여는 신입 초봉이 아닙니다.', '직원 평균급여는 신입 초봉이 아니에요.'],
  ];
  const COPY_RE = [
    [/^(.+?) 기업을 비교에 담았습니다\. 다른 기업을 하나 더 담으면 비교 화면으로 이동합니다\.$/, '비교함에 담았어요. 한 곳을 더 담으면 비교 화면이 열려요.'],
  ];
  // 화면 제목을 다시 풀어 쓴 부제, 영어 소제목, 진행 숫자, 같은 말 반복은 지운다
  const REMOVE = new Set(['SET YOUR CRITERIA', 'MY SCORECARD', 'COMPANY EXPLORER', 'YOUR COMPARISON', 'COMPICK NEWS, RSS', 'COMMUNITY',
    '내 기준으로 찾는 기업, COMPICK', '4가지 기준의 중요도를 골라 주세요.', '내 점수에 들어가는 기준',
    '선택한 중요도를 바탕으로 개인 점수표를 만들었어요.', '개인 점수표와 실제 공시 자료를 함께 확인하세요.',
    '내 기준 점수로 먼저 보고, 아래에서 공시값을 확인하세요.', '입력한 위치와 기업 주소로 카카오 길찾기를 조회합니다.',
    '검색 시 입력한 위치와 기업 주소로 카카오 길찾기를 조회합니다.', '주소나 장소를 입력하면 관련 주소 목록이 표시됩니다.',
    '거주지 미입력: 출퇴근 점수 제외', '기업별 출퇴근 시간을 계산합니다.', '편도 30분 이하 100점 / 60분 50점 / 90분 이상 0점',
    '최신순, 10분 캐시, RSS 제공 범위 내 기사', '서로의 경험을 존중하며 이야기해요.', '경험은 참고하고, 사실은 확인해요.']);
  const REMOVE_RE = [/^출퇴근 계산 중 \d+ \/ \d+곳$/, /^조회 \d+ \/ \d+곳, 점수 반영 \d+곳$/, /^전체 0곳 중 0~0위/];
  const norm = t => t.replace(/\s+/g, ' ').trim();
  function polishExplorerFooter(scope) {
    scope.querySelectorAll('.cp-list-count').forEach(node => {
      // 원래 목록이 산정한 범위를 재사용해 마지막 쪽과 검색·관심기업도 맞춘다.
      const match = norm(node.textContent).match(/^전체 (\d+)곳 중 (\d+)~(\d+)위/);
      if (!match) return;
      const [, total, start, end] = match;
      // 결과가 없으면 목록의 빈 안내 문구 하나만 남긴다 (같은 뜻 두 줄 방지)
      if (!Number(total) && scope.querySelector('.cp-list-empty')) { node.textContent = ''; node.style.display = 'none'; return; }
      // 2026-10-30 테스터 A: 검색 결과 1곳이면 '1곳 중 1~1위'로 어색했다
      let next = !Number(total) ? '표시할 기업이 없어요.' : total === '1' ? '검색 결과 1곳' : start === end ? total + '곳 중 ' + start + '위' : total + '곳 중 ' + start + '~' + end + '위';
      const state = I().state();
      // 2026-10-31 저축은행도 내 점수 순위라 핀테크와 같은 모양('저축은행 79곳 중 1~4위')으로 보인다
      if (state.dbExplorerKind === 'finance') next = Number(total) ? '저축은행 ' + next : '저축은행 0곳'; else if (state.dbExplorerKind === 'all' && Number(total)) {
        next += ' · 핀테크·저축은행 함께';  // 2026-11-01: '전체'는 두 분류를 함께 보여 준다
      }
      if (node.textContent !== next) node.textContent = next;
    });
  }
  function polishCopy(scope) {
    polishExplorerFooter(scope);
    const walker = document.createTreeWalker(scope, NodeFilter.SHOW_TEXT);
    const drop = [];
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      const t = norm(n.nodeValue);
      if (!t) continue;
      if (REMOVE.has(t) || REMOVE_RE.some(r => r.test(t))) { drop.push(n); continue; }
      let next = COPY.get(t);
      if (next === undefined) for (const [r, v] of COPY_RE) if (r.test(t)) { next = v; break; }
      if (next === undefined) {
        let v = n.nodeValue;
        for (const [from, to] of COPY_SUB) if (v.includes(from)) v = v.split(from).join(to);
        if (v !== n.nodeValue) next = v;
      }
      if (next !== undefined && next !== n.nodeValue) n.nodeValue = next;
    }
    drop.forEach(n => {
      const t = norm(n.nodeValue);
      let el = n.parentElement;
      if (!el || norm(el.textContent) !== t || el.matches('button,a,input,label')) { n.nodeValue = ''; return; }
      // 글자만 지우면 배경 있는 빈 상자(칩)가 남으므로, 같은 글자만 가진 바깥 상자까지 숨긴다
      while (el.parentElement && el.parentElement.id !== 'app' && norm(el.parentElement.textContent) === t) el = el.parentElement;
      el.style.display = 'none';
    });
    // 출발지를 넣었으면 'TOP 3: 출퇴근은 빼고 계산' 안내는 필요 없다
    if (scope.querySelector && scope.querySelector('.cm-summary-origin .cm-location-pin')) scope.querySelectorAll('.cp-score-results .fb-banner').forEach(b => b.remove());
  }
  let copyQueued = false;
  new MutationObserver(() => {
    if (copyQueued) return;
    copyQueued = true;
    requestAnimationFrame(() => { copyQueued = false; const app = document.getElementById('app'); if (app) polishCopy(app); });
  }).observe(document.documentElement, {childList: true, subtree: true, characterData: true});

  function install() {
    const data = window.COMPICKData;
    if (!data || data.__dpWrapped) return !!data;
    const base = data.enhance;
    data.enhance = function (root, screen, ctx) {
      base.call(this, root, screen, ctx);
      try {
        const n = screen.n;
        if (n.includes('개인 점수표')) { compareStatus(root); importanceEditors(root); }
        else if (n.includes('기업 보고서')) reportChips(root);
        else if (/ · 홈$/.test(n)) homeSteps(root);
      } catch (err) { console.warn('[design-polish]', err); }
    };
    data.__dpWrapped = true;
    return true;
  }
  if (!install()) document.addEventListener('DOMContentLoaded', install);
})();
