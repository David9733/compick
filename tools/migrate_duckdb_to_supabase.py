"""DuckDB 분석 DB 3종을 Supabase(Postgres)로 옮긴다. 배포판(Vercel)은 옮긴 표를 읽는다.

    # PowerShell
    $env:DATABASE_URL = "postgresql://...(Supabase Session pooler 주소)"
    .venv\\Scripts\\python tools\\migrate_duckdb_to_supabase.py            # 전체 옮기기
    .venv\\Scripts\\python tools\\migrate_duckdb_to_supabase.py --check    # 행 수만 비교

- DuckDB 파일 하나 = Postgres 스키마 하나 (backend/analytics_db.py 의 SCHEMAS).
- 표와 뷰를 모두 표로 옮긴다(뷰는 그 시점 결과를 그대로 담는다. 공시 자료라 배포 중에는 바뀌지 않는다).
- 자료형은 Python에서 같은 값이 나오게 고른다: DECIMAL→numeric, LIST/STRUCT/MAP→jsonb, JSON→text.
- 스키마를 통째로 지우고 다시 만든다(몇 번 실행해도 결과가 같다). 회원·커뮤니티 표(public)는 건드리지 않는다.
- 이 스키마들은 Supabase REST API에 노출되지 않는다(노출 스키마는 기본 public만). 서버 함수만 직접 접속해 읽는다.
- 접속 주소는 화면·로그에 쓰지 않는다.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

import duckdb
import psycopg

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from analytics_db import FILES, SCHEMAS   # noqa: E402

SIMPLE_TYPES = {
    'BOOLEAN': 'boolean',
    'TINYINT': 'smallint', 'SMALLINT': 'smallint', 'UTINYINT': 'smallint',
    'INTEGER': 'integer', 'USMALLINT': 'integer',
    'BIGINT': 'bigint', 'UINTEGER': 'bigint',
    'UBIGINT': 'numeric', 'HUGEINT': 'numeric', 'UHUGEINT': 'numeric',
    'FLOAT': 'real', 'DOUBLE': 'double precision',
    'VARCHAR': 'text', 'JSON': 'text',
    'DATE': 'date', 'TIME': 'time',
    'TIMESTAMP': 'timestamp', 'TIMESTAMP_NS': 'timestamp', 'TIMESTAMP_MS': 'timestamp', 'TIMESTAMP_S': 'timestamp',
    'TIMESTAMP WITH TIME ZONE': 'timestamptz',
    'INTERVAL': 'interval', 'BLOB': 'bytea', 'UUID': 'uuid',
}


def pg_type(duck_type: str) -> tuple[str, bool]:
    """(Postgres 자료형, JSON으로 바꿔 넣을지)."""
    t = duck_type.upper().strip()
    if t in SIMPLE_TYPES:
        return SIMPLE_TYPES[t], False
    m = re.fullmatch(r'DECIMAL\((\d+),\s*(\d+)\)', t)
    if m:
        return f'numeric({m.group(1)},{m.group(2)})', False
    if t.endswith(']') or t.startswith(('STRUCT', 'MAP', 'UNION')):
        return 'jsonb', True
    if t.startswith('ENUM'):
        return 'text', False
    raise ValueError(f'옮길 수 없는 DuckDB 자료형: {duck_type}')


def q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def relations(con):
    rows = con.execute("""SELECT table_name, table_type FROM information_schema.tables
                          WHERE table_schema = 'main' ORDER BY table_type, table_name""").fetchall()
    return [(name, kind) for name, kind in rows]


def columns(con, table):
    return [(r[0], r[1]) for r in con.execute(f'DESCRIBE {q(table)}').fetchall()]


def _json_value(value):
    return None if value is None else json.dumps(value, ensure_ascii=False, default=str)


def migrate_schema(pg, kind: str, path: Path):
    schema = SCHEMAS[kind]
    duck = duckdb.connect(str(path), read_only=True)
    summary = []
    try:
        with pg.transaction():
            pg.execute(f'DROP SCHEMA IF EXISTS {schema} CASCADE')
            pg.execute(f'CREATE SCHEMA {schema}')
            for table, table_type in relations(duck):
                cols = columns(duck, table)
                mapped = [(name, *pg_type(t)) for name, t in cols]
                ddl = ', '.join(f'{q(name)} {typ}' for name, typ, _ in mapped)
                pg.execute(f'CREATE TABLE {schema}.{q(table)} ({ddl})')
                json_idx = [i for i, (_, _, is_json) in enumerate(mapped) if is_json]
                select = 'SELECT ' + ', '.join(q(n) for n, _ in cols) + f' FROM {q(table)}'
                cur = duck.execute(select)
                count = 0
                col_list = ', '.join(q(n) for n, _ in cols)
                with pg.cursor().copy(f'COPY {schema}.{q(table)} ({col_list}) FROM STDIN') as copy:
                    while True:
                        batch = cur.fetchmany(5000)
                        if not batch:
                            break
                        for row in batch:
                            if json_idx:
                                row = list(row)
                                for i in json_idx:
                                    row[i] = _json_value(row[i])
                            copy.write_row(row)
                        count += len(batch)
                summary.append((table, table_type, count))
    finally:
        duck.close()
    return summary


def check(pg, kind: str, path: Path):
    schema = SCHEMAS[kind]
    duck = duckdb.connect(str(path), read_only=True)
    bad = []
    try:
        for table, _ in relations(duck):
            n_duck = duck.execute(f'SELECT count(*) FROM {q(table)}').fetchone()[0]
            try:
                n_pg = pg.execute(f'SELECT count(*) FROM {schema}.{q(table)}').fetchone()[0]
            except psycopg.Error:
                n_pg = None
            status = 'OK' if n_duck == n_pg else 'DIFF'
            if status != 'OK':
                bad.append(table)
            print(f'  {status:4} {schema}.{table}: duckdb {n_duck:,} / postgres {n_pg if n_pg is None else format(n_pg, ",")}')
    finally:
        duck.close()
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--check', action='store_true', help='옮기지 않고 행 수만 비교')
    ap.add_argument('--db-dir', default=str(ROOT / 'db'))
    args = ap.parse_args()
    url = (os.environ.get('DATABASE_URL') or '').strip()
    env_file = ROOT / '.env'
    if not url and env_file.exists():   # 저장소 루트 .env (깃에 올라가지 않는다)
        for line in env_file.read_text(encoding='utf-8-sig').splitlines():
            if line.strip().startswith('DATABASE_URL='):
                url = line.split('=', 1)[1].strip().strip('"').strip("'")
    if not url.startswith(('postgres://', 'postgresql://')):
        sys.exit('DATABASE_URL 환경변수에 Supabase Postgres 주소를 넣어 주세요.')
    db_dir = Path(args.db_dir)
    with psycopg.connect(url, autocommit=True, prepare_threshold=None, connect_timeout=15) as pg:
        if not args.check:
            for kind, name in FILES.items():
                started = time.time()
                summary = migrate_schema(pg, kind, db_dir / name)
                rows = sum(n for *_, n in summary)
                print(f'{SCHEMAS[kind]}: 표 {len(summary)}개, {rows:,}행 ({time.time() - started:.1f}초)')
        print('행 수 비교')
        bad = []
        for kind, name in FILES.items():
            bad += check(pg, kind, db_dir / name)
    if bad:
        sys.exit(f'행 수가 다른 표: {bad}')
    print('모든 표의 행 수가 같아요.')


if __name__ == '__main__':
    main()
