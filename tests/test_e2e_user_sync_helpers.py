"""브라우저 동기화 검사의 DB 판정은 시험 중인 회원 한 명의 값만 읽어야 한다."""
import sqlite3

from e2e_user_sync import db_rows


def test_db_rows_isolates_member_when_other_members_have_different_preferences(tmp_path):
    path = tmp_path / 'community.sqlite'
    with sqlite3.connect(path) as con:
        con.executescript('''
            CREATE TABLE user_favorites(user_id INTEGER, kind TEXT, corp_code TEXT);
            CREATE TABLE user_compare(user_id INTEGER, kind TEXT, corp_code TEXT, slot INTEGER);
            CREATE TABLE user_importance(user_id INTEGER, criterion TEXT, weight INTEGER);
            INSERT INTO user_favorites VALUES(1,'general','00634728'),(2,'finance','fb183');
            INSERT INTO user_compare VALUES(1,'general','00634728',0),(2,'finance','fb183',0);
            INSERT INTO user_importance VALUES(1,'pay',1),(2,'pay',5);
        ''')
    assert db_rows(path, 1) == (['general:00634728'], ['general:00634728'], {'pay': 1})
    assert db_rows(path, 2) == (['finance:fb183'], ['finance:fb183'], {'pay': 5})
    assert db_rows(path, 999) == ([], [], {})
