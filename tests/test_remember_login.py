"""새로고침해도 로그인 유지 (community_service resume). 실행: .venv/bin/python -m pytest tests/test_remember_login.py -q"""
from pathlib import Path
import hashlib
import sqlite3
import sys
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))  # 서버 코드
import community_service as cs  # noqa: E402

PW = 'abcd1234'


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    path = tmp_path / 'community.sqlite'
    monkeypatch.setenv('COMPICK_COMMUNITY_DB', str(path))
    return path


def call(session, action, **fields):
    return cs.handle({'token': f't-{action}', 'action': action, **fields}, session)


def signup(session, username='keep_user'):
    res = call(session, 'signup', username=username, password=PW, nickname='취준생')
    assert res['ok'], res
    return res['data']


def test_login_gives_a_token_and_db_keeps_only_its_hash(temp_db):
    data = signup({})
    token = data['remember']
    assert isinstance(token, str) and len(token) >= 40
    con = sqlite3.connect(temp_db)
    rows = con.execute('SELECT token_hash FROM login_tokens').fetchall()
    con.close()
    assert rows == [(hashlib.sha256(token.encode()).hexdigest(),)]
    assert token.encode() not in temp_db.read_bytes()
    s = {}
    assert call(s, 'login', username='keep_user', password=PW)['data']['remember'] != token   # 기기마다 따로


def test_resume_in_a_new_session_logs_in():
    token = signup({})['remember']
    fresh = {}                                    # 새로고침 = 새 Streamlit 세션
    res = call(fresh, 'resume', remember=token)
    assert res['ok'] and res['data']['username'] == 'keep_user' and 'remember' not in res['data']
    assert cs.account(fresh)['username'] == 'keep_user'


@pytest.mark.parametrize('bad', ['', 'x' * 43, None, 123, 'a' * 500])
def test_bad_token_does_not_log_in(bad):
    signup({})
    s = {}
    assert not call(s, 'resume', remember=bad)['ok']
    assert cs.account(s) is None


def test_expired_token_is_refused_and_removed(temp_db, monkeypatch):
    token = signup({})['remember']
    monkeypatch.setattr(cs.time, 'time', lambda: time.time_ns() / 1e9 + cs.REMEMBER_SECONDS + 10)
    s = {}
    assert not call(s, 'resume', remember=token)['ok']
    con = sqlite3.connect(temp_db)
    assert con.execute('SELECT count(*) FROM login_tokens').fetchone()[0] == 0
    con.close()


def test_logout_forgets_this_device_only():
    a, b = {}, {}
    token_a = signup(a)['remember']
    token_b = call(b, 'login', username='keep_user', password=PW)['data']['remember']
    assert call(a, 'logout', remember=token_a)['ok']
    assert cs.account(a) is None
    assert not call({}, 'resume', remember=token_a)['ok']
    assert call({}, 'resume', remember=token_b)['ok']


def test_tokens_go_with_the_member(temp_db):
    signup({})
    con = sqlite3.connect(temp_db)
    con.execute('PRAGMA foreign_keys = ON')
    con.execute("DELETE FROM users WHERE username='keep_user'")
    con.commit()
    assert con.execute('SELECT count(*) FROM login_tokens').fetchone()[0] == 0
    con.close()


def test_v2_file_gets_the_token_table(temp_db):
    call({}, 'list_posts', category='all', sort='latest', page=1)
    con = sqlite3.connect(temp_db)
    con.execute('DROP TABLE IF EXISTS login_tokens')
    con.execute('PRAGMA user_version = 2')
    con.commit()
    con.close()
    assert signup({})['remember']
    con = sqlite3.connect(temp_db)
    assert con.execute('PRAGMA user_version').fetchone()[0] == cs.SCHEMA_VERSION
    con.close()
