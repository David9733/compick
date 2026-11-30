"""출퇴근 캐시 SQLite 전환(2026-11-02): 예전 DuckDB 캐시 옮기기, 저장·읽기, 개인정보 규칙 유지."""
import sqlite3
import sys
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import commute_cache  # noqa: E402

ORIGIN = {'name': '수원역', 'x': 127.0001, 'y': 37.2661}
DEST = {'x': 127.0276, 'y': 37.4979}


def _isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(commute_cache, 'PATH', tmp_path / 'commute_cache.sqlite')
    monkeypatch.setattr(commute_cache, 'LEGACY', tmp_path / 'commute_cache.duckdb')
    monkeypatch.setattr(commute_cache, 'PREFILL', tmp_path / 'none.json')
    monkeypatch.setenv('COMPICK_COMMUTE_CACHE', '1')


def test_legacy_duckdb_rows_move_to_sqlite_once_and_old_file_is_kept(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    old = duckdb.connect(str(commute_cache.LEGACY))
    old.execute('CREATE TABLE transit_cache (origin_key VARCHAR, dest_key VARCHAR, origin_name VARCHAR, minutes DOUBLE, '
                'transfers INTEGER, fare INTEGER, route_type VARCHAR, queried_at VARCHAR, saved_at TIMESTAMP, PRIMARY KEY (origin_key, dest_key))')
    old.execute('INSERT INTO transit_cache VALUES (?,?,?,?,?,?,?,?,current_timestamp)',
                [commute_cache._key(ORIGIN), commute_cache._key(DEST), '수원역', 52.0, 1, 1650, '지하철', '2026-10-30 10:00'])
    old.close()
    hit = commute_cache.get(ORIGIN, DEST)
    assert hit and hit['분'] == 52.0 and hit['요금'] == 1650 and hit['저장된 결과']
    assert commute_cache.PATH.exists() and commute_cache.LEGACY.exists()
    con = sqlite3.connect(commute_cache.PATH)
    assert con.execute('SELECT count(*) FROM transit_cache').fetchone()[0] == 1
    con.close()


def test_put_then_get_uses_sqlite_and_skips_detailed_addresses(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    assert commute_cache.put(ORIGIN, DEST, {'분': 40, '환승': 0, '요금': 1500, '종류': '버스', '조회시각': '2026-11-02 09:00'})
    assert commute_cache.get(ORIGIN, DEST)['분'] == 40
    with open(commute_cache.PATH, 'rb') as f:
        assert f.read(16) == b'SQLite format 3\x00'
    home = {'name': '서울 마포구 월드컵북로 396', 'x': 126.9, 'y': 37.5}
    assert not commute_cache.put(home, DEST, {'분': 30})          # 상세 주소는 저장하지 않는다
    assert commute_cache.get(home, DEST) is None


def test_disabled_cache_reads_and_writes_nothing(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    monkeypatch.setenv('COMPICK_COMMUTE_CACHE', '0')
    assert not commute_cache.put(ORIGIN, DEST, {'분': 40})
    assert commute_cache.get(ORIGIN, DEST) is None and not commute_cache.PATH.exists()
