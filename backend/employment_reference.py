"""Read-only, source-bound savings-bank workforce display plus employment (H4) and pay scores.

2026-11-02 (팀 결측 검증 지적, 승연 결정): 화면은 report_inputs/employment/*.json이 아니라
DB(compick_finance_fsb_3y.duckdb)의 app_bank_employment·bank_employment_holds·bank_hr_sources를 읽는다.
JSON은 DB 적재의 원본으로만 남는다(work/bank_employment_v1/load_bank_employment_v1.py). 값을 고칠 때는 JSON을 고치고 다시 적재한다.

Only the FISIS headcount allowlist, the H4 score (2026-11-01 team decision: apply H4 as written) and the
NPS-estimate pay score are sent to the browser; NICE rates and H4 parts stay in the DB.
Banks with H4 hold reasons or a history hold get no employment score.
"""
from copy import deepcopy
from functools import lru_cache
import math
from pathlib import Path

import analytics_db

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / 'db' / 'compick_finance_fsb_3y.duckdb'
MODEL_ID = 'SB_EMP_REFERENCE_H4_20261101'
EXPECTED_PERIODS = ['2025-06-30', '2026-06-30']
PAY_NOTE = '급여 점수는 국민연금 고지금액으로 추정한 연봉의 저축은행 79곳 안 백분위예요. 공시 평균급여가 아니고, 고연봉일수록 낮게 추정돼요.'


def _count(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value) if math.isfinite(value) and value >= 0 and int(value) == value else None


def unavailable(reason='직원 현황 자료를 확인 중이에요.'):
    return {'status': 'unavailable', 'status_text': '자료 확인 중',
            'production_score': None, 'score_status': 'withheld',
            'score_note': '고용 점수는 자료 검증 중이며 내 적합도에 반영하지 않아요.',
            'reason': reason, 'current': None, 'previous': None,
            'change': None, 'employment_score': None, 'pay': None}


def _score(value):
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and 0 <= value <= 100 else None


def _day(value):
    return value.isoformat()[:10] if hasattr(value, 'isoformat') else value


def load_db(path=DB):
    """DB에서 은행별 행과 공통 정보(meta)를 읽는다. 표나 열이 없으면 예외(화면은 '자료 확인 중'으로 닫힌다)."""
    con = analytics_db.connect(path)
    try:
        cols = ('finance_cd, corp_code, period_previous, period_current, previous_staff, current_staff, previous_regular, current_regular, '
                'employment_score, est_annual_pay_manwon, nps_ym, pay_score, pay_ref_n')
        rows = [dict(zip([c.strip() for c in cols.split(',')], r)) for r in con.execute(f'select {cols} from app_bank_employment').fetchall()]
        holds = con.execute('select corp_code, hold_source, reason from bank_employment_holds order by corp_code, hold_source, reason').fetchall()
        rule = con.execute('select model_id from bank_employment_rules').fetchall()
        src = con.execute("select source_name, source_url, snapshot_frozen_at, original_source_revalidated, sha256 from bank_hr_sources where role = 'h4_inputs'").fetchall()
        note = con.execute("select note from bank_hr_sources where role = 'display_manifest'").fetchall()
    finally:
        con.close()
    if len(rule) != 1 or len(src) != 1 or len(note) != 1:
        raise ValueError('employment rule or source row mismatch')
    h4, history = {}, {}
    for corp, kind, reason in holds:
        (history if kind == 'history_hold' else h4).setdefault(corp, []).append(reason)
    name, url, frozen, revalidated, sha = src[0]
    meta = {'model_id': rule[0][0], 'verification_note': note[0][0],
            'source': {'name': name, 'url': url, 'snapshot_frozen_at': _day(frozen),
                       'original_source_revalidated': bool(revalidated), 'sha256': sha}}
    for r in rows:
        r['periods'] = [_day(r.pop('period_previous')), _day(r.pop('period_current'))]
        r['hold_reasons'] = h4.get(r['corp_code'], [])
        r['history_hold'] = '; '.join(history.get(r['corp_code'], [])) or None
    return rows, meta


def build(rows, meta):
    """은행 행 -> 화면 자료. 기준일이 다르거나 숫자가 이상하면 값을 지우고(0으로 바꾸지 않음) 점수는 보류한다."""
    result = {}
    for row in rows:
        code = row.get('finance_cd')
        if not isinstance(code, str) or not code or code in result:
            raise ValueError('employment source identifier mismatch')
        if meta['model_id'] != MODEL_ID or row.get('periods') != EXPECTED_PERIODS:
            result[code] = unavailable('직원 현황의 기준 기간을 확인 중이에요.')
            continue
        current_staff, current_regular = _count(row.get('current_staff')), _count(row.get('current_regular'))
        previous_staff, previous_regular = _count(row.get('previous_staff')), _count(row.get('previous_regular'))
        history_reason = row.get('history_hold')
        if history_reason:
            previous_staff = previous_regular = None

        def observation(period, staff, regular):
            valid = staff is not None and regular is not None and regular <= staff
            if not valid:
                staff = regular = None
            ratio = regular / staff if valid and staff > 0 else None
            status = 'collected' if valid else 'unconfirmed'
            return {'period': period, 'staff': staff, 'regular': regular,
                    'regular_ratio': ratio, 'status': status}

        previous = observation(EXPECTED_PERIODS[0], previous_staff, previous_regular)
        current = observation(EXPECTED_PERIODS[1], current_staff, current_regular)
        change = None
        if not history_reason and current['status'] == previous['status'] == 'collected':
            change = {'staff': current_staff - previous_staff,
                      'regular': current_regular - previous_regular,
                      'staff_rate': (current_staff / previous_staff - 1) if previous_staff else None}
        employment = _score(row.get('employment_score')) if not history_reason and not row.get('hold_reasons') else None
        result[code] = {
            'finance_cd': code, 'status': 'collected_with_reference_score' if employment is not None else 'collected_with_score_withheld',
            'status_text': '직원 현황 · H4 참고점수' if employment is not None else '직원 현황 · 점수 보류',
            'production_score': None, 'score_status': 'reference' if employment is not None else 'withheld',
            'employment_score': employment,
            'score_hold_reason': None if employment is not None else (history_reason or '; '.join(row.get('hold_reasons') or []) or '점수 산정 자료 확인 중'),
            'score_note': meta['verification_note'],
            'current': current, 'previous': previous, 'change': change,
            'history_status': previous['status'],
            'history_note': history_reason,
            'source': dict(meta['source']),
            'note': '각 기준일의 직원 현황이에요. 정규직 비율은 정규직 수를 직원 수로 나눈 값이며, 근속연수나 장기근속 확률이 아니에요.',
            'pay': _pay(row),
        }
    return result


def _pay(row):
    score = _score(row.get('pay_score'))
    if score is None and row.get('est_annual_pay_manwon') is None:
        return None
    return {'score': score, 'estimate_manwon': _count(row.get('est_annual_pay_manwon')),
            'nps_ym': row.get('nps_ym'), 'ref_n': row.get('pay_ref_n'), 'note': PAY_NOTE}


@lru_cache(maxsize=2)
def _bundle(path, mtime_ns):
    return build(*load_db(path))


def for_finance_code(finance_cd, path=None):
    """Return an isolated public payload, failing closed on a damaged/missing DB."""
    path = Path(path or DB)
    try:
        refs = _bundle(str(path), analytics_db.version_token(path))
        return deepcopy(refs.get(finance_cd) or unavailable())
    except (OSError, ValueError, KeyError, TypeError, OverflowError, *analytics_db.Error):
        return unavailable()
