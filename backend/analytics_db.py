"""분석 DB(기업 재무·고용 자료 3종)를 어디서 읽을지 정하는 어댑터.

- 로컬(Streamlit) 실행: 지금처럼 db/*.duckdb 파일을 읽기 전용으로 연다.
- 배포판(Vercel): 환경변수 COMPICK_DATA_SOURCE=supabase 이면 같은 표를 Supabase Postgres에서 읽는다.
  표는 tools/migrate_duckdb_to_supabase.py 가 DuckDB 파일 하나당 스키마 하나로 옮겨 둔다.

      compick_general_p2_fy2025.duckdb  ->  compick_general  (핀테크·금융IT 34곳, DART)
      compick_finance_fsb_3y.duckdb     ->  compick_finance  (저축은행 79곳, 중앙회 결산공시)
      compick_fsb_fisis_v1.duckdb       ->  compick_fisis    (금감원 FISIS 원자료)

호출하는 쪽은 duckdb.connect(path, read_only=True) 대신 connect(path)를 쓰면 된다.
돌려주는 객체는 duckdb 연결처럼 execute(sql, params).fetchall()/fetchone()/description, close(), with 문을 지원한다.
SQL은 두 DB에서 같이 도는 표준 SQL만 쓴다(? 자리표시자는 Postgres용으로 바꾼다).
접속 주소(DATABASE_URL)는 로그·예외 문구에 넣지 않는다.
"""
from __future__ import annotations

import os
import threading
from pathlib import Path

ENV_SOURCE = 'COMPICK_DATA_SOURCE'
FILES = {
    'general': 'compick_general_p2_fy2025.duckdb',
    'finance': 'compick_finance_fsb_3y.duckdb',
    'fisis': 'compick_fsb_fisis_v1.duckdb',
}
SCHEMAS = {
    'general': 'compick_general',
    'finance': 'compick_finance',
    'fisis': 'compick_fisis',
}
_KIND_BY_FILE = {name: kind for kind, name in FILES.items()}


class DataSourceError(RuntimeError):
    """배포판 분석 DB에 접속하지 못했거나 설정이 빠졌을 때."""


def use_postgres() -> bool:
    return os.environ.get(ENV_SOURCE, '').strip().lower() in ('supabase', 'postgres', 'postgresql')


def kind_of(path_or_kind) -> str:
    text = str(path_or_kind)
    if text in FILES:
        return text
    kind = _KIND_BY_FILE.get(Path(text).name)
    if kind is None:
        raise DataSourceError(f'알 수 없는 분석 DB입니다: {Path(text).name}')
    return kind


def available(path) -> bool:
    """DB를 읽을 수 있는지. Postgres 모드에서는 파일이 없어도 True."""
    return use_postgres() or Path(path).is_file()


def version_token(path):
    """캐시 열쇠용 값. DuckDB는 파일 수정 시각, Postgres는 스키마 이름(배포 중에는 바뀌지 않는다)."""
    if use_postgres():
        return SCHEMAS[kind_of(path)]
    return Path(path).stat().st_mtime_ns


def connect(path):
    """duckdb.connect(path, read_only=True)와 같은 방식으로 쓰는 연결."""
    if use_postgres():
        return PgReader(kind_of(path))
    import duckdb
    return duckdb.connect(str(path), read_only=True)


def _error_types():
    types = [DataSourceError]
    try:
        import duckdb
        types.append(duckdb.Error)
    except ImportError:
        pass
    try:
        import psycopg
        types.append(psycopg.Error)
    except ImportError:
        pass
    return tuple(types)


# `except analytics_db.Error:` 하나로 DuckDB·Postgres 오류를 함께 잡는다
Error = _error_types()


# ------------------------------------------------------------------ Postgres(Supabase)

_lock = threading.Lock()
_shared = {'con': None, 'schema': None}


def _to_pg(sql: str) -> str:
    """? -> %s, 글자 % -> %%. 작은따옴표 문자열 안은 그대로 둔다."""
    out, in_quote = [], False
    for ch in sql:
        if ch == "'":
            in_quote = not in_quote
            out.append(ch)
        elif in_quote:
            out.append('%%' if ch == '%' else ch)
        elif ch == '?':
            out.append('%s')
        elif ch == '%':
            out.append('%%')
        else:
            out.append(ch)
    return ''.join(out)


def _open():
    try:
        import psycopg
    except ImportError as exc:   # pragma: no cover - 배포 의존성에 들어 있다
        raise DataSourceError('psycopg가 설치되지 않았어요.') from exc
    from db_adapter import postgres_url
    url = postgres_url()
    if not url:
        raise DataSourceError('COMPICK_DATA_SOURCE=supabase 인데 DATABASE_URL이 비어 있어요.')
    # 읽기만 하므로 autocommit. prepare_threshold=None: Supabase 트랜잭션 풀러와 충돌하지 않게
    # 이 연결은 SET search_path·extra_float_digits 같은 세션 설정을 쓴다. Supabase 트랜잭션 풀러(6543)는
    # 질의마다 다른 DB 연결로 보낼 수 있어 설정이 사라진다(UndefinedTable). 같은 주소의 세션 풀러(5432)로 접속한다
    url = url.replace('.pooler.supabase.com:6543/', '.pooler.supabase.com:5432/')
    con = psycopg.connect(url, autocommit=True, prepare_threshold=None, connect_timeout=10)
    # Supabase 풀러는 extra_float_digits=0(유효숫자 15자리)으로 실수를 보낸다. DuckDB와 같은 값이 나오게 전체 자릿수로 받는다
    con.execute('SET extra_float_digits = 3')
    return con


class _Result:
    def __init__(self, description, rows):
        self.description = description
        self._rows = rows

    def fetchall(self):
        return list(self._rows)

    def fetchone(self):
        return self._rows[0] if self._rows else None


class PgReader:
    """프로세스당 연결 하나를 같이 쓰고, 질의마다 search_path를 해당 스키마로 맞춘다."""

    def __init__(self, kind: str):
        self.kind = kind
        self.schema = SCHEMAS[kind]

    def execute(self, sql, params=None):
        query = _to_pg(sql)
        values = list(params) if params is not None else []
        with _lock:
            for attempt in (1, 2):
                con = _shared['con']
                if con is None or con.closed:
                    con = _shared['con'] = _open()
                    _shared['schema'] = None
                try:
                    with con.cursor() as cur:
                        if _shared['schema'] != self.schema:
                            cur.execute(f'SET search_path TO {self.schema}, public')
                            _shared['schema'] = self.schema
                        cur.execute(query, values)
                        if cur.description is None:
                            return _Result(None, [])
                        description = [(col.name, col.type_code) for col in cur.description]
                        return _Result(description, cur.fetchall())
                except Exception as exc:   # 끊긴 연결은 한 번만 새로 열어 다시 시도한다
                    import psycopg
                    if attempt == 2 or not isinstance(exc, psycopg.OperationalError):
                        raise
                    try:
                        con.close()
                    finally:
                        _shared['con'] = None

    def close(self):
        pass   # 공유 연결은 프로세스가 끝날 때까지 유지한다

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False
