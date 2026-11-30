"""employee_headcount_v1: DART HTML total-row rules, evidence checks, and the employee_headcount_sources table."""
import json
import shutil

import duckdb
import pytest

import db_store_v1 as st
import employee_headcount_v1 as eh
from test_db_store_v1 import contract


def row(r, rp, t, tp, s):
    return ['합 계', r, rp, t, tp, s, '4.0', '1,000', '50', '-']


@pytest.mark.parametrize('cells, want', [
    (('116', '-', '13', '-', '129'), (116, 13, 0, eh.INCLUDED)),
    (('202', '-', '13', '1', '216'), (202, 14, 0, eh.ADDED)),          # KG이니시스: 단시간 1명을 더해야 합계
    (('1,200', '3', '50', '2', '1,255'), (1203, 52, 0, eh.ADDED)),
    (('147', '-', '-', '-', '147'), (147, None, 1, eh.DERIVED)),       # 기간제 공란: DB에는 NULL, 화면에서 합계-정규직
])
def test_reconcile_rules(cells, want):
    got = eh.reconcile(row(*cells))
    assert (got['regular'], got['contract'], got['contract_derived'], got['method']) == want
    assert got['regular'] + (got['contract'] or 0) == got['staff_total'] or got['contract'] is None


@pytest.mark.parametrize('cells', [
    ('100', '-', '5', '-', '110'),   # 단시간을 더해도 합계에 못 미침
    ('100', '-', '-', '-', '110'),   # 기간제 공란인데 정규직 != 합계
    ('-', '-', '5', '-', '5'),       # 정규직 없음
])
def test_reconcile_refuses_rows_that_do_not_close(cells):
    with pytest.raises(eh.HeadcountError):
        eh.reconcile(row(*cells))


def test_evidence_matches_html_and_the_approved_five():
    ev = eh.load()
    assert ev['fiscal_year'] == 2025 and len(ev['rows']) == 34
    added = sorted(r['name'] for r in ev['rows'].values() if r['method'] == eh.ADDED)
    assert added == sorted(['KG이니시스', '에프앤가이드', '다날', '뱅크웨어글로벌', '이니텍'])


def test_tampered_evidence_is_refused(tmp_path):
    shutil.copytree(eh.EVIDENCE, tmp_path / 'evidence')
    items = json.loads((tmp_path / 'evidence' / 'staff_tables.json').read_text())
    total = next(r for r in items[0]['table']['rows'] if r[0].replace(' ', '') == '합계')
    total[1] = str(int(total[1]) + 1)   # JSON copy no longer equals the HTML
    (tmp_path / 'evidence' / 'staff_tables.json').write_text(json.dumps(items, ensure_ascii=False))
    with pytest.raises(eh.HeadcountError, match='JSON table differs'):
        eh.load(tmp_path / 'evidence', eh.MANIFEST)
    shutil.copy(eh.EVIDENCE / 'staff_tables.json', tmp_path / 'evidence' / 'staff_tables.json')
    html = tmp_path / 'evidence' / f"{items[1]['corp_code']}.html"
    html.write_bytes(html.read_bytes() + b' ')
    with pytest.raises(eh.HeadcountError, match='hash'):
        eh.load(tmp_path / 'evidence', eh.MANIFEST)


def company(cc, total, regular, contract_):
    v = lambda x: {'value': x, 'status': 'observed' if x is not None else 'not_confirmed'}
    return {'corp_code': cc, 'model': 'general', 'employee': {'emp_total': v(total), 'emp_regular': v(regular), 'emp_contract': v(contract_)}}


def evidence(**rows):
    return {'fiscal_year': 2025, 'rows': {cc: {**eh.reconcile(row(*cells)), 'name': cc, 'url': 'u', 'sha256': 's'} for cc, cells in rows.items()}}


def test_apply_replaces_counts_without_touching_input():
    comps = [company('A', 216, None, 13), company('B', 147, 147, None)]
    ev = evidence(A=('202', '-', '13', '1', '216'), B=('147', '-', '-', '-', '147'))
    out, src = eh.apply(comps, ev, 2025)
    assert comps[0]['employee']['emp_regular']['value'] is None            # input not mutated
    assert out[0]['employee']['emp_regular']['value'] == 202 and out[0]['employee']['emp_contract']['value'] == 14
    assert out[1]['employee']['emp_contract']['value'] is None
    assert [s['aggregation_method'] for s in src] == [eh.ADDED, eh.DERIVED] and src[1]['cnttk_co'] is None
    assert eh.apply(comps, ev, 2026) == (comps, [])                         # other year: untouched


def test_apply_refuses_gaps_and_total_mismatch():
    ev = evidence(A=('202', '-', '13', '1', '216'))
    with pytest.raises(eh.HeadcountError, match='missing'):
        eh.apply([company('A', 216, None, 13), company('B', 10, 9, 1)], ev, 2025)
    with pytest.raises(eh.HeadcountError, match='API total'):
        eh.apply([company('A', 215, None, 13)], ev, 2025)


def source_rows(c):
    return [{'corp_code': e['corp_code'], 'fiscal_year': e['fiscal_year'], 'rgllbr_co': 9.0, 'rgllbr_abacpt_labrr_co': None, 'cnttk_co': 1.0,
             'cnttk_abacpt_labrr_co': None, 'sm': 10.0, 'raw_total_row': '[]', 'aggregation_method': eh.INCLUDED, 'status_reason': eh.REASONS[eh.INCLUDED],
             'source_url': 'u', 'source_sha256': 's'} for e in c['employees']]


def test_source_table_keys_and_foreign_keys(tmp_path):
    db = tmp_path / 'p2.duckdb'
    c = contract(2025)
    st.load_year({**c, 'employee_headcount_sources': source_rows(c)}, db)
    con = duckdb.connect(str(db))
    pk = con.execute("SELECT constraint_column_names FROM duckdb_constraints() WHERE table_name='employee_headcount_sources' AND constraint_type='PRIMARY KEY'").fetchone()[0]
    assert pk == ['corp_code', 'fiscal_year']
    fks = {tuple(r[0]) for r in con.execute("SELECT constraint_column_names FROM duckdb_constraints() WHERE table_name='employee_headcount_sources' AND constraint_type='FOREIGN KEY'").fetchall()}
    assert fks == {('corp_code', 'fiscal_year'), ('aggregation_method',)}
    cols = [r[0] for r in con.execute("SELECT column_name FROM information_schema.columns WHERE table_name='employee_headcount_sources'").fetchall()]
    assert 'source_kind' not in cols and 'status_reason' not in cols   # same for every row / decided by the method: stored once elsewhere
    assert con.execute('SELECT count(*) FROM employee_headcount_sources e JOIN headcount_methods m ON m.method=e.aggregation_method').fetchone()[0] == 2
    with pytest.raises(duckdb.ConstraintException):
        con.execute("INSERT INTO employee_headcount_sources(corp_code, fiscal_year, aggregation_method) VALUES ('Z', 2025, ?)", [eh.INCLUDED])
    con.close()
    st.load_year({**c, 'employee_headcount_sources': source_rows(c)}, db, replace=True)   # children deleted before employees


def test_source_row_without_employee_row_is_refused(tmp_path):
    c = contract(2025)
    bad = source_rows(c) + [{**source_rows(c)[0], 'corp_code': 'Z'}]
    with pytest.raises(st.LoadError, match='employee_headcount_sources'):
        st.load_year({**c, 'employee_headcount_sources': bad}, tmp_path / 'p2.duckdb')
