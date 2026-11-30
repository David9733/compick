"""Vercel 배포를 로컬에서 흉내 내는 시험 서버 (2026-11-03). 실제 배포와 같은 api/index.py와 host.html을 쓴다.

  SESSION_SECRET=<32자 이상> .venv/bin/python tools/vercel_dev.py [포트]
  # 배포판과 똑같이 Supabase에서 읽으려면 DATABASE_URL과 COMPICK_DATA_SOURCE=supabase 를 함께 준다

- GET  : frontend/ 정적 파일. '/'는 host.html (vercel.json의 rewrite와 같음). /api/snapshot·/api/health 는 api/index.py
- POST : /api/* 는 api/index.py의 handler로 보낸다
DATABASE_URL이 없으면 회원 DB는 SQLite(COMPICK_COMMUNITY_DB 또는 runtime/)를 쓴다. 실서버 회원 DB를 쓰지 않도록 COMPICK_RUNTIME_DIR을 따로 주는 것을 권한다.
"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from api.index import handler as ApiHandler   # noqa: E402


class DevHandler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith('/api/'):
            return ApiHandler.do_GET(self)
        if self.path.split('?', 1)[0] in ('/', '/app'):
            self.path = '/host.html'
        return super().do_GET()

    def do_POST(self):
        if self.path.startswith('/api/'):
            return ApiHandler.do_POST(self)
        self.send_error(404)

    _reply = ApiHandler._reply

    def log_message(self, *args):
        pass


if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8790
    server = ThreadingHTTPServer(('127.0.0.1', port), partial(DevHandler, directory=str(ROOT / 'frontend')))
    print(f'http://127.0.0.1:{port}', flush=True)
    server.serve_forever()
