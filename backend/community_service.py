"""COMPICK 로그인·커뮤니티 서버 쪽 처리 (기본은 표준 라이브러리 sqlite3, DATABASE_URL이 있으면 Postgres).

app.py가 프론트 컴포넌트에서 받은 server_request를 handle()로 넘기고,
결과를 server_response로 다시 컴포넌트에 돌려준다.

개인정보 원칙
- 비밀번호는 PBKDF2-SHA256(솔트 16바이트, 20만 회)로만 저장하고, 로그·응답에 비밀번호나 해시를 넣지 않는다.
- 출발지(home_area)는 주소·장소 이름을 받되 동·호수·층은 떼고 저장한다(2026-10-30).
- DB 위치: 환경변수 COMPICK_COMMUNITY_DB, 없으면 실행 데이터 폴더의 community.sqlite(runtime_paths). 지우려면 파일을 삭제한다.
  2026-11-03 Vercel 배포: 환경변수 DATABASE_URL(postgres://…)이 있으면 그 Postgres(Supabase)를 쓴다(db_adapter).
  스키마 버전은 PRAGMA user_version 대신 schema_meta 테이블에 두고, 처음 연결 때 v7까지 한 번에 만든다.
- 회원별 설정(스키마 v2, 2026-10-29): 관심기업, 비교함(2곳), 기준별 중요도(0~5), 출퇴근 이동수단.
  출발지 자체는 users.home_area(역·동 이름)만 쓴다. 좌표·상세 주소·경로는 저장하지 않는다.
- 알림(스키마 v4, 2026-10-29): 내 글에 댓글, 내 댓글에 답글이 달리면 notifications에 한 줄. 댓글과 같은 트랜잭션에서 만든다.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time

import db_adapter as db
from commute_cache import public_origin  # noqa: F401  (예전 규칙 호환용)
from commute_transport import origin_problem, search_text
from profanity_filter import E_PROFANITY, has_profanity

ROOT = Path(__file__).resolve().parents[1]  # 앱 루트 (backend/ 한 단계 위)
CATEGORIES = ('question', 'info', 'interview', 'study')
PAGE_SIZE = 6
ITERATIONS = 200_000
MAX_FAILURES = 5
LOCK_SECONDS = 30
SYSTEM_USERNAME = '__system__'   # 아이디 규칙(^[a-z0-9_]{4,20}$)상 가입·로그인이 불가능한 이름

E_LOGIN_REQUIRED = '로그인이 필요해요.'
E_BAD_LOGIN = '아이디 또는 비밀번호가 맞지 않아요.'
E_THROTTLED = '잠시 후 다시 시도해 주세요.'
E_HOME_AREA = '출발지는 주소나 장소 이름으로 입력해 주세요. (예: 서울 마포구 월드컵북로 396, 강남역)'
E_NO_POST = '글을 찾을 수 없어요.'
E_NO_COMMENT = '댓글을 찾을 수 없어요.'
E_FORBIDDEN = '내가 쓴 글이나 댓글만 지울 수 있어요.'
E_INTERNAL = '처리 중 문제가 생겼어요. 잠시 후 다시 시도해 주세요.'
E_RESUME = '로그인이 만료됐어요. 다시 로그인해 주세요.'
E_PREFS = '저장할 수 없는 설정이에요. 화면을 새로 고친 뒤 다시 시도해 주세요.'
SCHEMA_VERSION = 7
NOTIFICATION_LIMIT = 30
E_NO_NOTIFICATION = '알림을 찾을 수 없어요.'
E_NICKNAME_TAKEN = '이미 다른 회원이 쓰는 닉네임이에요. 다른 닉네임을 골라 주세요.'
E_NICKNAME_CHARS = '닉네임에는 < > & " \' 같은 기호를 쓸 수 없어요.'
# 2026-10-30 QA BUG-14: 화면에서는 글자로만 보이지만 태그처럼 보이는 닉네임은 사칭·혼란을 부른다.
_NICKNAME_BAD = re.compile(r'[<>&"\'`]')
REMEMBER_SECONDS = 30 * 24 * 3600   # 로그인 유지 30일
MAX_TOKENS_PER_USER = 10
_TOKEN = re.compile(r'^[A-Za-z0-9_-]{40,64}$')
MAX_FAVORITES = 200
PREF_KINDS = ('general', 'finance')
PREF_CRITERIA = ('company', 'employment', 'pay', 'commute')
TRAVEL_MODES = ('transit', 'car')
_CODE = re.compile(r'^[0-9A-Za-z]{2,12}$')

_USERNAME = re.compile(r'^[a-z0-9_]{4,20}$')

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    nickname TEXT NOT NULL,
    pw_salt TEXT NOT NULL,
    pw_hash TEXT NOT NULL,
    home_area TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    company TEXT,
    is_example INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    parent_id INTEGER REFERENCES comments(id) ON DELETE CASCADE,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS likes (
    post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    PRIMARY KEY (post_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_posts_created ON posts(created_at);
CREATE INDEX IF NOT EXISTS idx_comments_post ON comments(post_id);
"""

# 처음 DB를 만들 때만 넣는 예시 글. 통계·수치는 넣지 않는다.
EXAMPLE_POSTS = [
    ('question', '두 회사 공시를 비교할 때 어디부터 보세요?',
     '최종 합격한 두 곳 중 하나를 골라야 해요. 사업보고서를 처음 열어 보니 양이 너무 많네요. '
     '매출 추이, 부채비율, 직원 수 변화 중 어떤 걸 먼저 보는지 경험 공유 부탁드려요.', None),
    ('info', '출퇴근 시간은 평일 출근 시각 기준으로 다시 확인해 보세요',
     '지도 앱에서 한 번 찍어 본 시간만 믿었다가, 실제 출근 시간대에는 환승 대기가 길어서 놀랐어요. '
     '후보 회사가 두 곳이면 같은 출발지에서 같은 시각 기준으로 비교하는 걸 추천해요.', None),
    ('interview', '면접 전에 공시에서 확인하고 간 것들',
     '면접 전날 최근 사업보고서의 사업 내용과 주요 위험 요인을 읽고 갔어요. '
     '질문 받을 때 회사가 직접 밝힌 내용을 근거로 답할 수 있어서 도움이 됐습니다. 숫자는 외우기보다 흐름만 기억했어요.', None),
    ('study', '전자공시 같이 읽을 스터디원 구해요',
     '관심 기업 사업보고서를 매주 한 곳씩 읽고, 재무제표에서 궁금한 점을 서로 질문하는 스터디예요. '
     '온라인으로 진행하고, 금융권·제조업 지원자 모두 환영합니다.', None),
]


# ---------------------------------------------------------------- DB

def _db_path() -> Path:
    raw = os.environ.get('COMPICK_COMMUNITY_DB')
    if not raw:
        from runtime_paths import runtime_file
        return runtime_file('community.sqlite')   # 실행 데이터 폴더 runtime/ (2026-10-29)
    path = Path(raw)
    return path if path.is_absolute() else ROOT / path


def _now() -> str:
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def _connect():
    """sqlite3.Connection, 또는 DATABASE_URL이 있으면 같은 방식으로 쓰는 db_adapter.PgConnection."""
    url = db.postgres_url()
    if url is not None:
        return _connect_postgres(url)
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path), timeout=10)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys = ON')
    if con.execute('PRAGMA user_version').fetchone()[0] == 0:
        _initialize(con)
    if con.execute('PRAGMA user_version').fetchone()[0] < SCHEMA_VERSION:
        _migrate(con)
    return con


def _initialize(con: sqlite3.Connection) -> None:
    con.execute('BEGIN IMMEDIATE')
    try:
        # 다른 세션이 먼저 만들었을 수 있으니 잠금을 잡은 뒤 다시 확인
        if con.execute('PRAGMA user_version').fetchone()[0] == 0:
            for statement in SCHEMA.strip().split(';'):
                if statement.strip():
                    con.execute(statement)
            _seed(con)
            con.execute('PRAGMA user_version = 1')
        con.execute('COMMIT')
    except Exception:
        con.execute('ROLLBACK')
        raise


def _seed(con) -> None:
    """운영팀 시스템 계정과 예시 글. 스키마 v1을 처음 만들 때 한 번만(SQLite·Postgres 공통)."""
    now = _now()
    # 사용할 수 없는 비밀번호: 해시 자리에 16진수가 아닌 값을 둬서 어떤 입력과도 일치하지 않음
    cur = con.execute('INSERT INTO users (username, nickname, pw_salt, pw_hash, home_area, created_at) VALUES (?,?,?,?,?,?)',
                      (SYSTEM_USERNAME, 'COMPICK 운영팀', '', '!', None, now))
    system_id = cur.lastrowid
    for category, title, body, company in EXAMPLE_POSTS:
        con.execute('INSERT INTO posts (user_id, category, title, body, company, is_example, created_at) VALUES (?,?,?,?,?,1,?)',
                    (system_id, category, title, body, company, now))


# v1(회원·글) → v2(회원별 설정). 기존 행은 그대로 두고 테이블만 더한다.
SCHEMA_V2 = """
CREATE TABLE IF NOT EXISTS user_favorites (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('general', 'finance')),
    corp_code TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (user_id, kind, corp_code)
);
CREATE TABLE IF NOT EXISTS user_compare (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    slot INTEGER NOT NULL CHECK (slot IN (1, 2)),
    kind TEXT NOT NULL CHECK (kind IN ('general', 'finance')),
    corp_code TEXT NOT NULL,
    PRIMARY KEY (user_id, slot),
    UNIQUE (user_id, kind, corp_code)
);
CREATE TABLE IF NOT EXISTS user_importance (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    criterion TEXT NOT NULL CHECK (criterion IN ('company', 'employment', 'pay', 'commute')),
    weight INTEGER NOT NULL CHECK (weight BETWEEN 0 AND 5),
    updated_at TEXT NOT NULL,
    PRIMARY KEY (user_id, criterion)
);
CREATE TABLE IF NOT EXISTS user_commute (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    travel_mode TEXT NOT NULL CHECK (travel_mode IN ('transit', 'car')),
    updated_at TEXT NOT NULL
)
"""

# v2 → v3 (2026-10-29): 새로고침해도 로그인 유지. 브라우저에는 토큰, DB에는 그 SHA-256만 둔다.
SCHEMA_V3 = """
CREATE TABLE IF NOT EXISTS login_tokens (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    expires_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS login_tokens_user ON login_tokens(user_id)
"""

# v3 → v4 (2026-10-29): 댓글·답글 알림. 글·댓글·회원이 지워지면 알림도 함께 지워진다.
SCHEMA_V4 = """
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('comment', 'reply')),
    post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    comment_id INTEGER NOT NULL REFERENCES comments(id) ON DELETE CASCADE,
    actor_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    read_at TEXT
);
CREATE INDEX IF NOT EXISTS notifications_user ON notifications(user_id, id)
"""

# v4 → v5 (2026-10-29 규진 피드백): 댓글·대댓글 공감. 댓글이나 회원이 지워지면 공감도 함께 지워진다.
SCHEMA_V5 = """
CREATE TABLE IF NOT EXISTS comment_likes (
    comment_id INTEGER NOT NULL REFERENCES comments(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    PRIMARY KEY (comment_id, user_id)
)
"""


# v5 → v6: 문제별 마지막 답변. 같은 요청의 재전송은 중복 집계하지 않는다.
SCHEMA_V6 = """
CREATE TABLE IF NOT EXISTS user_quiz (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    question_key TEXT NOT NULL CHECK (length(question_key) BETWEEN 1 AND 160),
    correct INTEGER NOT NULL CHECK (correct IN (0, 1)),
    answered_at TEXT NOT NULL,
    PRIMARY KEY (user_id, question_key)
)
"""


# v6 → v7 (2026-11-03 승연: 비밀번호 찾기). 이메일·전화번호를 받지 않으므로 가입 때 한 번 보여 주는 복구 코드로 본인을 확인한다.
# DB에는 코드의 해시만 둔다. 회원이 지워지면 함께 지워진다
SCHEMA_V7 = """
CREATE TABLE IF NOT EXISTS user_recovery (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    code_salt TEXT NOT NULL,
    code_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
)
"""

MIGRATIONS = ((2, SCHEMA_V2), (3, SCHEMA_V3), (4, SCHEMA_V4), (5, SCHEMA_V5), (6, SCHEMA_V6), (7, SCHEMA_V7))


def _migrate(con: sqlite3.Connection) -> None:
    con.execute('BEGIN IMMEDIATE')
    try:
        version = con.execute('PRAGMA user_version').fetchone()[0]
        for target, schema in MIGRATIONS:
            if version < target:
                for statement in schema.strip().split(';'):
                    if statement.strip():
                        con.execute(statement)
                version = target
        con.execute(f'PRAGMA user_version = {SCHEMA_VERSION}')
        con.execute('COMMIT')
    except Exception:
        con.execute('ROLLBACK')
        raise


# ---------------------------------------------------------------- Postgres (2026-11-03 Vercel 배포)
# 스키마 문자열은 SQLite와 같은 것을 쓰고, Postgres에 없는 표현만 바꾼다(_pg_ddl).
# - INTEGER PRIMARY KEY AUTOINCREMENT → GENERATED BY DEFAULT AS IDENTITY
# - REAL(Postgres에서는 4바이트라 시각 초가 뭉개짐) → DOUBLE PRECISION
# - TEXT → TEXT COLLATE "C": 정렬·비교·LIKE 대소문자 처리를 SQLite(바이트 순서, ASCII만 대소문자 무시)와 같게
# - user_favorites에는 SQLite rowid(넣은 순서)를 대신할 rowid 열을 더한다
PG_LOCK_KEY = 0x434F4D5049434B   # 'COMPICK'. 스키마를 만드는 동안 다른 함수가 기다리게 하는 advisory lock 번호
PG_META = 'CREATE TABLE IF NOT EXISTS schema_meta (id INTEGER PRIMARY KEY CHECK (id = 1), version INTEGER NOT NULL)'
PG_EXTRA = {2: ('ALTER TABLE user_favorites ADD COLUMN IF NOT EXISTS rowid BIGINT GENERATED BY DEFAULT AS IDENTITY',)}
_pg_ready: set = set()   # 이 프로세스에서 스키마 확인을 마친 주소(서버리스 인스턴스마다 한 번만 확인)


def _pg_ddl(schema: str) -> list:
    sql = schema.replace('INTEGER PRIMARY KEY AUTOINCREMENT', 'INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY')
    sql = re.sub(r'\bREAL\b', 'DOUBLE PRECISION', sql)
    sql = re.sub(r'\bTEXT\b', 'TEXT COLLATE "C"', sql)
    return [s for s in sql.strip().split(';') if s.strip()]


def _pg_version(con) -> int:
    row = con.execute('SELECT version FROM schema_meta WHERE id=1').fetchone()
    return row['version'] if row else 0


def _pg_prepare(con) -> None:
    """잠금을 잡고 schema_meta를 확인해 v1(+예시 글)부터 SCHEMA_VERSION까지 한 트랜잭션에서 만든다."""
    try:
        db.advisory_xact_lock(con, PG_LOCK_KEY)   # 커밋·롤백 때 풀린다
        con.execute(PG_META)
        version = _pg_version(con)
        if version < SCHEMA_VERSION:
            if version == 0:
                for statement in _pg_ddl(SCHEMA):
                    con.execute(statement)
                _seed(con)
                version = 1
            for target, schema in MIGRATIONS:
                if version < target:
                    for statement in _pg_ddl(schema) + list(PG_EXTRA.get(target, ())):
                        con.execute(statement)
                    version = target
            con.execute('INSERT INTO schema_meta (id, version) VALUES (1, ?) '
                        'ON CONFLICT (id) DO UPDATE SET version=excluded.version', (version,))
            # Supabase는 public 스키마를 공개 REST API로도 내보낸다. RLS를 켜고 정책을 두지 않아 그 길로는 읽고 쓸 수 없게 한다
            # (이 서버가 접속하는 테이블 주인 계정은 RLS를 받지 않는다)
            for table in ['schema_meta'] + re.findall(r'CREATE TABLE IF NOT EXISTS (\w+)', SCHEMA + ''.join(s for _, s in MIGRATIONS)):
                con.execute(f'ALTER TABLE {table} ENABLE ROW LEVEL SECURITY')
        con.commit()
    except Exception:
        con.rollback()
        raise


def _connect_postgres(url: str):
    con = db.connect_postgres(url)
    if url not in _pg_ready:
        try:
            _pg_prepare(con)
        except Exception:
            con.close()
            raise
        _pg_ready.add(url)
    return con


# ---------------------------------------------------------------- 비밀번호·세션

def _hash(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, ITERATIONS).hex()


def _session_user_id(session):
    value = session.get('account_id')
    return value if isinstance(value, int) else None


def _account_dict(row):
    return {'id': row['id'], 'username': row['username'], 'nickname': row['nickname'], 'home_area': row['home_area']}


def account(session):
    """현재 로그인한 사용자 {id, username, nickname, home_area} 또는 None."""
    uid = _session_user_id(session)
    if uid is None:
        return None
    try:
        con = _connect()
        try:
            row = con.execute('SELECT id, username, nickname, home_area FROM users WHERE id=?', (uid,)).fetchone()
        finally:
            con.close()
    except db.Error:
        return None
    if row is None or row['username'] == SYSTEM_USERNAME:
        session.pop('account_id', None)
        return None
    return _account_dict(row)


# ---------------------------------------------------------------- 입력 검사

class _Fail(Exception):
    pass


def _text(request, field, lo, hi, message, required=True):
    value = request.get(field)
    if value is None:
        value = ''
    if not isinstance(value, str):
        raise _Fail(message)
    value = value.strip()
    if not value and not required:
        return None
    if not (lo <= len(value) <= hi):
        raise _Fail(message)
    return value


def _home_area(value):
    if value is None:
        return None
    if not isinstance(value, str):
        raise _Fail(E_HOME_AREA)
    value = value.strip()
    if not value:
        return None
    # 2026-10-30 승연: 상세 주소도 받는다. 동·호수·층은 떼고 건물 주소까지만 저장한다(개인정보 최소화).
    value = search_text(value)
    if len(value) > 60 or origin_problem(value):
        raise _Fail(E_HOME_AREA)
    return value


def _password(value):
    if not isinstance(value, str) or not (8 <= len(value) <= 64) \
            or not re.search(r'[A-Za-z]', value) or not re.search(r'\d', value):
        raise _Fail('비밀번호는 영문과 숫자를 섞어 8~64자로 입력해 주세요.')
    return value


def _int(value, message):
    if isinstance(value, bool):
        raise _Fail(message)
    try:
        return int(value)
    except (TypeError, ValueError):
        raise _Fail(message)


def _require_login(con, session):
    uid = _session_user_id(session)
    if uid is None:
        raise _Fail(E_LOGIN_REQUIRED)
    row = con.execute('SELECT id FROM users WHERE id=? AND username<>?', (uid, SYSTEM_USERNAME)).fetchone()
    if row is None:
        session.pop('account_id', None)
        raise _Fail(E_LOGIN_REQUIRED)
    return uid


# ---------------------------------------------------------------- 조회 도우미

_POST_SELECT = """
SELECT p.id, p.category, p.title, p.body, p.company, p.is_example, p.created_at, p.user_id,
       u.nickname AS author,
       (SELECT COUNT(*) FROM likes l WHERE l.post_id = p.id) AS likes,
       (SELECT COUNT(*) FROM likes l WHERE l.post_id = p.id AND l.user_id = ?) AS liked,
       (SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS comments
FROM posts p JOIN users u ON u.id = p.user_id
"""


def _summary(row, uid):
    preview = re.sub(r'\s*[\r\n]+\s*', ' ', row['body'])[:80]
    return {
        'id': row['id'], 'category': row['category'], 'title': row['title'], 'preview': preview,
        'company': row['company'], 'author': row['author'], 'own': uid is not None and row['user_id'] == uid,
        'is_example': bool(row['is_example']), 'created_at': row['created_at'][:16],
        'likes': row['likes'], 'liked': bool(row['liked']), 'comments': row['comments'],
    }


def _full(row, uid):
    data = _summary(row, uid)
    data['body'] = row['body']
    return data


def _load_post(con, post_id, uid):
    row = con.execute(_POST_SELECT + ' WHERE p.id = ?', (uid if uid is not None else -1, post_id)).fetchone()
    if row is None:
        raise _Fail(E_NO_POST)
    return row


def _post_detail(con, post_id, uid):
    post = _full(_load_post(con, post_id, uid), uid)
    rows = con.execute('SELECT c.id, c.post_id, c.parent_id, c.user_id, c.body, c.created_at, u.nickname AS author, '
                       '(SELECT COUNT(*) FROM comment_likes l WHERE l.comment_id = c.id) AS likes, '
                       'EXISTS(SELECT 1 FROM comment_likes l WHERE l.comment_id = c.id AND l.user_id = ?) AS liked '
                       'FROM comments c JOIN users u ON u.id = c.user_id WHERE c.post_id = ? ORDER BY c.created_at, c.id',
                       (uid if uid is not None else -1, post_id)).fetchall()
    comments = [{'id': r['id'], 'post_id': r['post_id'], 'parent_id': r['parent_id'], 'author': r['author'],
                 'own': uid is not None and r['user_id'] == uid, 'body': r['body'], 'created_at': r['created_at'][:16],
                 'likes': r['likes'], 'liked': bool(r['liked'])}
                for r in rows]
    return {'post': post, 'comments': comments}


# ---------------------------------------------------------------- 동작

def _nickname_key(nickname):
    return re.sub(r'\s+', '', nickname or '').casefold()


def _signup(con, request, session):
    username = request.get('username')
    if not isinstance(username, str) or not _USERNAME.match(username):
        raise _Fail('아이디는 영문 소문자, 숫자, 밑줄(_)로 4~20자로 입력해 주세요.')
    password = _password(request.get('password'))
    nickname = _text(request, 'nickname', 2, 12, '닉네임은 2~12자로 입력해 주세요.')
    if _NICKNAME_BAD.search(nickname):
        raise _Fail(E_NICKNAME_CHARS)
    if has_profanity(nickname):
        raise _Fail('닉네임에 욕설이나 비하 표현은 쓸 수 없어요.')
    home_area = _home_area(request.get('home_area'))
    if con.execute('SELECT 1 FROM users WHERE username=?', (username,)).fetchone():
        raise _Fail('이미 사용 중인 아이디예요.')
    # 2026-10-30 테스터 피드백: 같은 닉네임이면 글쓴이가 똑같이 보여 사칭할 수 있다. 공백·대소문자를 무시하고 막는다.
    # 이미 같은 닉네임인 기존 회원은 바꾸지 않는다(새 가입만 검사).
    if _nickname_key(nickname) in {_nickname_key(r[0]) for r in con.execute('SELECT nickname FROM users')}:
        raise _Fail(E_NICKNAME_TAKEN)
    salt = secrets.token_bytes(16)
    try:
        cur = con.execute('INSERT INTO users (username, nickname, pw_salt, pw_hash, home_area, created_at) VALUES (?,?,?,?,?,?)',
                          (username, nickname, salt.hex(), _hash(password, salt), home_area, _now()))
    except db.IntegrityError:
        raise _Fail('이미 사용 중인 아이디예요.')
    code = _issue_recovery(con, cur.lastrowid)   # 비밀번호 찾기용. 원문은 이번 응답에만
    con.commit()
    session['account_id'] = cur.lastrowid
    _reset_failures(session)
    return {'id': cur.lastrowid, 'username': username, 'nickname': nickname, 'home_area': home_area,
            'remember': _issue_token(con, cur.lastrowid), 'recovery_code': code}


def _token_hash(token):
    return hashlib.sha256(token.encode('ascii')).hexdigest()


def _issue_token(con, uid):
    """이 기기용 로그인 유지 토큰. 오래된 것부터 지워 회원당 MAX_TOKENS_PER_USER개까지 둔다."""
    token = secrets.token_urlsafe(32)
    now = time.time()
    con.execute('DELETE FROM login_tokens WHERE expires_at < ?', (now,))
    con.execute('INSERT INTO login_tokens (token_hash, user_id, created_at, expires_at) VALUES (?,?,?,?)',
                (_token_hash(token), uid, _now(), now + REMEMBER_SECONDS))
    con.execute('DELETE FROM login_tokens WHERE user_id=? AND token_hash NOT IN '
                '(SELECT token_hash FROM login_tokens WHERE user_id=? ORDER BY expires_at DESC LIMIT ?)', (uid, uid, MAX_TOKENS_PER_USER))
    con.commit()
    return token


def _resume(con, request, session):
    token = request.get('remember')
    if not isinstance(token, str) or not _TOKEN.match(token):
        raise _Fail(E_RESUME)
    now = time.time()
    row = con.execute('SELECT u.id, u.username, u.nickname, u.home_area, t.expires_at FROM login_tokens t JOIN users u ON u.id=t.user_id '
                      'WHERE t.token_hash=?', (_token_hash(token),)).fetchone()
    if row is None or row['username'] == SYSTEM_USERNAME:
        raise _Fail(E_RESUME)
    if row['expires_at'] < now:
        con.execute('DELETE FROM login_tokens WHERE token_hash=?', (_token_hash(token),))
        con.commit()
        raise _Fail(E_RESUME)
    session['account_id'] = row['id']
    _reset_failures(session)
    return _account_dict(row)


def _reset_failures(session):
    session['community_login_failures'] = 0
    session['community_login_locked_until'] = 0.0


def _login(con, request, session):
    now = time.time()
    locked_until = session.get('community_login_locked_until') or 0.0
    if now < locked_until:
        raise _Fail(E_THROTTLED)
    if locked_until:
        _reset_failures(session)   # 잠금이 풀리면 다시 5번 기회
    username, password = request.get('username'), request.get('password')
    row = None
    if isinstance(username, str) and isinstance(password, str) and username != SYSTEM_USERNAME:
        row = con.execute('SELECT id, username, nickname, home_area, pw_salt, pw_hash FROM users WHERE username=?',
                          (username.strip(),)).fetchone()
    ok = False
    if row is None:
        _hash(password if isinstance(password, str) else '', b'\0' * 16)   # 없는 아이디도 같은 시간이 걸리게
    else:
        try:
            salt = bytes.fromhex(row['pw_salt'])
            ok = bool(salt) and hmac.compare_digest(_hash(password, salt), row['pw_hash'])
        except ValueError:
            ok = False
    if not ok:
        failures = (session.get('community_login_failures') or 0) + 1
        session['community_login_failures'] = failures
        if failures >= MAX_FAILURES:
            session['community_login_locked_until'] = now + LOCK_SECONDS
        raise _Fail(E_BAD_LOGIN)
    _reset_failures(session)
    session['account_id'] = row['id']
    return {**_account_dict(row), 'remember': _issue_token(con, row['id'])}


def _logout(con, request, session):
    token = request.get('remember')
    if isinstance(token, str) and _TOKEN.match(token):
        con.execute('DELETE FROM login_tokens WHERE token_hash=?', (_token_hash(token),))
        con.commit()
    session.pop('account_id', None)
    return None


def _update_home(con, request, session):
    uid = _require_login(con, session)
    home_area = _home_area(request.get('home_area'))
    con.execute('UPDATE users SET home_area=? WHERE id=?', (home_area, uid))
    con.commit()
    return _account_dict(con.execute('SELECT id, username, nickname, home_area FROM users WHERE id=?', (uid,)).fetchone())


def _list_posts(con, request, session):
    uid = _session_user_id(session)
    category = request.get('category') or 'all'
    if category != 'all' and category not in CATEGORIES:
        raise _Fail('알 수 없는 게시판이에요.')
    sort = request.get('sort') or 'latest'
    if sort not in ('latest', 'likes'):
        raise _Fail('알 수 없는 정렬 방식이에요.')
    try:
        page = max(1, int(request.get('page') or 1))
    except (TypeError, ValueError):
        page = 1
    query = request.get('query')
    query = query.strip()[:60] if isinstance(query, str) else ''

    where, params = [], []
    if category != 'all':
        where.append('p.category = ?')
        params.append(category)
    if query:
        pattern = '%' + query.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
        where.append("(p.title LIKE ? ESCAPE '\\' OR p.body LIKE ? ESCAPE '\\' OR IFNULL(p.company,'') LIKE ? ESCAPE '\\')")
        params += [pattern, pattern, pattern]
    clause = (' WHERE ' + ' AND '.join(where)) if where else ''
    total = con.execute('SELECT COUNT(*) FROM posts p' + clause, params).fetchone()[0]
    last_page = max(1, -(-total // PAGE_SIZE))
    page = min(page, last_page)
    order = ' ORDER BY likes DESC, p.created_at DESC, p.id DESC' if sort == 'likes' else ' ORDER BY p.created_at DESC, p.id DESC'
    rows = con.execute(_POST_SELECT + clause + order + ' LIMIT ? OFFSET ?',
                       [uid if uid is not None else -1] + params + [PAGE_SIZE, (page - 1) * PAGE_SIZE]).fetchall()
    return {'posts': [_summary(r, uid) for r in rows], 'total': total, 'page': page, 'page_size': PAGE_SIZE}


def _get_post(con, request, session):
    post_id = _int(request.get('post_id'), E_NO_POST)
    return _post_detail(con, post_id, _session_user_id(session))


def _create_post(con, request, session):
    uid = _require_login(con, session)
    category = request.get('category')
    if category not in CATEGORIES:
        raise _Fail('게시판을 골라 주세요.')
    title = _text(request, 'title', 2, 60, '제목은 2~60자로 입력해 주세요.')
    body = _text(request, 'body', 2, 3000, '내용은 2~3000자로 입력해 주세요.')
    company = _text(request, 'company', 1, 30, '회사 이름은 30자 이내로 입력해 주세요.', required=False)
    if has_profanity(title, body):
        raise _Fail(E_PROFANITY)
    cur = con.execute('INSERT INTO posts (user_id, category, title, body, company, is_example, created_at) VALUES (?,?,?,?,?,0,?)',
                      (uid, category, title, body, company, _now()))
    con.commit()
    return {'post': _full(_load_post(con, cur.lastrowid, uid), uid)}


def _delete_post(con, request, session):
    uid = _require_login(con, session)
    post_id = _int(request.get('post_id'), E_NO_POST)
    row = con.execute('SELECT user_id FROM posts WHERE id=?', (post_id,)).fetchone()
    if row is None:
        raise _Fail(E_NO_POST)
    if row['user_id'] != uid:
        raise _Fail(E_FORBIDDEN)
    con.execute('DELETE FROM posts WHERE id=?', (post_id,))
    con.commit()
    return None


def _add_comment(con, request, session):
    uid = _require_login(con, session)
    post_id = _int(request.get('post_id'), E_NO_POST)
    if con.execute('SELECT 1 FROM posts WHERE id=?', (post_id,)).fetchone() is None:
        raise _Fail(E_NO_POST)
    body = _text(request, 'body', 1, 1000, '댓글은 1~1000자로 입력해 주세요.')
    if has_profanity(body):
        raise _Fail(E_PROFANITY)
    parent_id = request.get('parent_id')
    if parent_id is not None and parent_id != '':
        parent_id = _int(parent_id, E_NO_COMMENT)
        parent = con.execute('SELECT id, post_id, parent_id, user_id FROM comments WHERE id=?', (parent_id,)).fetchone()
        if parent is None or parent['post_id'] != post_id:
            raise _Fail(E_NO_COMMENT)
        parent_id = parent['parent_id'] or parent['id']   # 답글은 한 단계까지만
    else:
        parent, parent_id = None, None
    now = _now()
    try:
        cur = con.execute('INSERT INTO comments (post_id, user_id, parent_id, body, created_at) VALUES (?,?,?,?,?)',
                          (post_id, uid, parent_id, body, now))
        _notify(con, post_id, cur.lastrowid, uid, parent['user_id'] if parent is not None else None, now)
        con.commit()
    except db.Error:
        con.rollback()
        raise
    return _post_detail(con, post_id, uid)


def _notify(con, post_id, comment_id, actor_id, parent_author, now):
    """답글이면 원 댓글 작성자에게 'reply', 글 작성자에게 'comment'. 나 자신·운영팀 계정·중복은 건너뛴다."""
    author = con.execute('SELECT p.user_id, u.username FROM posts p JOIN users u ON u.id=p.user_id WHERE p.id=?',
                         (post_id,)).fetchone()
    targets = []
    if parent_author is not None:
        targets.append((parent_author, 'reply'))
    if author['username'] != SYSTEM_USERNAME:
        targets.append((author['user_id'], 'comment'))
    seen = {actor_id}
    for user_id, kind in targets:
        if user_id in seen:
            continue
        seen.add(user_id)
        con.execute('INSERT INTO notifications (user_id, kind, post_id, comment_id, actor_id, created_at) VALUES (?,?,?,?,?,?)',
                    (user_id, kind, post_id, comment_id, actor_id, now))


def _delete_comment(con, request, session):
    uid = _require_login(con, session)
    comment_id = _int(request.get('comment_id'), E_NO_COMMENT)
    row = con.execute('SELECT post_id, user_id FROM comments WHERE id=?', (comment_id,)).fetchone()
    if row is None:
        raise _Fail(E_NO_COMMENT)
    if row['user_id'] != uid:
        raise _Fail(E_FORBIDDEN)
    con.execute('DELETE FROM comments WHERE id=? OR parent_id=?', (comment_id, comment_id))
    con.commit()
    return _post_detail(con, row['post_id'], uid)


def _toggle_like(con, request, session):
    uid = _require_login(con, session)
    post_id = _int(request.get('post_id'), E_NO_POST)
    if con.execute('SELECT 1 FROM posts WHERE id=?', (post_id,)).fetchone() is None:
        raise _Fail(E_NO_POST)
    if con.execute('DELETE FROM likes WHERE post_id=? AND user_id=?', (post_id, uid)).rowcount:
        liked = False
    else:
        con.execute('INSERT INTO likes (post_id, user_id) VALUES (?,?)', (post_id, uid))
        liked = True
    con.commit()
    likes = con.execute('SELECT COUNT(*) FROM likes WHERE post_id=?', (post_id,)).fetchone()[0]
    return {'post_id': post_id, 'likes': likes, 'liked': liked}


def _toggle_comment_like(con, request, session):
    uid = _require_login(con, session)
    comment_id = _int(request.get('comment_id'), E_NO_COMMENT)
    if con.execute('SELECT 1 FROM comments WHERE id=?', (comment_id,)).fetchone() is None:
        raise _Fail(E_NO_COMMENT)
    if con.execute('DELETE FROM comment_likes WHERE comment_id=? AND user_id=?', (comment_id, uid)).rowcount:
        liked = False
    else:
        con.execute('INSERT INTO comment_likes (comment_id, user_id) VALUES (?,?)', (comment_id, uid))
        liked = True
    con.commit()
    likes = con.execute('SELECT COUNT(*) FROM comment_likes WHERE comment_id=?', (comment_id,)).fetchone()[0]
    return {'comment_id': comment_id, 'likes': likes, 'liked': liked}


# ---------------------------------------------------------------- 회원별 설정 (스키마 v2)

def _company_list(value, limit):
    if not isinstance(value, list) or len(value) > limit:
        raise _Fail(E_PREFS)
    out, seen = [], set()
    for item in value:
        if not isinstance(item, dict) or item.get('kind') not in PREF_KINDS \
                or not isinstance(item.get('code'), str) or not _CODE.match(item['code']):
            raise _Fail(E_PREFS)
        key = (item['kind'], item['code'])
        if key not in seen:
            seen.add(key)
            out.append({'kind': key[0], 'code': key[1]})
    return out


def _importance(value):
    if not isinstance(value, dict) or set(value) != set(PREF_CRITERIA):
        raise _Fail(E_PREFS)
    out = {}
    for c in PREF_CRITERIA:
        w = value[c]
        if isinstance(w, bool) or not isinstance(w, int) or not 0 <= w <= 5:
            raise _Fail(E_PREFS)
        out[c] = w
    if not any(out.values()):
        raise _Fail(E_PREFS)
    return out


def _prefs(con, uid):
    fav = [{'kind': r['kind'], 'code': r['corp_code']} for r in
           con.execute('SELECT kind, corp_code FROM user_favorites WHERE user_id=? ORDER BY created_at, rowid', (uid,))]
    cmp_ = [{'kind': r['kind'], 'code': r['corp_code']} for r in
            con.execute('SELECT kind, corp_code FROM user_compare WHERE user_id=? ORDER BY slot', (uid,))]
    imp = {r['criterion']: r['weight'] for r in con.execute('SELECT criterion, weight FROM user_importance WHERE user_id=?', (uid,))}
    mode = con.execute('SELECT travel_mode FROM user_commute WHERE user_id=?', (uid,)).fetchone()
    home = con.execute('SELECT home_area FROM users WHERE id=?', (uid,)).fetchone()
    return {'favorites': fav, 'compare': cmp_, 'importance': imp if len(imp) == len(PREF_CRITERIA) else None,
            'travel_mode': mode['travel_mode'] if mode else None, 'home_area': home['home_area'] if home else None}


def _prefs_get(con, request, session):
    return _prefs(con, _require_login(con, session))


def _prefs_set(con, request, session):
    """보낸 항목만 통째로 바꾼다. 하나라도 틀리면 아무것도 쓰지 않는다."""
    uid = _require_login(con, session)
    fav = _company_list(request['favorites'], MAX_FAVORITES) if 'favorites' in request else None
    cmp_ = _company_list(request['compare'], 2) if 'compare' in request else None
    imp = _importance(request['importance']) if 'importance' in request else None
    mode = request.get('travel_mode') if 'travel_mode' in request else None
    if 'travel_mode' in request and mode not in TRAVEL_MODES:
        raise _Fail(E_PREFS)
    now = _now()
    with con:
        if fav is not None:
            con.execute('DELETE FROM user_favorites WHERE user_id=?', (uid,))
            con.executemany('INSERT INTO user_favorites (user_id, kind, corp_code, created_at) VALUES (?,?,?,?)',
                            [(uid, f['kind'], f['code'], now) for f in fav])
        if cmp_ is not None:
            con.execute('DELETE FROM user_compare WHERE user_id=?', (uid,))
            con.executemany('INSERT INTO user_compare (user_id, slot, kind, corp_code) VALUES (?,?,?,?)',
                            [(uid, i + 1, c['kind'], c['code']) for i, c in enumerate(cmp_)])
        if imp is not None:
            con.executemany('INSERT INTO user_importance (user_id, criterion, weight, updated_at) VALUES (?,?,?,?) '
                            'ON CONFLICT(user_id, criterion) DO UPDATE SET weight=excluded.weight, updated_at=excluded.updated_at',
                            [(uid, c, w, now) for c, w in imp.items()])
        if mode is not None:
            con.execute('INSERT INTO user_commute (user_id, travel_mode, updated_at) VALUES (?,?,?) '
                        'ON CONFLICT(user_id) DO UPDATE SET travel_mode=excluded.travel_mode, updated_at=excluded.updated_at',
                        (uid, mode, now))
    return _prefs(con, uid)


# ---------------------------------------------------------------- 알림 (스키마 v4)

def _notifications(con, uid):
    rows = con.execute('SELECT n.id, n.kind, n.post_id, n.comment_id, n.created_at, n.read_at, '
                       'u.nickname AS actor, p.title AS post_title '
                       'FROM notifications n JOIN users u ON u.id=n.actor_id JOIN posts p ON p.id=n.post_id '
                       'WHERE n.user_id=? ORDER BY n.id DESC LIMIT ?', (uid, NOTIFICATION_LIMIT)).fetchall()
    unread = con.execute('SELECT COUNT(*) FROM notifications WHERE user_id=? AND read_at IS NULL', (uid,)).fetchone()[0]
    items = [{'id': r['id'], 'kind': r['kind'], 'post_id': r['post_id'], 'comment_id': r['comment_id'],
              'actor': r['actor'], 'post_title': r['post_title'], 'created_at': r['created_at'][:16],
              'read': r['read_at'] is not None} for r in rows]
    return {'items': items, 'unread': unread}


def _notifications_list(con, request, session):
    return _notifications(con, _require_login(con, session))


def _notifications_read(con, request, session):
    """{id: 알림 번호} 하나 또는 {all: true} 전부를 읽음으로. 내 알림만 바꾼다."""
    uid = _require_login(con, session)
    if request.get('all') is True:
        con.execute('UPDATE notifications SET read_at=? WHERE user_id=? AND read_at IS NULL', (_now(), uid))
    else:
        if request.get('id') is None:
            raise _Fail(E_NO_NOTIFICATION)
        note_id = _int(request.get('id'), E_NO_NOTIFICATION)
        if con.execute('SELECT 1 FROM notifications WHERE id=? AND user_id=?', (note_id, uid)).fetchone() is None:
            raise _Fail(E_NO_NOTIFICATION)
        con.execute('UPDATE notifications SET read_at=? WHERE id=? AND user_id=? AND read_at IS NULL', (_now(), note_id, uid))
    con.commit()
    return _notifications(con, uid)


QUIZ_TEMPLATE_IDS = frozenset(
    [f'meaning-{i}' for i in range(18)] +
    [f'compare-{i}' for i in range(7)] +
    [f'calc-{i}' for i in range(5)]
)


# 2026-10-31: 문제 은행(tools/build_quiz_bank.py가 만든 frontend/quiz-bank.json)의 키도 받는다.
# 형식만 보지 않고 은행에 실제로 있는 키인지 확인한다. 은행 파일이 바뀌면 다시 읽는다.
QUIZ_BANK = Path(__file__).resolve().parents[1] / 'frontend' / 'quiz-bank.json'
_quiz_bank_cache: tuple[float, frozenset] = (-1.0, frozenset())


def _quiz_bank_keys() -> frozenset:
    global _quiz_bank_cache
    try:
        mtime = QUIZ_BANK.stat().st_mtime
        if mtime != _quiz_bank_cache[0]:
            data = json.loads(QUIZ_BANK.read_text(encoding='utf-8'))
            _quiz_bank_cache = (mtime, frozenset(q['key'] for q in data.get('questions', []) if isinstance(q.get('key'), str)))
    except (OSError, ValueError, TypeError, KeyError):
        return frozenset()
    return _quiz_bank_cache[1]


def _quiz_progress(con, request, session):
    uid = _require_login(con, session)
    if 'expected_user_id' in request and (type(request['expected_user_id']) is not int or request['expected_user_id'] != uid):
        raise _Fail('로그인 계정이 바뀌었어요. 교실을 다시 열어 주세요.')
    rows = con.execute('SELECT question_key, correct, answered_at FROM user_quiz '
                       'WHERE user_id=? ORDER BY answered_at DESC, question_key', (uid,)).fetchall()
    answers = [dict(row, correct=bool(row['correct'])) for row in rows]
    return {'answered': len(answers), 'correct': sum(a['correct'] for a in answers), 'answers': answers}


def _quiz_save(con, request, session):
    uid = _require_login(con, session)
    if 'expected_user_id' in request and (type(request['expected_user_id']) is not int or request['expected_user_id'] != uid):
        raise _Fail('로그인 계정이 바뀌었어요. 교실을 다시 열어 주세요.')
    key, correct = request.get('question_key'), request.get('correct')
    if type(correct) is not bool or not isinstance(key, str) or len(key) > 160:
        raise _Fail('퀴즈 답변 형식을 확인해 주세요.')
    if key not in _quiz_bank_keys():
        match = re.fullmatch(r'kq1:([a-z]+-\d+):(general|finance):([A-Za-z0-9_-]{1,32}):(20\d{2})(?::([A-Za-z0-9_-]{1,32}))?', key)
        if not match or match[1] not in QUIZ_TEMPLATE_IDS:
            raise _Fail('퀴즈 답변 형식을 확인해 주세요.')
        if match[1].startswith('compare-') != (match[5] is not None) or match[3] == match[5]:
            raise _Fail('퀴즈 문제 키를 확인해 주세요.')
    # 2026-11-03 승연: 한 번 맞힌 문제는 나중에 틀려도 맞힌 문제로 계속 센다(화면 안내 '정답 수는 누적돼요'와 맞춤). 같은 문제는 여전히 한 번만 센다
    con.execute('INSERT INTO user_quiz (user_id, question_key, correct, answered_at) VALUES (?,?,?,?) '
                'ON CONFLICT(user_id, question_key) DO UPDATE SET correct=MAX(user_quiz.correct, excluded.correct), answered_at=excluded.answered_at',
                (uid, key, int(correct), _now()))
    con.commit()
    return _quiz_progress(con, request, session)


# ---------------------------------------------------------------- 복구 코드·비밀번호 찾기·바꾸기 (2026-11-03)
# 헷갈리는 글자(0·O·1·I·L)를 뺀 31자 중 16자(약 79비트). 'ABCD-EFGH-JKMN-PQRS'처럼 4자씩 끊어 보여 준다
RECOVERY_ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'
RECOVERY_LENGTH = 16
E_BAD_RECOVERY = '아이디 또는 복구 코드가 맞지 않아요.'
E_BAD_CURRENT = '지금 비밀번호가 맞지 않아요.'


def _new_recovery_code():
    raw = ''.join(secrets.choice(RECOVERY_ALPHABET) for _ in range(RECOVERY_LENGTH))
    return '-'.join(raw[i:i + 4] for i in range(0, RECOVERY_LENGTH, 4))


def _recovery_key(code):
    return re.sub(r'[^0-9A-Z]', '', code.upper()) if isinstance(code, str) else ''


def _issue_recovery(con, uid):
    """새 복구 코드를 만들어 해시만 저장하고, 코드 원문은 이번 응답에만 돌려준다(예전 코드는 못 쓰게 된다)."""
    code = _new_recovery_code()
    salt = secrets.token_bytes(16)
    con.execute('INSERT INTO user_recovery (user_id, code_salt, code_hash, created_at) VALUES (?,?,?,?) '
                'ON CONFLICT(user_id) DO UPDATE SET code_salt=excluded.code_salt, code_hash=excluded.code_hash, created_at=excluded.created_at',
                (uid, salt.hex(), _hash(_recovery_key(code), salt), _now()))
    return code


def _check_password(con, uid, password):
    row = con.execute('SELECT pw_salt, pw_hash FROM users WHERE id=?', (uid,)).fetchone()
    try:
        return bool(row and row['pw_salt']) and isinstance(password, str) and \
            hmac.compare_digest(_hash(password, bytes.fromhex(row['pw_salt'])), row['pw_hash'])
    except ValueError:
        return False


def _set_password(con, uid, password):
    salt = secrets.token_bytes(16)
    con.execute('UPDATE users SET pw_salt=?, pw_hash=? WHERE id=?', (salt.hex(), _hash(password, salt), uid))
    # 다른 기기의 로그인 유지는 모두 끊는다(비밀번호를 잃었거나 바꾼 뒤에는 예전 기기를 믿지 않는다)
    con.execute('DELETE FROM login_tokens WHERE user_id=?', (uid,))


def _reset_password(con, request, session):
    """아이디 + 복구 코드로 새 비밀번호를 정한다. 성공하면 이 기기에서 로그인하고, 쓴 복구 코드 대신 새 코드를 준다."""
    now = time.time()
    locked_until = session.get('community_login_locked_until') or 0.0
    if now < locked_until:
        raise _Fail(E_THROTTLED)
    if locked_until:
        _reset_failures(session)
    password = _password(request.get('new_password'))
    username, key = request.get('username'), _recovery_key(request.get('recovery_code'))
    row = None
    if isinstance(username, str) and username.strip() != SYSTEM_USERNAME and len(key) == RECOVERY_LENGTH:
        row = con.execute('SELECT u.id, u.username, u.nickname, u.home_area, r.code_salt, r.code_hash FROM users u '
                          'JOIN user_recovery r ON r.user_id=u.id WHERE u.username=?', (username.strip(),)).fetchone()
    ok = False
    if row is None:
        _hash(key, b'\0' * 16)   # 없는 아이디·코드도 같은 시간이 걸리게
    else:
        try:
            ok = hmac.compare_digest(_hash(key, bytes.fromhex(row['code_salt'])), row['code_hash'])
        except ValueError:
            ok = False
    if not ok:
        failures = (session.get('community_login_failures') or 0) + 1
        session['community_login_failures'] = failures
        if failures >= MAX_FAILURES:
            session['community_login_locked_until'] = now + LOCK_SECONDS
        raise _Fail(E_BAD_RECOVERY)
    _set_password(con, row['id'], password)
    code = _issue_recovery(con, row['id'])
    con.commit()
    _reset_failures(session)
    session['account_id'] = row['id']
    return {**_account_dict(row), 'remember': _issue_token(con, row['id']), 'recovery_code': code}


def _change_password(con, request, session):
    """로그인한 회원이 지금 비밀번호를 확인한 뒤 새 비밀번호로 바꾼다. 이 기기는 로그인을 유지한다."""
    uid = _require_login(con, session)
    if not _check_password(con, uid, request.get('current_password')):
        raise _Fail(E_BAD_CURRENT)
    _set_password(con, uid, _password(request.get('new_password')))
    con.commit()
    return {'remember': _issue_token(con, uid)}


def _new_recovery(con, request, session):
    """로그인한 회원이 지금 비밀번호를 확인한 뒤 새 복구 코드를 받는다(가입 때 코드를 못 받은 기존 회원도 여기서 받는다)."""
    uid = _require_login(con, session)
    if not _check_password(con, uid, request.get('current_password')):
        raise _Fail(E_BAD_CURRENT)
    code = _issue_recovery(con, uid)
    con.commit()
    return {'recovery_code': code}


def _recovery_status(con, request, session):
    uid = _require_login(con, session)
    row = con.execute('SELECT created_at FROM user_recovery WHERE user_id=?', (uid,)).fetchone()
    return {'has_code': row is not None, 'created_at': row['created_at'] if row else None}

ACTIONS = {
    'signup': _signup, 'login': _login, 'logout': _logout, 'resume': _resume, 'update_home': _update_home,
    'list_posts': _list_posts, 'get_post': _get_post, 'create_post': _create_post, 'delete_post': _delete_post,
    'add_comment': _add_comment, 'delete_comment': _delete_comment, 'toggle_like': _toggle_like, 'toggle_comment_like': _toggle_comment_like,
    'prefs_get': _prefs_get, 'prefs_set': _prefs_set,
    'quiz_save': _quiz_save, 'quiz_progress': _quiz_progress,
    'notifications_list': _notifications_list, 'notifications_read': _notifications_read,
    'reset_password': _reset_password, 'change_password': _change_password, 'new_recovery': _new_recovery,
    'recovery_status': _recovery_status,
}


def handle(request, session):
    """프론트의 server_request 하나를 처리해 {token, action, ok, error?, data?}를 돌려준다."""
    if not isinstance(request, dict):
        return {'token': None, 'action': None, 'ok': False, 'error': '알 수 없는 요청이에요.'}
    token, action = request.get('token'), request.get('action')
    response = {'token': token, 'action': action}
    fn = ACTIONS.get(action) if isinstance(action, str) else None
    if fn is None:
        return {**response, 'ok': False, 'error': '알 수 없는 요청이에요.'}
    try:
        con = _connect()
        try:
            data = fn(con, request, session)
        finally:
            con.close()
    except _Fail as exc:
        return {**response, 'ok': False, 'error': str(exc)}
    except db.Error:
        return {**response, 'ok': False, 'error': E_INTERNAL}
    except (ValueError, TypeError, OverflowError):   # 형식이 이상한 요청(예: page=Infinity)이 화면 전체를 멈추지 않게
        return {**response, 'ok': False, 'error': E_INTERNAL}
    return {**response, 'ok': True, 'data': data}
