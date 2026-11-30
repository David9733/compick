/* 콕이 재무 교실. 정의는 출처의 문장/식을 재사용한다. */
(() => {
  'use strict';
  /*KQ-TERMS-START*/
  const TERMS = [
  {
    "name": "영업이익률",
    "key": "op_margin",
    "kind": "general",
    "text": "매출 중 본업에서 남긴 이익의 비율이에요. 영업이익 ÷ 매출액.",
    "source": "company_report/v2.py · 영업이익률",
    "money": false
  },
  {
    "name": "부채비율",
    "key": "debt_ratio",
    "kind": "general",
    "text": "자본 대비 부채의 크기예요. 부채총계 ÷ 자본총계. 업종마다 보통 수준이 달라요.",
    "source": "company_report/v2.py · 부채비율",
    "money": false
  },
  {
    "name": "자기자본비율",
    "key": "equity_ratio",
    "kind": "general",
    "text": "전체 자산 중 갚을 필요가 없는 자기 돈(자본)의 비중이에요. 자본총계 ÷ 자산총계.",
    "source": "company_report/v2.py · 자기자본비율",
    "money": false
  },
  {
    "name": "유동비율",
    "key": "current_ratio",
    "kind": "general",
    "text": "1년 안에 갚을 빚(유동부채) 대비 1년 안에 현금화할 수 있는 자산(유동자산)의 비율이에요. 100% 미만이면 단기 지급 여력을 따로 확인해 봐야 해요.",
    "source": "company_report/v2.py · 유동비율",
    "money": false
  },
  {
    "name": "영업활동현금흐름",
    "key": "operating_cf",
    "kind": "general",
    "text": "본업으로 실제 들어오고 나간 현금의 합이에요. 장부상 이익과 다를 수 있어요.",
    "source": "company_report/v2.py · 영업활동현금흐름",
    "money": true
  },
  {
    "name": "ROA",
    "key": "roa",
    "kind": "general",
    "text": "총자산이익률. 가진 자산으로 1년에 이익을 얼마나 냈는지 보여 줘요. 당기순이익 ÷ (평균)총자산.",
    "source": "company_report/v2.py · ROA",
    "money": false
  },
  {
    "name": "BIS 자기자본비율",
    "key": "sb_bis_ratio",
    "kind": "finance",
    "text": "손실이 나도 버틸 자본이 충분한지 보는 건전성 지표예요.",
    "source": "company_report/v2.py · BIS 자기자본비율",
    "money": false
  },
  {
    "name": "고정이하여신비율",
    "key": "sb_substandard_ratio",
    "kind": "finance",
    "text": "전체 대출 중 고정·회수의문·추정손실로 분류된 부실 대출의 비율이에요.",
    "source": "company_report/v2.py · 고정이하여신비율",
    "money": false
  },
  {
    "name": "유동성비율(저축은행)",
    "key": "sb_liquidity_ratio",
    "kind": "finance",
    "text": "만기 3개월 이내 유동성부채 대비 유동성자산의 비율이에요. 예금 인출 등에 바로 대응할 수 있는지 봐요.",
    "source": "company_report/v2.py · 유동성비율(저축은행)",
    "money": false
  },
  {
    "name": "예대율",
    "key": "sb_loan_deposit_ratio",
    "kind": "finance",
    "text": "받은 예금 대비 내준 대출의 비율이에요.",
    "source": "company_report/v2.py · 예대율",
    "money": false
  },
  {
    "name": "소액신용대출 연체비율",
    "key": "sb_small_loan_delinquency",
    "kind": "finance",
    "text": "담보 없이 300만원 이하로 내준 소액 신용대출 가운데 제때 갚지 못한 대출의 비중이에요.",
    "source": "company_report/v2.py · 소액신용대출 연체비율",
    "money": false
  },
  {
    "name": "국민연금 상실률",
    "key": "nps_show_loss_rate_12m",
    "kind": "general",
    "text": "12개월 동안 국민연금 가입 자격을 잃은 인원을 평균 가입자 수로 나눈 값이에요.",
    "source": "company_report/v2.py · 국민연금 상실률",
    "money": false
  },
  {
    "name": "정규직 비율",
    "key": "employment_regular_ratio",
    "kind": "general",
    "text": "정규직 비율 = 1 − 기간제 ÷ 전체 직원(기간제를 모르면 정규직 ÷ 전체).",
    "source": "DB_컬럼설명_20261027.md · employment",
    "money": false
  },
  {
    "name": "매출액증가율",
    "key": "revenue_growth",
    "kind": "general",
    "text": "올해 매출이 작년보다 몇 % 늘었는지 보여 줘요. (올해 매출 ÷ 작년 매출) − 1.",
    "source": "company_report/v2.py · 매출액증가율",
    "money": false
  },
  {
    "name": "총자산증가율",
    "key": "asset_growth",
    "kind": "general",
    "text": "회사가 가진 자산 전체가 1년 동안 몇 % 늘었는지예요.",
    "source": "company_report/v2.py · 총자산증가율",
    "money": false
  },
  {
    "name": "ROE",
    "key": "sb_roe",
    "kind": "finance",
    "text": "자기자본이익률. 주주 돈(자기자본)으로 이익을 얼마나 냈는지예요. 당기순이익 ÷ 자기자본.",
    "source": "company_report/v2.py · ROE",
    "money": false
  },
  {
    "name": "국민연금 취득률",
    "key": "nps_show_new_rate_12m",
    "kind": "general",
    "text": "12개월 동안 새로 가입 자격을 얻은 인원을 평균 가입자 수로 나눈 값이에요. 입사자 수와 정확히 같지는 않아요.",
    "source": "company_report/v2.py · 국민연금 취득률",
    "money": false
  },
  {
    "name": "현금창출력",
    "key": "cash_generation",
    "kind": "general",
    "text": "영업활동현금흐름 ÷ 평균자산. 이자 지급을 영업활동에 넣어 공시한 회사는 그 이자를 다시 더해 회사마다 기준을 맞춰요.",
    "source": "company_report/v2.py · 현금창출력",
    "money": false
  }
];
  /*KQ-TERMS-END*/

  // 2026-10-30 승연: 어려운 재무 용어를 콕이가 쉽게 풀어 준다. 공식 정의(위 TERMS)는 그대로 두고 아래에 덧붙인다.
  // 판단 단어(좋은·나쁜·안전·위험·추천·유리)는 쓰지 않고 '무엇을 보는 숫자인지'만 말한다.
  const BASICS = [
    {name: '재무제표 3종', easy: '회사의 성적표 묶음이에요. 재무상태표는 "지금 가진 것과 빌린 것", 손익계산서는 "1년 동안 번 돈과 쓴 돈", 현금흐름표는 "실제로 통장에 들어오고 나간 돈"을 보여 줘요.', eg: '용돈 기입장으로 치면 지갑 잔액(재무상태표), 한 달 수입·지출(손익계산서), 실제 현금 이동(현금흐름표)이에요.'},
    {name: '자산 = 부채 + 자본', easy: '회사가 가진 모든 것(자산)은 빌린 돈(부채)과 주인이 낸 돈·쌓아 둔 이익(자본)으로 마련해요. 이 식은 언제나 맞아요.', eg: '1억짜리 가게를 대출 6천만원과 내 돈 4천만원으로 샀다면 자산 1억 = 부채 6천 + 자본 4천.'},
    {name: '매출 → 영업이익 → 순이익', easy: '매출은 판 돈 전부, 영업이익은 거기서 본업 비용(원가·월급·임대료)을 뺀 돈, 순이익은 이자·세금·일회성 손익까지 다 뺀 마지막 남은 돈이에요.', eg: '붕어빵 100만원어치 팔고(매출) 재료·알바비 70만원 쓰면 영업이익 30만원, 대출 이자·세금 10만원 내면 순이익 20만원.'},
    {name: '이익과 현금은 달라요', easy: '물건을 외상으로 팔면 장부에는 이익이 잡히지만 통장에 돈은 아직 없어요. 그래서 순이익과 영업현금흐름이 다르게 나올 수 있어요.', eg: '이번 달 판 100만원 중 40만원을 다음 달에 받기로 했다면, 매출은 100만원으로 기록되지만 들어온 현금은 60만원이에요.'},
  ];
  const EASY = {
    op_margin: ['100원어치 팔았을 때 본업으로 남는 돈이 몇 원인지예요.', '영업이익률 10% = 100원 팔면 본업으로 10원 남음.'],
    debt_ratio: ['내 돈(자본) 100원당 빌린 돈(부채)이 얼마인지예요. 업종마다 보통 수준이 달라서 같은 업종끼리 비교해요.', '부채비율 150% = 내 돈 100원에 빌린 돈 150원.'],
    equity_ratio: ['회사가 가진 자산 중 자본으로 마련한 몫이에요.', '자기자본비율 60% = 자산 100원 중 60원이 내 돈, 40원이 빚.'],
    current_ratio: ['1년 안에 갚을 돈과 1년 안에 쓸 수 있는 돈을 견줘 봐요. 100%면 둘이 같아요.', '유동비율 150% = 곧 갚을 돈 100원에 곧 쓸 수 있는 돈 150원.'],
    operating_cf: ['본업으로 실제 들어오고 나간 현금을 합친 값이에요. 장부에 기록한 이익과 다를 수 있어요.', '외상으로 판 매출이 있어도 돈을 아직 받지 못했다면, 매출에 잡힌 시점과 현금이 들어오는 시점이 달라요.'],
    roa: ['회사가 가진 전체 재산으로 1년에 얼마나 벌었는지예요.', 'ROA 2% = 자산 100원으로 1년에 순이익 2원.'],
    sb_bis_ratio: ['저축은행이 손실이 나도 버틸 수 있는 자기 돈이 얼마나 되는지 보는 숫자예요. 감독 기준과 함께 공시돼요.', 'BIS 비율 12% = 대출 종류별 가중치를 반영해 계산한 자산 100원당 자기자본 12원.'],
    sb_substandard_ratio: ['빌려준 돈 중 돌려받기 어려워 보이는 대출이 몇 %인지예요.', '고정이하여신비율 5% = 대출 100원 중 5원이 회수가 불확실한 쪽으로 분류됨.'],
    sb_liquidity_ratio: ['3개월 안에 내줘야 할 돈에 비해 3개월 안에 꺼내 쓸 수 있는 돈이 얼마인지예요.', '유동성비율 120% = 곧 내줄 돈 100원에 곧 쓸 수 있는 돈 120원.'],
    sb_loan_deposit_ratio: ['손님에게 받은 예금 중 얼마를 대출로 빌려줬는지예요.', '예대율 90% = 예금 100원 받아서 90원을 대출로 내줌.'],
    sb_small_loan_delinquency: ['담보 없이 300만원 이하로 빌려준 작은 신용대출 중 연체된 비중이에요.', '연체비율 8% = 소액신용대출 100원 중 8원이 제때 안 갚아짐.'],
    nps_show_loss_rate_12m: ['1년 동안 국민연금 가입이 끊긴 사람의 비율이에요. 퇴사 말고도 휴직·납부예외 등이 섞여서 퇴사자 수와 같지 않아요.', '상실률 20% = 평균 가입자 100명 중 20명분의 자격 상실 기록.'],
    employment_regular_ratio: ['전체 직원 중 기간을 정하지 않고 일하는 정규직이 몇 %인지예요.', '정규직 비율 90% = 직원 100명 중 90명이 정규직.'],
    revenue_growth: ['작년보다 매출이 얼마나 늘거나 줄었는지예요.', '매출 100억 → 120억이면 매출액증가율 20%.'],
    asset_growth: ['회사가 가진 재산 전체가 1년 새 얼마나 커지거나 줄었는지예요.', '자산 500억 → 550억이면 총자산증가율 10%.'],
    sb_roe: ['주인이 낸 돈(자기자본)으로 1년에 얼마나 벌었는지예요.', 'ROE 8% = 자기자본 100원으로 순이익 8원.'],
    nps_show_new_rate_12m: ['1년 동안 국민연금에 새로 가입된 사람의 비율이에요. 입사 말고도 복직 등이 섞여 입사자 수와 같지 않아요.', '취득률 30% = 평균 가입자 100명 중 30명분의 새 가입 기록.'],
    cash_generation: ['가진 재산에 비해 본업이 현금을 얼마나 만들어 내는지예요.', '현금창출력 10% = 평균 자산 100원으로 본업 현금 10원.'],
  };
  const finite = v => typeof v === 'number' && Number.isFinite(v);
  const shuffle = (xs, rng = Math.random) => {
    const a = [...xs];
    for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(rng() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
    return a;
  };
  const num = v => v.toLocaleString('ko-KR', {maximumFractionDigits: 2, minimumFractionDigits: 2});
  // 2026-10-30: 문제 속 금액은 원 단위 13자리 대신 억원(소수 첫째 자리)으로 읽기 쉽게 보여 준다
  const eok = v => (v / 1e8).toLocaleString('ko-KR', {maximumFractionDigits: 1, minimumFractionDigits: 1});
  // 해설 앞에서 이미 식을 보여 주므로 용어 설명 속 '÷' 식 문장은 뺀다
  const withoutFormula = text => String(text).split(/(?<=[.요])\s+/).filter(x => !x.includes('÷')).join(' ');
  // 사용자에게는 코드 경로 대신 어떤 문서의 정의인지 보여 준다
  const sourceLabel = src => /^company_report/.test(src) ? '기업 보고서 부록 용어' : /DB_컬럼설명|db/i.test(src) ? 'COMPICK DB 항목 설명' : '공시 용어 설명';
  const pct = v => num(v) + '%';
  const nameOf = r => r.card.name + (r.kind === 'finance' && !r.card.name.endsWith('저축은행') ? '저축은행' : '');
  function read(r, key, year = r.card.fiscal_year) {
    if (year === r.card.fiscal_year && Object.hasOwn(r.card, key)) return finite(r.card[key]) ? r.card[key] : null;
    const row = [...(r.metrics || []), ...(r.trend || [])].find(x => x.metric_key === key && x.fiscal_year === year);
    return finite(row?.value) && !['not_confirmed', 'exempt', 'presumed_exempt', 'capital_impaired'].includes(row.status) ? row.value : null;
  }
  function examples(term, reports) {
    return reports.filter(r => r.kind === term.kind && r.card?.name && Number.isInteger(r.card.fiscal_year))
      .map(r => { const raw = read(r, term.key); return {r, raw, value: raw == null ? null : raw * (!term.money && term.kind === 'general' ? 100 : 1)}; })
      .filter(x => finite(x.value));
  }
  const valueText = (t, value) => t.money ? (t.kind === 'general' ? eok(value) : num(value)) + '억원' : num(value) + '%';
  const labelOf = (x, term) => `${nameOf(x.r)} · ${x.r.card.fiscal_year} 회계연도${term?.key.startsWith('nps_') ? ` · 국민연금 ${x.r.card.nps_latest_ym || '수집 자료'} 기준 최근 12개월` : ''}`;
  const keyOf = (id, a, b) => `kq1:${id}:${a.kind}:${a.card.corp_code}:${a.card.fiscal_year}${b ? ':' + b.card.corp_code : ''}`;
  function question(id, stem, answer, distractors, explanation, evidence, rng) {
    const options = shuffle([...new Set([answer, ...distractors])].slice(0, 4), rng);
    if (options.length !== 4) return null;
    return {key: id, stem, answer, options, explanation, evidence};
  }
  const COMPARISONS = [0, 1, 2, 3, 7, 9, 12];
  const CALCULATIONS = [
    {term: 0, a: 'op_income', b: 'revenue', formula: '영업이익 ÷ 매출액 × 100', labels: ['영업이익', '매출액']},
    {term: 1, a: 'total_liabilities', b: 'total_equity', formula: '부채총계 ÷ 자본총계 × 100', labels: ['부채총계', '자본총계']},
    {term: 2, a: 'total_equity', b: 'total_assets', formula: '자본총계 ÷ 자산총계 × 100', labels: ['자본총계', '자산총계']},
    {term: 13, a: 'revenue', b: 'revenue', previous: true, formula: '(올해 매출 ÷ 작년 매출 − 1) × 100', labels: ['올해 매출', '작년 매출']},
    {term: 14, a: 'total_assets', b: 'total_assets', previous: true, formula: '(올해 자산 ÷ 작년 자산 − 1) × 100', labels: ['올해 자산', '작년 자산']}
  ];
  // 18개 의미 + 7개 비교 + 5개 계산 = 30개 템플릿. 결측 템플릿은 출제 후보에서 제외한다.
  const TEMPLATES = [
    ...TERMS.map((t, i) => ({id: `meaning-${i}`, type: 'meaning', term: i})),
    ...COMPARISONS.map((term, i) => ({id: `compare-${i}`, type: 'compare', term})),
    ...CALCULATIONS.map((c, i) => ({id: `calc-${i}`, type: 'calc', ...c}))
  ];
  function generate(template, reports, rng = Math.random) {
    const t = TERMS[template.term], rows = shuffle(examples(t, reports), rng), first = rows[0];
    if (!first) return null;
    if (template.type === 'meaning') {
      return question(keyOf(template.id, first.r), `${labelOf(first, t)}의 ${t.name}은 ${valueText(t, first.value)}예요. 이 항목의 뜻은 무엇일까요?`,
        t.text, shuffle(TERMS.filter(x => x.key !== t.key).map(x => x.text), rng).slice(0, 3), t.text, [{...first, term: t.key}], rng);
    }
    if (template.type === 'compare') {
      const second = rows.find(x => x.r.card.corp_code !== first.r.card.corp_code && x.r.card.fiscal_year === first.r.card.fiscal_year && num(x.value) !== num(first.value));
      if (!second) return null;
      const a = nameOf(first.r), b = nameOf(second.r), larger = first.value > second.value ? a : b;
      return question(keyOf(template.id, first.r, second.r), `${first.r.card.fiscal_year} 회계연도 ${t.name}: ${a} ${valueText(t, first.value)}, ${b} ${valueText(t, second.value)}. 수치가 더 큰 회사는 어디일까요?`,
        larger, [larger === a ? b : a, '두 회사의 수치가 같아요', '표시된 수치만으로 크기를 비교할 수 없어요'],
        `${larger}의 수치가 더 커요. ${t.text} 수치의 크기를 읽는 문제예요.`, [{...first, term: t.key}, {...second, term: t.key}], rng);
    }
    for (const x of rows) {
      const year = x.r.card.fiscal_year, a = read(x.r, template.a), b = read(x.r, template.b, year - (template.previous ? 1 : 0));
      if (!finite(a) || !finite(b) || b <= 0) continue;
      const result = (a / b - (template.previous ? 1 : 0)) * 100;
      if (!finite(result)) continue;
      const answer = pct(result);
      return question(keyOf(template.id, x.r), `${labelOf(x)}: ${template.labels[0]} ${eok(a)}억원, ${template.labels[1]} ${eok(b)}억원이에요. ${t.name}은 몇 %일까요? (원 단위 공시값으로 계산, 소수 둘째 자리까지)`,
        answer, [pct(result + 5), pct(result - 5), pct(result + 10)],
        `${template.formula} = ${answer}예요. ${withoutFormula(t.text)}`, [{r: x.r, value: a, term: template.a}, {r: x.r, value: b, term: template.b, year: year - (template.previous ? 1 : 0)}], rng);
    }
    return null;
  }
  function round(reports, rng = Math.random) {
    const candidates = TEMPLATES.map(t => ({type: t.type, q: generate(t, reports, rng)})).filter(x => x.q);
    // 실제 값이 있는 경우 매 라운드에 계산·의미·비교를 모두 포함한다.
    const picked = ['calc', 'meaning', 'compare'].map(type => shuffle(candidates.filter(x => x.type === type), rng)[0]).filter(Boolean);
    const selected = new Set(picked.map(x => x.q.key));
    const result = [...picked, ...shuffle(candidates.filter(x => !selected.has(x.q.key)), rng)].slice(0, 5).map(x => ({...x.q, type: x.type}));
    return result.length === 5 ? shuffle(result, rng) : [];
  }
  // 2026-10-30 실제 재무제표 같이 읽기: 핀테크 회사의 공시 줄을 하나씩 짚는다. 값은 trend의 공시값만 쓰고, 없으면 '확인 안 됨'.
  // 저축은행 DB에는 매출액·영업이익 줄이 없어 핀테크·금융IT(general)만 다룬다.
  const MISSING = '확인 안 됨';
  const BLOCKED = ['not_confirmed', 'exempt', 'presumed_exempt', 'capital_impaired'];
  const amount = v => finite(v) ? eok(v) + '억원' : MISSING;
  const pct1 = v => v.toLocaleString('ko-KR', {maximumFractionDigits: 1, minimumFractionDigits: 1}) + '%';
  const josa = (word, pair) => { const c = String(word).charCodeAt(String(word).length - 1); const batchim = c >= 0xAC00 && c <= 0xD7A3 && (c - 0xAC00) % 28 > 0; return word + (batchim ? pair[0] : pair[1]); };
  const STATEMENT = [
    {key: 'revenue', section: '손익계산서', label: '매출액', meaning: '1년 동안 상품·서비스를 팔아 번 돈 전부예요. 비용을 빼기 전의 맨 윗줄이에요.'},
    {key: 'op_income', section: '손익계산서', label: '영업이익', meaning: '매출에서 원가·월급·임대료 같은 본업 비용을 뺀 돈이에요. ' + EASY.op_margin[0]},
    {key: 'net_income', section: '손익계산서', label: '당기순이익', meaning: '영업이익에서 이자·세금·일회성 손익까지 모두 반영하고 마지막으로 남은 돈이에요.'},
    {key: 'total_assets', section: '재무상태표', label: '자산총계', meaning: '결산일에 회사가 가진 것 전부예요. ' + BASICS[1].easy},
    {key: 'total_liabilities', section: '재무상태표', label: '부채총계', meaning: '다른 사람에게 빌려서 언젠가 갚거나 내줘야 하는 돈이에요. ' + EASY.debt_ratio[0]},
    {key: 'total_equity', section: '재무상태표', label: '자본총계', meaning: '주인이 낸 돈과 그동안 쌓아 둔 이익이에요. ' + EASY.equity_ratio[0]},
    {key: 'operating_cf', section: '현금흐름표', label: '영업활동현금흐름', meaning: EASY.operating_cf[0] + ' ' + BASICS[3].easy}
  ];
  const SECTIONS = ['손익계산서', '재무상태표', '현금흐름표'];
  function lineRow(r, key, year) {
    const row = (r?.trend || []).find(x => x.metric_key === key && x.fiscal_year === year) || null;
    return {row, value: row && finite(row.value) && !BLOCKED.includes(row.status) ? row.value : null};
  }
  function statementYears(r) {
    const keys = new Set(STATEMENT.map(s => s.key));
    return [...new Set((r?.trend || []).filter(x => keys.has(x.metric_key) && Number.isInteger(x.fiscal_year)).map(x => x.fiscal_year))].sort((a, b) => b - a);
  }
  const ratio = (a, b) => finite(a) && finite(b) && b > 0 ? a / b * 100 : null;
  const need = (...pairs) => { const gap = pairs.find(([, v]) => !finite(v)); return gap ? `계산에 필요한 ${josa(gap[0], ['이', '가'])} ${MISSING}이라 비율은 계산하지 않았어요.` : ''; };
  function lineFact(key, v, prev, year) {
    const name = STATEMENT.find(s => s.key === key).label;
    if (!finite(v[key])) return `이 줄의 공시값이 ${MISSING}이라 계산하지 않았어요.`;
    const here = amount(v[key]);
    if (key === 'revenue') {
      const base = `${year}년 매출액은 ${here}이에요.`;
      if (!finite(prev.revenue) || prev.revenue <= 0) return base + ` ${year - 1}년 매출액은 ${MISSING}이라 증감은 계산하지 않았어요.`;
      const g = (v.revenue / prev.revenue - 1) * 100;
      return base + ` ${year - 1}년(${amount(prev.revenue)})보다 ${pct1(Math.abs(g))} ${g > 0 ? '늘었어요' : g < 0 ? '줄었어요' : '변하지 않았어요'}.`;
    }
    if (key === 'op_income') {
      const m = ratio(v.op_income, v.revenue);
      if (m == null) return `영업이익은 ${here}이에요. ` + (need(['매출액', v.revenue]) || '매출액이 0 이하라 영업이익률은 계산하지 않았어요.');
      const loss = v.op_income < 0 ? ` 영업이익이 0보다 작아 본업 비용이 매출보다 ${amount(-v.op_income)} 많았어요(영업손실).` : ` 100원어치 팔아 본업으로 약 ${Math.round(m)}원이 남은 셈이에요.`;
      return `영업이익 ${here} ÷ 매출액 ${amount(v.revenue)} = 영업이익률 ${pct1(m)}.` + loss;
    }
    if (key === 'net_income') {
      if (!finite(v.op_income)) return `당기순이익은 ${here}이에요. 영업이익이 ${MISSING}이라 둘의 차이는 계산하지 않았어요.`;
      const d = v.net_income - v.op_income;
      return `당기순이익은 ${here}으로 영업이익보다 ${amount(Math.abs(d))} ${d > 0 ? '많아요' : d < 0 ? '적어요' : '차이가 없어요'}.` + (d ? ` 이자·투자·세금 같은 본업 밖 손익이 반영된 차이예요.` : '');
    }
    if (key === 'total_assets') return `${year}년 말 회사가 가진 것 전부가 ${here}이에요. 아래 부채와 자본이 이 자산을 어디서 마련했는지 보여 줘요.`;
    if (key === 'total_liabilities') {
      const d = ratio(v.total_liabilities, v.total_equity);
      if (d == null) return `부채총계는 ${here}이에요. ` + (need(['자본총계', v.total_equity]) || '자본총계가 0 이하라 부채비율은 계산하지 않았어요.');
      return `부채 ${here} ÷ 자본 ${amount(v.total_equity)} = 부채비율 ${pct1(d)}. 자본 100원당 부채가 약 ${Math.round(d)}원이에요. 업종마다 보통 수준이 달라요.`;
    }
    if (key === 'total_equity') {
      const e = ratio(v.total_equity, v.total_assets);
      const head = e == null ? `자본총계는 ${here}이에요. ` + (need(['자산총계', v.total_assets]) || '자산총계가 0 이하라 자기자본비율은 계산하지 않았어요.')
        : `자본 ${here} ÷ 자산 ${amount(v.total_assets)} = 자기자본비율 ${pct1(e)}. 자산 100원 중 약 ${Math.round(e)}원을 자본으로 마련했어요.`;
      if (!finite(v.total_liabilities) || !finite(v.total_assets)) return head;
      const sum = v.total_liabilities + v.total_equity, gap = sum - v.total_assets;
      return head + ` 부채 + 자본 = ${amount(sum)}` + (eok(sum) === eok(v.total_assets) ? `으로 자산과 같아요.` : `으로 자산과 ${amount(Math.abs(gap))} 차이가 나요.`);
    }
    if (key === 'operating_cf') {
      if (!finite(v.net_income)) return `영업활동현금흐름은 ${here}이에요. 당기순이익이 ${MISSING}이라 둘의 차이는 계산하지 않았어요.`;
      const d = v.operating_cf - v.net_income;
      return `영업활동현금흐름은 ${here}으로 당기순이익 ${amount(v.net_income)}보다 ${amount(Math.abs(d))} ${d > 0 ? '많아요' : d < 0 ? '적어요' : '차이가 없어요'}.` + (d ? ' 외상 거래나 감가상각처럼 장부의 이익과 실제 현금이 움직이는 시점이 다를 때 이런 차이가 생겨요.' : '');
    }
    return name + ' ' + here;
  }
  const sourceText = (row, year) => !row?.source_name ? `출처 ${MISSING}`
    : `${/OFS/.test(row.source_name) ? row.source_name.replace(/\(OFS\)/, '').trim() + ' 별도재무제표' : row.source_name}, ${year}년` + (row.rcept_no ? ` · 접수번호 ${row.rcept_no}` : '');
  function statement(r, year) {
    if (!r || r.kind !== 'general') return null;
    const cells = Object.fromEntries(STATEMENT.map(s => [s.key, lineRow(r, s.key, year)]));
    const v = Object.fromEntries(STATEMENT.map(s => [s.key, cells[s.key].value]));
    const prev = {revenue: lineRow(r, 'revenue', year - 1).value};
    const lines = STATEMENT.map(s => ({...s, value: v[s.key], text: amount(v[s.key]), fact: lineFact(s.key, v, prev, year)}));
    const firstRow = STATEMENT.map(s => cells[s.key].row).find(Boolean);
    return {company: r.card?.name || MISSING, year, lines, source: sourceText(firstRow, year)};
  }
  // 2026-10-30 승연: 실제 회사의 7줄만으로는 배운 걸 써 볼 곳이 적다. 표준 양식(가상 회사·억원 예시)을 한 줄씩 읽고,
  // 원하면 실제 값이 있는 7줄만 고른 회사 숫자로 바꿔 본다. 예시 숫자는 합계·차감·대차가 맞게 만들었다.
  // kind: line 보통 줄, sub 소계, total 합계. sign: 빼는 줄은 -1. key: 실제 회사 값과 연결되는 줄.
  const STANDARD = [
    {section: '손익계산서', label: '매출액', ex: 100, kind: 'total', key: 'revenue', meaning: '1년 동안 상품·서비스를 팔아 번 돈 전부예요. 표의 맨 윗줄이에요.', tip: '작년보다 늘었는지, 같은 업종 회사와 규모가 어떤지 먼저 봐요.'},
    {section: '손익계산서', label: '매출원가', ex: -60, kind: 'line', meaning: '판 상품을 만들거나 사 오는 데 직접 든 돈이에요. 재료비, 제조 인건비 같은 것이 들어가요.', tip: '서비스 회사는 매출원가가 없거나 작게 잡히기도 해요.'},
    {section: '손익계산서', label: '매출총이익', ex: 40, kind: 'sub', meaning: '매출액 − 매출원가. 물건 자체로 남긴 돈이에요.', tip: '매출총이익 ÷ 매출액을 매출총이익률이라고 해요. 가격을 얼마나 받는지 보여 줘요.'},
    {section: '손익계산서', label: '판매비와관리비', ex: -25, kind: 'line', meaning: '팔고 관리하는 데 든 돈이에요. 사무직 월급, 광고비, 임대료, 감가상각비 등이 들어가요.', tip: '줄여서 판관비라고 해요. 매출보다 빨리 늘면 이익이 줄어요.'},
    {section: '손익계산서', label: '영업이익', ex: 15, kind: 'sub', key: 'op_income', meaning: '매출총이익 − 판관비. 본업으로 번 돈이에요.', tip: '영업이익 ÷ 매출액이 영업이익률이에요. 회사 점수에도 쓰는 핵심 줄이에요.'},
    {section: '손익계산서', label: '영업외수익', ex: 3, kind: 'line', meaning: '본업 밖에서 들어온 돈이에요. 이자수익, 배당금, 환율로 생긴 이익 등이 있어요.', tip: '해마다 크게 바뀔 수 있어 영업이익과 따로 봐요.'},
    {section: '손익계산서', label: '영업외비용', ex: -2, kind: 'line', meaning: '본업 밖에서 나간 돈이에요. 빌린 돈의 이자, 환율로 생긴 손실 등이 있어요.', tip: '이자비용이 크면 빚이 많다는 신호일 수 있어 부채와 함께 봐요.'},
    {section: '손익계산서', label: '법인세비용차감전순이익', ex: 16, kind: 'sub', meaning: '영업이익 + 영업외수익 − 영업외비용. 세금 내기 전 이익이에요.', tip: '세전이익이라고도 해요.'},
    {section: '손익계산서', label: '법인세비용', ex: -4, kind: 'line', meaning: '이익에 붙는 세금이에요.', tip: '세율은 이익 규모와 세금 혜택에 따라 회사마다 달라요.'},
    {section: '손익계산서', label: '당기순이익', ex: 12, kind: 'total', key: 'net_income', meaning: '세금까지 빼고 마지막에 남은 이익이에요.', tip: '주주에게 돌아갈 몫이에요. 일회성 손익이 섞일 수 있어 영업이익과 같이 봐요.'},
    {section: '재무상태표', label: '현금및현금성자산', ex: 30, kind: 'line', indent: 1, meaning: '바로 쓸 수 있는 돈이에요. 통장 잔고, 3개월 안에 찾을 수 있는 예금 등이에요.', tip: '아래 현금흐름표의 기말 현금과 같은 금액이에요.'},
    {section: '재무상태표', label: '매출채권', ex: 30, kind: 'line', indent: 1, meaning: '물건을 팔고 아직 못 받은 돈(외상값)이에요.', tip: '매출보다 빨리 늘면 돈을 늦게 받고 있다는 뜻일 수 있어요.'},
    {section: '재무상태표', label: '재고자산', ex: 20, kind: 'line', indent: 1, meaning: '팔려고 갖고 있는 상품·재료예요.', tip: 'IT·서비스 회사는 재고가 거의 없기도 해요.'},
    {section: '재무상태표', label: '유동자산', ex: 80, kind: 'sub', meaning: '1년 안에 현금으로 바꿀 수 있는 자산이에요.', tip: '유동자산 ÷ 유동부채가 유동비율이에요. 1년 안에 갚을 빚을 감당할 힘을 봐요.'},
    {section: '재무상태표', label: '유형자산', ex: 90, kind: 'line', indent: 1, meaning: '건물, 기계, 컴퓨터처럼 형태가 있는 오래 쓰는 자산이에요.', tip: '해마다 감가상각으로 장부 금액이 줄어요.'},
    {section: '재무상태표', label: '무형자산', ex: 30, kind: 'line', indent: 1, meaning: '소프트웨어, 특허, 영업권처럼 형태가 없는 자산이에요.', tip: '핀테크·IT 회사는 이 줄이 큰 경우가 많아요.'},
    {section: '재무상태표', label: '비유동자산', ex: 120, kind: 'sub', meaning: '1년 넘게 쓰거나 갖고 있을 자산이에요.', tip: ''},
    {section: '재무상태표', label: '자산총계', ex: 200, kind: 'total', key: 'total_assets', meaning: '유동자산 + 비유동자산. 회사가 가진 것 전부예요.', tip: '자산 = 부채 + 자본. 아래 두 덩어리를 더하면 이 금액이 돼요.'},
    {section: '재무상태표', label: '매입채무', ex: 20, kind: 'line', indent: 1, meaning: '재료·상품을 사고 아직 안 낸 돈(외상으로 산 돈)이에요.', tip: ''},
    {section: '재무상태표', label: '단기차입금', ex: 30, kind: 'line', indent: 1, meaning: '1년 안에 갚아야 하는 빌린 돈이에요.', tip: '이자가 붙는 빚이라 매입채무와 성격이 달라요.'},
    {section: '재무상태표', label: '유동부채', ex: 50, kind: 'sub', meaning: '1년 안에 갚아야 하는 빚이에요.', tip: ''},
    {section: '재무상태표', label: '장기차입금', ex: 30, kind: 'line', indent: 1, meaning: '1년 넘게 있다가 갚는 빌린 돈이에요.', tip: ''},
    {section: '재무상태표', label: '비유동부채', ex: 30, kind: 'sub', meaning: '1년이 지나서 갚아도 되는 빚이에요.', tip: ''},
    {section: '재무상태표', label: '부채총계', ex: 80, kind: 'total', key: 'total_liabilities', meaning: '유동부채 + 비유동부채. 남에게 갚아야 할 돈 전부예요.', tip: '부채 ÷ 자본이 부채비율이에요.'},
    {section: '재무상태표', label: '자본금', ex: 40, kind: 'line', indent: 1, meaning: '주주가 처음과 증자 때 넣은 돈 중 주식 액면 금액이에요.', tip: ''},
    {section: '재무상태표', label: '이익잉여금', ex: 80, kind: 'line', indent: 1, meaning: '그동안 번 순이익 중 배당하지 않고 회사에 쌓아 둔 돈이에요.', tip: '적자가 이어지면 줄고, 마이너스(결손금)가 되기도 해요.'},
    {section: '재무상태표', label: '자본총계', ex: 120, kind: 'total', key: 'total_equity', meaning: '자산 − 부채. 주주의 몫이에요.', tip: '자본 ÷ 자산이 자기자본비율이에요. 자본이 마이너스면 자본잠식이에요.'},
    {section: '현금흐름표', label: '영업활동현금흐름', ex: 18, kind: 'line', key: 'operating_cf', meaning: '본업으로 실제 들어오고 나간 현금이에요.', tip: '순이익보다 꾸준히 작으면 외상이나 재고에 돈이 묶이는지 봐요.'},
    {section: '현금흐름표', label: '투자활동현금흐름', ex: -10, kind: 'line', meaning: '설비·소프트웨어를 사거나 다른 회사에 투자하며 쓴 현금이에요. 보통 마이너스예요.', tip: '마이너스가 크면 미래를 위해 많이 쓰고 있다는 뜻일 수 있어요.'},
    {section: '현금흐름표', label: '재무활동현금흐름', ex: -5, kind: 'line', meaning: '돈을 빌리거나 갚고, 배당을 주며 생긴 현금이에요.', tip: '플러스면 돈을 새로 마련했고, 마이너스면 갚거나 나눠 줬다는 뜻이에요.'},
    {section: '현금흐름표', label: '현금의 증감', ex: 3, kind: 'sub', meaning: '영업 + 투자 + 재무. 한 해 동안 현금이 늘거나 준 금액이에요.', tip: ''},
    {section: '현금흐름표', label: '기초 현금', ex: 27, kind: 'line', meaning: '한 해를 시작할 때 갖고 있던 현금이에요.', tip: ''},
    {section: '현금흐름표', label: '기말 현금', ex: 30, kind: 'total', meaning: '기초 현금 + 현금의 증감. 한 해를 마칠 때 남은 현금이에요.', tip: '재무상태표의 현금및현금성자산과 같아요.'}
  ];
  const READER = {statement, statementYears, lines: STATEMENT, sections: SECTIONS, amount, standard: STANDARD};
  const CORE = {terms: TERMS, templates: TEMPLATES, examples, generate, round, reader: READER};
  globalThis.COMPICKQuizCore = CORE;
  if (typeof document === 'undefined') return;

  // 괄호·% 앞뒤에서 단어가 끊기지 않게 낱말 이음표(U+2060)로 묶는다 (2026-10-30 줄바꿈 검사)
  const WJ = '\u2060';
  const glue = t => String(t).replace(/([^\s\u2060])\(/g, '$1' + WJ + '(').replace(/\)([^\s\u2060.,!?·…])/g, ')' + WJ + '$1').replace(/%([가-힣])/g, '%' + WJ + '$1');
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = glue(text); return e; };
  const button = (text, fn, cls = '') => { const b = el('button', cls, text); b.type = 'button'; b.addEventListener('click', fn); return b; };
  const reports = () => ['general', 'finance'].flatMap(k => window.COMPICKDataInternals?.reports(k) || []);
  const STORAGE = 'compick.kokki.quiz.v1';
  // 2026-10-31: 문제는 tools/build_quiz_bank.py가 미리 만든 quiz-bank.json에서 고른다(정답·숫자는 코드, 문장은 Claude).
  // 은행을 못 읽으면 예전 생성기(round)로 대신한다. 앱 실행 중에는 API를 부르지 않는다.
  const BANK_URL = 'quiz-bank.json?v=20261031-bank2';
  let bankPromise = null;
  const loadBank = () => (bankPromise ??= fetch(BANK_URL).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(b => (Array.isArray(b.questions) ? b.questions : []).filter(q => Array.isArray(q.options) && q.options.length === 4 && q.options.includes(q.answer)))
    .catch(() => { bankPromise = null; return []; }));
  const TYPE_NAMES = {meaning: '뜻 읽기', compare: '숫자 비교', calc: '직접 계산', trap: '함정 비교', trend: '흐름 읽기', cash: '이익과 현금'};
  function bankRound(bank, rng = Math.random) {
    const solved = new Set(progress.filter(x => x.correct).map(x => x.question_key));
    // 아직 맞히지 못한 문제를 먼저, 유형이 고루 섞이게 고른다
    const fresh = shuffle(bank.filter(q => !solved.has(q.key)), rng), pool = fresh.length >= 5 ? fresh : shuffle(bank, rng);
    const picked = [], types = new Set();
    pool.forEach(q => { if (picked.length < 5 && !types.has(q.type)) { picked.push(q); types.add(q.type); } });
    pool.forEach(q => { if (picked.length < 5 && !picked.includes(q)) picked.push(q); });
    return shuffle(picked, rng);
  }
  // 콕이 성장: 서로 다른 문제를 맞힌 수로 단계를 정한다. 새 그림(kokki-grow-N.png)이 없으면 기존 표정 그림을 쓴다.
  const STAGES = [
    {min: 0, name: '알 속 콕이', img: 'kokki-grow-1', fallback: 'kokki-basic'},
    {min: 10, name: '아기 콕이', img: 'kokki-grow-2', fallback: 'kokki-curious'},
    {min: 30, name: '학생 콕이', img: 'kokki-grow-3', fallback: 'kokki-focus'},
    {min: 60, name: '졸업 콕이', img: 'kokki-grow-4', fallback: 'kokki-proud'}
  ];
  const solvedCount = () => new Set(progress.filter(x => x.correct).map(x => x.question_key)).size;
  const stageOf = n => STAGES.reduce((s, x, i) => (n >= x.min ? i : s), 0);
  const BADGES = 'compick.kokki.badges.v1';
  const badgeKey = () => String(owner ?? 'guest');
  const badgeRead = () => { try { const v = JSON.parse(localStorage.getItem(BADGES) || '{}'); return Number(v[badgeKey()]) || 0; } catch { return 0; } };
  const badgeAdd = () => { try { const v = JSON.parse(localStorage.getItem(BADGES) || '{}'); localStorage.setItem(BADGES, JSON.stringify({...v, [badgeKey()]: (Number(v[badgeKey()]) || 0) + 1})); } catch { /* 저장 못 해도 이번 화면에는 보여 준다 */ } };
  let stageAtStart = 0, badgeGiven = false;
  let dialog = null, returnFocus = null, activeTab = 'cards', questions = [], index = 0, selections = [], progress = [], owner = null, loadToken = 0;
  let saveMessage = '', noQuestions = false;
  const guestRead = () => { try { const v = JSON.parse(localStorage.getItem(STORAGE) || '[]'); return Array.isArray(v) ? v.filter(x => typeof x.question_key === 'string' && typeof x.correct === 'boolean') : []; } catch { return []; } };
  const apiCall = (action, params = {}) => new Promise(resolve => {
    if (!window.COMPICKLive?.call) { resolve({ok: false}); return; }
    window.COMPICKLive.call(action, params, resolve);
  });
  // 2026-10-31: 회원 저장이 실패한 답변은 계정별로 이 브라우저에 보관했다가 다음에 다시 보낸다(성장이 멈추지 않게)
  const PENDING = 'compick.kokki.quiz.pending.v1';
  const pendingRead = account => { try { const v = JSON.parse(localStorage.getItem(PENDING) || '{}')[account]; return Array.isArray(v) ? v : []; } catch { return []; } };
  const pendingWrite = (account, list) => { try { const v = JSON.parse(localStorage.getItem(PENDING) || '{}'); if (list.length) v[account] = list; else delete v[account]; localStorage.setItem(PENDING, JSON.stringify(v)); } catch { /* 보관 못 해도 이번 화면 진도는 유지 */ } };
  // 2026-11-03: 한 번 맞힌 문제는 나중에 틀려도 맞힌 문제로 남긴다(서버 quiz_save와 같은 규칙)
  const keepCorrect = (list, e) => ({...e, correct: e.correct || list.some(x => x.question_key === e.question_key && x.correct)});
  const merge = (list, extra) => [...list.filter(x => !extra.some(e => e.question_key === x.question_key)), ...extra.map(e => keepCorrect(list, e))];
  async function flushPending(account) {
    let rest = pendingRead(account), last = null;
    for (const e of [...rest]) {
      const res = await apiCall('quiz_save', {question_key: e.question_key, correct: e.correct, expected_user_id: account});
      if (owner !== account) return null;
      if (!res.ok) break;
      last = res.data.answers; rest = rest.filter(x => x.question_key !== e.question_key); pendingWrite(account, rest);
    }
    return {answers: last, rest};
  }
  async function loadProgress() {
    const token = ++loadToken;
    owner = window.COMPICKLive?.account?.id ?? null;
    const account = owner;
    progress = account == null ? guestRead() : [];
    saveMessage = account == null ? '진도는 이 브라우저에 저장돼요.' : '회원 진도를 불러오는 중이에요.';
    refreshProgress();
    if (account == null) return;
    const res = await apiCall('quiz_progress', {expected_user_id: account});
    if (token !== loadToken || owner !== account) return;
    if (res.ok) {
      progress = res.data.answers; saveMessage = '회원 진도는 계정에 저장돼요.';
      if (pendingRead(account).length) {
        const flushed = await flushPending(account);
        if (!flushed || token !== loadToken) return;
        progress = merge(flushed.answers || progress, flushed.rest);
        if (flushed.rest.length) saveMessage = `저장하지 못한 답변 ${flushed.rest.length}개를 이 브라우저에 보관 중이에요.`;
      }
    } else {
      progress = merge(progress, pendingRead(account));
      saveMessage = '회원 진도를 불러오지 못했어요. 이 브라우저에 보관한 기록으로 보여 드려요.';
    }
    refreshProgress();
  }
  function refreshProgress() {
    const node = dialog?.querySelector('.kq-progress');
    if (!node) return;
    updatePracticeHome();
    node.textContent = `연습 기록 ${progress.length}문제 · 맞힌 문제 ${progress.filter(x => x.correct).length}개 · ${saveMessage}`;
  }
  async function saveAnswer(q, correct) {
    const account = owner;
    const entry = {question_key: q.key, correct, answered_at: new Date().toISOString()};
    if (account == null) {
      progress = merge(progress, [entry]);
      try { localStorage.setItem(STORAGE, JSON.stringify(progress)); saveMessage = '진도는 이 브라우저에 저장돼요.'; }
      catch { saveMessage = '브라우저 저장을 사용할 수 없어 이번 화면에서만 진도를 표시해요.'; }
      refreshProgress(); return;
    }
    progress = merge(progress, [entry]); saveMessage = '답변을 저장하는 중이에요.'; refreshProgress();
    const res = await apiCall('quiz_save', {question_key: q.key, correct, expected_user_id: account});
    if (owner !== account) return;
    if (res.ok) { ++loadToken; progress = merge(res.data.answers, pendingRead(account)); saveMessage = '회원 진도는 계정에 저장돼요.'; }
    else { pendingWrite(account, merge(pendingRead(account), [entry])); saveMessage = '서버에 저장하지 못해 이 브라우저에 보관했어요. 다음에 열 때 다시 보내요.'; }
    refreshProgress();
    if (!res.ok && dialog) {
      const retry = button('답변 저장 다시 시도', () => { retry.remove(); saveAnswer(q, correct); }, 'kq-save-retry');
      dialog.querySelector('.kq-progress').append(' ', retry);
    }
  }
  function picture(name, fallback, cls) {
    const img = el('img', cls); img.alt = ''; img.setAttribute('aria-hidden', 'true'); img.decoding = 'async';
    img.addEventListener('error', () => { if (!img.dataset.fallback) { img.dataset.fallback = '1'; img.src = `illustrations/kokki/${fallback}.png`; } });
    img.src = `illustrations/kokki/${name}.png`; return img;
  }
  function growthCard(grew = false) {
    const n = solvedCount(), i = stageOf(n), stage = STAGES[i], next = STAGES[i + 1];
    const card = el('section', 'kq-growth' + (grew ? ' is-grew' : '')); card.setAttribute('aria-label', '콕이 성장 단계');
    const copy = el('div', 'kq-growth-copy');
    // 2026-11-02 팀 메모: '1단계 / 4단계'가 문제 진행 단계처럼 읽혔다. 맞힌 문제 수로 자라는 콕이 단계라고 밝힌다
    copy.append(el('small', '', grew ? '콕이가 자랐어요!' : `콕이 성장 ${i + 1}단계 (전체 ${STAGES.length}단계)`), el('strong', '', stage.name),
      el('p', '', next ? `맞힌 문제 ${n}개 · 다음 단계까지 ${next.min - n}문제` : `맞힌 문제 ${n}개 · 마지막 단계예요`),
      el('p', 'kq-growth-help', '문제를 맞힐수록 콕이가 단계별로 성장해요.'));
    const bar = el('div', 'kq-growth-bar'), fill = el('span');
    fill.style.width = (next ? Math.min(100, (n - stage.min) / (next.min - stage.min) * 100) : 100) + '%';
    bar.setAttribute('role', 'progressbar'); bar.setAttribute('aria-valuemin', String(stage.min)); bar.setAttribute('aria-valuemax', String(next ? next.min : n)); bar.setAttribute('aria-valuenow', String(n));
    bar.append(fill); copy.append(bar);
    const badges = badgeRead(); if (badges) copy.append(el('p', 'kq-growth-badges', `만점 배지 ${badges}개`));
    card.append(picture(stage.img, stage.fallback, 'kq-growth-img'), copy); return card;
  }
  // 2026-11-02 CLASS-06: 5문제 연습 첫 화면을 시안대로(제목 → 현재 단계 상자 → 성장 4단계 → 시작 버튼) 바꾼다.
  // 단계 카드를 누르면 그 단계 안내만 미리 보여 주고, 실제 진도(맞힌 문제 수)는 바꾸지 않는다.
  let previewStage = null;
  const stageNeed = (s, i) => (i ? `누적 정답 ${s.min}개` : `시작 · 정답 ${s.min}개`);
  // display-copy.js가 화면 글자의 '·'를 ', '로 바꾼다. 시안의 가운뎃점은 CSS 글자(.kq-dot)로 그려 그대로 보이게 한다.
  const dotted = (cls, a, b) => { const node = el('span', cls), dot = el('span', 'kq-dot'); dot.setAttribute('aria-hidden', 'true'); node.append(document.createTextNode(a + ' '), dot, document.createTextNode(' ' + b)); return node; };
  function practiceStatus(box) {
    const n = solvedCount(), i = stageOf(n), stage = STAGES[i], next = STAGES[i + 1];
    const top = el('div', 'kq-practice-status-top');
    const count = el('p', 'kq-practice-count'); count.append(document.createTextNode('누적 정답 '), el('strong', '', String(n)), document.createTextNode('개'));
    top.append(dotted('kq-stage-pill', `${i + 1}단계`, stage.name), count);
    const bar = el('div', 'kq-growth-bar kq-practice-bar'), fill = el('span');
    fill.style.width = (next ? Math.min(100, (n - stage.min) / (next.min - stage.min) * 100) : 100) + '%';
    bar.setAttribute('role', 'progressbar'); bar.setAttribute('aria-label', next ? `'${next.name}'까지 진행 정도` : '콕이 성장 진행 정도');
    bar.setAttribute('aria-valuemin', String(stage.min)); bar.setAttribute('aria-valuemax', String(next ? next.min : n)); bar.setAttribute('aria-valuenow', String(n)); bar.append(fill);
    box.replaceChildren(top, el('p', 'kq-practice-next', next ? `${next.min - n}개 더 맞히면 '${next.name}'로 변해요.` : '네 단계를 모두 마쳤어요. 콕이가 졸업했어요.'), bar);
    const badges = badgeRead(); if (badges) box.append(el('p', 'kq-practice-badges', `지금까지 받은 만점 배지 ${badges}개`));
  }
  function stagePreviewText(p, current) {
    const s = STAGES[p], rest = s.min - solvedCount();
    if (p === current) return `${p + 1}단계 '${s.name}': 지금 콕이의 모습이에요.`;
    if (p < current) return `${p + 1}단계 '${s.name}': ${p ? stageNeed(s, p) : '시작'}에서 지나온 모습이에요.`;
    return `${p + 1}단계 '${s.name}': 누적 정답 ${s.min}개가 되면 이 모습이 돼요. 지금부터 ${rest}개 더 맞히면 돼요.`;
  }
  function stageCards(list, note) {
    const current = stageOf(solvedCount());
    list.replaceChildren(...STAGES.map((s, i) => {
      const card = button('', () => { previewStage = i; stageCards(list, note); list.children[i]?.focus(); }, 'kq-stage-card');
      card.classList.toggle('is-current', i === current); card.classList.toggle('is-preview', i === previewStage);
      card.setAttribute('aria-pressed', String(i === previewStage));
      card.setAttribute('aria-label', `${i + 1}단계 ${s.name}, ${stageNeed(s, i)}${i === current ? ', 지금 단계' : ''}. 눌러서 안내 미리 보기`);
      card.append(el('small', 'kq-stage-step', `${i + 1}단계`), picture(s.img, s.fallback, 'kq-stage-img'), el('strong', '', s.name), i ? el('span', 'kq-stage-need', stageNeed(s, i)) : dotted('kq-stage-need', '시작', `정답 ${s.min}개`));
      if (i === current) card.append(el('span', 'kq-stage-now', '지금'));
      return card;
    }));
    note.textContent = previewStage == null ? '' : stagePreviewText(previewStage, current);
    note.hidden = previewStage == null;
  }
  function badgeIcon() {
    const ns = 'http://www.w3.org/2000/svg', svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24'); svg.setAttribute('width', '18'); svg.setAttribute('height', '18'); svg.setAttribute('aria-hidden', 'true');
    [['circle', {cx: 12, cy: 9, r: 6}], ['path', {d: 'M8.5 14 7 21l5-2.6L17 21l-1.5-7'}]].forEach(([tag, attrs]) => {
      const node = document.createElementNS(ns, tag); Object.entries(attrs).forEach(([k, v]) => node.setAttribute(k, String(v)));
      node.setAttribute('fill', 'none'); node.setAttribute('stroke', 'currentColor'); node.setAttribute('stroke-width', '1.7'); node.setAttribute('stroke-linejoin', 'round'); svg.append(node);
    });
    return svg;
  }
  function practiceHome() {
    const home = el('div', 'kq-practice');
    const title = el('h3', 'kq-practice-title'); title.tabIndex = -1;
    title.append(document.createTextNode(glue('5문제씩 연습하고,')), el('br'), document.createTextNode(glue('정답을 쌓아 콕이를 성장시켜요.')));
    const lead = el('p', 'kq-practice-lead'); lead.append(document.createTextNode(glue('실제 회사의 공시값으로 풀어요.')), el('br'), document.createTextNode(glue('틀려도 괜찮아요. 풀이를 보며 하나씩 익혀 보세요.')));
    const status = el('section', 'kq-practice-status'); status.setAttribute('aria-label', '지금 콕이 단계'); practiceStatus(status);
    const grow = el('section', 'kq-stage-section'); grow.setAttribute('aria-labelledby', 'kq-stage-heading');
    const heading = el('h4', '', '콕이는 이렇게 자라요'); heading.id = 'kq-stage-heading';
    const list = el('div', 'kq-stage-list'), note = el('p', 'kq-stage-preview'); note.setAttribute('aria-live', 'polite');
    stageCards(list, note);
    grow.append(heading, el('p', 'kq-stage-help', '모습을 눌러 단계별 안내를 미리 볼 수 있어요.'), list, note);
    const rule = el('p', 'kq-practice-rule'); rule.append(document.createTextNode(glue('정답 수는 연습할 때마다 누적돼요.')), el('br'), document.createTextNode(glue('같은 문제를 다시 맞혀도 중복으로 계산하지 않아요.')));
    home.append(title, lead, status, grow, rule);
    if (noQuestions) home.append(el('p', 'kq-practice-error', '문제로 쓸 공시값을 아직 불러오지 못했어요. 잠시 후 다시 시작해 주세요.'));
    const badge = el('p', 'kq-practice-badge'); badge.append(badgeIcon(), el('span', '', '한 번의 연습에서 5문제 모두 맞히면 만점 배지를 받아요.'));
    home.append(button(noQuestions ? '다시 불러와 시작' : '5문제 시작하기', startRound, 'kq-primary kq-practice-start'), badge);
    return home;
  }
  // 회원 진도는 창을 연 뒤에 도착한다. 첫 화면이 열려 있으면 상자와 카드만 새 진도로 바꾼다.
  function updatePracticeHome() {
    const status = dialog?.querySelector('.kq-practice-status'), list = dialog?.querySelector('.kq-stage-list'), note = dialog?.querySelector('.kq-stage-preview');
    if (status) practiceStatus(status);
    if (list && note) stageCards(list, note);
  }
  const kokki = mood => {
    // 사용자가 준 동작 시트를 그대로 표시한다. report.png는 캐릭터가 아닌 서류 소품이다.
    const poses = {report: [1110, 130, 300, 254], compare: [1100, 435, 330, 245], cheer: [600, 720, 330, 245]};
    if (!poses[mood]) { const img = el('img', 'kq-kokki'); img.src = `illustrations/kokki/kokki-${mood}.png`; img.alt = ''; img.setAttribute('aria-hidden', 'true'); return img; }
    const [x, y, w, h] = poses[mood], wrap = el('span', 'kq-kokki kq-action-pose'), crop = el('span', 'kq-action-crop'), img = el('img');
    wrap.setAttribute('aria-hidden', 'true'); crop.style.aspectRatio = w + ' / ' + h;
    img.alt = ''; img.decoding = 'async'; img.draggable = false;
    Object.assign(img.style, {width: 1536 / w * 100 + '%', height: 1024 / h * 100 + '%', left: -x / w * 100 + '%', top: -y / h * 100 + '%'});
    img.src = 'illustrations/kokki/kokki-actions-sheet.png';
    crop.append(img); wrap.append(crop); return wrap;
  };
  let lessonIndex = 0, chosen = [];
  // 학습 분류는 개념 기준. kind는 현재 확보한 공시 예제를 찾는 데만 사용한다.
  const sectorSpecific = t => String(t.key || '').startsWith('sb_') && t.key !== 'sb_roe';
  const groupOf = t => t.key.startsWith('nps_') || t.key === 'employment_regular_ratio' ? '고용 지표'
    : sectorSpecific(t) ? '업종별 지표'
    : ['debt_ratio', 'equity_ratio', 'current_ratio', 'operating_cf', 'cash_generation'].includes(t.key) ? '재무구조·현금흐름' : '성장·수익';
  const GROUPS = ['재무제표 기초', '성장·수익', '재무구조·현금흐름', '고용 지표', '업종별 지표'];
  const allLessons = [...BASICS.map((b, i) => ({...b, group: '재무제표 기초', id: 'basic-' + i})), ...TERMS.map(t => ({...t, group: groupOf(t), id: t.key}))];
  // 이전/다음 개념도 목차와 같은 순서로 이동한다.
  const LESSONS = GROUPS.flatMap(group => allLessons.filter(l => l.group === group));
  const BASIC_HINTS = ['세 장을 나란히 보면 장부의 이익과 실제 현금의 차이까지 살펴볼 수 있어요.', '자산은 돈을 어디에 썼는지, 부채와 자본은 그 돈을 어디서 마련했는지 보여 줘요.', '매출이 늘어도 비용이나 이자·세금이 늘면 남는 이익은 달라질 수 있어요.', '장부에 잡힌 매출과 입금 시점이 다를 수 있어요. 이익만 보지 말고 현금흐름도 함께 봐요.'];
  const READING_HINTS = {
    debt_ratio: '자본이 작거나 음수인 경우 비율 해석이 달라져요. 업종과 자본 금액을 함께 확인해요.',
    current_ratio: '100%만으로 결론 내리지 않고 현금, 매출채권, 재고의 구성도 살펴봐요.',
    operating_cf: '순이익과 다르게 움직이는지 같은 기간의 현금흐름을 함께 읽어요.',
    sb_bis_ratio: '다른 재무비율과 계산 기준이 달라요. 공시의 기준과 연도를 함께 확인해요.',
    sb_substandard_ratio: '대출 분류 기준이 담긴 비율이에요. 수치의 크기와 의미를 구분해서 읽어요.',
    sb_liquidity_ratio: '일반 기업의 유동비율과 달리 3개월 기준이에요. 두 비율을 섞어 비교하지 않아요.',
    nps_show_loss_rate_12m: '국민연금 상실자는 퇴사자와 같지 않아요. 납부예외 등이 포함되고 수집 시점에도 차이가 있어요.',
    nps_show_new_rate_12m: '새 가입에는 입사 외에 복직 등도 포함돼요. 채용 인원으로 그대로 읽지 않아요.',
    employment_regular_ratio: '비율과 함께 전체 직원 수, 기간제 직원 수를 확인해요.'
  };
  function lessonSelect(i, focus = true) { lessonIndex = i; readerMode = 'lesson'; activeTab = 'cards'; drawPanel(focus); }
  // 재무제표 읽기: 표준 양식(가상 회사 예시)을 한 줄씩. '관심 회사 숫자로 보기'를 켜면 실제 값이 있는 줄만 그 회사 숫자로 바뀐다.
  const STATEMENT_ENTRY = '재무제표 한 줄씩 읽기';
  let readerMode = 'lesson', stmtCorp = null, stmtYear = null, stmtStep = 0, stmtReal = false;
  const fintech = () => window.COMPICKDataInternals?.reports('general') || [];
  const exText = v => (v < 0 ? '(−) ' : '') + Math.abs(v).toLocaleString('ko-KR') + '억';
  function statementSelect(focus = true) {
    if (readerMode !== 'statement') {
      const pick = window.COMPICKDataInternals?.current?.();
      stmtCorp = pick?.kind === 'general' ? pick.card.corp_code : stmtCorp; stmtStep = 0;
    }
    readerMode = 'statement'; drawPanel(focus);
  }
  function drawStatement(reader) {
    const list = fintech(), r = list.find(x => x.card.corp_code === stmtCorp) || list[0];
    const hero = el('div', 'kq-lesson-heading'), copy = el('div');
    copy.append(el('p', 'kq-category', '재무제표 기초 · 표준 양식'));
    const title = el('h3', '', '표준 재무제표 같이 읽기'); title.id = 'kq-lesson-title'; title.tabIndex = -1;
    copy.append(title); hero.append(copy, kokki('report')); reader.append(hero);
    // 관심 회사 숫자로 보기
    const picker = el('div', 'kq-stmt-picker');
    const toggle = el('label', 'kq-stmt-toggle'), box = el('input'); box.type = 'checkbox'; box.checked = stmtReal && !!r;
    box.disabled = !r; toggle.append(box, el('span', '', '관심 회사 숫자로 보기'));
    box.addEventListener('change', () => { stmtReal = box.checked; drawPanel(false); dialog.querySelector('.kq-stmt-toggle input')?.focus(); });
    picker.append(toggle);
    let data = null;
    if (stmtReal && r) {
      stmtCorp = r.card.corp_code;
      const years = READER.statementYears(r);
      if (!years.includes(stmtYear)) stmtYear = years.includes(r.card.fiscal_year) ? r.card.fiscal_year : years[0];
      const company = el('label', 'kq-stmt-field'), csel = el('select'); company.append(el('span', '', '회사'), csel);
      list.forEach(x => { const o = el('option', '', x.card.name); o.value = x.card.corp_code; o.selected = x === r; csel.append(o); });
      csel.addEventListener('change', () => { stmtCorp = csel.value; drawPanel(false); dialog.querySelector('.kq-stmt-field select')?.focus(); });
      const yearBox = el('label', 'kq-stmt-field kq-stmt-year'), ysel = el('select'); yearBox.append(el('span', '', '연도'), ysel);
      years.forEach(y => { const o = el('option', '', y + '년'); o.value = y; o.selected = y === stmtYear; ysel.append(o); });
      ysel.addEventListener('change', () => { stmtYear = Number(ysel.value); drawPanel(false); dialog.querySelector('.kq-stmt-year select')?.focus(); });
      picker.append(company, yearBox);
      data = READER.statement(r, stmtYear);
    }
    reader.append(picker, el('p', 'kq-stmt-scope', data
      ? `색이 있는 ${READER.lines.length}줄만 ${data.company} ${data.year}년 공시 숫자(억원)예요. 나머지는 가상 회사 예시예요. 저축은행은 양식이 달라 핀테크·금융IT 회사만 골라요.`
      : '숫자는 가상 회사의 예시(억원)예요. 위아래 줄이 어떻게 더하고 빼지는지 따라가 보세요.'));
    const real = key => data?.lines.find(l => l.key === key);
    stmtStep = Math.min(Math.max(stmtStep, 0), STANDARD.length - 1);
    const sheet = el('div', 'kq-stmt-sheet');
    READER.sections.forEach(section => {
      const sec = el('section', 'kq-stmt-section'); sec.append(el('h4', '', section));
      STANDARD.forEach((line, i) => {
        if (line.section !== section) return;
        const hit = data && line.key ? real(line.key) : null;
        const value = hit ? hit.text : exText(line.ex);
        const b = button('', () => { stmtStep = i; drawPanel(false); dialog.querySelector('.kq-stmt-line.is-current')?.focus(); },
          'kq-stmt-line kq-stmt-' + line.kind + (line.indent ? ' is-indent' : '') + (hit ? ' is-real' : data ? ' is-example' : ''));
        b.append(el('span', '', line.label), el('strong', hit && hit.value == null ? 'is-missing' : '', value));
        b.setAttribute('aria-label', `${line.label} ${value}${hit ? '' : ' 예시'}`);
        if (i === stmtStep) { b.classList.add('is-current'); b.setAttribute('aria-current', 'step'); }
        sec.append(b);
      });
      sheet.append(sec);
    });
    reader.append(sheet);
    const line = STANDARD[stmtStep], hit = data && line.key ? real(line.key) : null;
    const talk = el('div', 'kq-feedback kq-stmt-talk'); talk.setAttribute('role', 'status'); talk.setAttribute('aria-live', 'polite');
    const words = el('div');
    words.append(el('small', 'kq-category', `${stmtStep + 1} / ${STANDARD.length} · ${line.section}`),
      el('strong', '', `${line.label} ${hit ? hit.text : exText(line.ex) + ' (예시)'}`), el('p', '', line.meaning));
    if (line.tip) words.append(el('p', 'kq-stmt-tip', '볼 때: ' + line.tip));
    if (hit) words.append(el('p', 'kq-stmt-fact', `${data.company}: ` + hit.fact));
    talk.append(kokki(hit && hit.value == null ? 'curious' : 'point'), words);
    // 표가 길어도 설명과 이전·다음 버튼이 늘 보이게 창 아래에 붙인다
    const dock = el('div', 'kq-stmt-dock'); dock.append(talk); reader.append(dock);
    const bottom = el('div', 'kq-lesson-bottom kq-stmt-bottom');
    bottom.append(el('small', 'kq-source', data ? '출처: ' + data.source : '예시 숫자는 설명을 위한 가상 회사예요.'));
    const prev = button('◂ 이전 줄', () => { stmtStep--; drawPanel(false); dialog.querySelector('.kq-stmt-prev')?.focus(); }, 'kq-secondary kq-stmt-prev'); prev.disabled = stmtStep === 0;
    const last = stmtStep === STANDARD.length - 1;
    bottom.append(prev, button(last ? '처음 줄로 ↺' : '다음 줄 ▸', () => { stmtStep = last ? 0 : stmtStep + 1; drawPanel(false); dialog.querySelector('.kq-stmt-next')?.focus(); }, 'kq-primary kq-stmt-next'));
    dock.append(bottom);
    // 고른 줄이 표에서 보이게(창 아래 설명에 가리지 않게) 스크롤
    requestAnimationFrame(() => {
      const cur = dialog?.querySelector('.kq-stmt-line.is-current'), dockNow = dialog?.querySelector('.kq-stmt-dock');
      if (!cur || !dockNow) return;
      cur.scrollIntoView({block: 'nearest'});
      let box = cur.parentElement; while (box && !/(auto|scroll)/.test(getComputedStyle(box).overflowY)) box = box.parentElement;
      const over = cur.getBoundingClientRect().bottom - dockNow.getBoundingClientRect().top + 10;
      if (box && over > 0) box.scrollTop += over;
    });
  }
  function basicVisual(i) {
    const box = el('div', 'kq-visual'); box.setAttribute('aria-label', '설명용 예시');
    const rows = i === 0 ? [['재무상태표', '어느 시점에', '가진 것과 마련한 돈'], ['손익계산서', '일정 기간에', '벌고 쓴 돈'], ['현금흐름표', '일정 기간에', '실제 들어오고 나간 돈']]
      : i === 1 ? [['자산', '1억원', '가진 가게'], ['부채', '6천만원', '빌린 돈'], ['자본', '4천만원', '내 돈']]
      : i === 2 ? [['매출', '100만원', '판 돈'], ['영업이익', '30만원', '본업 비용을 뺀 돈'], ['순이익', '20만원', '이자·세금까지 뺀 돈']]
      : [['장부에 잡힌 매출', '100만원', '외상 40만원 포함'], ['실제 받은 현금', '60만원', '나머지는 다음 달에']];
    rows.forEach((r, n) => {
      // 2026-11-02 팀 메모: 재무제표 3종은 셋째 줄('가진 것과 마련한 돈')이 핵심 뜻이라 강조한다
      const cell = el('div', 'kq-visual-cell'); cell.append(el('small', '', r[0]), el('strong', '', r[1]), el('span', i === 0 ? 'kq-visual-key' : '', r[2]));
      if (i === 1 && n > 0) cell.dataset.operator = n === 1 ? '=' : '+';
      if (i === 2 && n > 0) cell.dataset.operator = '→';
      box.append(cell);
    });
    return box;
  }
  function drawCards(panel) {
    const layout = el('div', 'kq-library'), nav = el('aside', 'kq-topic-nav'); nav.setAttribute('aria-label', '학습 목차');
    nav.append(el('p', 'kq-nav-heading', '하나씩 익혀요'), el('p', 'kq-nav-caption', `기초 ${BASICS.length}개 · 지표 ${TERMS.length}개 · 실제 재무제표`));
    const search = el('input', 'kq-topic-search'); search.type = 'search'; search.placeholder = '궁금한 용어 찾기'; search.setAttribute('aria-label', '학습 용어 검색');
    const list = el('div', 'kq-topic-list');
    function topics(query = '') {
      list.replaceChildren(); let found = 0;
      if (STATEMENT_ENTRY.toLowerCase().includes(query.trim().toLowerCase())) {
        list.append(el('p', 'kq-topic-group', '표 읽기 연습'));
        const item = button(STATEMENT_ENTRY, () => statementSelect(), 'kq-topic kq-topic-statement'); item.dataset.lesson = 'statement';
        item.setAttribute('aria-current', readerMode === 'statement' ? 'true' : 'false'); list.append(item); found++;
      }
      GROUPS.forEach(group => {
        const matches = LESSONS.map((l, i) => ({l, i})).filter(({l}) => l.group === group && l.name.toLowerCase().includes(query.trim().toLowerCase()));
        if (!matches.length) return;
        list.append(el('p', 'kq-topic-group', group));
        matches.forEach(({l, i}) => {
          const item = button(l.name, () => lessonSelect(i), 'kq-topic'); item.dataset.lesson = l.id;
          item.setAttribute('aria-current', readerMode === 'lesson' && i === lessonIndex ? 'true' : 'false'); list.append(item); found++;
        });
      });
      if (!found) list.append(el('p', 'kq-no-topic', '찾는 용어가 없어요. 다른 이름으로 검색해 보세요.'));
    }
    search.addEventListener('input', () => topics(search.value)); topics(); nav.append(search, list);
    const mobile = el('label', 'kq-mobile-topics'); mobile.append(el('span', '', '배울 개념'));
    const select = el('select'); select.setAttribute('aria-label', '배울 개념 선택');
    const practiceGroup = el('optgroup'); practiceGroup.label = '표 읽기 연습';
    const practiceOpt = el('option', '', STATEMENT_ENTRY); practiceOpt.value = 'statement'; practiceOpt.selected = readerMode === 'statement'; practiceGroup.append(practiceOpt); select.append(practiceGroup);
    GROUPS.forEach(group => { const optgroup = el('optgroup'); optgroup.label = group; LESSONS.forEach((l, i) => { if (l.group === group) { const opt = el('option', '', l.name); opt.value = i; opt.selected = readerMode === 'lesson' && i === lessonIndex; optgroup.append(opt); } }); select.append(optgroup); });
    select.addEventListener('change', () => select.value === 'statement' ? statementSelect() : lessonSelect(Number(select.value))); mobile.append(select);
    const reader = el('article', 'kq-lesson'); reader.setAttribute('aria-labelledby', 'kq-lesson-title');
    if (readerMode === 'statement') { reader.classList.add('kq-stmt'); drawStatement(reader); layout.append(nav, mobile, reader); panel.append(layout); return; }
    const l = LESSONS[lessonIndex], basic = lessonIndex < BASICS.length;
    const hero = el('div', 'kq-lesson-heading'), copy = el('div');
    copy.append(el('p', 'kq-category', l.group + (sectorSpecific(l) ? ' · 저축은행 기준' : '') + ' · ' + (lessonIndex + 1) + ' / ' + LESSONS.length));
    const title = el('h3', '', l.name); title.id = 'kq-lesson-title'; title.tabIndex = -1;
    copy.append(title); hero.append(copy, kokki('report')); reader.append(hero);
    reader.append(el('p', 'kq-lesson-lead', basic ? l.easy : EASY[l.key]?.[0] || withoutFormula(l.text)));
    if (sectorSpecific(l)) reader.append(el('p', 'kq-real-note kq-applicability', '저축은행 기준으로 설명하는 업종별 지표예요.'));
    if (basic) {
      reader.append(basicVisual(lessonIndex), el('p', 'kq-example-caption', '이해를 돕기 위한 가상 예시예요.'));
      const insight = el('section', 'kq-insight'); insight.append(el('h4', '', '이렇게 읽어 봐요'), el('p', '', BASIC_HINTS[lessonIndex])); reader.append(insight);
    } else {
      const practice = el('section', 'kq-mini-example'); practice.append(el('h4', '', '작은 숫자로 이해하기'), el('p', '', EASY[l.key]?.[1] || l.text)); reader.append(practice);
      const ex = examples(l, reports())[0];
      const real = el('section', 'kq-real-example'); real.append(el('span', 'kq-example-tag', '실제 공시에서 찾아보기'));
      if (ex) {
        real.append(el('p', 'kq-real-company', labelOf(ex, l)), el('strong', 'kq-real-value', valueText(l, ex.value)));
        if (l.key.startsWith('nps_')) real.append(el('p', 'kq-real-note', '국민연금 수집 자료 기준이며 회계연도 공시와 집계 기간이 달라요.'));
        // 2026-11-02 팀 메모: 버튼 이름대로 기업분석 보고서를 바로 연다(전에는 기업 탐색 상세로 가서 보고서를 다시 눌러야 했다).
        // 보고서에서 이전으로 돌아오면 이 재무 교실 화면을 다시 연다(classReturn, enhance 참고)
        const link = button('기업분석 보고서에서 확인 ↗', () => { classReturn = {screenId: window.COMPICK?.screenId, seenReport: false}; dialog.close(); window.COMPICKDataInternals?.select(ex.r, true); }, 'kq-analysis-link'); real.append(link);
      } else real.append(el('p', 'kq-real-note', '확인된 공시값을 불러오면 실제 회사의 예시를 보여 드려요.'));
      reader.append(real);
      const hint = el('section', 'kq-insight'); hint.append(el('h4', '', '함께 확인할 것'), el('p', '', READING_HINTS[l.key] || '같은 업종·같은 연도 회사와 비교해서 봐요. 지표 하나로 판단하지 않아요.')); reader.append(hint);
      const definition = el('details', 'kq-definition-detail'); definition.append(el('summary', '', '정의와 출처 확인'), el('p', '', l.text), el('small', 'kq-source', '정의 출처: ' + sourceLabel(l.source))); reader.append(definition);
    }
    const bottom = el('div', 'kq-lesson-bottom');
    if (lessonIndex > 0) bottom.append(button('← 이전 개념', () => lessonSelect(lessonIndex - 1), 'kq-secondary'));
    bottom.append(button(lessonIndex + 1 < LESSONS.length ? '다음 개념 →' : '처음 개념으로 ↺', () => lessonSelect((lessonIndex + 1) % LESSONS.length), 'kq-primary'));
    reader.append(bottom); layout.append(nav, mobile, reader); panel.append(layout);
  }
  async function startRound() {
    const bank = await loadBank();
    questions = bank.length >= 5 ? bankRound(bank) : round(reports());
    noQuestions = !questions.length; selections = []; chosen = []; index = 0;
    stageAtStart = stageOf(solvedCount()); badgeGiven = false; drawPanel(true);
  }
  function evidenceBox(q) {
    const details = el('details', 'kq-evidence'); details.append(el('summary', '', '사용한 공시값 확인'));
    q.evidence.forEach(e => {
      if (e.company) {
        const line = el('div', 'kq-evidence-row'), label = el('span', '', `${e.company} · ${e.year}년 · ${e.label}`);
        line.append(label, el('strong', '', e.display));
        if (e.url) { const a = el('a', 'kq-evidence-link', '공시 ↗'); a.href = e.url; a.target = '_blank'; a.rel = 'noopener'; line.append(a); }
        details.append(line); return;
      }
      const t = TERMS.find(t => t.key === e.term), year = e.year || e.r.card.fiscal_year;
      const row = [...(e.r.metrics || []), ...(e.r.trend || [])].find(x => x.metric_key === e.term && x.fiscal_year === year);
      const label = t?.name || row?.label || {revenue: '매출액', op_income: '영업이익', total_liabilities: '부채총계', total_equity: '자본총계', total_assets: '자산총계'}[e.term] || '공시값';
      const value = t ? valueText(t, e.value) : row?.display_text || eok(e.value) + '억원';
      const line = el('div', 'kq-evidence-row'); line.append(el('span', '', nameOf(e.r) + ' · ' + year + '년 · ' + label), el('strong', '', value)); details.append(line);
    });
    return details;
  }
  function drawQuiz(panel) {
    if (!questions.length) { panel.append(practiceHome()); return; }
    if (index === questions.length) {
      const score = selections.filter(Boolean).length, end = el('div', 'kq-welcome kq-result');
      if (score === questions.length && !badgeGiven) { badgeGiven = true; badgeAdd(); }
      end.append(kokki('cheer'), el('p', 'kq-category', '오늘의 연습 완료'), el('h3', '', `5문제 중 ${score}문제 정답`), el('p', '', '정답 수보다 중요한 건 숫자의 뜻을 이해한 거예요. 헷갈린 개념을 한 번 더 살펴봐요.'));
      if (score === questions.length) { const badge = el('div', 'kq-badge'); badge.append(picture('kokki-badge', 'kokki-happy', 'kq-badge-img'), el('strong', '', '만점 배지를 받았어요!')); end.append(badge); }
      end.append(growthCard(stageOf(solvedCount()) > stageAtStart));
      const review = el('div', 'kq-review-list');
      questions.forEach((q, i) => {
        const row = el('details', 'kq-review'); row.append(el('summary', '', (selections[i] ? '✓ ' : '다시 보기 · ') + (i + 1) + '번 ' + (TYPE_NAMES[q.type] || '문제')),
          el('p', '', q.stem), el('p', 'kq-review-answer', '정답: ' + q.answer), el('p', '', q.explanation));
        const template = TEMPLATES.find(t => t.id === q.key.split(':')[1]);
        const lessonKey = q.lesson_key || (template && TERMS[template.term].key), at = LESSONS.findIndex(l => l.key === lessonKey);
        if (at >= 0) row.append(button(LESSONS[at].name + ' 개념 다시 보기 →', () => { activeTab = 'cards'; lessonSelect(at); }, 'kq-analysis-link'));
        review.append(row);
      });
      end.append(review);
      const actions = el('div', 'kq-result-actions'); actions.append(button('개념 다시 살펴보기', () => { activeTab = 'cards'; drawPanel(true); }, 'kq-secondary'), button('새 문제 5개 풀기', startRound, 'kq-primary')); end.append(actions); panel.append(end); return;
    }
    const q = questions[index], answered = selections[index] !== undefined;
    const top = el('div', 'kq-question-top'); top.append(el('p', 'kq-step', `문제 ${index + 1} / 5`), el('span', 'kq-category', TYPE_NAMES[q.type] || '숫자 읽기')); panel.append(top);
    const track = el('div', 'kq-round-track'); track.setAttribute('aria-hidden', 'true'); questions.forEach((_, i) => { const bit = el('span', i < index ? 'is-done' : i === index ? 'is-current' : ''); track.append(bit); }); panel.append(track);
    const heading = el('h3', 'kq-question', q.stem); heading.tabIndex = -1; panel.append(heading);
    const options = el('div', 'kq-options'); options.setAttribute('role', 'group'); options.setAttribute('aria-label', '답변 선택');
    q.options.forEach((option, i) => {
      const b = button('', () => {
        if (selections[index] !== undefined) return;
        chosen[index] = option; selections[index] = option === q.answer; drawPanel(false); saveAnswer(q, selections[index]);
        dialog.querySelector('.kq-feedback')?.focus();
      }, 'kq-option');
      b.append(el('span', 'kq-option-index', String(i + 1)), el('span', 'kq-option-copy', option)); b.disabled = answered;
      if (answered && option === q.answer) { b.classList.add('kq-answer'); b.append(el('span', 'kq-answer-tag', '정답')); }
      else if (answered && option === chosen[index]) { b.classList.add('kq-wrong'); b.append(el('span', 'kq-answer-tag', '내 답')); }
      options.append(b);
    }); panel.append(options);
    if (answered) {
      const feedback = el('div', 'kq-feedback'); feedback.tabIndex = -1; feedback.setAttribute('role', 'status');
      const copy = el('div'); copy.append(el('strong', '', selections[index] ? '맞았어요. 이렇게 읽으면 돼요.' : '이 부분을 함께 짚어 봐요.'), el('p', '', q.explanation));
      feedback.append(kokki(q.type === 'compare' ? 'compare' : selections[index] ? 'happy' : 'point'), copy); panel.append(feedback, evidenceBox(q));
      const actions = el('div', 'kq-question-actions'); actions.append(button(index === 4 ? '결과 보기 →' : '다음 문제 →', () => { index++; drawPanel(true); }, 'kq-primary')); panel.append(actions);
    } else panel.append(el('p', 'kq-answer-hint', '답을 고르면 바로 풀이를 볼 수 있어요.'));
  }
  function drawPanel(focus = false) {
    if (!dialog) return;
    dialog.querySelectorAll('[role="tab"]').forEach(b => { const selected = b.dataset.tab === activeTab; b.setAttribute('aria-selected', String(selected)); b.tabIndex = selected ? 0 : -1; });
    const panel = dialog.querySelector('.kq-panel');
    // 같은 줄 읽기 화면을 다시 그릴 때는 읽던 위치를 유지한다(모바일에서 '다음 줄'을 눌러도 맨 위로 튀지 않게).
    const keep = !focus && readerMode === 'statement' ? [panel.querySelector('.kq-lesson.kq-stmt')?.scrollTop, panel.querySelector('.kq-topic-nav')?.scrollTop] : null;
    panel.replaceChildren(); panel.classList.toggle('is-quiz', activeTab === 'quiz'); panel.setAttribute('aria-labelledby', `kq-tab-${activeTab}`);
    if (activeTab === 'quiz') drawQuiz(panel); else drawCards(panel);
    refreshProgress(); panel.scrollTop = 0;
    if (keep) {
      const reader = panel.querySelector('.kq-lesson.kq-stmt'), nav = panel.querySelector('.kq-topic-nav');
      if (reader && keep[0] != null) reader.scrollTop = keep[0];
      if (nav && keep[1] != null) nav.scrollTop = keep[1];
      panel.querySelector('.kq-stmt-talk')?.scrollIntoView({block: 'nearest'});
    }
    if (focus) (panel.querySelector('#kq-lesson-title,.kq-question,.kq-practice-title,.kq-primary') || panel).focus();
  }
  function open(tab = 'cards') {
    previewStage = null;
    if (dialog?.open) { activeTab = tab; drawPanel(); return; }
    returnFocus = document.activeElement; activeTab = tab;
    dialog = el('dialog', 'kq-dialog'); dialog.setAttribute('aria-labelledby', 'kq-title');
    const header = el('header', 'kq-header'), copy = el('div'); copy.append(el('small', 'kq-eyebrow', '회사를 읽는 힘, 하나씩'), el('h2', '', '콕이의 재무 교실')); copy.querySelector('h2').id = 'kq-title';
    header.append(copy, button('닫기 ×', () => dialog.close(), 'kq-close'));
    // 2026-10-31: 5문제 연습을 다시 연다(문제 은행 + 콕이 성장). 10/30에는 품질 때문에 뺐었다.
    const tabs = el('div', 'kq-tabs'); tabs.setAttribute('role', 'tablist'); tabs.setAttribute('aria-label', '학습 방식');
    ['cards', 'quiz'].forEach((key, i) => {
      const b = button(i ? '5문제 연습' : '개념 익히기', () => { activeTab = key; drawPanel(true); }, 'kq-tab');
      b.id = `kq-tab-${key}`; b.dataset.tab = key; b.setAttribute('role', 'tab'); b.setAttribute('aria-controls', 'kq-panel');
      b.addEventListener('keydown', e => { if (['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) { e.preventDefault(); const next = e.key === 'Home' ? 0 : e.key === 'End' ? 1 : 1 - i; activeTab = next ? 'quiz' : 'cards'; drawPanel(); tabs.children[next].focus(); } }); tabs.append(b);
    });
    const progressNode = el('p', 'kq-progress'); progressNode.setAttribute('role', 'status');
    const panel = el('div', 'kq-panel'); panel.id = 'kq-panel'; panel.setAttribute('role', 'tabpanel'); panel.tabIndex = 0;
    dialog.append(header, tabs, panel, progressNode);
    const current = dialog;
    current.addEventListener('keydown', e => {
      if (e.key !== 'Tab') return;
      const nodes = [...current.querySelectorAll('button:not(:disabled),a[href],input:not(:disabled),select:not(:disabled),textarea:not(:disabled),summary,[tabindex="0"]')].filter(x => x.getClientRects().length);
      const first = nodes[0], last = nodes.at(-1);
      if (e.shiftKey && (document.activeElement === first || !nodes.includes(document.activeElement))) { e.preventDefault(); last?.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first?.focus(); }
    });
    current.addEventListener('close', () => { current.remove(); dialog = null; (returnFocus?.isConnected ? returnFocus : document.querySelector('.kq-entry'))?.focus({preventScroll: true}); });
    document.body.append(current); current.showModal(); drawPanel(true); loadProgress(); loadBank();
  }
  // 2026-10-30 승연: 홈·점수표 버튼 대신 위 메뉴에 둔다(어느 화면에서나 보이고, 홈의 주 행동과 겹치지 않게).
  // 데스크톱은 '커뮤니티' 옆, 모바일은 메뉴 창의 '커뮤니티' 아래.
  const BOOK = 'M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5v-15Z M4 20.5A2.5 2.5 0 0 0 6.5 23H20v-5 M8 7h8 M8 10.5h6';
  function bookIcon() {
    const ns = 'http://www.w3.org/2000/svg', svg = document.createElementNS(ns, 'svg'), path = document.createElementNS(ns, 'path');
    svg.setAttribute('viewBox', '0 0 24 24'); svg.setAttribute('width', '18'); svg.setAttribute('height', '18'); svg.setAttribute('aria-hidden', 'true');
    path.setAttribute('d', BOOK); path.setAttribute('fill', 'none'); path.setAttribute('stroke', 'currentColor'); path.setAttribute('stroke-width', '1.8'); path.setAttribute('stroke-linecap', 'round'); path.setAttribute('stroke-linejoin', 'round');
    svg.append(path); return svg;
  }
  function navEntry(source, cls) {
    const item = source.cloneNode(false);
    [...item.attributes].forEach(a => { if (a.name.startsWith('data-') || a.name === 'aria-current') item.removeAttribute(a.name); });
    item.classList.remove('ui-nav-current', 'ui-accent');
    item.classList.add('kq-entry', cls);
    item.setAttribute('role', 'button'); item.setAttribute('tabindex', '0'); item.setAttribute('aria-haspopup', 'dialog'); item.setAttribute('aria-label', '콕이 재무 교실');
    item.style.background = 'transparent';
    item.replaceChildren(bookIcon(), el('span', 'kq-nav-label', '재무 교실'));
    const go = ev => { ev.preventDefault(); ev.stopPropagation(); open(); };
    item.addEventListener('click', go, true);
    item.addEventListener('keydown', ev => { if (ev.key === 'Enter' || ev.key === ' ') go(ev); });
    return item;
  }
  function enhance(root, screen) {
    reopenAfterReport(screen);
    if (root.querySelector('.kq-entry')) return;
    const community = root.querySelector('[data-name="Global navigation"] [data-name="Navigation item / 커뮤니티"]');
    // 모바일 머리에는 로고·로그인·메뉴만 둔다(커뮤니티도 메뉴로 옮겨 감). 모바일은 메뉴 창에만 넣는다
    if (community && !/^M/.test(screen.n || '')) { community.after(navEntry(community, 'kq-nav')); return; }
    const panel = /도구 · menu$/.test(screen.n || '') && root.querySelector('[data-name="Dialog panel"]');
    const menuCommunity = panel && panel.querySelector('[data-name="Menu / 커뮤니티"]');
    if (menuCommunity) { const item = navEntry(menuCommunity, 'kq-menu'); item.classList.add('ui-mobile-menu-item'); menuCommunity.after(item); }
  }
  // 재무 교실 → 보고서 → 이전: 보고서를 연 화면으로 돌아오면 보던 개념을 다시 연다. 다른 화면으로 가면 잊는다
  let classReturn = null;
  function reopenAfterReport(screen) {
    if (!classReturn) return;
    const name = screen?.n || '';
    if (name.includes('기업 분석 보고서 미리보기')) { classReturn.seenReport = true; return; }
    if (!classReturn.seenReport) return;
    const back = window.COMPICK?.screenId === classReturn.screenId;
    classReturn = null;
    if (back) setTimeout(() => open('cards'), 0);
  }
  function install() {
    const data = window.COMPICKData;
    if (!data || data.__kqWrapped) return;
    const base = data.enhance;
    data.enhance = function(root, screen, ctx) { base.call(this, root, screen, ctx); enhance(root, screen); };
    data.__kqWrapped = true;
    // 마지막 스크립트가 도착하기 전에 첫 화면이 그려진 경우에도 입구를 붙인다.
    window.COMPICK?.render?.();
  }
  window.addEventListener('compick:account', () => {
    questions = []; selections = []; chosen = []; index = 0; noQuestions = false;
    // 계정이 바뀌면 그 계정의 진도를 다시 불러온다(창이 열려 있을 때만 요청한다)
    if (dialog) { drawPanel(); loadProgress(); }
  });
  install();
  document.addEventListener('DOMContentLoaded', install);
  window.COMPICKKokkiQuiz = {open, ...CORE};
})();
