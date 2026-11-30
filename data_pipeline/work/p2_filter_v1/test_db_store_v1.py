import copy
import datetime
import json

import duckdb
import pytest

import auto_update_p2 as au
import db_store_v1 as st


def contract(year, codes=('A', 'B'), score=50.0, missing_value=False):
    src = {'name': 'DART', 'rcept_no': f'{year}0001', 'url': None}
    metrics = []
    for cc in codes:
        metrics.append({'corp_code': cc, 'fiscal_year': year, 'metric_key': 'roa', 'axis': 'profit', 'value': None if missing_value else 0.1,
                        'unit': 'ratio', 'status': 'not_confirmed' if missing_value else 'observed', 'status_reason': '', 'source': src})
        metrics.append({'corp_code': cc, 'fiscal_year': year - 1, 'metric_key': 'revenue', 'axis': 'size', 'value': 100.0 + year,
                        'unit': '원', 'status': 'observed', 'status_reason': '', 'source': src})
    return {'meta': {'fiscal_year': year, 'note': f'y{year}'},
            'companies': [{'corp_code': cc, 'stock_code': '1', 'name': f'{cc}{year}', 'persona': 'p2', 'model': 'general', 'industry_code': 'x',
                           'industry_name': 'x', 'ref_group': 'g', 'market': '코스닥', 'fiscal_year': year, 'fs_div': 'OFS', 'products': ''} for cc in codes],
            'metrics': metrics,
            'scores': [{'corp_code': cc, 'fiscal_year': year, 'criterion': 'company', 'score': score, 'status': 'scored', 'axis_scores': {}, 'metric_scores': {},
                        'ref_group': 'g', 'ref_n': len(codes), 'metric_ref_n': {}, 'rule_version': 'r', 'weights_note': ''} for cc in codes],
            'employees': [{'corp_code': cc, 'fiscal_year': year, 'staff_total': 10.0, 'regular': 9.0, 'contract': 1.0, 'contract_derived': 0,
                           'avg_tenure_years': 3.0, 'avg_salary': 1.0, 'unit': '원', 'salary_note': '', 'status': 'observed', 'source': src} for cc in codes],
            'nps': [{'corp_code': cc, 'nps_match_status': 'matched', 'wkpl_nm': cc, 'latest_ym': f'{year}12', 'oldest_ym': f'{year}01', 'avg_members_12m': 10.0,
                     'loss_rate_12m': .1, 'new_rate_12m': .1, 'net_growth_12m': 0.0, 'status': 'observed', 'status_reason': '', 'note': ''} for cc in codes],
            'flags': [{'corp_code': codes[0], 'flag': 'settlement_caution', 'message': 'm'}]}


def q(db, sql, *p):
    con = duckdb.connect(str(db), read_only=True)
    try:
        return con.execute(sql, list(p)).fetchall()
    finally:
        con.close()


def test_years_stack_without_overwriting(tmp_path):
    db = tmp_path / 'p2.duckdb'
    st.load_year(contract(2025), db)
    report = st.load_year(contract(2026, score=70.0), db)
    assert q(db, 'SELECT base_year FROM loads ORDER BY 1') == [(2025,), (2026,)]
    assert q(db, 'SELECT fiscal_year, score FROM scores WHERE corp_code=? ORDER BY 1', 'A') == [(2025, 50.0), (2026, 70.0)]
    # the 2025 revenue reported as a comparative in FY2026 does not replace the FY2025 report's own row
    assert q(db, "SELECT base_year, value FROM metrics WHERE corp_code='A' AND metric_key='revenue' ORDER BY 1") == [(2025, 2125.0), (2026, 2126.0)]
    assert report['previous_year'] == 2025 and report['companies_dropped'] == []


def test_latest_views_follow_each_company(tmp_path):
    db = tmp_path / 'p2.duckdb'
    st.load_year(contract(2025, codes=('A', 'B')), db)
    st.load_year(contract(2026, codes=('A',)), db)
    assert q(db, 'SELECT corp_code, fiscal_year FROM latest_scores ORDER BY 1') == [('A', 2026), ('B', 2025)]
    assert q(db, "SELECT DISTINCT base_year FROM latest_metrics WHERE corp_code='B'") == [(2025,)]
    assert q(db, "SELECT name FROM companies WHERE corp_code='A'") == [('A2026',)]


def test_same_year_refused_unless_replace(tmp_path):
    db = tmp_path / 'p2.duckdb'
    st.load_year(contract(2025), db)
    with pytest.raises(st.LoadError, match='already loaded'):
        st.load_year(contract(2025, score=99.0), db)
    assert q(db, "SELECT score FROM scores WHERE corp_code='A'") == [(50.0,)]
    st.load_year(contract(2025, score=99.0), db, replace=True)
    assert q(db, "SELECT count(*), max(score) FROM scores") == [(2, 99.0)]


def test_failed_load_leaves_db_untouched(tmp_path):
    db = tmp_path / 'p2.duckdb'
    st.load_year(contract(2025), db)
    before = db.read_bytes()
    bad = contract(2026)
    bad['scores'].append(copy.deepcopy(bad['scores'][0]))  # duplicate primary key
    with pytest.raises(Exception):
        st.load_year(bad, db)
    assert db.read_bytes() == before and not (tmp_path / 'p2.duckdb.staging').exists()
    assert q(db, 'SELECT base_year FROM loads') == [(2025,)]


@pytest.mark.parametrize('mutate,reason', [
    (lambda c: c['meta'].update(fiscal_year=2024), 'fiscal_year'),
    (lambda c: c['scores'].append({**c['scores'][0], 'corp_code': 'Z'}), 'unknown companies'),
    (lambda c: c['metrics'][0].update(value=0.0, status='not_confirmed'), 'value/status'),
    (lambda c: c['metrics'][0].update(value=None, status='observed'), 'value/status'),
    (lambda c: c['metrics'][0].update(fiscal_year=2026), 'later than base_year'),
    # normalization: a dependent fact with two values for one key is refused, never collapsed
    (lambda c: c['metrics'][2].update(unit='%'), 'metric unit'),
    (lambda c: c['scores'][1].update(weights_note='other'), 'rule weights_note'),
    (lambda c: c['scores'][1].update(ref_n=99), 'ref_n'),
    (lambda c: c['flags'].append({'corp_code': 'B', 'flag': 'settlement_caution', 'message': 'other'}), 'flag message'),
    (lambda c: c['employees'][1].update(salary_note='other'), 'salary_note'),
    (lambda c: c['metrics'][0]['source'].update(url='x') or c['metrics'][1].update(source={**c['metrics'][1]['source'], 'url': 'y'}), 'filing url'),
    (lambda c: c['metrics'][0].update(source={'name': 'DART', 'rcept_no': None, 'url': None}), 'without a source'),
])
def test_contract_checks(tmp_path, mutate, reason):
    c = contract(2025)
    mutate(c)
    with pytest.raises(st.LoadError, match=reason):
        st.load_year(c, tmp_path / 'p2.duckdb', replace=True)


def test_missing_values_stay_null(tmp_path):
    db = tmp_path / 'p2.duckdb'
    st.load_year(contract(2025, missing_value=True), db)
    assert q(db, "SELECT value, status FROM metrics WHERE metric_key='roa' AND corp_code='A'") == [(None, 'not_confirmed')]


def test_annual_report_match():
    lst = {'status': '000', 'list': [{'report_nm': '분기보고서 (2026.09)', 'rcept_no': '1'},
                                    {'report_nm': '사업보고서 (2026.12)', 'rcept_no': '20270320000001'},
                                    {'report_nm': '[기재정정]사업보고서 (2026.12)', 'rcept_no': '20270401000002'},
                                    {'report_nm': '사업보고서 (2025.12)', 'rcept_no': '3'}]}
    assert au.annual_report(lst, 2026) == '20270401000002'
    assert au.annual_report({'status': '013'}, 2026) is None
    with pytest.raises(RuntimeError):
        au.annual_report({'status': '020'}, 2026)


def test_filing_request_has_no_key():
    req = au.filing_request('00156956', 2026, datetime.date(2027, 4, 1))
    assert 'crtfc_key' not in json.dumps(req) and req['params']['bgn_de'] == '20270101'


def test_decide():
    d = datetime.date
    assert au.decide({'A': '1', 'B': '2'}, 2026, d(2027, 3, 1))['action'] == 'update'
    assert au.decide({'A': None, 'B': None}, 2026, d(2027, 6, 1))['action'] == 'wait'
    assert au.decide({'A': '1', 'B': None}, 2026, d(2027, 4, 1))['action'] == 'wait'
    assert au.decide({'A': '1', 'B': None}, 2026, d(2027, 4, 16))['action'] == 'hold'
    r = au.decide({'A': '1', 'B': None}, 2026, d(2027, 4, 16), allow_missing=True)
    assert r['action'] == 'update' and r['missing'] == ['B']


def test_store_is_normalized(tmp_path):
    """No JSON columns; facts that depend on a non-key live in their own table."""
    db = tmp_path / 'p2.duckdb'
    st.load_year(contract(2025), db)
    json_cols = q(db, "SELECT table_name, column_name FROM information_schema.columns WHERE data_type='JSON'")
    assert json_cols == []
    cols = lambda t: {r[0] for r in q(db, f"SELECT column_name FROM information_schema.columns WHERE table_name='{t}'")}
    assert not {'unit', 'source_url', 'url'} & cols('metrics')
    assert not {'rule_version', 'weights_note', 'ref_group', 'ref_n', 'axis_scores'} & cols('scores')
    assert not {'fiscal_year', 'ref_group'} & cols('companies')
    assert 'message' not in cols('flags') and 'salary_note' not in cols('employees') and 'note' not in cols('nps')
    assert q(db, 'SELECT count(*) FROM filings') == [(1,)]
    assert 'ref_n' not in cols('score_runs') and 'note' not in cols('loads')
    assert q(db, "SELECT value FROM meta WHERE base_year=2025 AND key='ref_group'") == [('g',)]


def test_old_schema_file_is_refused(tmp_path):
    db = tmp_path / 'p2.duckdb'
    st.load_year(contract(2025), db)
    con = duckdb.connect(str(db))
    con.execute("UPDATE loads SET schema_version='p2-store-v1'")
    con.close()
    with pytest.raises(st.LoadError, match='rebuild'):
        st.load_year(contract(2026), db)


def test_screen_tables_are_materialized_and_refreshed(tmp_path):
    """반정규화: app_* 는 실제 테이블이고 정의 뷰 v_app_* 와 같다. 같은 연도를 다시 적재하면 화면 테이블도 새 값으로 바뀐다."""
    import app_views_v1 as av
    db = tmp_path / 'p2.duckdb'
    st.load_year(contract(2025, score=50.0), db)
    kinds = dict(q(db, "SELECT table_name, table_type FROM information_schema.tables WHERE table_name LIKE '%app_%'"))
    for name in av.GENERAL_SCREENS:
        assert kinds[name] == 'BASE TABLE' and kinds['v_' + name] == 'VIEW'
        assert q(db, f'SELECT count(*) FROM (SELECT * FROM {name} EXCEPT ALL SELECT * FROM v_{name})') == [(0,)]
    assert q(db, "SELECT DISTINCT company_score FROM app_company_card") == [(50.0,)]
    st.load_year(contract(2025, score=99.0), db, replace=True)
    assert q(db, "SELECT DISTINCT company_score FROM app_company_card") == [(99.0,)]  # not stale
    st.load_year(contract(2026, score=70.0), db)
    assert q(db, "SELECT DISTINCT fiscal_year, company_score FROM app_company_card") == [(2026, 70.0)]


def test_foreign_keys_are_declared_and_enforced(tmp_path):
    import duckdb
    db = tmp_path / 'p2.duckdb'
    st.load_year(contract(2025), db)
    st.load_year(contract(2025, score=60.0), db, replace=True)  # children-first delete keeps the reload possible
    con = duckdb.connect(str(db))
    fks = {(t, tuple(c), r) for t, c, r in con.execute(
        "SELECT table_name, constraint_column_names, referenced_table FROM duckdb_constraints() WHERE constraint_type='FOREIGN KEY'").fetchall()}
    assert ('scores', ('corp_code',), 'companies') in fks and ('score_components', ('corp_code', 'fiscal_year', 'criterion'), 'scores') in fks
    assert ('metrics', ('metric_key', 'axis'), 'metric_roles') in fks and ('flags', ('fiscal_year', 'flag'), 'flag_texts') in fks
    for bad in ("INSERT INTO scores VALUES ('ZZ', 2025, 'company', 1, 'scored')",           # unknown company
                "INSERT INTO scores VALUES ('A', 2025, 'nope', 1, 'scored')",              # no score run for that criterion
                "DELETE FROM companies WHERE corp_code='A'"):                                # still referenced
        with pytest.raises(duckdb.ConstraintException):
            con.execute(bad)
    con.close()
