"""분석 전 DB 자료의 관측 기간 점검. 결과: outputs/monthly_data_audit.json

월별 재분석이 가능한지 보려고 일반기업 매출·국민연금, 저축은행 국민연금 기준월, FISIS 표별 기간을 확인한다. DB는 읽기 전용이다.
실행: python -X utf8 data_period_audit.py [--root COMPICK_폴더] [--check]
--check를 주면 파일을 쓰지 않고 저장된 결과와 같은지만 확인한다.
"""
import json
import sys

import duckdb

from analysis_common import ANALYSIS_DIR, parse_root


def rows(con, sql):
    return [list(r) for r in con.execute(sql).fetchall()]


def main():
    root = parse_root()
    db = root / 'db'
    with duckdb.connect(str(db / 'compick_general_p2_fy2025.duckdb'), read_only=True) as g:
        general_revenue = rows(g, "select fiscal_year, count(distinct corp_code), count(value) from app_trend where metric_key='revenue' group by 1 order by 1")
        general_nps = rows(g, 'select oldest_ym, latest_ym, count(*), count(distinct corp_code) from nps group by 1, 2 order by 1, 2')
    with duckdb.connect(str(db / 'compick_finance_fsb_3y.duckdb'), read_only=True) as f:
        bank_nps = rows(f, 'select nps_ym, count(*), count(nps_members) from app_bank_employment group by 1 order by 1')
    with duckdb.connect(str(db / 'compick_fsb_fisis_v1.duckdb'), read_only=True) as x:
        periods = rows(x, 'select term, start_month, end_month from fisis_periods order by 1')
        lists = rows(x, """select v.list_no, l.term, count(distinct v.base_month), min(v.base_month), max(v.base_month)
            from fisis_values v join fisis_lists l using (list_no) group by 1, 2 order by 1""")
        nps_accounts = rows(x, "select list_no, account_cd, account_nm from fisis_accounts where regexp_matches(account_nm, '국민연금') order by 1, 2")
    result = {'general_revenue': general_revenue, 'general_nps': general_nps, 'bank_nps_snapshot': bank_nps,
              'fisis_periods': periods, 'fisis_lists': lists, 'fisis_nps_accounts': nps_accounts}
    path = ANALYSIS_DIR / 'outputs' / 'monthly_data_audit.json'
    if '--check' in sys.argv:
        saved = json.loads(path.read_text(encoding='utf-8'))
        same = saved == result
        print('저장된 결과와 같음' if same else '저장된 결과와 다름')
        if not same:
            for key in result:
                if saved.get(key) != result[key]:
                    print(key, '\n  저장:', saved.get(key), '\n  계산:', result[key])
        return 0 if same else 1
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
