"""Stamp the package version into each DuckDB (db_version table, one row, primary key package_version) and compact the file.
사용: python3 tools/set_db_version.py 2.4.1 db/compick_general_p2_fy2025.duckdb db/compick_finance_fsb_3y.duckdb db/compick_fsb_fisis_v1.duckdb
VERSION 파일, CHANGELOG.md와 같은 번호를 넣는다. 압축본이 원본과 내용이 다르면 바꾸지 않고 멈춘다.
"""
import datetime
import os
import re
import shutil
import sys
import tempfile

import duckdb

DDL = 'CREATE TABLE db_version(package_version VARCHAR PRIMARY KEY, released_at VARCHAR NOT NULL, changelog VARCHAR NOT NULL)'


def objects(con: duckdb.DuckDBPyConnection) -> list:
    return sorted(con.execute('SELECT table_name, table_type FROM information_schema.tables').fetchall())


def same_content(a_path: str, b_path: str) -> bool:
    a, b = duckdb.connect(a_path, read_only=True), duckdb.connect(b_path, read_only=True)
    try:
        if objects(a) != objects(b):
            return False
        return all(sorted(map(str, a.execute(f'SELECT * FROM "{t}"').fetchall())) == sorted(map(str, b.execute(f'SELECT * FROM "{t}"').fetchall()))
                   for t, _ in objects(a))
    finally:
        a.close()
        b.close()


def stamp(path: str, version: str, released_at: str) -> int:
    con = duckdb.connect(path)
    try:
        con.execute('BEGIN')
        con.execute('DROP TABLE IF EXISTS db_version')
        con.execute(DDL)
        con.execute('INSERT INTO db_version VALUES (?, ?, ?)', [version, released_at, f'CHANGELOG.md {version}'])
        con.execute('COMMIT')
        con.execute('CHECKPOINT')
    finally:
        con.close()
    # DuckDB files keep freed pages; copying into a fresh file drops them
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'compact.duckdb')
        m = duckdb.connect(':memory:')
        m.execute(f"ATTACH '{path}' AS s (READ_ONLY)")
        m.execute(f"ATTACH '{out}' AS t")
        m.execute('COPY FROM DATABASE s TO t')
        m.close()
        if not same_content(path, out):
            raise SystemExit(f'{path}: 압축본 내용이 원본과 달라 바꾸지 않음')
        if os.path.getsize(out) < os.path.getsize(path):
            shutil.copyfile(out, path)
    return os.path.getsize(path)


if __name__ == '__main__':
    if len(sys.argv) < 3 or not re.fullmatch(r'\d+\.\d+\.\d+', sys.argv[1]):
        raise SystemExit(__doc__)
    when = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec='seconds')
    for p in sys.argv[2:]:
        print(p, stamp(p, sys.argv[1], when))
