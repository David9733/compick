"""pytest가 앱 루트와 backend/ 를 import 경로에 넣는다 (2026-10-30 폴더 정리).

2026-11-03 Vercel(Postgres) 대비:
- 보통 실행(SQLite)에서는 DATABASE_URL을 지워, 테스트가 실제 Postgres에 쓰는 일이 없게 한다.
- COMPICK_PG_TEST_URL에 로컬 Postgres 주소(localhost·127.0.0.1만 허용)를 주면, community_service를 쓰는
  테스트 모듈을 그 Postgres로 돌린다. 테스트마다 public 스키마를 비우고 다시 만든다(그래서 로컬 주소만 받는다).
  SQLite 파일을 직접 열어 확인하는 테스트는 그 지점에서 건너뛰고, 같은 확인은 test_community_postgres.py가 한다.
"""
from pathlib import Path
import sqlite3
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT / 'backend', ROOT, Path(__file__).resolve().parent):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from pg_support import pg_test_url, reset_pg_schema  # noqa: E402


def _uses_community(module):
    return any(getattr(v, '__name__', None) == 'community_service' for v in vars(module).values())


@pytest.fixture(autouse=True)
def _community_db_backend(request, monkeypatch):
    url = pg_test_url()
    if url is None or not _uses_community(request.module) or getattr(request.module, 'PG_NATIVE', False):
        monkeypatch.delenv('DATABASE_URL', raising=False)
        yield
        return
    monkeypatch.setenv('DATABASE_URL', url)
    reset_pg_schema(url)

    def _sqlite_only(*args, **kwargs):
        pytest.skip('SQLite 파일을 직접 여는 검사 (Postgres 모드에서는 test_community_postgres.py가 확인)')

    monkeypatch.setattr(sqlite3, 'connect', _sqlite_only)
    yield
