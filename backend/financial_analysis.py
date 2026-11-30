"""Read-only, display-only financial analysis derived from the app_ tables.

No score, ranking, database, or missing observation is changed. All ratios returned
here use percentage units; general-company amounts use won. Explicit ``root`` is
an application directory containing data/. Without root, COMPICK_DB_DIR takes
precedence over the data directory next to this module, as in data_reports.
"""
from collections import defaultdict
from datetime import date, datetime
from fractions import Fraction
import math
import os
from pathlib import Path
from statistics import median

import analytics_db

VERSION = 'financial-analysis-v2'
YEARS = (2023, 2024, 2025)
GENERAL_FILE = 'compick_general_p2_fy2025.duckdb'
FINANCE_FILE = 'compick_finance_fsb_3y.duckdb'
GENERAL_METRICS = ('revenue', 'op_income', 'net_income', 'operating_cf', 'total_assets', 'total_liabilities', 'total_equity')
METRIC_LABELS = {'revenue': '매출액', 'op_income': '영업이익', 'net_income': '당기순이익', 'operating_cf': '영업활동현금흐름', 'total_assets': '자산총계', 'total_liabilities': '부채총계', 'total_equity': '자본총계'}
NULL_STATUSES = {'not_confirmed', 'exempt', 'presumed_exempt', 'capital_impaired'}
AREAS = (
    ('profitability', '수익성', .15),
    ('asset_quality', '자산건전성', .40),
    ('capital', '자본적정성', .30),
    ('liquidity', '유동성', .15),
)
FISIS_URL = 'https://fisis.fss.or.kr/'


def _number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def _rows(db, sql):
    cur = db.execute(sql)
    names = [col[0] for col in cur.description]
    return [dict(zip(names, row)) for row in cur.fetchall()]


def _version(db):
    """Package metadata, never presented as an original-source collection date."""
    try:
        rows = _rows(db, 'SELECT * FROM db_version')
    except analytics_db.Error:
        return {'version': None, 'packaged_at': None}
    if not rows:
        return {'version': None, 'packaged_at': None}
    row = rows[-1]
    # db_version's first two columns are the package version and its recorded time.
    values = list(row.values())
    stamp = values[1] if len(values) > 1 else None
    if isinstance(stamp, (datetime, date)):
        stamp = stamp.isoformat()
    return {'version': str(values[0]) if values[0] is not None else None,
            'packaged_at': str(stamp) if stamp is not None else None}


def _ratio(numerator, revenue):
    return _number(numerator / revenue * 100) if numerator is not None and revenue is not None and revenue > 0 else None


def _source_compatibility(records, keys):
    """Only compare facts with confirmed won/OFS/filing and report-year scope.

    Comparison information from the same report is required, so a newly restated
    period cannot silently be mixed with an earlier report's original figure.
    There is no source-precision allowance: unknown scope remains unavailable.
    """
    signatures = set()
    for record in records:
        if any(record.get(key) is None for key in keys):
            labels = '·'.join(METRIC_LABELS[key] for key in keys if record.get(key) is None)
            return False, labels + ' 값을 확인할 수 없어 계산하지 않아요.'
        for key in keys:
            source = record.get('metric_sources', {}).get(key, {})
            if source.get('ambiguous') or source.get('value_matches') is False:
                return False, '같은 지표의 값이나 원문 출처가 일치하지 않아 계산하지 않아요.'
            if source.get('unit') != '원':
                return False, '원 단위로 통일된 금액 출처를 확인할 수 없어 계산하지 않아요.'
            if source.get('fs_div') != 'OFS':
                return False, '같은 별도재무제표(OFS) 범위를 확인할 수 없어 계산하지 않아요.'
            if not source.get('rcept_no') or source.get('base_year') is None or source.get('fiscal_year') != record['year']:
                return False, '금액의 공시·보고서 기준연도·값의 연도를 확인할 수 없어 계산하지 않아요.'
            signatures.add((source['rcept_no'], source['base_year'], source['fs_div'], source['unit']))
    if len(signatures) != 1:
        return False, '서로 다른 공시나 보고서 기준연도의 값을 섞지 않고 비교정보가 같은 자료만 계산해요.'
    return True, ''


def _operating_change(previous, current):
    if previous is None or previous['year'] != current['year'] - 1:
        return None, '같은 범위의 전년도 매출액·영업이익이 있어야 증감을 분해할 수 있어요.'
    ok, reason = _source_compatibility((previous, current), ('revenue', 'op_income'))
    if not ok:
        return None, reason
    if previous['revenue'] <= 0 or current['revenue'] <= 0:
        return None, '두 해 매출액이 모두 0보다 클 때만 영업이익 증감을 분해해요.'
    # Exact rational arithmetic verifies the identity before converting the
    # components to JSON numbers. No reported amount is rounded or adjusted.
    r0, r1 = Fraction(str(previous['revenue'])), Fraction(str(current['revenue']))
    p0, p1 = Fraction(str(previous['op_income'])), Fraction(str(current['op_income']))
    m0, m1 = p0 / r0, p1 / r1
    revenue_effect = (m1 + m0) / 2 * (r1 - r0)
    margin_effect = (r1 + r0) / 2 * (m1 - m0)
    delta = p1 - p0
    if revenue_effect + margin_effect != delta:
        return None, '분해 금액의 합이 영업이익 증감과 일치하지 않아 표시하지 않아요.'
    values = [_number(value) for value in (delta, revenue_effect, margin_effect)]
    if any(value is None for value in values):
        return None, '분해 금액의 숫자 범위를 확인할 수 없어 표시하지 않아요.'
    return {'previous_year': previous['year'], 'previous_op_income': previous['op_income'],
            'current_op_income': current['op_income'], 'delta': values[0],
            'revenue_effect': values[1], 'margin_effect': values[2],
            'reconciliation_error': float(revenue_effect + margin_effect - delta)}, '매출 규모 변화분과 영업이익률 변화분의 합은 영업이익 증감과 같아요.'


def _balance_change(previous, current):
    if previous is None or previous['year'] != current['year'] - 1:
        return None, '같은 범위의 전년도 자산·부채·자본이 있어야 증감을 나눌 수 있어요.'
    keys = ('total_assets', 'total_liabilities', 'total_equity')
    ok, reason = _source_compatibility((previous, current), keys)
    if not ok:
        return None, reason
    balances = []
    for record in (previous, current):
        a, liabilities, equity = (Fraction(str(record[key])) for key in keys)
        residual = a - liabilities - equity
        if residual:
            return None, str(record['year']) + '년 자산과 부채·자본의 합이 일치하지 않아 증감 분해를 표시하지 않아요.'
        balances.append((a, liabilities, equity))
    delta = [after - before for before, after in zip(*balances)]
    residual = delta[0] - delta[1] - delta[2]
    converted = [_number(value) for value in delta]
    if residual or any(value is None for value in converted):
        return None, '자산 증감과 부채·자본 증감 합계를 확인할 수 없어 표시하지 않아요.'
    return {'previous_year': previous['year'], 'delta_assets': converted[0],
            'delta_liabilities': converted[1], 'delta_equity': converted[2],
            'reconciliation_error': float(residual)}, '두 해 모두 자산 = 부채 + 자본을 확인했어요. 현금 조달·사용 내역을 뜻하는 분해는 아니에요.'


def _general(db):
    cards = {row['corp_code']: row for row in _rows(db, 'SELECT * FROM app_company_card')}
    # app_metrics carries the public source links omitted from app_trend.
    provenance = {}
    for row in _rows(db, 'SELECT * FROM app_metrics'):
        if row.get('fiscal_year') in YEARS and row.get('metric_key') in GENERAL_METRICS:
            key = (row['corp_code'], row['fiscal_year'], row['metric_key'])
            source = {
                'source_url': row.get('source_url'), 'source_name': row.get('source_name'),
                'rcept_no': row.get('rcept_no'), 'base_year': row.get('base_year'),
                'fiscal_year': row.get('fiscal_year'), 'unit': row.get('unit'),
                'fs_div': 'OFS' if '(OFS)' in str(row.get('source_name') or '') else None,
                'source_value': _number(row.get('value')),
            }
            old = provenance.get(key)
            if old and (old.get('ambiguous') or old != source):
                source['ambiguous'] = True
            provenance[key] = source
    grouped = defaultdict(dict)
    for row in _rows(db, 'SELECT * FROM app_trend ORDER BY corp_code, fiscal_year, metric_key'):
        if row.get('fiscal_year') in YEARS and row.get('metric_key') in GENERAL_METRICS:
            grouped[(row['corp_code'], row['fiscal_year'])][row['metric_key']] = row
    companies = defaultdict(list)
    available_years = set()
    for (code, year), metrics in sorted(grouped.items()):
        card = cards.get(code, {})
        values = {key: _number(metrics.get(key, {}).get('value'))
                  if metrics.get(key, {}).get('status') not in NULL_STATUSES else None
                  for key in GENERAL_METRICS}
        revenue, net_income, cash = (values[key] for key in ('revenue', 'net_income', 'operating_cf'))
        gap = _number(cash - net_income) if cash is not None and net_income is not None else None
        metric_sources = {key: dict(provenance.get((code, year, key), {})) for key in GENERAL_METRICS}
        for key, meta in metric_sources.items():
            if meta:
                meta['value_matches'] = meta.get('source_value') is not None and meta['source_value'] == values[key]
        source = metric_sources['revenue']
        ratio_status = 'missing_revenue' if revenue is None else 'non_positive_revenue' if revenue <= 0 else 'available'
        missing = [key for key, value in values.items() if value is None]
        status_text = '공시값 확인'
        if missing:
            status_text = '확인 안 된 지표: ' + ', '.join(METRIC_LABELS[key] for key in missing)
        elif ratio_status != 'available':
            status_text = '매출이 0 이하라 매출 대비 비율을 표시하지 않아요.'
        record = {
            'year': year, **values,
            'net_margin': _ratio(net_income, revenue), 'cash_margin': _ratio(cash, revenue),
            'gap': gap, 'gap_margin': _ratio(gap, revenue),
            'status': 'partial' if missing else 'complete', 'status_text': status_text,
            'ratio_status': ratio_status,
            'metric_statuses': {key: metrics.get(key, {}).get('status', 'not_confirmed') for key in GENERAL_METRICS},
            'metric_reasons': {key: metrics.get(key, {}).get('status_reason') for key in GENERAL_METRICS},
            'metric_sources': metric_sources,
            'source_url': source.get('source_url') or card.get('source_url') or ('https://dart.fss.or.kr/dsaf001/main.do?rcpNo='+str(card['rcept_no']) if card.get('rcept_no') else None),
            'source_scope': 'metric' if source.get('source_url') else 'company_report',
            'source_report_year': card.get('fiscal_year'),
            'source_name': source.get('source_name') or 'DART 사업보고서(OFS)',
        }
        ok, profit_reason = _source_compatibility((record,), ('net_income', 'op_income'))
        record['profit_gap'] = _number(record['net_income'] - record['op_income']) if ok else None
        if ok and record['profit_gap'] is None:
            ok, profit_reason = False, '차이 금액의 숫자 범위를 확인할 수 없어 표시하지 않아요.'
        record['profit_gap_margin'] = _ratio(record['profit_gap'], revenue)
        record['profit_gap_status_text'] = profit_reason if not ok else '순이익과 영업이익의 차이예요. 세금 등도 포함될 수 있어 차이의 원인은 공시 주석을 확인해 주세요.'
        previous = companies[code][-1] if companies[code] else None
        record['operating_change'], record['operating_change_status_text'] = _operating_change(previous, record)
        record['balance_change'], record['balance_change_status_text'] = _balance_change(previous, record)
        companies[code].append(record)
        available_years.add(year)
    out = []
    for code, history in companies.items():
        card = cards.get(code, {})
        out.append({'code': code, 'name': card.get('name') or code,
                    'industry': card.get('industry_name') or '업종 확인 안 됨', 'years': history})
    out.sort(key=lambda row: (row['name'], row['code']))
    return {'years': sorted(available_years), 'companies': out}


def _change(previous, current):
    if (previous is None or previous['year'] != current['year'] - 1
            or previous['status'] != 'scored' or current['status'] != 'scored'
            or previous['score'] is None or current['score'] is None):
        return None
    contributions = []
    for area, label, weight in AREAS:
        before, after = previous['areas'][area], current['areas'][area]
        if before is None or after is None:
            return None
        delta = after - before
        contributions.append({'area': area, 'label': label, 'weight': weight,
                              'previous': before, 'current': after, 'delta': delta,
                              'contribution': delta * weight})
    score_delta = current['score'] - previous['score']
    if not math.isclose(sum(part['contribution'] for part in contributions), score_delta, rel_tol=1e-9, abs_tol=1e-7):
        return None  # Do not invent a residual contribution for inconsistent inputs.
    return {'previous_year': previous['year'], 'delta': score_delta, 'contributions': contributions}


def _finance(db):
    components = defaultdict(dict)
    for row in _rows(db, 'SELECT * FROM app_bank_score_items'):
        if row.get('fiscal_year') in YEARS and row.get('component') in ('spread', 'credit_cost', 'roa'):
            components[(row['corp_code'], row['fiscal_year'])][row['component']] = row
    # 2026-10-30 피드백: 대손비용률(한 해 비용)과 함께 연말 부실여신 규모인 고정이하여신비율을 보인다.
    # 출처는 저축은행중앙회 결산공시(app_bank_metrics). 값이 관측되지 않은 칸은 None으로 둔다.
    has_metrics = bool(_rows(db, "SELECT 1 FROM information_schema.tables WHERE table_schema = current_schema() AND table_name = 'app_bank_metrics'"))
    npl = {(row['corp_code'], row['fiscal_year']): row for row in _rows(
        db, "SELECT corp_code, fiscal_year, value, status, period_title FROM app_bank_metrics WHERE metric_key = 'sb_substandard_ratio'")} if has_metrics else {}
    banks = defaultdict(list)
    names = {}
    for row in _rows(db, 'SELECT * FROM app_bank_score ORDER BY corp_code, fiscal_year'):
        year, code = row['fiscal_year'], row['corp_code']
        if year not in YEARS:
            continue
        items = components[(code, year)]
        score = _number(row.get('score')) if row.get('status') == 'scored' else None
        usable = row.get('status') == 'scored' and score is not None
        areas = {area: _number(row.get('area_' + area)) if usable else None for area, _, _ in AREAS}
        status = row.get('status') or 'held'
        status_text = row.get('status_text') or ('공시값 확인' if usable else '비교 보류')
        if not usable:
            status_text = row.get('status_reason') or ('점수 산정 자료 확인 안 됨' if status == 'scored' else status_text)
        record = {
            'year': year, 'rule_version': row.get('rule_version'), 'spread': _number(items.get('spread', {}).get('value')),
            'credit_cost': _number(items.get('credit_cost', {}).get('value')),
            'roa': _number(items.get('roa', {}).get('value')),
            'npl': _number((npl.get((code, year)) or {}).get('value')) if (npl.get((code, year)) or {}).get('status') == 'observed' else None,
            'npl_period': (npl.get((code, year)) or {}).get('period_title'),
            'roa_percentile': _number(items.get('roa', {}).get('percentile')) if usable else None,
            'score': score, 'status': status, 'status_text': status_text,
            'areas': areas, 'change': None,
            'metric_reasons': {key: items.get(key, {}).get('missing_reason') for key in ('spread', 'credit_cost', 'roa')},
            'source_url': FISIS_URL, 'source_name': '금융감독원 FISIS 공시 기반 계산값',
        }
        record['change'] = _change(banks[code][-1] if banks[code] else None, record)
        if record['change'] is None:
            record['change_status_text'] = ('전년과 당해년의 점수 및 영역 자료가 모두 있을 때 변화 기여도를 표시해요.')
        else:
            record['change_status_text'] = '영역별 점수 변화 × 고정 영역 비중'
        banks[code].append(record)
        names[code] = row.get('name') or code
    years = sorted({record['year'] for history in banks.values() for record in history})
    benchmarks = {}
    for year in years:
        population = [record for history in banks.values() for record in history
                      if record['year'] == year and record['status'] == 'scored' and record['score'] is not None]
        benchmark = {'scored_n': len(population), 'population': '같은 해 점수 산정 저축은행'}
        for key in ('spread', 'credit_cost', 'roa', 'npl'):
            values = [record[key] for record in population if record[key] is not None]
            benchmark[key + '_median'] = median(values) if values else None
            benchmark[key + '_n'] = len(values)
        benchmarks[str(year)] = benchmark
    return {'years': years, 'banks': sorted([{'code': code, 'name': names[code], 'years': history}
                                           for code, history in banks.items()], key=lambda row: (row['name'], row['code'])),
            'benchmarks': benchmarks}


def load_financial_analysis(root=None):
    """Return JSON-safe display analysis. Explicit root is an app folder, not a DB folder."""
    db_dir = (Path(root).expanduser() / 'db' if root is not None
              else Path(os.getenv('COMPICK_DB_DIR', Path(__file__).resolve().parents[1] / 'db')).expanduser())
    result = {
        'version': VERSION,
        'general': {'years': [], 'companies': []}, 'finance': {'years': [], 'banks': [], 'benchmarks': {}},
        'database_versions': {}, 'source_snapshot_at': {}, 'errors': [],
        'formulas': {
            'net_margin': '당기순이익 ÷ 매출액 × 100', 'cash_margin': '영업활동현금흐름 ÷ 매출액 × 100',
            'profit_gap': '당기순이익 − 영업이익', 'profit_gap_margin': '(당기순이익 − 영업이익) ÷ 매출액 × 100',
            'operating_change': '매출 규모 변화분 = 두 해 영업이익률의 평균 × 매출액 증감; 이익률 변화분 = 두 해 매출액의 평균 × 영업이익률 증감 (영업이익률은 소수 비율)',
            'balance_change': '자산총계 증감 = 부채총계 증감 + 자본총계 증감 (두 해 대차등식 확인)',
            'gap': '영업활동현금흐름 − 당기순이익', 'gap_margin': '(영업활동현금흐름 − 당기순이익) ÷ 매출액 × 100',
            'spread': '(대출금이자 연간누계 ÷ 전·당년말 평균 대출금 − 예수금이자 연간누계 ÷ 전·당년말 평균 예수금) × 100 (%p)',
            'credit_cost': '(대손상각비 연간누계 − 대손충당금환입 연간누계) ÷ 전·당년말 평균 대출금 × 100 (%)',
            'npl': '고정이하여신 ÷ 총여신 × 100 (%), 저축은행중앙회 결산공시 값',
            'score_change': '영역별 전년 대비 점수 차이 × 고정 비중(수익성 0.15, 자산건전성 0.40, 자본 0.30, 유동성 0.15)',
        },
        'notes': [
            '금액은 원, 일반기업 매출 대비 비율은 %, 은행 금리차는 %p, 대손비용률·ROA는 %, 점수 변화는 점 단위예요.',
            '일반기업은 DART 별도재무제표(OFS) 기준이에요. 매출이 없거나 0 이하이면 매출 대비 비율을 표시하지 않아요.',
            '기업 변화 분해는 같은 공시의 비교정보·원 단위·별도재무제표 범위를 확인한 값만 사용해요. 2023년은 2022년 비교값이 없어 전년 대비 분해를 표시하지 않아요.',
            '순이익−영업이익 차이에는 법인세 등도 포함될 수 있어 영업외이익이나 일회성 이익으로 단정하지 않아요.',
            '영업이익 증감 분해는 매출과 영업이익률의 산술적 관계이며 매출 수량·가격·원가 각각의 인과적 효과를 뜻하지 않아요.',
            '대차등식은 저장된 금액이 정확히 일치할 때만 사용해요. 원문 반올림 정밀도를 확인하지 못했으므로 임의 오차 허용이나 잔차 보정은 하지 않아요. 영업이익 분해도 정확한 유리수로 합계를 확인한 뒤 화면용 숫자로 변환해요.',
            '이익과 현금의 차이만으로 원인을 확정할 수 없어요. 결제사 정산금과 운전자본, 비현금 항목 등의 주석을 함께 확인해 주세요.',
            '금리차와 대손비용률의 평균잔액은 전년 말과 당년 말 잔액의 산술평균이에요. 금리차와 대손비용률은 분모가 달라 각각 표시해요. 두 값을 빼서 실이익률로 표시하지 않아요.',
            '은행 중앙값은 같은 해 점수가 있는 집단을 기준으로 하며 지표별 확보 개수를 함께 표시해요.',
            '점수·백분위는 같은 해 비교 집단 안 위치예요. 원지표가 상승해도 상대 위치는 내려갈 수 있어요.',
            '영역별 변화는 두 해 모두 점수가 있고 기여도 합이 총점 변화와 일치할 때만 표시해요.',
            '일반기업 source_url은 지표별 원문 링크를 우선하며, 지표별 출처를 확인하지 못한 경우 회사 카드의 기준연도 사업보고서 링크만 표시해요. 비교연도의 값은 해당 보고서의 비교정보일 수 있어요.',
            'source_snapshot_at은 DB 패키지 기록 시점이며 원문 수집 시점이나 실시간 갱신 시점이 아니에요.',
        ],
        'source_fields': {
            'general': {'values': 'app_trend', 'provenance': 'app_metrics', 'amount_unit': '원'},
            'finance': {
                'spread': {'flow_accounts': ['SE006·A13 이자수익_대출금이자', 'SE006·B11 이자비용_예수금이자'], 'flow_column': 'b 연간누계', 'balance_accounts': ['SE003·A33 대출금', 'SE004·A111 예수금'], 'balance_average': '전년 12월 말·당년 12월 말 산술평균', 'unit': '%p'},
                'credit_cost': {'flow_accounts': ['SE006·B3G0', 'SE006·A24D0'], 'flow_column': 'b 연간누계', 'balance_accounts': ['SE003·A33 대출금'], 'balance_average': '전년 12월 말·당년 12월 말 산술평균', 'unit': '%'},
                'roa': {'accounts': ['SE010·C ROA 공시값'], 'unit': '%'},
                'values': 'app_bank_score_items', 'scores': 'app_bank_score',
            },
        },
        'sources': [
            {'name': 'DART 사업보고서(OFS)', 'url': 'https://dart.fss.or.kr/', 'years': []},
            {'name': '금융감독원 FISIS 공시 기반 계산값', 'url': FISIS_URL, 'years': []},
        ],
    }
    for section, filename, loader in (('general', GENERAL_FILE, _general), ('finance', FINANCE_FILE, _finance)):
        path = db_dir / filename
        if not analytics_db.available(path):
            result['errors'].append({'section': section, 'message': '분석용 공시 DB를 확인할 수 없어요.'})
            continue
        db = None
        try:
            db = analytics_db.connect(path)
            result[section] = loader(db)
            meta = _version(db)
            result['database_versions'][section] = meta['version']
            result['source_snapshot_at'][section] = meta['packaged_at']
        except analytics_db.Error:
            result['errors'].append({'section': section, 'message': '분석에 필요한 공시 자료를 확인할 수 없어요.'})
        finally:
            if db is not None:
                db.close()
    result['sources'][0]['years'] = result['general']['years']
    result['sources'][1]['years'] = result['finance']['years']
    return result
