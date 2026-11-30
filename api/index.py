"""COMPICK Vercel 서버 함수. Streamlit(app.py)이 하던 서버 일을 요청 단위로 처리한다.

경로 (vercel.json 이 /api/<route> 를 이 파일로 보낸다)
  GET  /api/snapshot   기업 자료 전체(Supabase 분석 스키마에서 만든 JSON, gzip). CDN에 하루 캐시
  POST /api/config     출퇴근 설정 + 로그인 정보 + 기업 자료 버전
  POST /api/server     회원·커뮤니티·퀴즈(community_service), 콕이 챗봇(rag_service)
  POST /api/commute    출퇴근 길찾기(commute_service)
  POST /api/news       뉴스 목록 한 쪽(news_service, 배포할 때 묶은 뉴스)
  GET  /api/health     상태 확인

데이터
  - 기업 재무·고용 자료: Supabase 스키마 compick_general / compick_finance / compick_fisis (backend/analytics_db.py)
  - 회원·커뮤니티·세션: Supabase public 스키마 (backend/community_service.py, 아래 web_sessions)
로그인 상태: 서명한 쿠키(compick_sid)에는 임의의 세션 id만 담고, 세션 내용은 DB(web_sessions)에 둔다.
비밀값(DATABASE_URL, SESSION_SECRET, API 키)은 Vercel 환경변수에만 둔다. 응답·로그에 쓰지 않는다.
"""
from __future__ import annotations

import gzip
import hashlib
import hmac
import json
import os
import secrets
import shutil
import sys
import threading
import time
from http import cookies
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT / 'backend', ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

if os.environ.get('VERCEL'):
    # 서버리스에서 쓸 수 있는 곳은 /tmp 뿐이다. 분석 자료는 Supabase에서 읽는다
    os.environ.setdefault('COMPICK_RUNTIME_DIR', '/tmp/compick-runtime')
    os.environ.setdefault('COMPICK_DATA_SOURCE', 'supabase')
    # Vercel 서버 시계는 UTC다. 글 작성 시각·조회 시각이 한국 시간으로 남게 프로세스 시간대를 서울로 맞춘다
    os.environ['TZ'] = 'Asia/Seoul'
    if hasattr(time, 'tzset'):
        time.tzset()

COOKIE = 'compick_sid'
SESSION_DAYS = 30
MAX_BODY = 256 * 1024
NEWS_FILE = ROOT / 'frontend' / 'data' / 'news_cache.json'

_data_lock = threading.Lock()
_cache: dict = {}


# ------------------------------------------------------------------ 기업 자료

def snapshot():
    """app.py snapshot()과 같은 내용. 함수 인스턴스마다 한 번 만들어 메모리에 둔다."""
    with _data_lock:
        if 'data' not in _cache:
            import data_reports
            from financial_analysis import load_financial_analysis
            result = {'general': {}, 'finance': {}, 'database_info': data_reports.database_info(),
                      'financial_analysis': load_financial_analysis()}
            for kind in ('general', 'finance'):
                result[kind] = data_reports.load_all_reports(kind)
            body = json.dumps(result, ensure_ascii=False, default=str, sort_keys=True)
            data = json.loads(body)
            data['version'] = hashlib.sha256(body.encode()).hexdigest()[:16]
            _cache['data'] = data
            _cache['gzip'] = gzip.compress(json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8'), 6)
        return _cache['data']


def snapshot_gzip():
    snapshot()
    return _cache['gzip']


def news_store():
    with _data_lock:
        if 'news' not in _cache:
            from news_rss import company_catalog
            from news_service import NewsStore
            from runtime_paths import runtime_file
            data = _cache.get('data')
            catalog = {kind: [r['card'] for r in data[kind].values()] for kind in ('general', 'finance')}
            target = runtime_file('news_cache.json')
            if NEWS_FILE.exists() and not target.exists():
                shutil.copyfile(NEWS_FILE, target)
            _cache['news'] = NewsStore(company_catalog(catalog), target)
        return _cache['news']


# ------------------------------------------------------------------ 세션

def _secret() -> bytes:
    raw = os.environ.get('SESSION_SECRET', '')
    if len(raw) < 32:
        raise RuntimeError('SESSION_SECRET(32자 이상)이 설정되지 않았어요.')
    return raw.encode()


def _sign(sid: str) -> str:
    return sid + '.' + hmac.new(_secret(), sid.encode(), hashlib.sha256).hexdigest()[:32]


def _verify(value: str | None) -> str | None:
    if not value or '.' not in value:
        return None
    sid, _ = value.rsplit('.', 1)
    return sid if hmac.compare_digest(_sign(sid), value) else None


_session_table_ready = False


def _session_db():
    """회원 DB(Supabase 또는 로컬 SQLite)와 같은 곳에 세션 표를 둔다."""
    global _session_table_ready
    import community_service
    con = community_service._connect()
    if not _session_table_ready:
        con.execute('CREATE TABLE IF NOT EXISTS web_sessions (id TEXT PRIMARY KEY, data TEXT NOT NULL, updated_at REAL NOT NULL)')
        if getattr(con, 'dialect', '') == 'postgres':
            con.execute('ALTER TABLE web_sessions ENABLE ROW LEVEL SECURITY')   # 공개 REST API로는 읽지 못하게
        con.commit()
        _session_table_ready = True
    return con


def load_session(sid: str | None) -> dict:
    if not sid:
        return {}
    con = _session_db()
    try:
        row = con.execute('SELECT data, updated_at FROM web_sessions WHERE id=?', (sid,)).fetchone()
    finally:
        con.close()
    if row is None or time.time() - float(row[1]) > SESSION_DAYS * 86400:
        return {}
    try:
        data = json.loads(row[0])
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def save_session(sid: str, data: dict):
    body = json.dumps(data, ensure_ascii=False, default=str)
    con = _session_db()
    try:
        con.execute('INSERT INTO web_sessions (id, data, updated_at) VALUES (?, ?, ?) '
                    'ON CONFLICT (id) DO UPDATE SET data=excluded.data, updated_at=excluded.updated_at',
                    (sid, body, time.time()))
        if secrets.randbelow(50) == 0:   # 가끔 오래된 세션 정리
            con.execute('DELETE FROM web_sessions WHERE updated_at < ?', (time.time() - SESSION_DAYS * 86400,))
        con.commit()
    finally:
        con.close()


# ------------------------------------------------------------------ 처리

def route_config(body, session):
    import commute_service
    import community_service
    import fuel_price
    data = snapshot()
    return {'commute_config': {**commute_service.public_config(data), 'fuel': fuel_price.current()},
            'account': community_service.account(session),
            'snapshot_version': data['version']}


def route_server(body, session):
    import community_service
    request = body if isinstance(body, dict) else {}
    if request.get('action') == 'rag_ask':
        import rag_service
        response = rag_service.handle(request, session, snapshot())
    else:
        response = community_service.handle(request, session)
    return {'response': response, 'account': community_service.account(session)}


def route_commute(body, session):
    import commute_service
    private = session.setdefault('private_commute', {})
    return {'response': commute_service.process(body if isinstance(body, dict) else {}, private, snapshot())}


def route_news(body, session):
    snapshot()
    request = body.get('request') if isinstance(body, dict) else None
    return {'response': news_store().page(request) if isinstance(request, str) else None}


POST_ROUTES = {'config': route_config, 'server': route_server, 'commute': route_commute, 'news': route_news}


def _route(path: str) -> str:
    parsed = urlparse(path)
    qs = parse_qs(parsed.query)
    if qs.get('route'):
        return qs['route'][0]
    return parsed.path.rstrip('/').rsplit('/', 1)[-1]


class handler(BaseHTTPRequestHandler):
    def _reply(self, status, payload, extra_headers=None, raw=None, content_type='application/json; charset=utf-8'):
        body = raw if raw is not None else json.dumps(payload, ensure_ascii=False, default=str).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        route = _route(self.path)
        try:
            if route == 'snapshot':
                if 'gzip' not in (self.headers.get('Accept-Encoding') or ''):
                    data = json.dumps(snapshot(), ensure_ascii=False, separators=(',', ':')).encode('utf-8')
                    return self._reply(200, None, {'Cache-Control': 'public, max-age=300, s-maxage=86400'}, raw=data)
                return self._reply(200, None, {'Content-Encoding': 'gzip', 'Vary': 'Accept-Encoding',
                                               'Cache-Control': 'public, max-age=300, s-maxage=86400, stale-while-revalidate=604800'},
                                   raw=snapshot_gzip())
            if route == 'health':
                import analytics_db
                return self._reply(200, {'ok': True, 'data_source': 'supabase' if analytics_db.use_postgres() else 'duckdb'},
                                   {'Cache-Control': 'no-store'})
        except Exception as exc:   # noqa: BLE001
            sys.stderr.write(f'compick api {route} failed: {type(exc).__name__}\n')
            return self._reply(500, {'error': '서버 오류가 났어요. 잠시 후 다시 시도해 주세요.'})
        self._reply(404, {'error': 'not found'})

    def do_POST(self):
        route = _route(self.path)
        fn = POST_ROUTES.get(route)
        if fn is None:
            return self._reply(404, {'error': 'not found'})
        try:
            length = int(self.headers.get('Content-Length') or 0)
            if length > MAX_BODY:
                return self._reply(413, {'error': 'too large'})
            body = json.loads(self.rfile.read(length) or b'{}') if length else {}
        except (ValueError, TypeError):
            return self._reply(400, {'error': 'bad request'})
        try:
            jar = cookies.SimpleCookie(self.headers.get('Cookie') or '')
            sid = _verify(jar[COOKIE].value if COOKIE in jar else None)
            session = load_session(sid)
            before = json.dumps(session, sort_keys=True, default=str)
            result = fn(body, session)
            headers = {'Cache-Control': 'no-store'}
            if json.dumps(session, sort_keys=True, default=str) != before:
                sid = sid or secrets.token_urlsafe(24)
                save_session(sid, session)
                secure = '; Secure' if os.environ.get('VERCEL') else ''
                headers['Set-Cookie'] = (f'{COOKIE}={_sign(sid)}; Path=/; Max-Age={SESSION_DAYS * 86400}; '
                                         f'HttpOnly; SameSite=Lax{secure}')
        except Exception as exc:   # noqa: BLE001  내용(비밀값 포함 가능)은 남기지 않고 종류만 남긴다
            sys.stderr.write(f'compick api {route} failed: {type(exc).__name__}\n')
            return self._reply(500, {'error': '서버 오류가 났어요. 잠시 후 다시 시도해 주세요.'})
        self._reply(200, result, headers)

    def log_message(self, *args):
        pass
