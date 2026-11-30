"""저축은행 고용 참고점수(H4)와 급여 점수(국민연금 추정 연봉)의 입력값·점수를 저축은행 DuckDB에 넣는다 (v2.11.0, 2026-11-01).

원자료는 앱이 읽는 frontend/report_inputs/employment/ 의 JSON 세 개다. 이 스크립트는 그 파일을 읽기만 한다
(앱의 읽기 경로 frontend/backend/employment_reference.py는 그대로 JSON을 읽는다).
은행 키는 FISIS 7자리 코드(bank_code)이고, 기존 bank_fisis_map(finance_cd -> corp_code, 79↔79 총자산 대조)으로
DB의 corp_code(fbNNN)로 바꾼다. 79곳 모두 매핑되지 않으면 적재를 거부한다.

  bank_hr_sources          source_file -> sha256, 출처 이름·URL, 스냅숏 날짜, 원공시 재검증 여부, 메모
  bank_employment_rules    rule_version -> model_id, alpha, half_rate, 산식, 공개 규칙
  bank_employment_inputs   corp_code -> E0/E1/C0/C1, 이탈율 L과 원문, 입·퇴사 수, 기준일 2개, 이탈율 표시 라벨
  bank_employment_scores   (corp_code, rule_version) -> status(scored|held), status_reason, score(H4), h3_score_reference
  bank_employment_holds    (corp_code, rule_version, hold_source) -> reason   보류 이유를 하나씩(h4_input | history_hold)
  bank_pay_rules           rule_version -> model_id, 기준, 산식, 화면 라벨
  bank_pay_estimates       corp_code -> 추정 연봉(만원), 국민연금 기준월·가입자 수·사업장명
  bank_pay_scores          (corp_code, rule_version) -> status, status_reason, score
H4의 A·B·T·P·R·산식 점수와 급여 백분위 분모 ref_n은 저장하지 않고 app_views_v1.v_app_bank_employment가 계산한다.
적재할 때 뷰의 계산값이 JSON 값과 같은지(1e-9) 확인하고, 다르면 되돌린다.

  python3 bank_employment_v1/load_bank_employment_v1.py <저축은행 duckdb> [../frontend/report_inputs/employment]
"""
import hashlib
import json
import sys
from pathlib import Path

import duckdb

WORK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORK / 'p2_filter_v1'))
import app_views_v1  # noqa: E402

DEFAULT_INPUTS = WORK.parent / 'frontend' / 'report_inputs' / 'employment'
H4_FILE, MANIFEST_FILE, PAY_FILE = 'h4_source_20261101.json', 'display_manifest_20261101.json', 'bank_pay_nps_20261101.json'
EXPECTED_BANKS = 79
TOLERANCE = 1e-9

EMP_RULE = 'sb-emp-h4-20261101'
EMP_FORMULA = ('S = 100 × B × min(A×T, P); A = 1 − α(1 − C1/E1), B = 2^(−L/h), T = min(E1/E0, 1), '
               'P = 1 − max(C0 − C1, 0)/E0. E = 직원 수, C = 정규직 수(0 = 전년 기준일, 1 = 올해 기준일), L = 이탈율')
EMP_PUBLISH = ('H4 보류 이유가 없고 display_manifest의 history_holds에 없는 은행만 점수를 보여 준다(2026-11-01 팀 결정). '
               '과거 계약구성·인력유출·인원감소 참고지수이며 개인 잔존확률이 아니다.')
PAY_LABEL = '국민연금 기준 추정 연봉'
PAY_FORMULA = ('추정 연봉(만원) = 국민연금 고지금액 ÷ 가입자 수 ÷ 0.09 × 12. '
               '점수 = 100 × (L + 0.5T) ÷ n, L = 더 낮은 은행 수, T = 같은 값 은행 수(자기 포함), n = 79')

DDL = [
    "CREATE TABLE IF NOT EXISTS bank_hr_sources(source_file VARCHAR PRIMARY KEY, sha256 VARCHAR NOT NULL, role VARCHAR NOT NULL "
    "CHECK (role IN ('h4_inputs','display_manifest','pay_inputs')), source_name VARCHAR, source_url VARCHAR, snapshot_frozen_at VARCHAR, "
    "original_source_revalidated BOOLEAN, upstream_sha256 VARCHAR, note VARCHAR)",
    "CREATE TABLE IF NOT EXISTS bank_employment_rules(rule_version VARCHAR PRIMARY KEY, model_id VARCHAR NOT NULL, alpha DOUBLE NOT NULL, "
    "half_rate DOUBLE NOT NULL, formula VARCHAR NOT NULL, publish_rule VARCHAR NOT NULL, decided_at VARCHAR NOT NULL)",
    "CREATE TABLE IF NOT EXISTS bank_employment_inputs(corp_code VARCHAR PRIMARY KEY, source_file VARCHAR NOT NULL, "
    "period_previous DATE NOT NULL, period_current DATE NOT NULL, previous_staff INTEGER NOT NULL, current_staff INTEGER NOT NULL, "
    "previous_regular INTEGER NOT NULL, current_regular INTEGER NOT NULL, exit_rate DOUBLE NOT NULL, raw_exit_text VARCHAR, "
    "hire_count INTEGER, exit_count INTEGER, exit_period VARCHAR, exit_denominator VARCHAR, exit_label VARCHAR, "
    "CHECK (previous_staff > 0 AND current_staff > 0 AND previous_regular <= previous_staff AND current_regular <= current_staff), "
    "FOREIGN KEY(corp_code) REFERENCES companies(corp_code), FOREIGN KEY(source_file) REFERENCES bank_hr_sources(source_file))",
    "CREATE TABLE IF NOT EXISTS bank_employment_scores(corp_code VARCHAR, rule_version VARCHAR, status VARCHAR NOT NULL "
    "CHECK (status IN ('scored','held')), status_reason VARCHAR, score DOUBLE, h3_score_reference DOUBLE, "
    "CHECK ((score IS NULL) = (status = 'held')), CHECK (status = 'scored' OR coalesce(trim(status_reason), '') <> ''), "
    "PRIMARY KEY(corp_code, rule_version), FOREIGN KEY(corp_code) REFERENCES bank_employment_inputs(corp_code), "
    "FOREIGN KEY(rule_version) REFERENCES bank_employment_rules(rule_version))",
    "CREATE TABLE IF NOT EXISTS bank_employment_holds(corp_code VARCHAR, rule_version VARCHAR, hold_source VARCHAR "
    "CHECK (hold_source IN ('h4_input','history_hold')), reason VARCHAR NOT NULL, PRIMARY KEY(corp_code, rule_version, hold_source), "
    "FOREIGN KEY(corp_code, rule_version) REFERENCES bank_employment_scores(corp_code, rule_version))",
    "CREATE TABLE IF NOT EXISTS bank_pay_rules(rule_version VARCHAR PRIMARY KEY, model_id VARCHAR NOT NULL, label VARCHAR NOT NULL, "
    "basis VARCHAR NOT NULL, formula VARCHAR NOT NULL, decided_at VARCHAR NOT NULL)",
    "CREATE TABLE IF NOT EXISTS bank_pay_estimates(corp_code VARCHAR PRIMARY KEY, source_file VARCHAR NOT NULL, "
    "est_annual_pay_manwon INTEGER, nps_ym VARCHAR, nps_members INTEGER, nps_workplace VARCHAR, "
    "FOREIGN KEY(corp_code) REFERENCES companies(corp_code), FOREIGN KEY(source_file) REFERENCES bank_hr_sources(source_file))",
    "CREATE TABLE IF NOT EXISTS bank_pay_scores(corp_code VARCHAR, rule_version VARCHAR, status VARCHAR NOT NULL "
    "CHECK (status IN ('scored','held')), status_reason VARCHAR, score DOUBLE, "
    "CHECK ((score IS NULL) = (status = 'held')), CHECK (status = 'scored' OR coalesce(trim(status_reason), '') <> ''), "
    "PRIMARY KEY(corp_code, rule_version), FOREIGN KEY(corp_code) REFERENCES bank_pay_estimates(corp_code), "
    "FOREIGN KEY(rule_version) REFERENCES bank_pay_rules(rule_version))",
]
CHILD_FIRST = ('bank_employment_holds', 'bank_employment_scores', 'bank_employment_inputs', 'bank_employment_rules',
               'bank_pay_scores', 'bank_pay_estimates', 'bank_pay_rules', 'bank_hr_sources')


class BankEmploymentError(ValueError):
    pass


def _count(value, what):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0 or int(value) != value:
        raise BankEmploymentError(f'{what}: 0 이상 정수가 아님 ({value!r})')
    return int(value)


def read_inputs(inputs: Path) -> dict:
    raw = {name: (inputs / name).read_bytes() for name in (H4_FILE, MANIFEST_FILE, PAY_FILE)}
    sha = {name: hashlib.sha256(b).hexdigest() for name, b in raw.items()}
    manifest = json.loads(raw[MANIFEST_FILE])
    if manifest['source_file'] != H4_FILE or manifest['source_sha256'] != sha[H4_FILE]:
        raise BankEmploymentError('h4_source 해시가 display_manifest와 다름')
    h4 = json.loads(raw[H4_FILE])
    pay = json.loads(raw[PAY_FILE])
    if len(h4) != manifest['expected_rows'] or len(h4) != EXPECTED_BANKS or len(pay['rows']) != EXPECTED_BANKS:
        raise BankEmploymentError(f"행 수가 {EXPECTED_BANKS}이 아님 (H4 {len(h4)}, 급여 {len(pay['rows'])})")
    return {'h4': h4, 'manifest': manifest, 'pay': pay, 'sha': sha}


def bank_map(con, data) -> dict:
    """FISIS code -> corp_code through the existing bank_fisis_map. Every input bank must map, one to one."""
    m = dict(con.execute('SELECT finance_cd, corp_code FROM bank_fisis_map').fetchall())
    for label, rows in (('H4', data['h4']), ('급여', data['pay']['rows'])):
        codes = [r['bank_code'] for r in rows]
        missing = sorted(set(codes) - set(m))
        if missing or len(set(codes)) != len(codes) or len(set(codes)) != EXPECTED_BANKS:
            raise BankEmploymentError(f'{label}: bank_fisis_map으로 corp_code를 찾지 못했거나 중복 코드가 있음 {missing}')
    return m


def build_rows(data, m) -> dict:
    h4, manifest, pay, sha = data['h4'], data['manifest'], data['pay'], data['sha']
    alphas = {r['alpha'] for r in h4}
    halves = {r['half_rate'] for r in h4}
    models = {r['model_id'] for r in h4}
    if len(alphas) != 1 or len(halves) != 1 or models != {manifest['model_id']}:
        raise BankEmploymentError(f'H4 규칙 상수가 은행마다 다름: alpha {alphas}, half_rate {halves}, model {models}')
    history = manifest.get('history_holds') or {}
    if set(history) - set(m):
        raise BankEmploymentError(f'history_holds에 매핑 안 되는 코드: {sorted(set(history) - set(m))}')
    sources = [
        [H4_FILE, sha[H4_FILE], 'h4_inputs', manifest['source_name'], manifest['source_url'], manifest['snapshot_frozen_at'],
         manifest['original_source_revalidated'], None, '은행당 1행, FISIS 직원 현황 2개 기준일과 NICE 이탈율'],
        [MANIFEST_FILE, sha[MANIFEST_FILE], 'display_manifest', None, None, manifest['snapshot_frozen_at'], None, None,
         manifest['verification_note']],
        [PAY_FILE, sha[PAY_FILE], 'pay_inputs', '국민연금 사업장 가입자 고지금액', None, None, None,
         json.dumps(pay['source_sha256'], ensure_ascii=False, sort_keys=True), pay['basis']],
    ]
    rules = [[EMP_RULE, manifest['model_id'], alphas.pop(), halves.pop(), EMP_FORMULA, EMP_PUBLISH, '2026-11-01']]
    inputs, scores, holds = [], [], []
    for r in h4:
        code = m[r['bank_code']]
        periods = r['source_fisis_period']
        if periods != manifest['expected_periods']:
            raise BankEmploymentError(f"{r['bank']}: 기준일이 manifest와 다름 {periods}")
        inputs.append([code, H4_FILE, periods[0], periods[1],
                       _count(r['previous_staff'], 'previous_staff'), _count(r['current_staff'], 'current_staff'),
                       _count(r['previous_regular'], 'previous_regular'), _count(r['current_regular'], 'current_regular'),
                       float(r['exit_rate']), r['raw_exit_text'], r['hire_count'], r['exit_count'],
                       r['source_exit_period'], r['source_exit_denominator'], r['source_exit_label']])
        reasons = [('h4_input', x) for x in r.get('hold_reasons') or []]
        if r['bank_code'] in history:
            reasons.append(('history_hold', history[r['bank_code']]))
        scored = not reasons and manifest.get('production_score_allowed') is True
        if scored and r['conditional_score'] is None:
            raise BankEmploymentError(f"{r['bank']}: 보류 이유가 없는데 conditional_score가 없음")
        # same wording as employment_reference.py: the history reason first, otherwise the H4 reasons joined
        reason = None if scored else (history.get(r['bank_code']) or '; '.join(x for _, x in reasons) or '점수 산정 자료 확인 중')
        scores.append([code, EMP_RULE, 'scored' if scored else 'held', reason, r['conditional_score'] if scored else None,
                       r['old_h3_score']])
        holds += [[code, EMP_RULE, src, text] for src, text in reasons]
    pay_rule = pay['rule'].split(' ')[0]
    pay_rules = [[pay_rule, pay['model_id'], PAY_LABEL, pay['basis'], PAY_FORMULA, '2026-11-01']]
    estimates, pay_scores = [], []
    for r in pay['rows']:
        code = m[r['bank_code']]
        est = r['est_annual_pay_manwon']
        estimates.append([code, PAY_FILE, None if est is None else _count(est, 'est_annual_pay_manwon'), r['nps_ym'],
                          None if r['nps_members'] is None else _count(r['nps_members'], 'nps_members'), r['nps_workplace']])
        ok = r['pay_score'] is not None
        pay_scores.append([code, pay_rule, 'scored' if ok else 'held', None if ok else '국민연금 추정 연봉 없음', r['pay_score']])
    return {'bank_hr_sources': sources, 'bank_employment_rules': rules, 'bank_employment_inputs': inputs,
            'bank_employment_scores': scores, 'bank_employment_holds': holds, 'bank_pay_rules': pay_rules,
            'bank_pay_estimates': estimates, 'bank_pay_scores': pay_scores}


def verify_view(con, data, m) -> int:
    """The view recomputes A, B, T, P, R, the formula score and the pay percentile; they must equal the JSON values."""
    got = {r[0]: r[1:] for r in con.execute(
        'SELECT finance_cd, a_contract, b_exit, t_staff, p_regular_loss, regular_ratio, formula_score, binding_stock_rule, '
        'employment_score, pay_score, pay_score_check, pay_ref_n FROM v_app_bank_employment').fetchall()}
    if len(got) != EXPECTED_BANKS:
        raise BankEmploymentError(f'v_app_bank_employment 행 수 {len(got)}')
    pay = {r['bank_code']: r for r in data['pay']['rows']}
    bad = []
    for r in data['h4']:
        a, b, t, p, ratio, s, binding, emp, ps, ps_check, ref_n = got[r['bank_code']]
        for name, mine, theirs in (('A', a, r['A']), ('B', b, r['B']), ('T', t, r['T']), ('P', p, r['P']), ('R', ratio, r['R']),
                                   ('S', s, r['candidate_score']), ('pay', ps_check, pay[r['bank_code']]['pay_score'])):
            if abs(mine - theirs) > TOLERANCE:
                bad.append((r['bank'], name, mine, theirs))
        if binding != r['binding_stock_rule']:
            bad.append((r['bank'], 'binding', binding, r['binding_stock_rule']))
        if emp is not None and abs(emp - s) > TOLERANCE:
            bad.append((r['bank'], 'score', emp, s))
        if ref_n != pay[r['bank_code']]['ref_n'] or ps != pay[r['bank_code']]['pay_score']:
            bad.append((r['bank'], 'ref_n/pay', ref_n, ps))
    if bad:
        raise BankEmploymentError(f'뷰 재계산이 JSON과 다름: {bad[:5]}')
    return len(got)


def load(db_path: str, inputs_dir: str = str(DEFAULT_INPUTS)) -> dict:
    data = read_inputs(Path(inputs_dir))
    con = duckdb.connect(db_path)
    try:
        m = bank_map(con, data)
        rows = build_rows(data, m)
        for ddl in DDL:
            con.execute(ddl)
        # reload: delete children first, each in its own transaction (DuckDB checks a parent delete against rows deleted
        # earlier in the same transaction), then insert parents first in one transaction
        for t in CHILD_FIRST:
            con.execute(f'DELETE FROM {t}')
        con.execute('BEGIN')
        for t in reversed(CHILD_FIRST):
            if rows[t]:
                con.executemany(f"INSERT INTO {t} VALUES ({','.join('?' * len(rows[t][0]))})", rows[t])
        app_views_v1.install_finance(con)
        checked = verify_view(con, data, m)
        con.execute('COMMIT')
        counts = {t: con.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in reversed(CHILD_FIRST)}
        counts['app_bank_employment'] = con.execute('SELECT count(*) FROM app_bank_employment').fetchone()[0]
        status = dict(con.execute('SELECT status, count(*) FROM bank_employment_scores GROUP BY 1').fetchall())
        held = con.execute("SELECT c.name, s.status_reason FROM bank_employment_scores s JOIN companies c USING(corp_code) "
                           "WHERE s.status='held' ORDER BY 1").fetchall()
    except Exception:
        try:
            con.execute('ROLLBACK')
        except duckdb.Error:  # failed before BEGIN: nothing to roll back
            pass
        raise
    finally:
        con.close()
    return {'rows': counts, 'mapped': len(m), 'view_checked': checked, 'employment_status': status, 'held': held}


if __name__ == '__main__':
    print(json.dumps(load(*sys.argv[1:3]), ensure_ascii=False, indent=1))
