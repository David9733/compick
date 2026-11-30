"""콕이 퀴즈 진도: 임시 회원 DB만 사용한다."""
from pathlib import Path
import sqlite3
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))  # 서버 코드
import community_service as cs


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    path = tmp_path / 'community.sqlite'
    monkeypatch.setenv('COMPICK_COMMUNITY_DB', str(path))
    return path


def call(session, action, **fields):
    return cs.handle({'token': 'test-' + action, 'action': action, **fields}, session)


def member(username):
    session = {}
    assert call(session, 'signup', username=username, password='abcd1234', nickname=username)['ok']
    return session


KEY = 'kq1:meaning-0:general:00264547:2025'
COMPARE = 'kq1:compare-0:general:00264547:2025:00159342'


def test_authenticated_progress_isolated_and_persists():
    a, b = member('reader_a'), member('reader_b')
    assert call(a, 'quiz_progress')['data'] == {'answered': 0, 'correct': 0, 'answers': []}
    result = call(a, 'quiz_save', question_key=KEY, correct=True)['data']
    assert result['answered'] == result['correct'] == 1
    assert result['answers'][0]['correct'] is True
    assert result['answers'][0]['answered_at']
    assert call(b, 'quiz_progress')['data']['answered'] == 0
    assert call(a, 'quiz_save', question_key=COMPARE, correct=False)['ok']
    assert call(a, 'logout')['ok']
    assert call(a, 'login', username='reader_a', password='abcd1234')['ok']
    assert call(a, 'quiz_progress')['data']['answered'] == 2


def test_once_correct_stays_correct_and_no_duplicate_on_retry():
    # 2026-11-03: 한 번 맞힌 문제는 나중에 틀려도 맞힌 문제로 남는다. 같은 문제는 한 번만 센다
    a = member('reader_a')
    for correct, counted in ((False, 0), (True, 1), (True, 1), (False, 1)):
        data = call(a, 'quiz_save', question_key=KEY, correct=correct)['data']
        assert data['answered'] == 1
        assert data['correct'] == counted
    assert call(a, 'quiz_progress')['data']['answers'][0]['correct'] is True


def test_login_required_and_client_user_id_not_trusted():
    for action in ('quiz_save', 'quiz_progress'):
        assert call({}, action, question_key=KEY, correct=True)['error'] == cs.E_LOGIN_REQUIRED
    a, b = member('reader_a'), member('reader_b')
    assert call(a, 'quiz_save', question_key=KEY, correct=True, user_id=b['account_id'])['ok']
    assert call(b, 'quiz_progress')['data']['answered'] == 0


@pytest.mark.parametrize('key', [None, '', 7, 'x' * 161, 'kq1:meaning-18:general:a:2025',
    'kq1:calc-5:general:a:2025', 'kq1:compare-7:general:a:2025:b', 'kq1:meaning-0:other:a:2025',
    'kq1:meaning-0:general:a:1900', 'kq1:compare-0:general:a:2025',
    'kq1:meaning-0:general:a:2025:b', 'kq1:compare-0:general:a:2025:a',
    "kq1:meaning-0:general:a'; DROP TABLE users;--:2025"])
def test_invalid_key_rejected_without_saving(key):
    a = member('reader_a')
    assert not call(a, 'quiz_save', question_key=key, correct=True)['ok']
    assert call(a, 'quiz_progress')['data']['answered'] == 0


@pytest.mark.parametrize('correct', [None, 0, 1, 'true', [], {}])
def test_correct_requires_boolean(correct):
    a = member('reader_a')
    assert not call(a, 'quiz_save', question_key=KEY, correct=correct)['ok']


def test_v5_migration_preserves_data_and_cascades(temp_db):
    a = member('reader_a')
    with sqlite3.connect(temp_db) as con:
        con.execute('DROP TABLE user_quiz')
        con.execute('PRAGMA user_version = 5')
    assert call(a, 'quiz_save', question_key=KEY, correct=True)['ok']
    with sqlite3.connect(temp_db) as con:
        assert con.execute('PRAGMA user_version').fetchone()[0] == cs.SCHEMA_VERSION == 7
        assert con.execute('SELECT username FROM users WHERE id=?', (a['account_id'],)).fetchone()[0] == 'reader_a'
        con.execute('PRAGMA foreign_keys = ON')
        con.execute('DELETE FROM users WHERE id=?', (a['account_id'],))
        assert con.execute('SELECT COUNT(*) FROM user_quiz').fetchone()[0] == 0


def test_stale_queued_request_cannot_write_into_another_account():
    a, b = member('reader_a'), member('reader_b')
    for action in ('quiz_save', 'quiz_progress'):
        result = call(b, action, question_key=KEY, correct=True, expected_user_id=a['account_id'])
        assert not result['ok']
    assert call(b, 'quiz_progress')['data']['answered'] == 0
    assert call(a, 'quiz_save', question_key=KEY, correct=True, expected_user_id=a['account_id'])['ok']


def test_bank_question_keys_are_saved_and_unknown_keys_rejected():
    import json
    bank = json.loads(cs.QUIZ_BANK.read_text(encoding='utf-8'))['questions']
    session = member('bank_reader')
    keys = [q['key'] for q in bank[:3]] + [next(q['key'] for q in bank if q['type'] == 'trend')]
    for k in keys:
        assert call(session, 'quiz_save', question_key=k, correct=True)['ok'], k
    data = call(session, 'quiz_progress')['data']
    assert data['correct'] == len(keys)
    assert not call(session, 'quiz_save', question_key='kq3:trend:99999999:2025', correct=True)['ok']
    assert not call(session, 'quiz_save', question_key=keys[0], correct='yes')['ok']
