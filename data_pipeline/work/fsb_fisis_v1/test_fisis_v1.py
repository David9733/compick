"""FISIS 수집기 테스트. 실제 API는 부르지 않는다(가짜 응답 형식은 윤호 2026-10-27 실호출 기록과 같음)."""
import json

import pytest

import build_fisis_db_v1 as b
import collect_fisis_v1 as c

SBI_2025 = {('SE010', 'C'): '0.80', ('SE008', 'A4'): '6.13', ('SE019', 'C'): '4.29', ('SE008', 'A9'): '82.2',
            ('SE018', 'A'): '19.39', ('SE018', 'B'): '15.40'}


def companies(n_live=79):
    rows = [{'finance_cd': f'00{10000 + i}', 'finance_nm': f'은행{i}저축은행'} for i in range(n_live - 1)]
    rows.append({'finance_cd': '0010370', 'finance_nm': '에스비아이저축은행'})
    rows.append({'finance_cd': '0099999', 'finance_nm': '(주)옛날상호저축은행[폐]'})
    return rows


class Fake:
    def __init__(self, n_live=79, fail=None, err=None):
        self.n_live, self.fail, self.err, self.calls = n_live, fail or set(), err, []

    def __call__(self, service, params, key):
        assert key == 'K'
        self.calls.append((service, dict(params)))
        if self.err:
            return {'result': {'err_cd': self.err, 'err_msg': 'x'}}
        if service == 'companySearch':
            return {'result': {'err_cd': '000', 'err_msg': '정상', 'list': companies(self.n_live)}}
        cd, ln, term = params['financeCd'], params['listNo'], params['termg'] if 'termg' in params else params['term']
        if (cd, ln) in self.fail:
            return {'result': {'err_cd': '000', 'err_msg': '정상', 'list': []}}
        months = ['202212', '202312', '202412', '202512'] if term == 'Y' else [f'{y}{m}' for y in (2023, 2024, 2025) for m in ('03', '06', '09', '12')]
        rows = []
        for m in months:
            accts = [k for k in SBI_2025 if k[0] == ln] or [(ln, 'A')]
            for _, ac in accts:
                v = SBI_2025.get((ln, ac)) if (cd == '0010370' and m == '202512') else '1.5'
                rows.append({'base_month': m, 'account_cd': ac, 'account_nm': '연체율' if ac == 'C' else '금액계정', 'a': v, 'b': '9' if ln == 'SE006' else None})
        return {'result': {'err_cd': '000', 'err_msg': '정상', 'list': rows}}


@pytest.fixture(autouse=True)
def raw_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(c, 'RAW', tmp_path / 'raw')
    return tmp_path


def test_live_companies_excludes_closed_and_requires_79():
    assert len(c.live_companies('K', Fake(), 0)) == 79
    with pytest.raises(c.FisisError, match='78곳'):
        c.live_companies('K', Fake(n_live=78), 0)


def test_auth_error_stops_and_saves_nothing(raw_dir):
    with pytest.raises(SystemExit, match='인증키'):
        c.live_companies('K', Fake(err='011'), 0)
    assert not (raw_dir / 'raw').exists()


def test_limit_error_is_resumable():
    with pytest.raises(c.FisisError, match='한도'):
        c.live_companies('K', Fake(err='020'), 0)


def test_plan_and_periods():
    assert c.periods('Y') == ('202212', '202512') and c.periods('Q') == ('202301', '202512')
    assert [p for p in c.PLAN if p[1] == 'Q'] == [('SE011', 'Q')]
    assert {p[0] for p in c.PLAN} == {'SE003', 'SE004', 'SE006', 'SE008', 'SE010', 'SE011', 'SE017', 'SE018', 'SE019'}


def test_units():
    assert c.unit_of('SE008', '고정이하여신비율', 'a')[0] == '%'
    assert c.unit_of('SE003', '대출채권_대출금', 'a')[0] == '원'
    assert c.unit_of('SE003', '대출채권_대출금', 'b')[0] == '%'      # 구성비
    assert c.unit_of('SE006', '이자수익_대출금이자', 'b')[0] == '원'  # 누계
    assert c.unit_of('SE010', '총자산순이익률(ROA)', 'a')[0] == '%'   # 률
    assert c.unit_of('SE010', '수지비율_영업비용', 'a')[0] == '원'      # 비율 아래 금액 줄
    assert c.unit_of('SE019', '연체율_연체금액', 'a')[0] == '원'
    assert c.unit_of('SE008', '대손충당금적립비율(총여신대비)', 'a')[0] == '%'
    assert c.unit_of('SE003', '현금 및 예치금_예치금_(지급준비예치금)', 'a')[0] == '원'


def test_relabel_keeps_values():
    r = {'list_no': 'SE010', 'account_nm': '총자산순이익률(ROA)', 'col_a': '0.8', 'unit': '원', 'unit_b': None, 'unit_rule': 'x'}
    out = c.relabel_units([r])
    assert out[0]['unit'] == '%' and out[0]['col_a'] == '0.8' and r['unit'] == '원'  # 원본은 바꾸지 않는다


def test_collect_build_and_test_set(raw_dir):
    fake = Fake(fail={('0010000', 'SE019')})
    out = c.collect('K', fake, 0, log=lambda *_: None)
    assert len(out['calls']) == 79 * 9 and sum(1 for x in out['calls'] if x['n_rows'] == 0) == 1
    assert all('auth' not in json.dumps(p) for _, p in fake.calls) and 'K' not in json.dumps(out)
    j = raw_dir / 'c.json'
    j.write_text(json.dumps(out, ensure_ascii=False), encoding='utf-8')
    s = b.build(str(j), str(raw_dir / 'f.duckdb'))
    assert s['companies'] == 79 and s['calls_bad'] == 1 and s['verified'] == 6 and s['se011_quarters'] == 12 and s['non_numeric_cells'] == 0
    assert s['by_list']['SE019'] == 78  # 못 받은 1곳은 값을 만들지 않음
    # 다시 실행하면 원응답 파일을 쓰고 API를 다시 부르지 않음
    again = Fake()
    c.collect('K', again, 0, log=lambda *_: None)
    assert [x for x in again.calls if x[0] == 'statisticsInfoSearch' and x[1]['financeCd'] != '0010000'] == []


def test_test_set_mismatch_blocks(raw_dir):
    out = c.collect('K', Fake(), 0, log=lambda *_: None)
    for r in out['records']:
        if r['finance_cd'] == '0010370' and r['list_no'] == 'SE010' and r['base_month'] == '202512':
            r['col_a'] = '0.95'
    j = raw_dir / 'c.json'
    j.write_text(json.dumps(out, ensure_ascii=False), encoding='utf-8')
    with pytest.raises(ValueError, match='8.3'):
        b.build(str(j), str(raw_dir / 'f.duckdb'))


def test_normalized_tables_and_app_table(raw_dir):
    import duckdb
    out = c.collect('K', Fake(), 0, log=lambda *_: None)
    j = raw_dir / 'c.json'
    j.write_text(json.dumps(out, ensure_ascii=False), encoding='utf-8')
    b.build(str(j), str(raw_dir / 'f.duckdb'))
    con = duckdb.connect(str(raw_dir / 'f.duckdb'), read_only=True)
    cols = lambda t: [r[0] for r in con.execute(f"select column_name from information_schema.columns where table_name='{t}'").fetchall()]
    assert 'finance_nm' not in cols('fisis_values') and 'account_nm' not in cols('fisis_values') and 'term' not in cols('fisis_values')
    assert 'term' not in cols('fisis_calls') and 'acquired_at' not in cols('fisis_values')
    assert con.execute('select count(*) from app_fisis_raw').fetchone()[0] == len(out['records'])
    assert con.execute("select col_b_num from app_fisis_raw where list_no='SE006' limit 1").fetchone()[0] == 9.0


def test_account_name_conflict_blocks(raw_dir):
    out = c.collect('K', Fake(), 0, log=lambda *_: None)
    out['records'][0]['account_nm'] = '다른 이름'
    j = raw_dir / 'c.json'
    j.write_text(json.dumps(out, ensure_ascii=False), encoding='utf-8')
    with pytest.raises(ValueError, match='account'):
        b.build(str(j), str(raw_dir / 'f.duckdb'))
