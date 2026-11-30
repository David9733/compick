"""비밀번호 찾기(복구 코드)·바꾸기 (2026-11-03). 임시 회원 DB만 사용한다."""
from pathlib import Path
import sqlite3
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import community_service as cs


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    path = tmp_path / 'community.sqlite'
    monkeypatch.setenv('COMPICK_COMMUNITY_DB', str(path))
    return path


def call(session, action, **fields):
    return cs.handle({'token': 'test-' + action, 'action': action, **fields}, session)


def signup(username='finder_a', password='abcd1234'):
    session = {}
    res = call(session, 'signup', username=username, password=password, nickname=username)
    assert res['ok']
    return session, res['data']


def test_signup_gives_recovery_code_and_db_keeps_only_hash(temp_db):
    _, data = signup()
    code = data['recovery_code']
    assert len(code) == 19 and code.count('-') == 3 and not set(code.replace('-', '')) & set('0O1IL')
    with sqlite3.connect(temp_db) as con:
        stored = ' '.join(map(str, con.execute('SELECT * FROM user_recovery').fetchone()))
    assert code.replace('-', '') not in stored and code not in stored


def test_reset_with_code_sets_new_password_rotates_code_and_signs_out_other_devices():
    first, data = signup()
    old_token, code = data['remember'], data['recovery_code']
    other = {}
    res = call(other, 'reset_password', username='finder_a', recovery_code=code.lower().replace('-', ' '), new_password='newpass99')
    assert res['ok'] and res['data']['username'] == 'finder_a' and res['data']['recovery_code'] != code
    assert other['account_id'] == res['data']['id']
    assert not call({}, 'login', username='finder_a', password='abcd1234')['ok']
    assert call({}, 'login', username='finder_a', password='newpass99')['ok']
    assert not call({}, 'resume', remember=old_token)['ok']            # 예전 기기 로그인 유지는 끊김
    assert not call({}, 'reset_password', username='finder_a', recovery_code=code, new_password='again123')['ok']   # 쓴 코드는 다시 못 씀


def test_wrong_code_or_user_is_same_error_and_locks_after_five():
    _, data = signup()
    session = {}
    for _ in range(cs.MAX_FAILURES):
        res = call(session, 'reset_password', username='finder_a', recovery_code='AAAA-AAAA-AAAA-AAAA', new_password='newpass99')
        assert res['error'] == cs.E_BAD_RECOVERY
    res = call(session, 'reset_password', username='finder_a', recovery_code=data['recovery_code'], new_password='newpass99')
    assert res['error'] == cs.E_THROTTLED
    assert call({}, 'reset_password', username='nobody_x', recovery_code=data['recovery_code'], new_password='newpass99')['error'] == cs.E_BAD_RECOVERY


def test_weak_new_password_rejected_before_code_is_used():
    _, data = signup()
    res = call({}, 'reset_password', username='finder_a', recovery_code=data['recovery_code'], new_password='short')
    assert not res['ok'] and '8~64자' in res['error']
    assert call({}, 'reset_password', username='finder_a', recovery_code=data['recovery_code'], new_password='newpass99')['ok']


def test_change_password_needs_current_and_keeps_this_device():
    session, data = signup()
    assert call(session, 'change_password', current_password='wrong1234', new_password='newpass99')['error'] == cs.E_BAD_CURRENT
    res = call(session, 'change_password', current_password='abcd1234', new_password='newpass99')
    assert res['ok'] and res['data']['remember']
    assert not call({}, 'resume', remember=data['remember'])['ok']
    assert call({}, 'resume', remember=res['data']['remember'])['ok']
    assert call({}, 'login', username='finder_a', password='newpass99')['ok']


def test_existing_member_without_code_can_issue_one(temp_db):
    session, data = signup()
    with sqlite3.connect(temp_db) as con:
        con.execute('DELETE FROM user_recovery')
    assert call(session, 'recovery_status')['data']['has_code'] is False
    assert call(session, 'new_recovery', current_password='bad00000')['error'] == cs.E_BAD_CURRENT
    code = call(session, 'new_recovery', current_password='abcd1234')['data']['recovery_code']
    assert call(session, 'recovery_status')['data']['has_code'] is True
    assert call({}, 'reset_password', username='finder_a', recovery_code=code, new_password='newpass99')['ok']


def test_logged_out_cannot_change_or_issue():
    assert not call({}, 'change_password', current_password='abcd1234', new_password='newpass99')['ok']
    assert not call({}, 'new_recovery', current_password='abcd1234')['ok']
