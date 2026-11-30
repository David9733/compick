"""로컬 Postgres 시험 도우미 (tests/conftest.py, test_community_postgres.py가 같이 쓴다)."""
from urllib.parse import urlsplit
import os

import pytest

PG_TEST_URL = os.environ.get('COMPICK_PG_TEST_URL', '').strip()
_LOCAL_HOSTS = {'localhost', '127.0.0.1', '::1'}


def pg_test_url():
    """로컬 시험용 Postgres 주소 또는 None. 로컬이 아니면 테스트를 멈춘다(스키마를 지우므로)."""
    if not PG_TEST_URL:
        return None
    if urlsplit(PG_TEST_URL).hostname not in _LOCAL_HOSTS:
        pytest.exit('COMPICK_PG_TEST_URL은 localhost/127.0.0.1 Postgres만 받아요(테스트가 스키마를 지워요).', returncode=2)
    return PG_TEST_URL


def reset_pg_schema(url):
    """public 스키마를 통째로 지우고 다시 만든다. community_service의 '스키마 확인 끝' 기억도 지운다."""
    import psycopg
    import community_service
    with psycopg.connect(url, autocommit=True) as con:
        con.execute('DROP SCHEMA IF EXISTS public CASCADE')
        con.execute('CREATE SCHEMA public')
    community_service._pg_ready.clear()
