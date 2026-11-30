"""회원별 관심기업·비교함·중요도·출퇴근 설정 (community_service prefs_get / prefs_set). 실행: python -m pytest tests/test_user_prefs.py -q"""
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


def login_new(session, username='pref_user'):
    res = call(session, 'signup', username=username, password=PW, nickname=username[:12])
    assert res['ok'], res


def test_prefs_need_login():
    assert call({}, 'prefs_get')['error'] == cs.E_LOGIN_REQUIRED
    assert call({}, 'prefs_set', favorites=[])['error'] == cs.E_LOGIN_REQUIRED


def test_empty_prefs_for_new_member():
    s = {}
    login_new(s)
    data = call(s, 'prefs_get')['data']
    assert data == {'favorites': [], 'compare': [], 'importance': None, 'travel_mode': None, 'home_area': None}


def test_round_trip_and_replace():
    s = {}
    login_new(s)
    fav = [{'kind': 'general', 'code': '00634728'}, {'kind': 'finance', 'code': 'fb027'}]
    res = call(s, 'prefs_set', favorites=fav, compare=fav[:1],
               importance={'company': 4, 'employment': 3, 'pay': 5, 'commute': 2}, travel_mode='car')
    assert res['ok'], res
    data = call(s, 'prefs_get')['data']
    assert data['favorites'] == fav and data['compare'] == fav[:1]
    assert data['importance'] == {'company': 4, 'employment': 3, 'pay': 5, 'commute': 2} and data['travel_mode'] == 'car'
    # 보낸 항목만 통째로 바뀌고, 안 보낸 항목은 그대로
    call(s, 'prefs_set', favorites=[])
    data = call(s, 'prefs_get')['data']
    assert data['favorites'] == [] and data['compare'] == fav[:1] and data['importance']['pay'] == 5


def test_members_do_not_see_each_other():
    a, b = {}, {}
    login_new(a, 'member_a')
    login_new(b, 'member_b')
    call(a, 'prefs_set', favorites=[{'kind': 'general', 'code': '00634728'}])
    assert call(b, 'prefs_get')['data']['favorites'] == []


@pytest.mark.parametrize('fields', [
    {'favorites': [{'kind': 'stock', 'code': '00634728'}]},          # 모르는 분류
    {'favorites': [{'kind': 'general', 'code': "x'; drop"}]},        # 코드 형식
    {'favorites': 'general:00634728'},                                # 목록이 아님
    {'compare': [{'kind': 'general', 'code': 'a1'}] * 3},             # 비교함은 2곳까지
    {'importance': {'company': 0, 'employment': 0, 'pay': 0, 'commute': 0}},  # 모두 0이면 점수 불가
    {'importance': {'company': 6, 'employment': 1, 'pay': 1, 'commute': 1}},  # 0~5만
    {'importance': {'company': 1}},                                   # 네 기준이 다 있어야 함
    {'travel_mode': 'bike'},
])
def test_invalid_prefs_rejected_without_partial_write(fields):
    s = {}
    login_new(s)
    call(s, 'prefs_set', favorites=[{'kind': 'general', 'code': '00634728'}])
    res = call(s, 'prefs_set', **fields)
    assert not res['ok']
    assert call(s, 'prefs_get')['data']['favorites'] == [{'kind': 'general', 'code': '00634728'}]


def test_duplicates_collapse_and_limit():
    s = {}
    login_new(s)
    dup = [{'kind': 'general', 'code': '00634728'}] * 3
    assert call(s, 'prefs_set', favorites=dup)['ok']
    assert call(s, 'prefs_get')['data']['favorites'] == dup[:1]
    too_many = [{'kind': 'general', 'code': f'{i:08d}'} for i in range(cs.MAX_FAVORITES + 1)]
    assert not call(s, 'prefs_set', favorites=too_many)['ok']


def test_old_v1_file_is_migrated(temp_db):
    # 10/29 v4 패키지가 만든 v1 DB(회원·글만)에 설정 테이블이 붙는지
    call({}, 'list_posts', category='all', sort='latest', page=1)
    con = sqlite3.connect(temp_db)
    for t in ('user_favorites', 'user_compare', 'user_importance', 'user_commute'):
        con.execute(f'DROP TABLE IF EXISTS {t}')
    con.execute('PRAGMA user_version = 1')
    con.commit()
    con.close()
    s = {}
    login_new(s)
    assert call(s, 'prefs_set', favorites=[{'kind': 'general', 'code': '00634728'}])['ok']
    con = sqlite3.connect(temp_db)
    assert con.execute('PRAGMA user_version').fetchone()[0] == cs.SCHEMA_VERSION
    assert con.execute('SELECT count(*) FROM posts WHERE is_example=1').fetchone()[0] == 4   # 기존 글 보존
    con.close()


def test_member_rows_go_with_the_member(temp_db):
    s = {}
    login_new(s)
    call(s, 'prefs_set', favorites=[{'kind': 'general', 'code': '00634728'}], travel_mode='transit')
    con = sqlite3.connect(temp_db)
    con.execute('PRAGMA foreign_keys = ON')
    con.execute("DELETE FROM users WHERE username='pref_user'")
    con.commit()
    assert con.execute('SELECT count(*) FROM user_favorites').fetchone()[0] == 0
    assert con.execute('SELECT count(*) FROM user_commute').fetchone()[0] == 0
    con.close()
