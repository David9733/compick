"""community_service 단위 테스트. 실행: python -m pytest tests/test_community_service.py -q"""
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


def signup(session, username='user_one', nickname=None, **extra):
    # 닉네임은 회원마다 달라야 한다(2026-10-30 중복 닉네임 금지)
    res = call(session, 'signup', username=username, password=PW, nickname=nickname or ('취준생' if username == 'user_one' else username[:12]), **extra)
    assert res['ok'], res
    return res


def test_examples_seeded_once(temp_db):
    res = call({}, 'list_posts', category='all', sort='latest', page=1)
    assert res['ok'] and res['data']['total'] == 4
    posts = res['data']['posts']
    assert {p['category'] for p in posts} == set(cs.CATEGORIES)
    assert all(p['is_example'] and p['author'] == 'COMPICK 운영팀' and not p['own'] for p in posts)
    # 다시 연결해도 중복 시드가 생기지 않음
    assert call({}, 'list_posts', category='all', sort='latest', page=1)['data']['total'] == 4
    # 운영팀 계정은 로그인 불가
    assert not call({}, 'login', username=cs.SYSTEM_USERNAME, password='')['ok']


def test_signup_login_logout_and_account():
    s = {}
    res = signup(s, home_area='배방역')
    assert res['token'] == 't-signup' and res['action'] == 'signup'
    assert isinstance(res['data'].pop('remember'), str)   # 로그인 유지 토큰 (test_remember_login.py)
    # 2026-11-03: 가입 응답에는 비밀번호 찾기용 복구 코드가 한 번 붙는다(계정 정보에는 없음)
    code = res['data'].pop('recovery_code')
    assert len(code) == 19
    assert res['data'] == cs.account(s) == {'id': s['account_id'], 'username': 'user_one', 'nickname': '취준생', 'home_area': '배방역'}
    assert 'password' not in str(res) and PW not in str(res)
    assert call(s, 'logout')['ok'] and cs.account(s) is None
    res = call(s, 'login', username='user_one', password=PW)
    assert res['ok'] and res['data']['username'] == 'user_one' and cs.account(s)['id'] == s['account_id']
    dup = call({}, 'signup', username='user_one', password=PW, nickname='다른사람')
    assert not dup['ok'] and '이미' in dup['error']


def test_password_is_hashed(temp_db):
    signup({})
    con = sqlite3.connect(temp_db)
    salt, digest = con.execute("SELECT pw_salt, pw_hash FROM users WHERE username='user_one'").fetchone()
    con.close()
    assert PW not in (salt, digest) and len(bytes.fromhex(salt)) == 16 and len(digest) == 64


def test_signup_validation():
    bad = [
        dict(username='AB', password=PW, nickname='닉네임'),
        dict(username='good_name', password='abcdefgh', nickname='닉네임'),
        dict(username='good_name', password='12345678', nickname='닉네임'),
        dict(username='good_name', password='a1', nickname='닉네임'),
        dict(username='good_name', password=PW, nickname='닉'),
        dict(username='good_name', password=PW, nickname='가' * 13),
    ]
    for fields in bad:
        res = call({}, 'signup', **fields)
        assert not res['ok'] and res['error'], fields


def test_wrong_password_and_unknown_user_same_message():
    signup({})
    wrong = call({}, 'login', username='user_one', password='wrong1234')
    unknown = call({}, 'login', username='nobody_here', password=PW)
    assert not wrong['ok'] and not unknown['ok']
    assert wrong['error'] == unknown['error'] == '아이디 또는 비밀번호가 맞지 않아요.'


def test_login_throttle(monkeypatch):
    signup({})
    clock = [1000.0]
    monkeypatch.setattr(cs.time, 'time', lambda: clock[0])
    s = {}
    for _ in range(5):
        assert call(s, 'login', username='user_one', password='wrong1234')['error'] == '아이디 또는 비밀번호가 맞지 않아요.'
    locked = call(s, 'login', username='user_one', password=PW)
    assert not locked['ok'] and locked['error'] == '잠시 후 다시 시도해 주세요.'
    clock[0] += 29
    assert call(s, 'login', username='user_one', password=PW)['error'] == '잠시 후 다시 시도해 주세요.'
    clock[0] += 2
    assert call(s, 'login', username='user_one', password=PW)['ok']
    # 다른 세션은 영향 없음
    other = {}
    for _ in range(4):
        call(other, 'login', username='user_one', password='wrong1234')
    assert call(other, 'login', username='user_one', password=PW)['ok']


def test_home_area_validation():
    # 2026-10-30: 상세 주소도 받는다. 동·호수·층은 떼고 저장, 링크·특수문자·60자 초과는 거부
    msg = cs.E_HOME_AREA
    s = {}
    signup(s, username='user_two', home_area='배방역')
    for bad in ('https://x.example', 'a@b.com', '<script>', '가' * 61):
        res = call(s, 'update_home', home_area=bad)
        assert not res['ok'] and res['error'] == msg, bad
    assert call(s, 'update_home', home_area='역삼동')['data']['home_area'] == '역삼동'
    assert call(s, 'update_home', home_area='2호선 강남역')['ok']
    assert call(s, 'update_home', home_area='서울 마포구 월드컵북로 396 101동 1203호')['data']['home_area'] == '서울 마포구 월드컵북로 396'
    assert call(s, 'update_home', home_area='금호어울림 101동 302호')['data']['home_area'] == '금호어울림'
    assert call(s, 'update_home', home_area='')['data']['home_area'] is None
    assert call({}, 'update_home', home_area='배방역')['error'] == '로그인이 필요해요.'


def test_create_list_search_sort_paging():
    s = {}
    signup(s)
    assert call({}, 'create_post', category='info', title='제목', body='본문')['error'] == '로그인이 필요해요.'
    assert not call(s, 'create_post', category='nope', title='제목입니다', body='본문입니다')['ok']
    assert not call(s, 'create_post', category='info', title='a', body='본문입니다')['ok']
    assert not call(s, 'create_post', category='info', title='제목입니다', body='x' * 3001)['ok']
    assert not call(s, 'create_post', category='info', title='제목입니다', body='본문입니다', company='c' * 31)['ok']
    created = call(s, 'create_post', category='question', title='Alpha 회사 질문', body='첫 줄\n둘째 줄 ' + '가' * 100, company='에이회사')
    assert created['ok']
    post = created['data']['post']
    assert post['own'] and not post['is_example'] and post['author'] == '취준생' and post['likes'] == 0 and post['comments'] == 0
    assert post['body'].startswith('첫 줄\n') and '\n' not in post['preview'] and len(post['preview']) == 80
    assert len(post['created_at']) == 16
    for i in range(6):
        assert call(s, 'create_post', category='study', title=f'스터디 모집 {i}', body='같이 공부해요')['ok']

    page1 = call(s, 'list_posts', category='all', sort='latest', page=1)['data']
    assert page1['total'] == 11 and page1['page_size'] == 6 and len(page1['posts']) == 6
    assert page1['posts'][0]['title'] == '스터디 모집 5'
    page2 = call(s, 'list_posts', category='all', sort='latest', page=2)['data']
    assert len(page2['posts']) == 5 and page2['page'] == 2
    assert {p['id'] for p in page1['posts']}.isdisjoint(p['id'] for p in page2['posts'])

    assert call(s, 'list_posts', category='study', sort='latest', page=1)['data']['total'] == 7
    assert call(s, 'list_posts', category='all', query='alpha', sort='latest', page=1)['data']['total'] == 1  # 대소문자 무시
    assert call(s, 'list_posts', category='all', query='에이회사', sort='latest', page=1)['data']['total'] == 1  # company
    assert call(s, 'list_posts', category='all', query='%', sort='latest', page=1)['data']['total'] == 0  # 와일드카드 이스케이프

    other = {}
    signup(other, username='user_two')
    assert call(other, 'toggle_like', post_id=post['id'])['data'] == {'post_id': post['id'], 'likes': 1, 'liked': True}
    top = call(other, 'list_posts', category='all', sort='likes', page=1)['data']['posts'][0]
    assert top['id'] == post['id'] and top['liked'] and not top['own'] and top['likes'] == 1
    assert not call(s, 'list_posts', category='all', sort='likes', page=1)['data']['posts'][0]['liked']
    assert not call(s, 'list_posts', category='bad', sort='latest', page=1)['ok']


def test_comments_reply_flattening_and_delete():
    a, b = {}, {}
    signup(a)
    signup(b, username='user_two', nickname='두번째')
    pid = call(a, 'create_post', category='interview', title='면접 후기', body='후기입니다')['data']['post']['id']
    assert call({}, 'add_comment', post_id=pid, body='hi')['error'] == '로그인이 필요해요.'
    assert not call(a, 'add_comment', post_id=pid, body='')['ok']
    top = call(a, 'add_comment', post_id=pid, body='첫 댓글')['data']['comments'][0]
    assert top['parent_id'] is None and top['own'] and top['author'] == '취준생'
    detail = call(b, 'add_comment', post_id=pid, body='답글', parent_id=top['id'])['data']
    reply = detail['comments'][1]
    assert reply['parent_id'] == top['id'] and reply['own'] and not detail['comments'][0]['own']
    # 답글에 답글 → 최상위 댓글에 붙음
    nested = call(a, 'add_comment', post_id=pid, body='답글의 답글', parent_id=reply['id'])['data']['comments'][-1]
    assert nested['parent_id'] == top['id']
    assert [c['body'] for c in call(a, 'get_post', post_id=pid)['data']['comments']] == ['첫 댓글', '답글', '답글의 답글']
    # 다른 글의 댓글을 부모로 지정 불가
    other_pid = call(a, 'create_post', category='info', title='다른 글', body='내용입니다')['data']['post']['id']
    assert not call(a, 'add_comment', post_id=other_pid, body='x', parent_id=top['id'])['ok']
    assert call(a, 'get_post', post_id=pid)['data']['post']['comments'] == 3

    assert not call(a, 'delete_comment', comment_id=reply['id'])['ok']   # 남의 댓글
    after = call(b, 'delete_comment', comment_id=reply['id'])['data']
    assert [c['body'] for c in after['comments']] == ['첫 댓글', '답글의 답글']
    after = call(a, 'delete_comment', comment_id=top['id'])['data']        # 답글까지 삭제
    assert after['comments'] == [] and after['post']['comments'] == 0


def test_delete_post_permissions_and_cascade(temp_db):
    a, b = {}, {}
    signup(a)
    signup(b, username='user_two')
    pid = call(a, 'create_post', category='info', title='지울 글', body='내용입니다')['data']['post']['id']
    call(b, 'add_comment', post_id=pid, body='댓글')
    call(b, 'toggle_like', post_id=pid)
    assert call({}, 'delete_post', post_id=pid)['error'] == '로그인이 필요해요.'
    assert not call(b, 'delete_post', post_id=pid)['ok']
    example_id = call({}, 'list_posts', category='all', sort='latest', page=2)['data']['posts'][-1]['id']
    assert not call(a, 'delete_post', post_id=example_id)['ok']           # 예시 글은 아무도 못 지움
    res = call(a, 'delete_post', post_id=pid)
    assert res['ok'] and res['data'] is None
    assert not call(a, 'get_post', post_id=pid)['ok']
    con = sqlite3.connect(temp_db)
    assert con.execute('SELECT COUNT(*) FROM comments WHERE post_id=?', (pid,)).fetchone()[0] == 0
    assert con.execute('SELECT COUNT(*) FROM likes WHERE post_id=?', (pid,)).fetchone()[0] == 0
    con.close()


def test_like_toggle():
    s = {}
    signup(s)
    pid = call({}, 'list_posts', category='all', sort='latest', page=1)['data']['posts'][0]['id']
    assert call({}, 'toggle_like', post_id=pid)['error'] == '로그인이 필요해요.'
    assert call(s, 'toggle_like', post_id=pid)['data'] == {'post_id': pid, 'likes': 1, 'liked': True}
    assert call(s, 'toggle_like', post_id=pid)['data'] == {'post_id': pid, 'likes': 0, 'liked': False}
    assert not call(s, 'toggle_like', post_id=999999)['ok']


def test_unknown_action_and_bad_request():
    res = cs.handle({'token': 'x', 'action': 'drop_tables'}, {})
    assert res == {'token': 'x', 'action': 'drop_tables', 'ok': False, 'error': res['error']} and res['error']
    assert not cs.handle('nope', {})['ok']
    assert not call({}, 'get_post', post_id='abc')['ok']


def test_account_for_deleted_user(temp_db):
    s = {}
    signup(s)
    con = sqlite3.connect(temp_db)
    con.execute('DELETE FROM users WHERE username=?', ('user_one',))
    con.commit()
    con.close()
    assert cs.account(s) is None and 'account_id' not in s
