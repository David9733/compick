/* 2026-10-29 기업 비교 표 행 이름 용어 툴팁.
   - 문장은 새로 짓지 않는다. 기업 보고서 부록 용어(company_report/v2.py GLOSSARY)의 문장을 그대로 쓰고,
     부록에 없는 용어만 DB 설명(work/db/DB_컬럼설명_20261027.md, app_metrics.help, meta.nps_note)을 쓴다.
   - 판단 단어(좋은·나쁜·안전·위험·추천)와 '퇴사율'이 든 문장은 뺐다. 예외: '위험가중자산'은 BIS 공시 항목 이름이라 남겼다.
   - 정의가 없는 행(매출액, 영업이익, 당기순이익, 총계 금액 등)에는 툴팁을 달지 않는다.
   - data-bridge.js·feedback-v1.js가 표를 만든 뒤에 덧붙이기만 한다. 행 이름 글자는 바꾸지 않는다.
   검사: tests/test_compare_glossary.py가 아래 GLOSSARY 블록을 읽어 출처 문장과 금지어를 확인한다. */
(() => {
  /*GLOSSARY-START*/
  const GLOSSARY = [
    {"labels": ["영업이익률"], "source": "report:영업이익률", "text": "매출 중 본업에서 남긴 이익의 비율이에요. 영업이익 ÷ 매출액."},
    {"labels": ["부채비율"], "source": "report:부채비율", "text": "자본 대비 부채의 크기예요. 부채총계 ÷ 자본총계. 업종마다 보통 수준이 달라요."},
    {"labels": ["유동비율"], "source": "report:유동비율", "text": "1년 안에 갚을 빚(유동부채) 대비 1년 안에 현금화할 수 있는 자산(유동자산)의 비율이에요. 100% 미만이면 단기 지급 여력을 따로 확인해 봐야 해요."},
    {"labels": ["자기자본비율"], "source": "report:자기자본비율", "text": "전체 자산 중 갚을 필요가 없는 자기 돈(자본)의 비중이에요. 자본총계 ÷ 자산총계."},
    {"labels": ["자기자본비율(정산금 제외 참고)"], "source": "db:app_metrics.help", "text": "자본총계 ÷ (자산총계 − 고객 정산금). 주석으로 정산금이 확인된 결제사만, 점수 아님"},
    {"labels": ["영업활동현금흐름"], "source": "report:영업활동현금흐름", "text": "본업으로 실제 들어오고 나간 현금의 합이에요. 장부상 이익과 다를 수 있어요."},
    {"labels": ["현금창출력"], "source": "report:현금창출력", "text": "영업활동현금흐름 ÷ 평균자산. 이자 지급을 영업활동에 넣어 공시한 회사는 그 이자를 다시 더해 회사마다 기준을 맞춰요."},
    {"labels": ["매출액증가율"], "source": "report:매출액증가율", "text": "올해 매출이 작년보다 몇 % 늘었는지 보여 줘요. (올해 매출 ÷ 작년 매출) − 1."},
    {"labels": ["총자산증가율"], "source": "report:총자산증가율", "text": "회사가 가진 자산 전체가 1년 동안 몇 % 늘었는지예요."},
    {"labels": ["ROA", "총자산이익율", "총자산이익률"], "source": "report:ROA", "text": "총자산이익률. 가진 자산으로 1년에 이익을 얼마나 냈는지 보여 줘요. 당기순이익 ÷ (평균)총자산."},
    {"labels": ["ROE", "자기자본이익율", "자기자본이익률"], "source": "report:ROE", "text": "자기자본이익률. 주주 돈(자기자본)으로 이익을 얼마나 냈는지예요. 당기순이익 ÷ 자기자본."},
    {"labels": ["위험가중자산에 대한 자기자본비율(BIS기준)", "BIS 자기자본비율", "BIS비율", "BIS 비율"], "source": "report:BIS 자기자본비율", "text": "위험가중자산 대비 자기자본 비율이에요. 손실이 나도 버틸 자본이 충분한지 보는 건전성 지표예요."},
    {"labels": ["고정이하여신비율"], "source": "report:고정이하여신비율", "text": "전체 대출 중 고정·회수의문·추정손실로 분류된 부실 대출의 비율이에요."},
    {"labels": ["유동성비율"], "source": "report:유동성비율(저축은행)", "text": "만기 3개월 이내 유동성부채 대비 유동성자산의 비율이에요. 예금 인출 등에 바로 대응할 수 있는지 봐요."},
    {"labels": ["예대율"], "source": "report:예대율", "text": "받은 예금 대비 내준 대출의 비율이에요."},
    {"labels": ["소액신용대출 금액"], "source": "report:소액신용대출", "text": "저축은행이 담보 없이 내주는 소액(300만원 이하) 신용대출이에요."},
    {"labels": ["소액신용대출연체비율"], "source": "report:소액신용대출 연체비율", "text": "담보 없이 300만원 이하로 내준 소액 신용대출 가운데 제때 갚지 못한 대출의 비중이에요."},
    {"labels": ["국민연금 상실률", "국민연금 12개월 상실률", "12개월 상실률"], "source": "report:국민연금 상실률 + db:meta.nps_note", "text": "12개월 동안 국민연금 가입 자격을 잃은 인원을 평균 가입자 수로 나눈 값이에요. 국민연금 상실자는 퇴사자가 아님(납부예외 포함, 1개월 시차)."},
    {"labels": ["국민연금 취득률"], "source": "report:국민연금 취득률", "text": "12개월 동안 새로 가입 자격을 얻은 인원을 평균 가입자 수로 나눈 값이에요. 입사자 수와 정확히 같지는 않아요."},
    {"labels": ["정규직 비율"], "source": "db:DB_컬럼설명_20261027.md employment", "text": "정규직 비율 = 1 − 기간제 ÷ 전체 직원(기간제를 모르면 정규직 ÷ 전체)."}
  ];
  /*GLOSSARY-END*/

  const clean = s => String(s || '').replace(/[​-‍⁠﻿]/g, '').replace(/\s+/g, ' ').trim();
  const BY_LABEL = new Map();
  GLOSSARY.forEach(g => g.labels.forEach(l => BY_LABEL.set(clean(l), g.text)));
  let seq = 0, openTip = null;

  function close() {
    if (!openTip) return;
    openTip.tip.hidden = true;
    openTip.button.classList.remove('is-open');
    openTip = null;
  }

  // 툴팁은 position:fixed다. 화면 루트에 transform이 있으면 그 상자가 기준이 되므로, (0,0)에 놓고 잰 차이만큼 보정한다.
  function place(button, tip) {
    tip.style.left = '0px'; tip.style.top = '0px';
    // 2026-10-30: 화면을 scale()로 줄였을 때도 맞도록 배율(s)까지 보정한다(이동만 보정해서 툴팁이 엉뚱한 곳에 떴다)
    const origin = tip.getBoundingClientRect(), b = button.getBoundingClientRect();
    const s = origin.width / (tip.offsetWidth || origin.width || 1) || 1;
    const gap = 6, margin = 8, w = origin.width, h = origin.height;
    let left = Math.min(Math.max(margin, b.left), window.innerWidth - w - margin);
    let top = b.bottom + gap;
    if (top + h > window.innerHeight - margin) top = Math.max(margin, b.top - gap - h);
    tip.style.left = (left - origin.left) / s + 'px';
    tip.style.top = (top - origin.top) / s + 'px';
  }

  function open(button, tip, pinned) {
    if (openTip && openTip.tip !== tip) close();
    tip.hidden = false;
    button.classList.add('is-open');
    place(button, tip);
    openTip = { button, tip, pinned: !!pinned };
  }

  function decorate(th) {
    if (th.querySelector('.cg-term')) return;
    const textNodes = [];
    for (const n of th.childNodes) { if (n.nodeType !== Node.TEXT_NODE) break; textNodes.push(n); }
    const label = textNodes.map(n => n.nodeValue).join('');
    const text = BY_LABEL.get(clean(label));
    if (!text) return;
    const id = 'cg-tip-' + (++seq);
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'cg-term';
    button.setAttribute('aria-describedby', id);
    const name = document.createElement('span');
    name.className = 'cg-term-name';
    name.textContent = label.trim();
    const icon = document.createElement('span');
    icon.className = 'cg-term-icon';
    icon.setAttribute('aria-hidden', 'true');
    icon.textContent = 'ⓘ';
    button.append(name, icon);
    const tip = document.createElement('span');
    tip.className = 'cg-tip';
    tip.id = id;
    tip.setAttribute('role', 'tooltip');
    tip.hidden = true;
    tip.textContent = text;
    textNodes.forEach(n => n.remove());
    th.prepend(button, tip);

    button.addEventListener('pointerenter', ev => { if (ev.pointerType === 'mouse' && !(openTip && openTip.pinned)) open(button, tip, false); });
    button.addEventListener('pointerleave', ev => { if (ev.pointerType === 'mouse' && openTip && openTip.tip === tip && !openTip.pinned) close(); });
    button.addEventListener('focus', () => { if (button.matches(':focus-visible')) open(button, tip, false); });
    button.addEventListener('blur', () => { if (openTip && openTip.tip === tip) close(); });
    // 탭(터치)과 클릭은 열고 닫기를 번갈아 한다
    button.addEventListener('click', ev => {
      ev.preventDefault(); ev.stopPropagation();
      if (openTip && openTip.tip === tip && openTip.pinned) close(); else open(button, tip, true);
    });
  }

  function apply(root) {
    if (!openTip || !openTip.button.isConnected) openTip = null;
    root.querySelectorAll('.cp-comparison-table th.cp-matrix-label').forEach(decorate);
  }

  document.addEventListener('keydown', ev => { if (ev.key === 'Escape' && openTip) { const b = openTip.button; close(); b.focus({ preventScroll: true }); } });
  document.addEventListener('pointerdown', ev => { if (openTip && !openTip.button.contains(ev.target)) close(); }, true);
  document.addEventListener('scroll', close, true);
  window.addEventListener('resize', close);

  function install() {
    const data = window.COMPICKData;
    if (!data || data.__cgWrapped) return !!data;
    const base = data.enhance;
    data.enhance = function (root, screen, ctx) {
      base.call(this, root, screen, ctx);
      try {
        const n = screen.n;
        if (n.includes('비교함') || n.includes('기업 비교 분석')) apply(root);
      } catch (err) { console.warn('[compare-glossary]', err); }
    };
    data.__cgWrapped = true;
    return true;
  }
  if (!install()) document.addEventListener('DOMContentLoaded', install);
  window.COMPICKCompareGlossary = { lookup: label => BY_LABEL.get(clean(label)) || null, apply };
})();
