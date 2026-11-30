"""company_address_v1.json의 본사 주소를 P2 DuckDB의 workplaces 테이블에 넣고 화면 테이블을 다시 채운다.

workplaces는 회사당 1행(기준연도와 무관)이라 load_year로 다시 적재해도 지워지지 않는다. DB를 새 파일로 다시 만들면
이 스크립트를 한 번 더 돌린다. 출퇴근 점수는 저장하지 않는다(사용자 출발지로 화면에서 계산).
"""
import json
import sys
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'p2_filter_v1'))
import app_views_v1  # noqa: E402

COLS = ['corp_code', 'address_raw', 'address_clean', 'address_status', 'address_problem', 'raw_sha256']
STATUSES = {'auto', 'needs_manual'}


def load(db_path: str, address_json: str) -> dict:
    data = json.loads(Path(address_json).read_text(encoding='utf-8'))
    rows = data['companies']
    bad = [r['corp_code'] for r in rows if r['address_status'] not in STATUSES]
    if bad:
        raise ValueError(f'unknown address_status: {bad}')
    con = duckdb.connect(db_path)
    try:
        con.execute('BEGIN')
        con.execute(app_views_v1.WORKPLACE_DDL)
        con.execute('DELETE FROM workplaces')
        con.executemany(f"INSERT INTO workplaces VALUES ({','.join('?' * len(COLS))})", [[r[c] for c in COLS] for r in rows])
        orphan = con.execute('SELECT count(*) FROM workplaces WHERE corp_code NOT IN (SELECT corp_code FROM companies)').fetchone()[0]
        missing = con.execute('SELECT count(*) FROM companies WHERE corp_code NOT IN (SELECT corp_code FROM workplaces)').fetchone()[0]
        if orphan or missing:
            raise ValueError(f'workplaces와 companies가 맞지 않음: 회사 없는 주소 {orphan}, 주소 없는 회사 {missing}')
        app_views_v1.install_general(con)
        con.execute('COMMIT')
        n = con.execute("SELECT count(*), count(*) FILTER (WHERE address_status='auto') FROM workplaces").fetchone()
    except Exception:
        con.execute('ROLLBACK')
        raise
    finally:
        con.close()
    return {'workplaces': n[0], 'auto': n[1], 'source': data['source'], 'fetched_at': data['fetched_at']}


if __name__ == '__main__':
    print(load(sys.argv[1], sys.argv[2]))
