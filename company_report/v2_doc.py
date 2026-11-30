"""DB 보고서 한 건 + 비교 묶음 + 뉴스 캐시 -> 보고서 v2 문서(블록 목록).

블록 종류: p, note, table, list(근거 포함), chart, tows, src. 화면 HTML과 PDF가 같은 문서를 쓴다.
값이 없으면 0이나 평균으로 채우지 않고 '확인 안 됨'으로 둔다.
"""
from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
import json
from pathlib import Path

from company_report import v2

MISSING = '확인 안 됨'
TEAM = '5K-B'
GENERAL_GROUP = '핀테크'
BANK_GROUP = '저축은행'
AXES = [('axis_growth', '성장성'), ('axis_profit', '수익성'), ('axis_balance', '재무구조'), ('axis_cash', '현금흐름')]
GENERAL_POSITION_KEYS = ['revenue_growth', 'asset_growth', 'op_margin', 'roa', 'equity_ratio', 'current_ratio',
                         'cash_generation', 'debt_ratio']
BANK_POSITION = [('sb_roa', True), ('sb_roe', True), ('sb_bis_ratio', True), ('sb_substandard_ratio', False),
                 ('sb_liquidity_ratio', True), ('sb_small_loan_delinquency', False)]
BANK_LABELS = {'sb_roa': 'ROA(총자산이익률)', 'sb_roe': 'ROE(자기자본이익률)', 'sb_bis_ratio': 'BIS 자기자본비율',
               'sb_substandard_ratio': '고정이하여신비율', 'sb_liquidity_ratio': '유동성비율',
               'sb_small_loan_delinquency': '소액신용대출 연체비율', 'sb_total_assets': '총자산',
               'sb_staff_total': '임직원 수', 'sb_branches': '점포 수', 'sb_customers': '거래자 수',
               'sb_loan_deposit_ratio': '예대율', 'sb_equity': '자기자본'}
BANK_UNITS = {'sb_total_assets': '억원', 'sb_equity': '억원', 'sb_staff_total': '명', 'sb_branches': '개',
              'sb_customers': '명'}
FLAG_LEVEL = {'risk': '위험', 'caution': '주의', 'info': '참고'}
# 2026-10-30 승연: 공개 웹페이지에서 '이 회사 면접에 나왔다'고 적힌 질문을 우리 말로 줄인 목록(사람이 확인).
# 로그인이 필요한 후기 사이트는 수집하지 않는다. 파일이 없거나 회사가 없으면 빈 목록.
INTERVIEW_FILE = Path(__file__).resolve().parents[1] / 'db' / 'interview_questions_v1.json'
INTERVIEW_TYPES = ('인성', '직무', 'PT·토론', '기타')


@lru_cache(maxsize=1)
def _interview_data() -> dict:
    try:
        return json.loads(INTERVIEW_FILE.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}


# 2026-10-30 승연: 핵심가치·인재상(회사 공식 홈페이지, 원문 대조)과 연혁(DART 사업보고서 '회사의 연혁', 저축은행은 공식 홈페이지).
# 2026-11-01: v2(홈페이지 크롤링 추가분 포함)가 있으면 v2, 없으면 사람 검증본 v1
_VALUES_DIR = Path(__file__).resolve().parents[1] / 'db'
VALUES_FILE = _VALUES_DIR / 'company_values_v2.json' if (_VALUES_DIR / 'company_values_v2.json').exists() else _VALUES_DIR / 'company_values_v1.json'
HISTORY_FILE = Path(__file__).resolve().parents[1] / 'db' / 'company_history_v1.json'


@lru_cache(maxsize=2)
def _json_file(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}


def company_profile(kind: str, code: str) -> dict:
    values = (_json_file(VALUES_FILE).get(kind) or {}).get(code) or {}
    hist_data = _json_file(HISTORY_FILE)
    hist = (hist_data.get(kind) or {}).get(code) or {}
    events = hist.get('events') or []
    return {'values': values, 'values_checked_at': _json_file(VALUES_FILE).get('checked_at'),
            'history': {'events': v2.select_milestones(events), 'total': len(events),
                        'source_url': hist.get('source_url'), 'source': hist.get('source') or hist_data.get('source')}}


PEER_QUESTION_LIMIT = 6


def _valid_questions(entry: dict) -> list[dict]:
    return [q for q in entry.get('questions', [])
            if q.get('q') and q.get('type') in INTERVIEW_TYPES and str(q.get('source_url', '')).startswith('https://')]


def _peer_questions(kind: str, code: str, group: dict | None) -> dict:
    """2026-10-30 승연: 공개 질문이 없는 회사는 같은 업종 회사의 실제 질문을 회사 이름과 함께 보인다.
    같은 업종(DB 업종 분류)에 없으면 같은 묶음 전체(핀테크·저축은행)에서. 회사를 돌아가며 최근 것부터 고른다."""
    data = (_interview_data().get(kind) or {})
    cards = (group or {}).get('cards') or {}
    industry = (cards.get(code) or {}).get('industry_name') if kind == 'general' else None
    def pool(same_industry: bool):
        rows = []
        for other, entry in data.items():
            if other == code:
                continue
            if same_industry and (cards.get(other) or {}).get('industry_name') != industry:
                continue
            name = (cards.get(other) or {}).get('name') or entry.get('name', '').split('(')[0].strip()
            if kind == 'finance' and not name.endswith('저축은행'):
                name += '저축은행'
            qs = sorted(_valid_questions(entry), key=lambda q: -(q.get('year') or 0))
            if qs:
                rows.append((name, qs))
        return rows
    rows, scope, title = (pool(True), f'같은 업종({industry})', '같은 업종 회사의') if industry else ([], '', '')
    if not rows:
        group_name = '저축은행' if kind == 'finance' else '핀테크·금융IT'
        rows, scope, title = pool(False), f'같은 묶음({group_name})', f'{group_name} 다른 회사의'
    picked, seen_types = [], set()
    for depth in range(max((len(qs) for _, qs in rows), default=0)):
        for name, qs in rows:
            if depth < len(qs) and len(picked) < PEER_QUESTION_LIMIT:
                picked.append({**qs[depth], 'company': name})
    return {'scope': scope, 'title': title, 'questions': picked}


def interview_questions(kind: str, code: str, group: dict | None = None) -> dict:
    data = _interview_data()
    questions = _valid_questions((data.get(kind) or {}).get(code) or {})
    peer = {'scope': '', 'questions': []} if questions else _peer_questions(kind, code, group)
    return {'checked_at': data.get('checked_at'), 'questions': questions, 'peer': peer}


# ---------- 작은 도우미 ----------
def num(value, unit='', decimals=0, scale=1.0) -> str:
    return MISSING if value is None else f'{value / scale:,.{decimals}f}{unit}'


def pct(value, decimals=1) -> str:
    return MISSING if value is None else f'{value * 100:,.{decimals}f}%'


def won(value) -> str:
    if value is None:
        return MISSING
    if value >= 1e8:
        return f'약 {int(value // 1e8)}억 {(value % 1e8) / 1e4:,.0f}만원'
    return f'약 {value / 1e4:,.0f}만원'


def bank_text(value, key) -> str:
    unit = BANK_UNITS.get(key, '%')
    return num(value, unit, 0 if unit != '%' else 2)


def table(head, rows, cls=''):
    return {'type': 'table', 'head': head, 'rows': rows, 'cls': cls}


def where(rank_n) -> str:
    if not rank_n:
        return MISSING
    q = v2.quartile(*rank_n)
    return {'top': '상위 25%', 'bottom': '하위 25%'}.get(q, '중간')


# ---------- 출처 ----------
def build_sources(r, news) -> list[dict]:
    card, bank = r['card'], r['kind'] == 'finance'
    sources = []
    if bank:
        years = sorted({x['fiscal_year'] for x in r['trend']})
        span = f'{years[0]}~{years[-1]}' if years else ''
        sources.append({'id': 'DB', 'label': f'저축은행중앙회 결산공시({span}), 각 저축은행 입력값', 'url': ''})
    else:
        urls = {}
        for x in r['trend']:
            if x.get('source_url'):
                urls.setdefault(x['source_url'], set()).add(x['fiscal_year'])
        for i, (url, years) in enumerate(urls.items()):
            sid = 'DB' if i == 0 else f'DB{i + 1}'
            sources.append({'id': sid, 'label': f'DART {max(years)}년 사업보고서, {min(years)}~{max(years)}년 별도 재무정보',
                            'url': url})
        if not sources:
            sources.append({'id': 'DB', 'label': 'DART 사업보고서 공시 DB', 'url': card.get('source_url') or ''})
        emp = r.get('employee_source') or {}
        sources.append({'id': 'EMP', 'label': f"DART {card.get('fiscal_year')}년 사업보고서, 직원 등의 현황",
                        'url': emp.get('source_url') or card.get('source_url') or ''})
        sources.append({'id': 'NPS', 'label': f"국민연금 사업장 가입자 자료, 12개월 구간 끝 {card.get('nps_latest_ym') or MISSING}",
                        'url': ''})
    fetched = (news.get('fetched_at') or '')[:10]
    sources.append({'id': 'NEWS', 'label': f'Google 뉴스 검색 결과 제목, {fetched or "수집 시각 확인 안 됨"} 수집', 'url': ''})
    return sources


# ---------- 1. 채용 분석 및 기업정보 ----------
def nps_cell(card, key, label):
    shown = card.get('nps_show_' + key)
    if shown is None:
        reason = card.get('nps_display_note') or card.get('nps_note') or '국민연금 자료와 연결되지 않음'
        return [label, '표시 안 함', reason]
    return [label, pct(shown), '12개월 합계 ÷ 평균 가입자 수']


def section_hiring_general(r, review):
    c, year = r['card'], r['card'].get('fiscal_year')
    ratio = c.get('employment_regular_ratio')
    contract_note = '전체에서 정규직을 빼서 계산' if c.get('contract_derived') else '공시값'
    rows = [
        ['직원 수', num(c.get('staff_total'), '명'), f'{year}년 말 사업보고서'],
        ['정규직 비율', pct(ratio), f"정규직 {num(c.get('regular'), '명')}"],
        ['계약직', num(c.get('contract'), '명'), contract_note],
        ['평균 근속', num(c.get('avg_tenure_years'), '년', 1), c.get('avg_tenure_note') or '공시값'],
        ['1인 평균급여', won(c.get('avg_salary')), '전 직원 평균이에요. 신입 연봉이 아니에요.'],
        nps_cell(c, 'new_rate_12m', '국민연금 취득률(12개월)'),
        nps_cell(c, 'loss_rate_12m', '국민연금 상실률(12개월)'),
        nps_cell(c, 'net_growth_12m', '국민연금 순증가율(12개월)'),
        ['국민연금 평균 가입자', num(c.get('nps_avg_members_12m'), '명'), f"구간 끝 {c.get('nps_latest_ym') or MISSING}"],
    ]
    blocks = [table(['항목', '값', '기준'], rows, 'basis3'),
              {'type': 'note', 'text': '국민연금 상실자에는 납부예외 등이 포함돼 퇴사자 수와 달라요. 1개월 시차가 있어요.'}]
    ranks = [x for x in (c.get('employment_rank_text'), c.get('pay_rank_text')) if x]
    if ranks:
        blocks.append({'type': 'p', 'text': f"고용 점수 {c.get('employment_rank_text') or MISSING}, "
                                            f"급여 점수 {c.get('pay_rank_text') or MISSING}."})
    if review and review.get('culture_metrics'):
        items = [{'t': f"{m['label']} {m['value']:,}{m['unit']}", 'basis': f"DART {review['fiscal_year']}년 사업보고서 원문 확인"}
                 for m in review['culture_metrics']]
        blocks += [{'type': 'h4', 'text': '제도 사용 현황'}, {'type': 'list', 'items': items},
                   {'type': 'note', 'text': '사업보고서에 적힌 사용 인원이에요. 이것만으로 조직 분위기를 판단할 수는 없어요.'}]
    blocks.append({'type': 'src', 'ids': ['EMP', 'NPS'] + (['REVIEW'] if review else [])})
    return blocks


def bank_series(r, keys):
    years = sorted({x['fiscal_year'] for x in r['trend']})
    vals = {(x['metric_key'], x['fiscal_year']): x for x in r['trend']}
    rows = []
    for k in keys:
        cells = []
        for y in years:
            row = vals.get((k, y))
            text = (row or {}).get('display_text') or MISSING
            cells.append(text if (row or {}).get('value') is not None or not row else (row.get('status_text') or MISSING))
        rows.append([BANK_LABELS.get(k, k)] + cells)
    return years, rows


def section_hiring_bank(r):
    years, rows = bank_series(r, ['sb_staff_total', 'sb_branches', 'sb_customers'])
    return [table(['항목'] + [f'{y}년' for y in years], rows),
            {'type': 'note', 'text': '결산공시에는 평균급여, 근속, 정규직 구분이 없어 확인 안 됨으로 둬요.'},
            {'type': 'src', 'ids': ['DB']}]


# ---------- 2. 최신 트렌드 ----------
def section_news(news, now):
    if not news.get('ok') and not news.get('items'):
        return [{'type': 'p', 'text': '이 회사 뉴스는 아직 받아 오지 못했어요.'}], v2.summarize_news([], now)
    s = v2.summarize_news(news['items'], now)
    if not s['total']:
        return [{'type': 'p', 'text': f"최근 30일({s['start']}~{s['end']}) 사이 회사 이름으로 찾은 뉴스 제목이 없어요."},
                {'type': 'src', 'ids': ['NEWS']}], s
    blocks = [{'type': 'p', 'text': f"최근 30일({s['start']}~{s['end']}) 뉴스 제목 {s['total']}건을 주제별로 나눴어요."},
              table(['주제', '건수'], [[label, f'{n}건'] for _, label, n in s['by_topic']], 'narrow'),
              {'type': 'h4', 'text': '최근 제목 5건'},
              table(['날짜', '주제', '제목', '언론사'],
                    [[x['date'], x['topic_label'], {'text': x['title'], 'url': x.get('url')}, x.get('source') or MISSING]
                     for x in s['top']], 'news'),
              {'type': 'note', 'text': '주제는 제목 낱말로 자동 분류해 틀릴 수 있어요. 기사 본문은 저장하지 않아요.'},
              {'type': 'src', 'ids': ['NEWS']}]
    return blocks, s


# ---------- 3. 재무 ----------
def financial_signals(r) -> list[dict]:
    year = r['card'].get('fiscal_year')
    v = {(x['metric_key'], x['fiscal_year']): x.get('value') for x in r.get('trend', [])}
    eok = lambda x: f'{x / 1e8:,.1f}억원'
    out = []
    op, cf, ni = v.get(('op_income', year)), v.get(('operating_cf', year)), v.get(('net_income', year))
    if op is not None and op <= 0:
        out.append({'t': '영업손실', 'basis': f'{year}년 영업이익 {eok(op)}. 한 해만 그런지, 계속 그런지 3개년 추이로 봐요.'})
    if op and op > 0 and cf is not None:
        ratio = cf / op
        if ratio >= 1:
            out.append({'t': '이익보다 현금이 더 들어옴', 'basis': f'{year}년 영업활동현금흐름 {eok(cf)}, 영업이익 {eok(op)}의 {ratio:.2f}배'})
        elif ratio < 0.5:
            out.append({'t': '이익에 비해 현금 유입이 적음', 'basis': f'{year}년 영업활동현금흐름 {eok(cf)}, 영업이익의 {ratio * 100:.0f}%'})
    if op and op > 0 and ni is not None and ni > op * 1.2 and ni - op >= 1e9:
        out.append({'t': '순이익이 영업이익보다 큼', 'basis': f'{year}년 당기순이익 {eok(ni)}, 영업이익 {eok(op)}, 차이 {eok(ni - op)}. 법인세 등이 반영된 차이예요. 세부 항목은 공시 주석에 있어요.'})
    return out


def general_positions(r, group) -> list[dict]:
    c, year = r['card'], r['card'].get('fiscal_year')
    mine = {m['metric_key']: m for m in r['metrics'] if m.get('fiscal_year') == year}
    out = []
    for key in GENERAL_POSITION_KEYS:
        m = mine.get(key)
        if not m or m.get('value') is None:
            continue
        peers = [rows[key]['value'] for code, rows in group['metrics'].items() if key in rows]
        rank_n = v2.position(peers, m['value'], bool(m.get('higher_is_better')))
        if rank_n:
            out.append({'label': m['label'], 'display': m['display_text'], 'rank': rank_n[0], 'n': rank_n[1], 'year': year})
    workforce = [('avg_salary', '1인 평균급여', True, won), ('avg_tenure_years', '평균 근속', True, lambda x: f'{x:.1f}년'),
                 ('nps_show_loss_rate_12m', '국민연금 상실률', False, pct)]
    for key, label, hib, fmt in workforce:
        value = c.get(key)
        # 2026-11-02 결측 검증 U6: 고용 점수가 부분 점수(상실률 가드 제외)면 상실률은 비교에 쓰지 않으므로 순위를 매기지 않는다
        if key == 'nps_show_loss_rate_12m' and c.get('employment_status') == 'scored_partial':
            continue
        rank_n = v2.position([x.get(key) for x in group['cards'].values()], value, hib)
        if rank_n:
            out.append({'label': label, 'display': fmt(value), 'rank': rank_n[0], 'n': rank_n[1], 'year': year})
    return out


def general_unranked(r) -> list[list[str]]:
    """2026-11-02 결측 검증 U4·U6: 값이 없어 순위를 못 매기는 지표와 비교에서 뺀 지표를 표에 남긴다(0으로 채우지 않음)."""
    c, year = r['card'], r['card'].get('fiscal_year')
    mine = {m['metric_key']: m for m in r['metrics'] if m.get('fiscal_year') == year}
    held = c.get('company_score') is None
    rows = []
    for key in GENERAL_POSITION_KEYS:
        m = mine.get(key)
        if m and m.get('value') is None:
            why = '회사 점수 보류 원인' if held and key != 'debt_ratio' else '값 없음'
            rows.append([m.get('label') or key, m.get('display_text') or MISSING, '순위 없음', why])
    eq = (mine.get('equity_ratio') or {}).get('value')
    if held and not any(r[3] == '회사 점수 보류 원인' for r in rows) and eq is not None and eq <= 0:
        rows.append(['회사 점수', '보류', '순위 없음', '자기자본이 0 이하(자본잠식)라 회사 점수를 매기지 않아요'])
    if c.get('employment_status') == 'scored_partial' and c.get('nps_show_loss_rate_12m') is not None:
        rows.append(['국민연금 상실률', pct(c.get('nps_show_loss_rate_12m')), '순위 없음',
                     '비교에 쓰지 않음(국민연금 사업장이 회사 전체와 맞지 않거나 가입자가 적음)'])
    return rows


def bank_positions(r, group) -> list[dict]:
    c, year = r['card'], r['card'].get('fiscal_year')
    same = [x for x in group['cards'].values() if x.get('fiscal_year') == year]
    out = []
    for key, hib in BANK_POSITION:
        rank_n = v2.position([x.get(key) for x in same], c.get(key), hib)
        if rank_n:
            out.append({'label': BANK_LABELS[key], 'display': bank_text(c.get(key), key),
                        'rank': rank_n[0], 'n': rank_n[1], 'year': year})
    return out


def trend_table(r):
    years = sorted({x['fiscal_year'] for x in r['trend']})
    vals = {(x['metric_key'], x['fiscal_year']): x for x in r['trend']}
    labels = {}
    for x in r['trend']:
        labels.setdefault(x['metric_key'], BANK_LABELS.get(x['metric_key']) or x['label'])
    rows = []
    for key, label in labels.items():
        cells = []
        for y in years:
            row = vals.get((key, y))
            if not row:
                cells.append(MISSING)
            elif row.get('value') is None:
                cells.append(row.get('status_text') or MISSING)
            else:
                cells.append(row.get('display_text') or MISSING)
        rows.append([label] + cells)
    return years, rows


BANK_AREAS = (('bank_area_profitability', '수익성 (15)'), ('bank_area_asset_quality', '자산건전성 (40)'),
              ('bank_area_capital', '자본적정성 (30)'), ('bank_area_liquidity', '유동성 (15)'))


def bank_score_line(c):
    """저축은행 점수 v0.2 (savings-yunho-v0.2, 최종안 2026-10-29) 한 줄."""
    if isinstance(c.get('bank_score'), (int, float)):
        return f"저축은행 점수 {c['bank_score']:.1f}점, {c.get('bank_score_rank_text') or MISSING}."
    return f"저축은행 점수 없음: {c.get('bank_score_status_text') or MISSING}."


def section_finance(r, positions, group_label):
    c, bank = r['card'], r['kind'] == 'finance'
    years, rows = trend_table(r)
    blocks = []
    if not bank:
        by = lambda k: [next((x['value'] for x in r['trend'] if x['metric_key'] == k and x['fiscal_year'] == y), None) for y in years]
        scale = lambda vs: [None if v is None else v / 1e8 for v in vs]
        blocks.append({'type': 'charts', 'items': [
            {'title': '매출액 (별도)', 'unit': '억원', 'labels': [str(y) for y in years], 'values': scale(by('revenue'))},
            {'title': '영업이익 (별도)', 'unit': '억원', 'labels': [str(y) for y in years], 'values': scale(by('op_income'))}]})
    blocks.append(table(['지표'] + [f'{y}년' for y in years], rows))
    blocks.append({'type': 'src', 'ids': [s for s in ('DB', 'DB2', 'DB3')]})
    unranked = [] if bank else general_unranked(r)
    if positions or unranked:
        blocks += [{'type': 'h4', 'text': f'{group_label} 안에서의 위치 ({c.get("fiscal_year")}년)'},
                   table(['지표', '값', '순위', '구간'],
                         [[p['label'], p['display'], f"{p['n']}곳 중 {p['rank']}위", where((p['rank'], p['n']))] for p in positions]
                         + unranked)]
    if bank:
        blocks.append({'type': 'note', 'text': '각 저축은행이 직접 입력한 값이에요. 금감원과 중앙회가 검증한 값이 아니에요. '
                                               + bank_score_line(c) + ' 점수는 FISIS 공시로 계산한 같은 해 저축은행 안 위치이고, 규제 충족 판정은 하지 않아요.'})
    else:
        blocks.append({'type': 'note', 'text': f"회사 점수 {c.get('company_rank_text') or MISSING}. "
                                               '비교 묶음은 잠정 핀테크 묶음이에요. 업종에 따라 해석이 달라 단일 합격 기준은 없어요.'})
        signals = financial_signals(r)
        flags = [{'t': f"{FLAG_LEVEL.get(l, l)} 경고", 'basis': m} for l, m in zip(c.get('flag_levels') or [], c.get('flag_messages') or [])]
        if signals or flags:
            blocks += [{'type': 'h4', 'text': '숫자로 본 확인할 점'}, {'type': 'list', 'items': signals + flags}]
    return blocks


# ---------- 4. 고객/자사/경쟁사 ----------
def peer_rows(r, group):
    c, bank = r['card'], r['kind'] == 'finance'
    if bank:
        rows = [{'code': code, 'group': None, 'size': x.get('sb_total_assets')} for code, x in group['cards'].items()
                if x.get('fiscal_year') == c.get('fiscal_year')]
    else:
        rows = [{'code': code, 'group': x.get('industry_name'),
                 'size': (group['metrics'].get(code, {}).get('revenue') or {}).get('value')} for code, x in group['cards'].items()]
    return v2.select_peers(c['corp_code'], rows)


def section_compare(r, group, positions):
    c, bank = r['card'], r['kind'] == 'finance'
    peers, scope = peer_rows(r, group)
    blocks = [{'type': 'h4', 'text': '고객'}]
    if bank:
        blocks.append({'type': 'p', 'text': f"{c.get('fiscal_year')}년 결산공시 거래자 수 {num(c.get('sb_customers'), '명')}. "
                                            '고객 연령, 지역, 상품별 구성은 수집하지 않았어요.'})
    else:
        blocks.append({'type': 'p', 'text': f"DB의 주요 제품 항목: {c.get('products') or MISSING}. "
                                            '주요 고객사와 고객층은 수집하지 않았어요.'})
    blocks.append({'type': 'h4', 'text': '자사'})
    if bank:
        blocks.append({'type': 'p', 'text': bank_score_line(c)})
        if isinstance(c.get('bank_score'), (int, float)):
            blocks.append(table(['영역 (비중)', '점수(0~100)'], [[label, num(c.get(key), '점', 1)] for key, label in BANK_AREAS]))
            blocks.append({'type': 'note', 'text': '영역 점수는 같은 해 저축은행 77곳 안 위치예요. 50점이 안전선은 아니에요.'})
    else:
        rows = [[label, num(c.get(key), '점', 1)] for key, label in AXES]
        rows.append(['회사 점수 순위', c.get('company_rank_text') or MISSING])
        blocks += [table(['영역', '점수(0~100)'], rows, 'narrow'),
                   {'type': 'note', 'text': '영역 점수는 E70 점수예요. 50점이 기준점(성장·이익 0%, 자기자본비율 50%, 유동비율 100%)이고, 높으면 기준점 위, 낮으면 아래예요. 50점이 안전선은 아니에요.'}]
    blocks.append({'type': 'h4', 'text': '경쟁사'})
    if not peers:
        blocks.append({'type': 'p', 'text': '규모 값이 없어 비교 회사를 고르지 못했어요.'})
        return blocks
    if bank:
        basis = f'저축은행 {len(group["cards"])}곳 중 총자산 규모가 가장 가까운 3곳이에요.'
    elif scope == 'group':
        basis = f"같은 업종({c.get('industry_name')}) 안에서 매출 규모가 가장 가까운 3곳이에요."
    else:
        basis = f"같은 업종 회사가 3곳 미만이라 핀테크 {len(group['cards'])}곳 전체에서 매출 규모가 가까운 3곳을 골랐어요."
    codes = [c['corp_code']] + [p['code'] for p in peers]
    cards = [c] + [group['cards'][p['code']] for p in peers]
    full = lambda n: n + ('저축은행' if bank and not n.endswith('저축은행') else '')
    names = [full(x['name']) + (' (자사)' if i == 0 else '') for i, x in enumerate(cards)]
    if bank:
        keys = ['sb_total_assets', 'sb_roa', 'sb_roe', 'sb_bis_ratio', 'sb_substandard_ratio', 'sb_liquidity_ratio',
                'sb_staff_total', 'sb_branches']
        rows = [[BANK_LABELS[k]] + [bank_text(x.get(k), k) for x in cards] for k in keys]
    else:
        def metric(code, key):
            m = group['metrics'].get(code, {}).get(key)
            return m['display_text'] if m and m.get('display_text') else MISSING
        rows = [[label] + [metric(code, key) for code in codes] for key, label in
                [('revenue', '매출액'), ('op_margin', '영업이익률'), ('roa', 'ROA'), ('debt_ratio', '부채비율')]]
        rows += [['직원 수'] + [num(x.get('staff_total'), '명') for x in cards],
                 ['1인 평균급여'] + [won(x.get('avg_salary')) for x in cards],
                 ['평균 근속'] + [num(x.get('avg_tenure_years'), '년', 1) for x in cards]]
        rows += [[f'{label} 점수'] + [num(x.get(key), '점', 1) for x in cards] for key, label in AXES]
    blocks += [{'type': 'p', 'text': basis}, table(['항목'] + names, rows, 'peers'),
               {'type': 'src', 'ids': ['DB']}]
    return blocks


# ---------- 문서 ----------
def kpis(r):
    c, bank = r['card'], r['kind'] == 'finance'
    year = c.get('fiscal_year')
    if bank:
        return [{'label': BANK_LABELS[k], 'value': bank_text(c.get(k), k), 'sub': f'{year}년 결산공시'}
                for k in ('sb_total_assets', 'sb_bis_ratio', 'sb_substandard_ratio', 'sb_staff_total')]
    latest = {x['metric_key']: x for x in r['trend'] if x['fiscal_year'] == year}
    show = lambda k: (latest.get(k) or {}).get('display_text') or MISSING
    return [{'label': '매출액(별도)', 'value': show('revenue'), 'sub': f'{year}년 공시'},
            {'label': '영업이익률', 'value': show('op_margin'), 'sub': f'{year}년 공시'},
            {'label': '부채비율', 'value': show('debt_ratio'), 'sub': f'{year}년 공시'},
            {'label': '직원 수', 'value': num(c.get('staff_total'), '명'), 'sub': f'{year}년 말'}]


def motivation_facts(r, tows, s_news):
    c, bank = r['card'], r['kind'] == 'finance'
    facts = []
    if bank:
        facts.append(f"{c.get('fiscal_year')}년 총자산 {bank_text(c.get('sb_total_assets'), 'sb_total_assets')}")
        if c.get('sb_customers') is not None:
            facts.append(f"거래자 수 {num(c.get('sb_customers'), '명')}")
    elif c.get('products'):
        facts.append(f"주요 제품: {c['products']}")
    facts += [x['basis'] for x in tows['S'][:1]]
    if s_news['top']:
        facts.append(f"최근 뉴스 「{s_news['top'][0]['title']}」")
    return facts


def build_document(r: dict, group: dict, news: dict, review: dict | None = None, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    c, bank = r['card'], r['kind'] == 'finance'
    name = c['name'] + ('저축은행' if bank and not c['name'].endswith('저축은행') else '')
    group_label = BANK_GROUP if bank else GENERAL_GROUP
    sources = build_sources(r, news)
    interview = interview_questions(r['kind'], c['corp_code'], group)
    profile = company_profile(r['kind'], c['corp_code'])
    if review:
        sources.append({'id': 'REVIEW', 'label': f"DART {review['fiscal_year']}년 사업보고서, 직원 현황 원문(팀 확인 {review['reviewed_at']})",
                        'url': review.get('source_url') or ''})
    news_blocks, s_news = section_news(news, now)
    positions = bank_positions(r, group) if bank else general_positions(r, group)
    flags = [] if bank else [{'level': l, 'message': m} for l, m in zip(c.get('flag_levels') or [], c.get('flag_messages') or [])]
    tows = v2.build_tows(positions, s_news['items'], flags, group_label)
    sections = [
        {'no': '01', 'title': '채용 분석 및 기업정보', 'blocks': [{'type': 'profile', 'profile': profile}]
            + (section_hiring_bank(r) if bank else section_hiring_general(r, review))},
        {'no': '02', 'title': '최신 트렌드 분석', 'blocks': news_blocks},
        {'no': '03', 'title': '재무제표 및 사업보고서', 'blocks': section_finance(r, positions, group_label)},
        {'no': '04', 'title': '고객, 자사, 경쟁사 분석', 'blocks': section_compare(r, group, positions)},
        {'no': '05', 'title': '데이터로 정리한 SWOT 분석', 'blocks': [
            {'type': 'tows', 'tows': tows},
            {'type': 'note', 'text': '강점·약점은 비교 묶음 상위·하위 25% 지표(없으면 순위가 가장 높은·낮은 지표), '
                                     '기회·위협은 최근 30일 뉴스 제목과 공시 경고로 자동 분류했어요.'}]},
    ]
    intro = [['기업명', name], ['구분', '저축은행' if bank else f"{c.get('market') or MISSING} {c.get('stock_code') or ''}".strip()],
             ['업종', '저축은행' if bank else (c.get('industry_name') or MISSING)]]
    if not bank:
        intro.append(['주요 제품', c.get('products') or MISSING])
    rank_line = bank_score_line(c) if bank else f"회사 점수 {c.get('company_rank_text') or MISSING}."
    return {'meta': {'company': name, 'kind': r['kind'], 'fiscal_year': c.get('fiscal_year'), 'team': TEAM,
                     'as_of': now.astimezone(v2.KST).strftime('%Y.%m.%d'),
                     'basis': '저축은행중앙회 결산공시' if bank else 'DART 사업보고서, 별도재무제표'},
            'kpis': kpis(r), 'rank_line': rank_line, 'intro': intro, 'sections': sections, 'sources': sources,
            'motivation': v2.motivation_template(name, motivation_facts(r, tows, s_news)),
            'interview': interview,
            'missing': ['채용 공고와 전형', '기업 문화 원문'] + ([] if interview['questions'] else ['공개 면접 후기'])
                       + ([] if bank else ['사업부문별 매출'])}
