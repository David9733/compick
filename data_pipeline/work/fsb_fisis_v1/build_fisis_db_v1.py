"""fisis_collect_v1.json -> compick_fsb_fisis_v1.duckdb.

원본은 3NF로 나눠 저장한다(같은 사실은 한 곳에).
  fisis_companies(finance_cd) 회사명 / fisis_lists(list_no) 주기와 칸 뜻 / fisis_periods(term) 조회 구간
  fisis_accounts(list_no, account_cd) 계정명과 단위 / fisis_values(회사, 표, 계정, 기준월) 원문 값과 상태
  fisis_calls(회사, 표) 호출 결과 / meta 출처와 수집 시각
화면과 분석은 반정규화 테이블 app_fisis_raw(설계서 8.2절 스키마로 펼침 + 숫자 열)를 읽는다. 정의는 v_app_fisis_raw이고,
적재 때마다 수집 원자료와 8.2절 열이 한 행이라도 다르면 멈춘다.
검증(설계서 8.3): 에스비아이 2025-12 공시 비율 6개가 설계서 2.1절 값과 같아야 한다. 같으면 그 6행만 verified.
"""
import csv
import json
import sys
from pathlib import Path

import duckdb

import collect_fisis_v1 as cf

HERE = Path(__file__).resolve().parent
SBI = '0010370'
TEST_SET = {('SE010', 'C'): 0.80, ('SE008', 'A4'): 6.13, ('SE019', 'C'): 4.29, ('SE008', 'A9'): 82.2,
            ('SE018', 'A'): 19.39, ('SE018', 'B'): 15.40}
TOL = {('SE008', 'A9'): 0.05}
RAW_COLS = ['finance_cd', 'finance_nm', 'list_no', 'account_cd', 'account_nm', 'term', 'base_month', 'col_a', 'col_b',
            'unit', 'unit_b', 'unit_rule', 'acquired_at', 'status']
DDL = [
    'CREATE TABLE fisis_companies(finance_cd VARCHAR PRIMARY KEY, finance_nm VARCHAR NOT NULL)',
    'CREATE TABLE fisis_periods(term VARCHAR PRIMARY KEY, start_month VARCHAR, end_month VARCHAR)',
    'CREATE TABLE fisis_lists(list_no VARCHAR PRIMARY KEY, term VARCHAR NOT NULL REFERENCES fisis_periods(term), col_a_nm VARCHAR, col_b_nm VARCHAR)',
    '''CREATE TABLE fisis_accounts(list_no VARCHAR REFERENCES fisis_lists(list_no), account_cd VARCHAR, account_nm VARCHAR,
       unit VARCHAR, unit_b VARCHAR, unit_rule VARCHAR, PRIMARY KEY(list_no, account_cd))''',
    '''CREATE TABLE fisis_values(finance_cd VARCHAR REFERENCES fisis_companies(finance_cd), list_no VARCHAR, account_cd VARCHAR,
       base_month VARCHAR, col_a VARCHAR, col_b VARCHAR, status VARCHAR NOT NULL,
       PRIMARY KEY(finance_cd, list_no, account_cd, base_month), FOREIGN KEY(list_no, account_cd) REFERENCES fisis_accounts(list_no, account_cd))''',
    '''CREATE TABLE fisis_calls(finance_cd VARCHAR REFERENCES fisis_companies(finance_cd), list_no VARCHAR REFERENCES fisis_lists(list_no),
       err_cd VARCHAR, err_msg VARCHAR, n_rows INTEGER, raw_sha256 VARCHAR, PRIMARY KEY(finance_cd, list_no))''',
    'CREATE TABLE fisis_test_set(list_no VARCHAR, account_cd VARCHAR, expected DOUBLE, got DOUBLE, ok BOOLEAN, PRIMARY KEY(list_no, account_cd), '
    'FOREIGN KEY(list_no, account_cd) REFERENCES fisis_accounts(list_no, account_cd))',
    'CREATE TABLE meta(key VARCHAR PRIMARY KEY, value VARCHAR)',
]
VIEW = '''CREATE VIEW v_app_fisis_raw AS
    SELECT v.finance_cd, c.finance_nm, v.list_no, v.account_cd, a.account_nm, l.term, v.base_month, v.col_a, v.col_b,
           a.unit, a.unit_b, a.unit_rule, (SELECT value FROM meta WHERE key='acquired_at') AS acquired_at, v.status,
           TRY_CAST(replace(v.col_a, ',', '') AS DOUBLE) AS col_a_num, TRY_CAST(replace(v.col_b, ',', '') AS DOUBLE) AS col_b_num,
           l.col_a_nm, l.col_b_nm
    FROM fisis_values v JOIN fisis_companies c USING(finance_cd) JOIN fisis_lists l USING(list_no)
    JOIN fisis_accounts a USING(list_no, account_cd)'''


def num(x):
    try:
        return float(str(x).replace(',', ''))
    except (TypeError, ValueError):
        return None


def one(pairs, what):
    """함수 종속 검사: 같은 키에 값이 둘 이상이면 거부."""
    out = {}
    for k, v in pairs:
        if out.setdefault(k, v) != v:
            raise ValueError(f'{what}: {k} 에 값이 둘 ({out[k]!r} / {v!r})')
    return out


def check_test_set(records) -> list:
    got = {(r['list_no'], r['account_cd']): r for r in records
           if r['finance_cd'] == SBI and r['base_month'] == '202512' and r['term'] == 'Y'}
    out = []
    for k, want in TEST_SET.items():
        r = got.get(k)
        v = num(r['col_a']) if r else None
        ok = v is not None and abs(v - want) <= TOL.get(k, 0.005)
        out.append({'list_no': k[0], 'account_cd': k[1], 'expected': want, 'got': v, 'ok': ok})
        if ok:
            r['status'] = 'verified'
    return out


def normalize(data) -> dict:
    recs = data['records']
    keys = [(r['finance_cd'], r['list_no'], r['account_cd'], r['base_month']) for r in recs]
    if len(keys) != len(set(keys)):
        raise ValueError('같은 (회사, 표, 계정, 기준월) 행이 두 번 있음')
    names = one([(c['finance_cd'], c['finance_nm']) for c in data['companies']] + [(r['finance_cd'], r['finance_nm']) for r in recs], 'finance_nm')
    terms = one([(r['list_no'], r['term']) for r in recs] + list(dict(cf.PLAN).items()), 'list term')
    accts = one([((r['list_no'], r['account_cd']), (r['account_nm'], r['unit'], r['unit_b'], r['unit_rule'])) for r in recs], 'account')
    if one([(r['acquired_at'], 1) for r in recs], 'acquired') and len({r['acquired_at'] for r in recs}) > 1:
        raise ValueError('수집 시각이 둘 이상')
    return {'companies': sorted(names.items()), 'periods': [(t, *cf.periods(t)) for t in sorted(set(terms.values()))],
            'lists': [(ln, t, *cf.COLUMNS[ln]) for ln, t in sorted(terms.items())],
            'accounts': [(*k, *v) for k, v in sorted(accts.items())],
            'values': [(r['finance_cd'], r['list_no'], r['account_cd'], r['base_month'], r['col_a'], r['col_b'], r['status']) for r in recs],
            'calls': [(c['finance_cd'], c['list_no'], c['err_cd'], c['err_msg'], c['n_rows'], c['raw_sha256']) for c in data['calls']]}


def build(collect_json: str, db_path: str) -> dict:
    data = json.loads(Path(collect_json).read_text(encoding='utf-8'))
    test = check_test_set(data['records'])
    if not all(t['ok'] for t in test):
        raise ValueError(f'설계서 8.3 검증 세트 불일치: {[t for t in test if not t["ok"]]}')
    n = normalize(data)
    p = Path(db_path)
    tmp = p.with_name(p.name + '.staging')
    tmp.unlink(missing_ok=True)
    con = duckdb.connect(str(tmp))
    try:
        for d in DDL:
            con.execute(d)
        for t, rows in [('fisis_companies', n['companies']), ('fisis_periods', n['periods']), ('fisis_lists', n['lists']),
                        ('fisis_accounts', n['accounts']), ('fisis_values', n['values']), ('fisis_calls', n['calls'])]:
            if rows:
                con.executemany(f"INSERT INTO {t} VALUES ({','.join('?' * len(rows[0]))})", rows)
        con.executemany('INSERT INTO fisis_test_set VALUES (?,?,?,?,?)', [list(t.values()) for t in test])
        con.executemany('INSERT INTO meta VALUES (?,?)', [
            ('source', '금융감독원 FISIS OpenAPI statisticsInfoSearch (상호저축은행 partDiv=E). 업무보고서 기반이며 국가승인통계가 아님'),
            ('acquired_at', data['acquired_at']),
            ('col_note', 'SE006은 col_a 당분기, col_b 누계: 연간 지표는 col_b. SE003, SE004의 col_b는 구성비(%)'),
            ('unit_note', 'FISIS 응답에 단위가 없어 규칙으로 정함(unit_rule). 금액은 원, 계정명에 율/비율이면 %'),
            ('status_note', 'verified = 설계서 8.3 검증 세트와 일치(에스비아이 2025 6개), provisional = 원자료 그대로'),
            ('missing_policy', '받지 못한 값은 행이 없음. 0이나 평균으로 채우지 않음. 호출 결과는 fisis_calls')])
        con.execute(VIEW)
        # 반정규화: 실테이블로 채우고, 8.2절 열이 수집 원자료와 같아야 끝낸다
        con.execute('CREATE TABLE app_fisis_raw AS SELECT * FROM v_app_fisis_raw')
        con.execute(f"CREATE TEMP TABLE src({', '.join(c + ' VARCHAR' for c in RAW_COLS)})")
        con.executemany(f"INSERT INTO src VALUES ({','.join('?' * len(RAW_COLS))})", [[r[c] for c in RAW_COLS] for r in data['records']])
        cl = ','.join(RAW_COLS)
        diff = con.execute(f'SELECT count(*) FROM ((SELECT {cl} FROM app_fisis_raw EXCEPT ALL SELECT {cl} FROM src) '
                           f'UNION ALL (SELECT {cl} FROM src EXCEPT ALL SELECT {cl} FROM app_fisis_raw))').fetchone()[0]
        if diff:
            raise ValueError(f'app_fisis_raw가 수집 원자료와 {diff}행 다름')
        bad_num = con.execute("SELECT count(*) FROM app_fisis_raw WHERE (col_a IS NOT NULL AND trim(col_a)<>'' AND col_a_num IS NULL) "
                              "OR (col_b IS NOT NULL AND trim(col_b)<>'' AND col_b_num IS NULL)").fetchone()[0]
        summary = {'companies': con.execute('SELECT count(*) FROM fisis_companies').fetchone()[0],
                   'values': con.execute('SELECT count(*) FROM fisis_values').fetchone()[0],
                   'accounts': con.execute('SELECT count(*) FROM fisis_accounts').fetchone()[0],
                   'calls_bad': con.execute("SELECT count(*) FROM fisis_calls WHERE err_cd<>'000' OR n_rows=0").fetchone()[0],
                   'by_list': dict(con.execute('SELECT list_no, count(DISTINCT finance_cd) FROM fisis_values GROUP BY 1 ORDER BY 1').fetchall()),
                   'se011_quarters': con.execute("SELECT count(DISTINCT base_month) FROM fisis_values WHERE list_no='SE011'").fetchone()[0],
                   'verified': con.execute("SELECT count(*) FROM fisis_values WHERE status='verified'").fetchone()[0],
                   'non_numeric_cells': bad_num}
        with open(p.with_suffix('.csv'), 'w', encoding='utf-8-sig', newline='') as f:
            w = csv.writer(f)
            w.writerow(RAW_COLS)
            w.writerows(con.execute(f'SELECT {cl} FROM app_fisis_raw ORDER BY finance_cd, list_no, term, base_month, account_cd').fetchall())
        con.execute('CHECKPOINT')
        con.close()
    except Exception:
        con.close()
        tmp.unlink(missing_ok=True)
        raise
    tmp.replace(p)
    return summary


if __name__ == '__main__':
    print(json.dumps(build(sys.argv[1], sys.argv[2]), ensure_ascii=False, indent=1))
