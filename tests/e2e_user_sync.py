"""회원별 설정 DB 저장 흐름을 실제 앱에서 확인한다 (Playwright).

  COMPICK_COMMUNITY_DB=<임시파일> 로 띄운 앱 주소와 그 DB 경로를 받는다. 실제 회원 DB로 돌리지 말 것.
  .venv/bin/python tests/e2e_user_sync.py http://127.0.0.1:8548 <임시 community.sqlite>

1. 브라우저 A: 가입(로그인) → 관심기업 2곳, 비교함 1곳, 중요도 바꾸기 → DB에 저장되는지
2. 브라우저 B(새 세션, 빈 상태): 같은 아이디로 로그인 → 관심기업·비교함·중요도가 그대로 돌아오는지
3. 로그아웃 상태 변경은 DB에 쓰이지 않는지
"""
import sqlite3
import sys
import time
import uuid

from playwright.sync_api import sync_playwright

from capture_screens import app_frame

PW = 'abcd1234'


def wait(fn, timeout=25):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.5)
    return fn()


def server(f, action, **params):
    """앱의 서버 통로로 요청 하나를 보내고 응답을 기다린다."""
    f.evaluate("([a,p])=>{window.__res=null;window.COMPICKLive.call(a,p,r=>{window.__res=r;})}", [action, params])
    return wait(lambda: f.evaluate("()=>window.__res"))


def db_rows(path, user_id):
    con = sqlite3.connect(path)
    try:
        fav = con.execute("SELECT kind||':'||corp_code FROM user_favorites WHERE user_id=? ORDER BY rowid", (user_id,)).fetchall()
        cmp_ = con.execute("SELECT kind||':'||corp_code FROM user_compare WHERE user_id=? ORDER BY slot", (user_id,)).fetchall()
        imp = dict(con.execute("SELECT criterion, weight FROM user_importance WHERE user_id=?", (user_id,)).fetchall())
        return [r[0] for r in fav], [r[0] for r in cmp_], imp
    finally:
        con.close()


def main(url: str, db_path: str) -> int:
    ok = True
    username = 'sync_' + uuid.uuid4().hex[:12]
    with sync_playwright() as p:
        browser = p.chromium.launch()
        a = browser.new_context().new_page()
        a.goto(url)
        fa = app_frame(a)
        time.sleep(2)
        res = server(fa, 'signup', username=username, password=PW, nickname='동기화')
        print('signup', res.get('ok'), res.get('error'))
        assert res and res.get('ok'), res
        user_id = res['data']['id']
        assert wait(lambda: fa.evaluate("()=>!!window.COMPICKLive.account"))
        # 가입 직후 prefs_get → 기본값 저장이 끝난 뒤 사용자 변경을 시작한다.
        assert wait(lambda: len(db_rows(db_path, user_id)[2]) == 4), '설정 초기화 시간 초과'
        fa.evaluate("""()=>{user.rssFavorites=['general:00634728','general:00260745'];user.dbCompare=[{kind:'general',code:'00634728'}];
                       COMPICK.go('90:77');COMPICK.save();COMPICK.render();}""")
        fa.get_by_role('radio', name='급여 및 복리후생 중요도 1', exact=True).click()
        saved = wait(lambda: (lambda r: r if r[0] == ['general:00634728', 'general:00260745'] and r[2].get('pay') == 1 else None)(db_rows(db_path, user_id)))
        print('A saved to DB', db_rows(db_path, user_id))
        ok &= bool(saved) and db_rows(db_path, user_id)[1] == ['general:00634728']

        b = browser.new_context().new_page()
        b.goto(url)
        fb = app_frame(b)
        time.sleep(2)
        print('B before login', fb.evaluate("()=>user.rssFavorites||[]"))
        res = server(fb, 'login', username=username, password=PW)
        print('login', res.get('ok'))
        got = wait(lambda: fb.evaluate("()=>(user.rssFavorites||[]).length===2&&(user.dbCompare||[]).length===1&&Number(COMPICK.named('입력값/급여·복리후생'))===1"))
        imp = fb.evaluate("()=>Number(COMPICK.named('입력값/급여·복리후생'))")
        print('B restored', fb.evaluate("()=>[user.rssFavorites,user.dbCompare]"), 'pay importance', imp)
        ok &= bool(got) and imp == 1

        server(fb, 'logout')
        wait(lambda: fb.evaluate("()=>!window.COMPICKLive.account"))
        fb.evaluate("()=>{user.rssFavorites=['general:00156956'];COMPICK.save();}")
        time.sleep(3)
        after = db_rows(db_path, user_id)[0]
        print('after logout change, DB favorites', after)
        ok &= after == ['general:00634728', 'general:00260745']
        browser.close()
    print('E2E', 'PASS' if ok else 'FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1], sys.argv[2]))
