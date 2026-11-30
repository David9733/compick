"""알림(스키마 v4) 단위 테스트. 실행: .venv/bin/python -m pytest tests/test_notifications.py -q

- 내 글에 남이 댓글을 달면 'comment', 내 댓글에 남이 답글을 달면 'reply' 알림이 생긴다.
- 내가 단 댓글로는 알림이 생기지 않고, 댓글 하나로 같은 사람에게 알림이 두 번 가지 않는다.
- 목록·읽음 처리는 로그인한 본인 알림만 다룬다.
"""
from pathlib import Path
import sqlite3
import sys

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


def user(username, nickname):
    s = {}
    res = call(s, 'signup', username=username, password=PW, nickname=nickname)
    assert res['ok'], res
    return s


def post(session, title='두 회사 고민이에요'):
    res = call(session, 'create_post', category='question', title=title, body='본문이에요')
    assert res['ok'], res
    return res['data']['post']['id']


def comment(session, post_id, body='댓글이에요', parent_id=None):
    res = call(session, 'add_comment', post_id=post_id, body=body, parent_id=parent_id)
    assert res['ok'], res
    return res['data']['comments'][-1]['id']


def notes(session):
    res = call(session, 'notifications_list')
    assert res['ok'], res
    return res['data']


def test_schema_v4_table_and_foreign_keys(temp_db):
    call({}, 'list_posts')
    con = sqlite3.connect(temp_db)
    try:
        assert con.execute('PRAGMA user_version').fetchone()[0] == cs.SCHEMA_VERSION >= 4   # v5: 댓글 공감
        fks = {(r[2], r[3]) for r in con.execute('PRAGMA foreign_key_list(notifications)')}
        assert fks == {('users', 'user_id'), ('posts', 'post_id'), ('comments', 'comment_id'), ('users', 'actor_id')}
        with pytest.raises(sqlite3.IntegrityError):
            con.execute("INSERT INTO notifications (user_id, kind, post_id, comment_id, actor_id, created_at) "
                        "VALUES (1, 'like', 1, 1, 1, 'x')")
    finally:
        con.close()


def test_migrates_v3_db_without_touching_rows(temp_db):
    a = user('writer_a', '작성자')
    pid = post(a)
    con = sqlite3.connect(temp_db)
    con.execute('DROP TABLE notifications')
    con.execute('PRAGMA user_version = 3')
    con.commit()
    con.close()
    b = user('reader_b', '읽는이')
    comment(b, pid)
    con = sqlite3.connect(temp_db)
    try:
        assert con.execute('PRAGMA user_version').fetchone()[0] == cs.SCHEMA_VERSION
        assert con.execute('SELECT COUNT(*) FROM posts WHERE id=?', (pid,)).fetchone()[0] == 1
    finally:
        con.close()
    assert notes(a)['unread'] == 1


def test_comment_on_my_post_notifies_author():
    a, b = user('writer_a', '작성자'), user('reader_b', '읽는이')
    pid = post(a, '헥토파이낸셜 어때요')
    cid = comment(b, pid)
    data = notes(a)
    assert data['unread'] == 1 and len(data['items']) == 1
    item = data['items'][0]
    assert item['kind'] == 'comment' and item['post_id'] == pid and item['comment_id'] == cid
    assert item['actor'] == '읽는이' and item['post_title'] == '헥토파이낸셜 어때요' and item['read'] is False
    assert item['created_at']
    assert notes(b) == {'items': [], 'unread': 0}


def test_own_comment_does_not_notify():
    a = user('writer_a', '작성자')
    pid = post(a)
    comment(a, pid)
    assert notes(a)['unread'] == 0


def test_reply_notifies_parent_author_and_post_author():
    a, b, c = user('writer_a', '작성자'), user('reader_b', '읽는이'), user('third_c', '셋째')
    pid = post(a)
    b_comment = comment(b, pid)
    call(a, 'notifications_read', all=True)
    comment(c, pid, '답글이에요', parent_id=b_comment)
    kinds_b = [n['kind'] for n in notes(b)['items']]
    kinds_a = [n['kind'] for n in notes(a)['items'] if not n['read']]
    assert kinds_b == ['reply'] and kinds_a == ['comment']


def test_author_replying_to_comment_notifies_commenter_only():
    a, b = user('writer_a', '작성자'), user('reader_b', '읽는이')
    pid = post(a)
    b_comment = comment(b, pid)
    comment(a, pid, '고마워요', parent_id=b_comment)
    assert [n['kind'] for n in notes(b)['items']] == ['reply']
    assert notes(a)['unread'] == 1   # b의 첫 댓글 알림만


def test_no_double_notify_when_post_author_is_parent_author():
    a, b = user('writer_a', '작성자'), user('reader_b', '읽는이')
    pid = post(a)
    a_comment = comment(a, pid)
    comment(b, pid, '답글이에요', parent_id=a_comment)
    items = notes(a)['items']
    assert [n['kind'] for n in items] == ['reply']


def test_example_post_by_system_user_creates_no_notification(temp_db):
    b = user('reader_b', '읽는이')
    pid = call({}, 'list_posts')['data']['posts'][0]['id']
    comment(b, pid)
    con = sqlite3.connect(temp_db)
    try:
        assert con.execute('SELECT COUNT(*) FROM notifications').fetchone()[0] == 0
    finally:
        con.close()


def test_read_one_and_all_only_own_rows():
    a, b = user('writer_a', '작성자'), user('reader_b', '읽는이')
    pid = post(a)
    comment(b, pid, '하나')
    comment(b, pid, '둘')
    items = notes(a)['items']
    assert [n['kind'] for n in items] == ['comment', 'comment'] and items[0]['comment_id'] > items[1]['comment_id']   # 최신순
    other = call(b, 'notifications_read', id=items[0]['id'])
    assert not other['ok'] and other['error']
    assert notes(a)['unread'] == 2
    res = call(a, 'notifications_read', id=items[0]['id'])
    assert res['ok'] and res['data']['unread'] == 1
    assert res['data']['items'][0]['read'] is True
    res = call(a, 'notifications_read', id=items[0]['id'])   # 다시 읽어도 괜찮다
    assert res['ok'] and res['data']['unread'] == 1
    res = call(a, 'notifications_read', all=True)
    assert res['ok'] and res['data']['unread'] == 0


def test_list_is_capped_at_30_with_full_unread_count():
    a, b = user('writer_a', '작성자'), user('reader_b', '읽는이')
    pid = post(a)
    for i in range(33):
        comment(b, pid, f'댓글 {i}')
    data = notes(a)
    assert len(data['items']) == cs.NOTIFICATION_LIMIT == 30 and data['unread'] == 33


@pytest.mark.parametrize('fields', [{}, {'id': 'abc'}, {'id': True}, {'id': None}, {'all': 'yes'}, {'all': False}])
def test_read_validation(fields):
    a, b = user('writer_a', '작성자'), user('reader_b', '읽는이')
    comment(b, post(a))
    res = call(a, 'notifications_read', **fields)
    assert not res['ok'] and res['error']
    assert notes(a)['unread'] == 1


def test_login_required():
    for action, fields in (('notifications_list', {}), ('notifications_read', {'all': True})):
        res = call({}, action, **fields)
        assert not res['ok'] and res['error'] == cs.E_LOGIN_REQUIRED


def test_deleting_comment_or_post_removes_notifications():
    a, b = user('writer_a', '작성자'), user('reader_b', '읽는이')
    pid = post(a)
    cid = comment(b, pid)
    comment(a, pid, '답글', parent_id=cid)
    assert notes(a)['unread'] == 1 and notes(b)['unread'] == 1
    assert call(b, 'delete_comment', comment_id=cid)['ok']   # 답글도 함께 지워짐
    assert notes(a)['unread'] == 0 and notes(b)['unread'] == 0
    comment(b, pid)
    assert call(a, 'delete_post', post_id=pid)['ok']
    assert notes(a) == {'items': [], 'unread': 0}


def test_failed_comment_creates_no_notification():
    a, b = user('writer_a', '작성자'), user('reader_b', '읽는이')
    pid = post(a)
    assert not call(b, 'add_comment', post_id=pid, body='')['ok']
    assert not call(b, 'add_comment', post_id=pid, body='x', parent_id=99999)['ok']
    assert notes(a)['unread'] == 0
