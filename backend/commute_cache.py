"""출퇴근(대중교통) 조회 결과 저장소 — 2026-10-28 강사 피드백 반영 v1.

같은 출발지(역·동)에서 같은 회사까지의 대중교통 시간은 매번 API를 부르지 않고 DB에서 읽는다.
API 호출 횟수(하루 무료 한도)를 아끼고, 내 점수표가 뜨는 시간을 줄이기 위해서다.

개인정보 원칙 (점수설계서 v3 4.2절과 같은 기준)
- 역 이름 또는 동·읍·면 단위 출발지만 저장한다. 건물 번호가 붙은 상세 주소는 저장하지 않는다.
- 사용자 아이디, 입력한 원문, 접속 정보는 저장하지 않는다. 출발지 이름·좌표, 회사 코드, 소요시간만 남긴다.
- 끄려면 환경변수 COMPICK_COMMUTE_CACHE=0. 지우려면 runtime/commute_cache.sqlite 파일을 삭제한다.

저장 형식 (2026-11-02): 앱이 실행 중에 쓰는 데이터는 회원 DB처럼 SQLite(표준 라이브러리 sqlite3)로 통일한다.
분석 데이터(db/*.duckdb)는 DuckDB 그대로다. 예전 runtime/commute_cache.duckdb가 있으면 처음 열 때 한 번 옮기고,
예전 파일은 지우지 않는다.
"""
from pathlib import Path
from datetime import datetime
import os
import re

import json
from functools import lru_cache

import sqlite3

from runtime_paths import runtime_file
PATH = runtime_file('commute_cache.sqlite')    # 실행 데이터 폴더 runtime/ (2026-10-29, 11-02 SQLite로)
LEGACY = runtime_file('commute_cache.duckdb')  # 11/02 이전 형식. 처음 열 때 옮기고 그대로 둔다
COLUMNS = ('origin_key', 'dest_key', 'origin_name', 'minutes', 'transfers', 'fare', 'route_type', 'queried_at')
# 시연 출발지(서울역·강남역)에서 미리 받은 경로. 패키지에 들어가는 읽기 전용 파일 (tools/prefill_commute.py, 2026-10-31)
PREFILL = Path(__file__).resolve().parents[1] / 'db' / 'commute_prefill.json'
_PUBLIC_ORIGIN = re.compile(r'(역(\s|$)|[가-힣0-9]+(동|읍|면|리|가)$)')


def enabled():
    return os.environ.get('COMPICK_COMMUTE_CACHE', '1') != '0'


def public_origin(origin):
    """역·동 단위 출발지만 저장 대상으로 본다. 숫자 번지가 붙은 이름은 제외."""
    name = str(origin.get('name', '')).strip()
    if not name or re.search(r'\d', re.sub(r'\d+호선', '', name)):
        return False   # 호선 번호 말고 숫자가 있으면(번지, 아파트 동·호수 등) 저장하지 않음
    return bool(_PUBLIC_ORIGIN.search(name))


def _key(point):
    return f"{float(point['x']):.5f},{float(point['y']):.5f}"


def _migrate_legacy(con):
    """예전 DuckDB 캐시의 행을 새 SQLite로 한 번 옮긴다. 실패해도 앱은 API 조회로 계속 동작한다."""
    if not LEGACY.exists():
        return 0
    try:
        import duckdb
        old = duckdb.connect(str(LEGACY), read_only=True)
        try:
            rows = old.execute(f'SELECT {", ".join(COLUMNS)} FROM transit_cache').fetchall()
        finally:
            old.close()
    except Exception:  # noqa: BLE001  duckdb가 없거나 파일이 열려 있으면 옮기지 않는다
        return 0
    con.executemany(f'INSERT OR IGNORE INTO transit_cache ({", ".join(COLUMNS)}) VALUES (?,?,?,?,?,?,?,?)', rows)
    con.commit()
    return len(rows)


def _connect():
    PATH.parent.mkdir(parents=True, exist_ok=True)
    fresh = not PATH.exists()
    con = sqlite3.connect(str(PATH), timeout=5)
    con.execute("""CREATE TABLE IF NOT EXISTS transit_cache (
        origin_key TEXT NOT NULL, dest_key TEXT NOT NULL, origin_name TEXT,
        minutes REAL, transfers INTEGER, fare INTEGER, route_type TEXT,
        queried_at TEXT, saved_at TEXT DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (origin_key, dest_key))""")
    if fresh:
        _migrate_legacy(con)
    return con


@lru_cache(maxsize=2)
def _prefill(mtime_ns):
    try:
        return json.loads(PREFILL.read_text(encoding='utf-8')).get('routes', {})
    except (OSError, ValueError):
        return {}


def prefilled(origin, dest):
    if not PREFILL.exists():
        return None
    r = _prefill(PREFILL.stat().st_mtime_ns).get(f'{_key(origin)}>{_key(dest)}')
    return {**r, '저장된 결과': True} if r else None


def get(origin, dest):
    hit = prefilled(origin, dest)
    if hit:
        return hit
    if not enabled() or not public_origin(origin) or not (PATH.exists() or LEGACY.exists()):
        return None
    try:
        con = _connect()
        try:
            row = con.execute('SELECT minutes, transfers, fare, route_type, queried_at FROM transit_cache WHERE origin_key=? AND dest_key=?',
                              [_key(origin), _key(dest)]).fetchone()
        finally:
            con.close()
    except sqlite3.Error:
        return None   # 저장소를 다른 프로그램이 잠그고 있으면 그냥 API로 조회
    if not row:
        return None
    minutes, transfers, fare, route_type, queried_at = row
    return {'분': minutes, '환승': transfers, '요금': fare, '종류': route_type, '조회시각': queried_at, '저장된 결과': True}


def put(origin, dest, result):
    if not enabled() or not public_origin(origin) or '오류' in result or result.get('분') is None:
        return False
    try:
        con = _connect()
        try:
            con.execute('INSERT OR REPLACE INTO transit_cache (origin_key, dest_key, origin_name, minutes, transfers, fare, route_type, queried_at) VALUES (?,?,?,?,?,?,?,?)',
                        [_key(origin), _key(dest), str(origin.get('name', ''))[:60], result.get('분'), result.get('환승'), result.get('요금'),
                         result.get('종류'), result.get('조회시각') or datetime.now().strftime('%Y-%m-%d %H:%M')])
            con.commit()
        finally:
            con.close()
        return True
    except sqlite3.Error:
        return False


def transit(origin, dest, key, session, get_http, fetch):
    """저장된 결과가 있으면 그것을, 없으면 fetch(카카오 조회) 후 저장."""
    hit = get(origin, dest)
    if hit:
        return hit
    res = fetch(origin, dest, key, session, get_http)
    put(origin, dest, res)
    return res
