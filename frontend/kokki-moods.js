/* 2026-10-29 콕이 기분 (kokki moods)
   회사마다 점수 특징을 콕이 표정과 작은 소품으로 보여 준다. 점수·데이터는 바꾸지 않고 읽기만 한다.
   - mood(input): 순수 함수. 규칙 우선순위 = 자료 부족 → 확인할 숫자 → 80점 이상 강점 → 기준 사이 큰 차이 → 고른 편
   - 기업 상세 오른쪽 카드의 '콕이 한마디'와 비교 화면(카드 머리·결론)에만 붙인다.
     (2026-10-29 규진: 목록 행·상세 머리 카드·01 한 줄 설명의 콕이는 뺐다)
   문구는 묘사만 한다(좋다/나쁘다 같은 판단 단어를 쓰지 않는다). team-fixes-1029.js 다음에 로드한다. */
(function (root) {
  'use strict';

  const STRONG_MIN = 80;   // 강점으로 보는 기준 점수
  const GAP_MIN = 40;      // 저울을 드는 기준 사이 점수 차
  const EVEN_MAX = 20;     // '비슷한 편'으로 말하는 최대 차이
  const WARN_FLAGS = ['capital_impairment', 'operating_loss', 'net_loss', 'cash_outflow'];
  const WARN_NAMES = { capital_impairment: '자본잠식', operating_loss: '영업손실', net_loss: '순손실', cash_outflow: '영업현금 유출' };
  const CRITERIA = [['company', '회사'], ['employment', '고용'], ['pay', '급여'], ['commute', '출퇴근']];
  const CRITERION_ITEM = { company: 'trophy', employment: 'shield', pay: 'coins', commute: 'map' };
  const ITEM_NAMES = {
    trophy: '트로피', shield: '방패', coins: '동전 주머니', map: '지도', scale: '저울',
    question: '물음표', magnifier: '돋보기', drop: '물방울', report: '장부'
  };
  const SCORED = ['scored', 'scored_partial'];

  const num = v => (typeof v === 'number' && Number.isFinite(v)) ? v : null;
  // 받침 여부로 조사 고르기 (을/를, 이/가)
  function josa(word, withFinal, without) {
    const code = String(word || '').trim().slice(-1).charCodeAt(0);
    const has = code >= 0xac00 && code <= 0xd7a3 ? (code - 0xac00) % 28 > 0 : false;
    return word + (has ? withFinal : without);
  }
  const holding = item => josa(ITEM_NAMES[item], '을', '를') + ' 들었어요';

  function result(key, pose, item, caption, label) {
    return Object.freeze({ key, pose, item, caption: '콕이: ' + caption, label });
  }

  function generalMood(input) {
    const scores = input.scores || {};
    const statuses = input.statuses || {};
    const flags = input.flags || [];
    const na = input.notApplicable || [];
    // 1) 자료 부족: 회사·고용·급여 중 점수가 없거나 보류 (출퇴근은 사용자가 넣는 값이라 제외)
    // 2026-10-31 저축은행은 고용·급여 자료가 없는 기준이라(notApplicable) 빼고 본다
    const missing = CRITERIA.slice(0, 3).filter(([k]) => !na.includes(k) && (num(scores[k]) == null || (statuses[k] && !SCORED.includes(statuses[k]))));
    if (missing.length && input.bankHold) {
      // 2026-10-31 저축은행 비교 보류: 보류 사유(status_text)를 그대로 보여 준다
      const reason = typeof input.bankHold.text === 'string' ? input.bankHold.text.trim() : '';
      const caption = reason ? '저축은행 점수는 비교 보류예요. ' + reason.replace(/[.!。]+$/, '') + '. 아래 공시값을 같이 봐 주세요.'
        : '저축은행 점수는 비교 보류예요. 사유와 공시값을 같이 확인해 주세요.';
      return result('missing', 'curious', 'question', caption, '비교 보류');
    }
    if (missing.length) {
      const names = missing.map(([, n]) => n).join('·');
      return result('missing', 'curious', 'question', josa(names, '은', '는') + ' 점수 자료가 모자라요. 아래 공시값을 같이 봐 주세요.', '자료가 모자라요');
    }
    // 2) 확인할 숫자: 손실·현금 유출·자본잠식 표시
    const warns = WARN_FLAGS.filter(f => flags.includes(f));
    if (warns.length) {
      const names = warns.map(f => WARN_NAMES[f]).join('·');
      return result('check', 'focus', 'magnifier', names + ' 표시가 있어서 돋보기를 들었어요. 숫자를 꼭 확인해 봐요.', '숫자를 꼭 확인해 봐요');
    }
    const avail = CRITERIA.map(([k, n]) => ({ k, n, v: num(scores[k]) })).filter(x => x.v != null);
    const hi = avail.reduce((a, b) => (b.v > a.v ? b : a), avail[0]);
    const lo = avail.reduce((a, b) => (b.v < a.v ? b : a), avail[0]);
    if (!hi) return result('even', 'basic', null, '점수가 있는 기준이 아직 없어요.', '점수 없음');
    // 2026-10-31 점수가 있는 기준이 하나뿐이면(저축은행·출퇴근 없음) '제일 높다' 없이 그 점수만 말한다
    if (avail.length < 2) {
      const item = hi.v >= STRONG_MIN ? CRITERION_ITEM[hi.k] : null;
      return result(item ? 'strong-' + hi.k : 'even', item ? (hi.k === 'company' ? 'proud' : 'happy') : 'basic', item,
        hi.n + ' 점수가 ' + Math.round(hi.v) + '점이에요.' + (item ? ' 그래서 ' + holding(item) + '.' : ''), hi.n + ' 점수 ' + Math.round(hi.v) + '점');
    }
    // 3) 80점 이상 강점
    if (hi.v >= STRONG_MIN) {
      const item = CRITERION_ITEM[hi.k];
      const extra = hi.k === 'employment' ? ' 오래 다니는 사람이 많은 편이에요.' : '';
      return result('strong-' + hi.k, hi.k === 'company' ? 'proud' : 'happy', item,
        hi.n + ' 점수가 제일 높아서 ' + holding(item) + '.' + extra, hi.n + ' 점수 ' + Math.round(hi.v) + '점');
    }
    const gap = hi.v - lo.v;
    // 4) 기준 사이 큰 차이
    if (avail.length >= 2 && gap >= GAP_MIN) {
      return result('gap', 'basic', 'scale', josa(hi.n, '과', '와') + ' ' + lo.n + ' 점수 차이가 ' + Math.round(gap) + '점이라 ' + holding('scale') + '.',
        '기준 사이 차이 ' + Math.round(gap) + '점');
    }
    // 5) 고른 편
    if (gap <= EVEN_MAX) return result('even', 'happy', null, '기준별 점수가 비슷한 편이에요. 제일 높은 건 ' + hi.n + ' 점수예요.', '기준별 점수가 비슷해요');
    return result('even', 'basic', null, '제일 높은 건 ' + hi.n + ' 점수(' + Math.round(hi.v) + '점)예요.', hi.n + ' 점수가 제일 높아요');
  }

  function mood(input) {
    if (!input) return null;
    return generalMood(input);
  }

  // 보고서(card) → mood 입력. 출퇴근은 commute 결과가 있을 때만
  // 2026-10-31 저축은행도 핀테크와 같은 모양으로 만든다: bank_score = 회사·사업 점수, 고용·급여는 없음, 출퇴근 포함
  function inputFromReport(r, commuteScore) {
    const c = (r && r.card) || {};
    if (r && r.kind === 'finance') {
      const company = (c.bank_score_status !== 'withheld' && num(c.bank_score) != null) ? c.bank_score : null;
      return {
        kind: 'general', bank: true, notApplicable: ['employment', 'pay'],
        scores: { company, employment: null, pay: null, commute: num(commuteScore) },
        statuses: { company: company == null ? 'withheld' : 'scored' },
        flags: c.bank_deficit ? ['net_loss'] : [],
        bankHold: company == null ? { text: c.bank_score_status_text } : null
      };
    }
    return {
      kind: 'general',
      scores: { company: c.company_score, employment: c.employment_score, pay: c.pay_score, commute: num(commuteScore) },
      statuses: { company: c.company_status, employment: c.employment_status, pay: c.pay_status },
      flags: Array.isArray(c.flags) ? c.flags : []
    };
  }

  // 콕이 한마디 (2026-10-29 승연: 상세 오른쪽 빈 곳). 세부 점수에서 제일 높은 것·낮은 것을 묘사만 한다
  const AXES = [['axis_growth', '성장'], ['axis_profit', '수익'], ['axis_balance', '재무구조'], ['axis_cash', '현금']];
  const BANK_CARD_AREAS = [['bank_area_profitability', '수익성'], ['bank_area_asset_quality', '자산건전성'], ['bank_area_capital', '자본'], ['bank_area_liquidity', '유동성']];
  function extremes(pairs) {
    const xs = pairs.map(([k, n, v]) => ({ k, n, v: num(v) })).filter(x => x.v != null);
    if (xs.length < 2) return null;
    const hi = xs.reduce((a, b) => (b.v > a.v ? b : a), xs[0]), lo = xs.reduce((a, b) => (b.v < a.v ? b : a), xs[0]);
    return hi.v === lo.v ? null : { hi, lo };
  }
  // 첫 문장: 기준·영역 이름과 소품 이름을 굵게
  function emphasize(t) {
    const words = [...CRITERIA.map(([, n]) => n + ' 점수'), ...Object.values(ITEM_NAMES)];
    return words.reduce((acc, w) => acc.split(w).join('**' + w + '**'), t).replace(/\*\*\*\*/g, '');
  }
  // '**굵게**' 표시를 <b>로 바꿔 붙인다(innerHTML 없이)
  function richText(el, t) {
    // 굵은 말의 마지막 낱말과 뒤에 붙은 조사('위치**예요')는 한 덩어리로 묶어 그 사이에서 줄이 바뀌지 않게 한다 (2026-10-29)
    const parts = String(t).split('**');
    const bold = text => { const b = document.createElement('b'); b.textContent = text; return b; };
    for (let i = 0; i < parts.length; i++) {
      const part = parts[i];
      if (!part) continue;
      if (!(i % 2)) { el.append(part); continue; }
      const next = parts[i + 1] || '', tail = (next.match(/^[^\s]+/) || [''])[0];
      if (!tail) { el.append(bold(part)); continue; }
      const cut = part.lastIndexOf(' ') + 1, glue = document.createElement('span');
      glue.className = 'km-glue';
      if (cut) el.append(bold(part.slice(0, cut)));
      glue.append(bold(part.slice(cut)), tail);
      el.append(glue);
      parts[i + 1] = next.slice(tail.length);
    }
    return el;
  }
  function remarks(input, card) {
    const m = mood(input), out = [emphasize(m.caption.replace(/^콕이: /, ''))], c = card || {};
    // 2026-10-31 저축은행: 회사 점수가 있을 때만 영역 설명을 덧붙인다(보류면 첫 줄만)
    if (input.bank) {
      if (num(input.scores && input.scores.company) == null) return out;
      const e = extremes(BANK_CARD_AREAS.map(([k, n]) => [k, n, c[k]]));
      if (e) out.push('회사 점수 안에서는 **' + e.hi.n + '(' + Math.round(e.hi.v) + ')**이 제일 높고 **' + e.lo.n + '(' + Math.round(e.lo.v) + ')**이 제일 낮아요.');
      out.push('회사 점수는 **같은 해 저축은행 사이의 위치**예요. 공시 원값도 같이 봐 주세요.');
      return out.slice(0, 3);
    }
    const e = extremes(AXES.map(([k, n]) => [k, n, c[k]]));
    if (e) out.push('회사 점수 안에서는 **' + e.hi.n + '(' + Math.round(e.hi.v) + ')**이 제일 높고 **' + e.lo.n + '(' + Math.round(e.lo.v) + ')**이 제일 낮아요.');
    return out.slice(0, 3);
  }

  const api = { mood, inputFromReport, remarks, ITEM_NAMES, STRONG_MIN, GAP_MIN, plain: t => String(t).split('**').join('') };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  if (typeof document === 'undefined') return;

  /* ---------- 화면 ---------- */
  // 픽셀 소품: 12×12 칸 지도. K 외곽선, Y 노랑, O 주황, C 크림, W 밝은 점, G 세이지, B 물색
  const PAL = { K: '#302B22', Y: '#FFBC00', O: '#E99A00', C: '#FFF4CC', W: '#FFFFFF', G: '#8DB39C', B: '#8CCBE6' };
  const PIX = {
    trophy: ['.KKKKKKKKKK.', 'KKYYYYYYYYKK', 'K.KYWYYYYK.K', 'K.KYWYYYYK.K', '.KKYYYYYYKK.', '...KYYYYK...', '....KYYK....', '.....KK.....', '....KOOK....', '...KOOOOK...', '...KKKKKK...'],
    shield: ['..KKKKKKKK..', '.KGGGGGGGGK.', '.KGWWGGGGGK.', '.KGWGGYGGGK.', '.KGGGYYYGGK.', '.KGGGGYGGGK.', '..KGGGGGGK..', '..KGGGGGGK..', '...KGGGGK...', '....KGGK....', '.....KK.....'],
    coins: ['...KK..KK...', '....KOOK....', '.....KK.....', '...KCCCCK...', '..KCCCCCCK..', '.KCCCYYYCCK.', '.KCCYCCCCCK.', '.KCCCYYCCCK.', '.KCCCCCYCCK.', '.KCCYYYCCCK.', '..KCCCCCCK..', '...KKKKKK...'],
    scale: ['.....KK.....', '.KKKKKKKKKK.', '.K...KK...K.', 'K.K..KK..K.K', 'KYYK.KK.KYYK', '.KK..KK..KK.', '.....KK.....', '.....KK.....', '....KOOK....', '...KOOOOK...', '...KKKKKK...'],
    question: ['...KKKKK....', '..KYYYYYK...', '.KYYKKKYYK..', '.KKK...KYK..', '......KYYK..', '.....KYYK...', '....KYYK....', '....KKKK....', '............', '....KYYK....', '....KKKK....'],
    magnifier: ['..KKKK......', '.KWCCCK.....', 'KWCCCCCK....', 'KCCCCCCK....', 'KCCCCCCK....', '.KCCCCK.....', '..KKKKOK....', '......KOK...', '.......KOK..', '........KOK.', '.........KK.'],
    drop: ['.....KK.....', '....KBBK....', '....KBBK....', '...KBBBBK...', '..KBWBBBBK..', '..KBWBBBBK..', '.KBWBBBBBBK.', '.KBBBBBBBBK.', '.KBBBBBBBBK.', '..KBBBBBBK..', '...KKKKKK...']
  };
  const PNG_ITEMS = { map: 'illustrations/kokki/kokki-map.png', report: 'illustrations/kokki/kokki-report.png' };
  const SVG_NS = 'http://www.w3.org/2000/svg';

  function pixelSvg(rows) {
    const svg = document.createElementNS(SVG_NS, 'svg');
    svg.setAttribute('viewBox', '0 0 12 12');
    svg.setAttribute('shape-rendering', 'crispEdges');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('focusable', 'false');
    const top = Math.floor((12 - rows.length) / 2);
    rows.forEach((row, y) => {
      let x = 0;
      while (x < row.length) {
        const ch = row[x];
        let end = x + 1;
        while (end < row.length && row[end] === ch) end++;
        if (PAL[ch]) {
          const rect = document.createElementNS(SVG_NS, 'rect');
          rect.setAttribute('x', x); rect.setAttribute('y', y + top);
          rect.setAttribute('width', end - x); rect.setAttribute('height', 1);
          rect.setAttribute('fill', PAL[ch]);
          svg.append(rect);
        }
        x = end;
      }
    });
    return svg;
  }

  function itemNode(item) {
    if (PNG_ITEMS[item]) {
      const img = document.createElement('img');
      img.src = PNG_ITEMS[item]; img.alt = ''; img.setAttribute('aria-hidden', 'true'); img.decoding = 'async';
      return img;
    }
    return PIX[item] ? pixelSvg(PIX[item]) : null;
  }

  function poseImg(pose) {
    const img = document.createElement('img');
    img.src = 'illustrations/kokki/kokki-' + pose + '.png';
    img.className = 'km-chick'; img.alt = ''; img.setAttribute('aria-hidden', 'true'); img.decoding = 'async';
    return img;
  }

  // size: 'xl'(콕이 한마디) | 'sm'(비교 카드 머리) | 'verdict'(비교 결론)
  function moodNode(m, size, existingChick) {
    const wrap = document.createElement('span');
    wrap.className = 'km-mood km-' + size + ' km-key-' + m.key;
    wrap.setAttribute('aria-hidden', 'true');
    wrap.title = m.caption.replace(/^콕이: /, '콕이 · ');
    wrap.dataset.kmKey = m.key;
    wrap.append(existingChick || poseImg(m.pose));
    const node = m.item && itemNode(m.item);
    if (node) { const badge = document.createElement('span'); badge.className = 'km-item km-item-' + m.item; badge.append(node); wrap.append(badge); }
    return wrap;
  }

  const I = () => root.COMPICKDataInternals;
  const commuteScore = r => { try { const x = root.COMPICKCommute && root.COMPICKCommute.result && root.COMPICKCommute.result(r); return x && x.score; } catch (err) { return null; } };
  // 2026-10-31 저축은행도 출퇴근 점수를 같이 넘긴다
  const moodOf = r => mood(inputFromReport(r, r ? commuteScore(r) : null));
  const sig = m => m.key + '|' + m.pose + '|' + (m.item || '');

  function detail(rootEl) {
    const r = I().current();
    if (!r) return;
    const m = moodOf(r);
    // 오른쪽 카드 아래: 콕이 한마디
    const action = I().find(rootEl, 'Report actions');
    if (action) {
      const lines = remarks(inputFromReport(r, commuteScore(r)), r.card);
      const key = sig(m) + '|' + lines.join('|');
      let box = action.querySelector(':scope > .km-talk');
      if (!box || box.dataset.kmSig !== key) {
        box && box.remove();
        box = document.createElement('section');
        box.className = 'km-talk'; box.dataset.kmSig = key;
        box.setAttribute('aria-label', '콕이 한마디');
        const bubble = document.createElement('div'); bubble.className = 'km-talk-bubble';
        const head = document.createElement('strong'); head.textContent = '콕이 한마디'; bubble.append(head);
        lines.forEach(t => bubble.append(richText(document.createElement('p'), t)));
        box.append(bubble, moodNode(m, 'xl'));
        action.append(box);
      }
    }
  }

  function compare(rootEl) {
    const s = I().state();
    const picked = (s.dbCompare || []).map(x => (I().reports(x.kind) || []).find(r => r.card.corp_code === x.code)).filter(Boolean).slice(0, 2);
    if (picked.length !== 2) return;
    // 2026-10-29 승연: 비교 화면 콕이가 많아 기업 카드 머리 콕이는 뺐다. 결론 줄의 콕이 하나만 남긴다
    // 결론 콕이: 앞선 회사의 소품을 같이 든다 (1점 이상 차이일 때만. 2026-10-31 저축은행도 포함)
    const verdictImg = rootEl.querySelector('.fb-verdict-row > img.fb-kokki-verdict');
    if (!verdictImg) return;
    const ps = picked.map(r => I().personal(r));
    if (ps.some(p => num(p && p.score) == null) || Math.abs(ps[0].score - ps[1].score) < 1) return;
    const win = ps[0].score >= ps[1].score ? 0 : 1;
    const m = moodOf(picked[win]);
    if (!m.item) return;
    const wrap = moodNode(m, 'verdict', verdictImg.cloneNode(true));
    wrap.title = '콕이 · ' + I().publicName(picked[win]) + ': ' + m.caption.replace(/^콕이: /, '');
    verdictImg.replaceWith(wrap);
  }

  function install() {
    const data = root.COMPICKData;
    if (!data || data.__kmWrapped) return !!data;
    const base = data.enhance;
    data.enhance = function (rootEl, screen, ctx) {
      base.call(this, rootEl, screen, ctx);
      try {
        const n = screen.n;
        if (n.includes(' · 기업 보고서')) detail(rootEl);
        else if (n.includes('비교함') || n.includes('기업 비교 분석')) compare(rootEl);
      } catch (err) { console.warn('[kokki-moods]', err); }
    };
    data.__kmWrapped = true;
    return true;
  }
  root.KokkiMoods = api;
  if (!install()) document.addEventListener('DOMContentLoaded', install);
})(typeof window !== 'undefined' ? window : globalThis);
