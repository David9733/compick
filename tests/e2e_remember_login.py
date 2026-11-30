"""새로고침해도 로그인이 유지되는지 실제 앱에서 확인한다 (Playwright). 실제 회원 DB로 돌리지 말 것.

  COMPICK_COMMUNITY_DB=<임시파일> 로 띄운 앱 주소를 받는다. 아이디 remember_t가 미리 가입돼 있어야 한다(없으면 만든다).
  .venv/bin/python tests/e2e_remember_login.py http://127.0.0.1:8564
"""
import sys
import time

from playwright.sync_api import sync_playwright

from capture_screens import app_frame
from e2e_user_sync import server, wait

USER, PW = 'remember_t', 'abcd1234'
KEY = 'compick.remember.v1'


def acct(f):
    return f.evaluate("()=>window.COMPICKLive?.account?.username||null")


def main(url):
    ok = True
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={'width': 1440, 'height': 900})
        pg.goto(url); f = app_frame(pg); time.sleep(2)
        server(f, 'signup', username=USER, password=PW, nickname='유지테스트')   # 이미 있으면 실패해도 됨
        server(f, 'logout')
        pg.reload(); f = app_frame(pg); time.sleep(3)
        # 로그인 창으로 로그인 (토큰은 이 경로에서만 저장된다)
        frame = pg.frame_locator('iframe')
        frame.locator('.lv-account-btn').first.click(); time.sleep(.5)
        frame.locator('.lv-modal input[name="username"], .lv-modal input').first.fill(USER)
        frame.locator('.lv-modal input[type="password"]').first.fill(PW)
        frame.locator('.lv-modal button[type="submit"]').first.click()
        wait(lambda: acct(f)); token = f.evaluate(f"()=>localStorage.getItem('{KEY}')")
        print('login', acct(f), 'token saved', bool(token)); ok &= acct(f) == USER and bool(token)
        pg.reload(); f = app_frame(pg)
        got = wait(lambda: acct(f), 20); print('after reload', got); ok &= got == USER
        frame = pg.frame_locator('iframe'); frame.locator("[aria-label*='커뮤니티']").first.click(); time.sleep(3)
        print('after community', acct(f), f.evaluate("()=>COMPICK.screenId")); ok &= acct(f) == USER
        frame.locator('.lv-account-btn').first.click(); time.sleep(.5)
        frame.locator('.lv-menu-item', has_text='로그아웃').first.click()
        wait(lambda: not acct(f)); print('after logout', acct(f), 'token', f.evaluate(f"()=>localStorage.getItem('{KEY}')"))
        ok &= acct(f) is None and f.evaluate(f"()=>localStorage.getItem('{KEY}')") is None
        pg.reload(); f = app_frame(pg); time.sleep(5); print('reload after logout', acct(f)); ok &= acct(f) is None
        b.close()
    print('E2E', 'PASS' if ok else 'FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
