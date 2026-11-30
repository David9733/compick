"""댓글·대댓글 공감 (community_service toggle_comment_like, 스키마 v5). 실행: .venv/bin/python -m pytest tests/test_comment_likes.py -q"""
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


def call(s, action, **f):
    return cs.handle({'token': 't-' + action, 'action': action, **f}, s)


def member(name):
    s = {}
    assert call(s, 'signup', username=name, password=PW, nickname=name[:8])['ok']
    return s


def setup_thread():
    a, b = member('author_a'), member('reader_b')
    post = call(a, 'create_post', category='question', title='질문 있어요', body='본문입니다 본문', company='')['data']['post']
    top = call(b, 'add_comment', post_id=post['id'], body='댓글이에요')['data']['comments'][-1]
    reply = call(a, 'add_comment', post_id=post['id'], parent_id=top['id'], body='답글이에요')['data']['comments'][-1]
    return a, b, post, top, reply


def test_toggle_counts_and_shows_in_detail():
    a, b, post, top, reply = setup_thread()
    res = call(a, 'toggle_comment_like', comment_id=top['id'])
    assert res['ok'] and res['data'] == {'comment_id': top['id'], 'likes': 1, 'liked': True}
    assert call(b, 'toggle_comment_like', comment_id=top['id'])['data']['likes'] == 2
    assert call(b, 'toggle_comment_like', comment_id=reply['id'])['data']['liked'] is True
    detail = {c['id']: c for c in call(a, 'get_post', post_id=post['id'])['data']['comments']}
    assert detail[top['id']]['likes'] == 2 and detail[top['id']]['liked'] is True
    assert detail[reply['id']]['likes'] == 1 and detail[reply['id']]['liked'] is False
    # 다시 누르면 취소
    assert call(a, 'toggle_comment_like', comment_id=top['id'])['data'] == {'comment_id': top['id'], 'likes': 1, 'liked': False}


def test_login_and_valid_comment_required():
    a, b, post, top, reply = setup_thread()
    assert call({}, 'toggle_comment_like', comment_id=top['id'])['error'] == cs.E_LOGIN_REQUIRED
    for bad in (None, 'x', -1, 999999):
        assert not call(a, 'toggle_comment_like', comment_id=bad)['ok']


def test_logged_out_detail_shows_counts_not_liked():
    a, b, post, top, reply = setup_thread()
    call(b, 'toggle_comment_like', comment_id=top['id'])
    c = {x['id']: x for x in call({}, 'get_post', post_id=post['id'])['data']['comments']}
    assert c[top['id']]['likes'] == 1 and c[top['id']]['liked'] is False


def test_likes_go_with_comment_and_member(temp_db):
    a, b, post, top, reply = setup_thread()
    call(b, 'toggle_comment_like', comment_id=reply['id'])
    call(a, 'toggle_comment_like', comment_id=top['id'])
    call(b, 'delete_comment', comment_id=top['id'])   # 댓글을 지우면 답글과 그 공감도 함께 지워진다
    con = sqlite3.connect(temp_db)
    assert con.execute('SELECT count(*) FROM comment_likes').fetchone()[0] == 0
    con.close()


def test_v4_file_gets_the_table(temp_db):
    call({}, 'list_posts', category='all', sort='latest', page=1)
    con = sqlite3.connect(temp_db)
    con.execute('DROP TABLE IF EXISTS comment_likes')
    con.execute('PRAGMA user_version = 4')
    con.commit(); con.close()
    a, b, post, top, reply = setup_thread()
    assert call(a, 'toggle_comment_like', comment_id=top['id'])['ok']
    con = sqlite3.connect(temp_db)
    assert con.execute('PRAGMA user_version').fetchone()[0] == cs.SCHEMA_VERSION == 7
    con.close()
