"""저축은행 본점 주소를 저축은행 DuckDB의 bank_workplaces 테이블에 넣고 화면 테이블을 다시 채운다 (v2.10.0, 2026-10-31).

핀테크 commute_v1/load_workplaces_v1.py와 같은 방식: 은행당 1행, 다시 돌려도 결과가 같다.
본점 고르기: 중앙회 점포의 BANK_CODE가 우리 corp_code와 같고 점포명이 정확히 '본점'인 줄.
없으면 '본점'이 들어간 줄이 하나뿐일 때 그 줄. 그래도 하나로 정해지지 않으면 주소 NULL + missing + 이유.

  python3 fsb_branches_v1/load_bank_workplaces_v1.py <저축은행 duckdb> fsb_branches_v1/raw/fsb_branches_<날짜>.json
"""
import datetime
import hashlib
import json
import sys
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'p2_filter_v1'))
import app_views_v1  # noqa: E402

COLS = ['corp_code', 'branch_name', 'address_raw', 'address_jibun', 'zip_code', 'address_status', 'address_problem',
        'source_url', 'fetched_at', 'raw_sha256']


def pick_head_office(branches: list[dict]) -> tuple[dict | None, str | None]:
    exact = [b for b in branches if (b.get('BRANCH_NAME') or '').strip() == '본점']
    if len(exact) == 1:
        return exact[0], None
    named = [b for b in branches if '본점' in (b.get('BRANCH_NAME') or '')]
    if not exact and len(named) == 1:
        return named[0], None
    if not named:
        return None, '중앙회 점포 목록에 본점 표시가 없음'
    return None, f'본점 후보가 {len(exact) or len(named)}곳이라 하나로 정하지 않음'


KST = datetime.timezone(datetime.timedelta(hours=9))


def kst_time(text: str) -> datetime.datetime:
    """meta의 ISO 시각(+09:00 등)을 한국시간 TIMESTAMP 값으로. 시간대가 없으면 받지 않는다."""
    t = datetime.datetime.fromisoformat(text)
    if t.tzinfo is None:
        raise ValueError(f'fetched_at에 시간대가 없음: {text}')
    return t.astimezone(KST).replace(tzinfo=None)


def rows_for(raw_path: Path, corp_codes: list[str]) -> list[list]:
    raw = raw_path.read_bytes()
    meta = json.loads(raw_path.with_suffix('.json.meta.json').read_text(encoding='utf-8'))
    if hashlib.sha256(raw).hexdigest() != meta['sha256']:
        raise ValueError(f'{raw_path.name}: 원자료 해시가 meta와 다름')
    rec = json.loads(raw.decode())['REC']
    out = []
    for code in corp_codes:
        hq, problem = pick_head_office([b for b in rec if b.get('BANK_CODE') == code])
        if hq and not (hq.get('ADDRESS') or '').strip():
            hq, problem = None, '본점 주소 칸이 비어 있음'
        out.append([code,
                    hq['BRANCH_NAME'].strip() if hq else None,
                    hq['ADDRESS'].strip() if hq else None,
                    (hq.get('NAVER_MAP_ADDR') or '').strip() or None if hq else None,
                    (hq.get('ZIP_CODE') or '').strip() or None if hq else None,
                    'found' if hq else 'missing', problem,
                    meta['url'], kst_time(meta['fetched_at']), meta['sha256']])
    return out


def load(db_path: str, raw_json: str) -> dict:
    con = duckdb.connect(db_path)
    try:
        codes = [c for c, in con.execute('SELECT corp_code FROM companies ORDER BY 1').fetchall()]
        rows = rows_for(Path(raw_json), codes)
        con.execute('BEGIN')
        # v2.12.0 전 파일은 fetched_at이 VARCHAR. 참조하는 테이블이 없어 지우고 새 정의로 만든다(값은 아래에서 다시 넣음)
        old_type = con.execute("SELECT data_type FROM information_schema.columns "
                               "WHERE table_name='bank_workplaces' AND column_name='fetched_at'").fetchone()
        if old_type and old_type[0] != 'TIMESTAMP':
            con.execute('DROP TABLE bank_workplaces')
        con.execute(app_views_v1.BANK_WORKPLACE_DDL)
        con.execute('DELETE FROM bank_workplaces')
        con.executemany(f"INSERT INTO bank_workplaces VALUES ({','.join('?' * len(COLS))})", rows)
        app_views_v1.install_finance(con)
        con.execute('COMMIT')
        n = con.execute("SELECT count(*), count(*) FILTER (WHERE address_status='found') FROM bank_workplaces").fetchone()
    except Exception:
        con.execute('ROLLBACK')
        raise
    finally:
        con.close()
    missing = [(r[0], r[6]) for r in rows if r[5] == 'missing']
    return {'bank_workplaces': n[0], 'found': n[1], 'missing': missing}


if __name__ == '__main__':
    print(load(sys.argv[1], sys.argv[2]))
