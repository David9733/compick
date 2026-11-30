"""회원·커뮤니티 DB를 SQLite와 Postgres(Supabase) 둘 다에서 쓰게 하는 얇은 어댑터 (2026-11-03, Vercel 배포용).

- 환경변수 DATABASE_URL이 postgres:// 또는 postgresql:// 로 시작하면 Postgres, 없으면 지금처럼 SQLite를 쓴다.
  다른 형식이 들어 있으면 조용히 SQLite로 넘어가지 않고 오류를 낸다(서버리스에서는 SQLite 파일이 사라지므로).
- PgConnection은 community_service가 쓰는 sqlite3.Connection 기능만 흉내 낸다:
  execute/executemany(? 자리표시자), fetchone/fetchall/반복, 이름·번호로 읽는 행, rowcount, lastrowid,
  commit/rollback/close, `with con:`(성공하면 commit, 오류면 rollback — 연결은 닫지 않는다).
- lastrowid: id 열이 자동 번호인 테이블(ID_TABLES)에 넣는 INSERT는 Postgres에서 `RETURNING id`를 붙여 같은 값을 얻는다.
- 예외: IntegrityError·Error는 sqlite3 예외와 psycopg 예외를 함께 담은 튜플이라 `except db.Error:` 하나로 둘 다 잡힌다.
- 접속 정보(DATABASE_URL)는 로그·예외 문구에 넣지 않는다.
"""
from __future__ import annotations

import os
import re
import sqlite3

try:   # SQLite만 쓰는 로컬 실행에는 psycopg가 없어도 된다
    import psycopg
except ImportError:   # pragma: no cover - psycopg 설치 여부에 따라 다름
    psycopg = None

ENV_URL = 'DATABASE_URL'
_PG_SCHEMES = ('postgres://', 'postgresql://')

if psycopg is not None:
    IntegrityError = (sqlite3.IntegrityError, psycopg.IntegrityError)
    Error = (sqlite3.Error, psycopg.Error)
else:
    IntegrityError = (sqlite3.IntegrityError,)
    Error = (sqlite3.Error,)

# id INTEGER 자동 번호를 가진 테이블. 여기에 넣는 INSERT에만 RETURNING id를 붙인다
ID_TABLES = frozenset({'users', 'posts', 'comments', 'notifications'})
_INSERT_TABLE = re.compile(r'^\s*INSERT\s+INTO\s+([A-Za-z_][A-Za-z0-9_]*)', re.IGNORECASE)

# SQLite에만 있는 표현을 Postgres 표현으로. 정확히 같은 글자만 바꾼다(테스트로 고정)
PG_REPLACEMENTS = (
    ('IFNULL(', 'COALESCE('),
    # SQLite LIKE는 ASCII 대소문자를 무시한다. Postgres는 ILIKE + COLLATE "C" 열이라야 같다
    (' LIKE ? ESCAPE', ' ILIKE ? ESCAPE'),
    ('MAX(user_quiz.correct, excluded.correct)', 'GREATEST(user_quiz.correct, excluded.correct)'),
)


class ConfigError(RuntimeError):
    """DATABASE_URL 형식이 틀렸거나 psycopg가 없을 때."""


def postgres_url() -> str | None:
    """DATABASE_URL이 Postgres 주소면 그 값, 비어 있으면 None. 다른 형식이면 ConfigError."""
    raw = (os.environ.get(ENV_URL) or '').strip()
    if not raw:
        return None
    if not raw.startswith(_PG_SCHEMES):
        raise ConfigError('DATABASE_URL은 postgres:// 또는 postgresql:// 로 시작해야 해요.')
    return raw


def to_pg_sql(sql: str) -> str:
    """sqlite 자리표시자 ?를 %s로, 글자 %를 %%로 바꾼다. 작은따옴표 문자열 안은 그대로 둔다."""
    for old, new in PG_REPLACEMENTS:
        sql = sql.replace(old, new)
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


class Row:
    """sqlite3.Row처럼 row['col']과 row[0] 둘 다 되고, dict(row)·keys()도 된다."""
    __slots__ = ('_names', '_values', '_index')

    def __init__(self, names, values):
        self._names = names
        self._values = tuple(values)
        self._index = {name: i for i, name in enumerate(names)}

    def __getitem__(self, key):
        if isinstance(key, (int, slice)):
            return self._values[key]
        return self._values[self._index[key]]

    def keys(self):
        return list(self._names)

    def __iter__(self):
        return iter(self._values)

    def __len__(self):
        return len(self._values)

    def __repr__(self):
        return f'Row({dict(zip(self._names, self._values))!r})'


def _row_factory(cursor):
    names = tuple(col.name for col in cursor.description or ())
    return lambda values: Row(names, values)


class PgCursor:
    def __init__(self, cursor, lastrowid=None):
        self._cursor = cursor
        self.lastrowid = lastrowid

    @property
    def rowcount(self):
        return self._cursor.rowcount

    def fetchone(self):
        return self._cursor.fetchone() if self._cursor.description else None

    def fetchall(self):
        return self._cursor.fetchall() if self._cursor.description else []

    def __iter__(self):
        return iter(self.fetchall())


class PgConnection:
    """psycopg 연결을 sqlite3.Connection처럼 쓰게 감싼다."""
    dialect = 'postgres'

    def __init__(self, raw):
        self._raw = raw

    def execute(self, sql, params=()):
        params = tuple(params) if params is not None else ()
        match = _INSERT_TABLE.match(sql)
        wants_id = bool(match) and match.group(1).lower() in ID_TABLES and 'RETURNING' not in sql.upper()
        query = to_pg_sql(sql) + (' RETURNING id' if wants_id else '')
        cur = self._raw.cursor(row_factory=_row_factory)
        cur.execute(query, params)
        lastrowid = cur.fetchone()[0] if wants_id else None
        return PgCursor(cur, lastrowid)

    def executemany(self, sql, seq):
        rows = [tuple(p) for p in seq]
        cur = self._raw.cursor()
        if rows:
            cur.executemany(to_pg_sql(sql), rows)
        return PgCursor(cur)

    def commit(self):
        self._raw.commit()

    def rollback(self):
        self._raw.rollback()

    def close(self):
        self._raw.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        # sqlite3.Connection과 같게: 성공하면 commit, 오류면 rollback. 연결은 닫지 않는다
        if exc_type is None:
            self.commit()
        else:
            self.rollback()
        return False


def connect_postgres(url: str, timeout: int = 10) -> PgConnection:
    if psycopg is None:
        raise ConfigError('DATABASE_URL이 있지만 psycopg가 설치되지 않았어요(requirements-vercel.txt).')
    # prepare_threshold=None: Supabase 풀러(트랜잭션 모드)에서 준비된 문장 충돌이 없게 끈다
    raw = psycopg.connect(url, connect_timeout=timeout, prepare_threshold=None)
    return PgConnection(raw)


def advisory_xact_lock(con: PgConnection, key: int) -> None:
    """이 트랜잭션이 끝날 때까지 잡는 잠금. 여러 함수가 동시에 처음 실행돼도 스키마를 한 번만 만든다."""
    con.execute('SELECT pg_advisory_xact_lock(?)', (key,))
