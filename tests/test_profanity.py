"""커뮤니티 욕설 필터 (profanity_filter, community_service). 실행: .venv/bin/python -m pytest tests/test_profanity.py -q"""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))  # 서버 코드
import community_service as cs  # noqa: E402
import profanity_filter as pf  # noqa: E402


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setenv('COMPICK_COMMUNITY_DB', str(tmp_path / 'community.sqlite'))


def call(s, action, **f):
    return cs.handle({'token': 't-' + action, 'action': action, **f}, s)


@pytest.mark.parametrize('text', ['시발', '시 1 발', '씨.발', 'ㅅㅂ', '병신같네', '개 새 끼', 'FUCK you', '존나 별로'])
def test_catches_variants(text):
    assert pf.has_profanity(text)


@pytest.mark.parametrize('text', ['시발점에서 출발해요', '화면이 꺼져요', '껌을 씹다', '새끼손가락', '면접 후기 공유해요', ''])
def test_ordinary_words_pass(text):
    assert not pf.has_profanity(text)


def test_post_comment_and_nickname_are_blocked():
    s = {}
    assert call(s, 'signup', username='clean_user', password='abcd1234', nickname='깨끗해')['ok']
    bad = call(s, 'create_post', category='question', title='질문이요', body='이 회사 존나 별로', company='')
    assert not bad['ok'] and bad['error'] == pf.E_PROFANITY
    post = call(s, 'create_post', category='question', title='질문이요', body='면접 어땠나요', company='')['data']['post']
    bad = call(s, 'add_comment', post_id=post['id'], body='ㅅㅂ')
    assert not bad['ok'] and bad['error'] == pf.E_PROFANITY
    assert call(s, 'add_comment', post_id=post['id'], body='저도 궁금해요')['ok']
    assert not call({}, 'signup', username='bad_user', password='abcd1234', nickname='병신')['ok']


def test_duplicate_nickname_is_blocked_ignoring_case_and_spaces():
    # 2026-10-30 테스터 A: 같은 닉네임으로 가입하면 글쓴이가 똑같이 보였다
    assert call({}, 'signup', username='nick_one', password='abcd1234', nickname='콕이 팬')['ok']
    for nick in ('콕이 팬', '콕이팬', ' 콕이  팬 '):
        res = call({}, 'signup', username='nick_' + str(len(nick)), password='abcd1234', nickname=nick)
        assert not res['ok'] and res['error'] == cs.E_NICKNAME_TAKEN
    res = call({}, 'signup', username='nick_ok', password='abcd1234', nickname='COMPICK fan')
    assert res['ok']
    assert not call({}, 'signup', username='nick_ok2', password='abcd1234', nickname='compick FAN')['ok']


def test_nickname_with_tag_like_symbols_is_blocked():
    # 2026-10-30 QA BUG-14: 「<b>x</b>」 같은 닉네임이 가입되던 문제
    for i, nick in enumerate(('<b>x</b>', 'a&b팬', '"콕이"', "콕'이")):
        res = call({}, 'signup', username=f'tag_user{i}', password='abcd1234', nickname=nick)
        assert not res['ok'] and res['error'] == cs.E_NICKNAME_CHARS
    assert call({}, 'signup', username='tag_ok', password='abcd1234', nickname='콕이_팬 2')['ok']
