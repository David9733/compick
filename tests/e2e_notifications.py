"""알림과 글쓰기 기업 자동완성을 실제 앱에서 확인한다 (Playwright).

  COMPICK_COMMUNITY_DB=<임시파일> 로 띄운 앱 주소, 그 DB 경로, 스크린샷 폴더를 받는다. 실제 회원 DB로 돌리지 말 것.
  .venv/bin/python tests/e2e_notifications.py http://127.0.0.1:8565 <임시 community.sqlite> <out_dir>

1. A(1440): 가입 → 글쓰기에서 '헥' 한 글자, '저축' 두 글자로 기업 추천 → ↓ Enter로 고르고 글 올리기
2. B(390): 가입 → A 글에 댓글
3. A: 30초 확인 주기 안에 종 배지 1 → 다른 화면에서 알림 클릭 → 그 글이 열리고 배지 0, DB read_at 기록
4. A가 B 댓글에 답글 → B 배지 1, 종류 'reply' → '모두 읽음'으로 0
"""
from pathlib import Path
import sqlite3
import sys
import time

from playwright.sync_api import sync_playwright

from capture_screens import app_frame
from e2e_user_sync import server, wait

PW = 'abcd1234'
POLL_WAIT = 45   # 앱의 확인 주기는 30초


def badge(f):
    return f.evaluate("()=>{const b=document.querySelector('.lv-bell-badge');return b&&!b.hidden?b.textContent:'0'}")


def db(path, sql, *args):
    con = sqlite3.connect(path)
    try:
        return con.execute(sql, args).fetchall()
    finally:
        con.close()


def check(ok, label, detail=''):
    print(('PASS ' if ok else 'FAIL ') + label, detail)
    return bool(ok)


def suggestions(f, focus='company'):
    """window.COMPICKSuggest.attach가 붙인 목록(입력칸의 aria-controls)에서 보이는 추천 이름들."""
    return f.evaluate("""(focus)=>{const i=document.querySelector(`[data-lv-focus="${focus}"]`);const l=i&&document.getElementById(i.getAttribute('aria-controls'));
        return l&&!l.hidden?[...l.querySelectorAll('[role=option] strong')].map(n=>n.textContent):[]}""", focus)


def main(url: str, db_path: str, out: Path) -> int:
    out.mkdir(parents=True, exist_ok=True)
    ok = True
    with sync_playwright() as p:
        browser = p.chromium.launch()
        a = browser.new_context(viewport={'width': 1440, 'height': 810}).new_page()
        a.goto(url)
        fa = app_frame(a)
        time.sleep(2)
        ok &= check(fa.evaluate("()=>!document.querySelector('.lv-bell')"), 'logged out: no bell')
        ok &= check(server(fa, 'signup', username='note_alice', password=PW, nickname='앨리스').get('ok'), 'A signup')
        wait(lambda: fa.evaluate("()=>!!document.querySelector('.lv-bell')"))
        ok &= check(badge(fa) == '0', 'A bell shown, no badge')

        # 1. 글쓰기 자동완성
        fa.evaluate("()=>{COMPICK.go('382:89315');COMPICK.render();}")
        fa.locator('.lv-head .lv-primary').click()
        company = fa.locator('input[data-lv-focus="company"]')
        company.click()
        company.type('헥')
        got = wait(lambda: suggestions(fa))
        ok &= check('헥토파이낸셜' in got and len(got) <= 8, "'헥' suggestions", got)
        ok &= check(company.get_attribute('aria-expanded') == 'true', 'combobox expanded')
        company.fill('')
        company.type('저축')
        banks = wait(lambda: suggestions(fa))
        ok &= check(len(banks) == 8 and all('저축은행' in n for n in banks), "'저축' suggestions max 8", banks)
        company.press('ArrowDown')
        company.press('ArrowDown')
        active = company.get_attribute('aria-activedescendant')
        ok &= check(bool(active) and active.endswith('-1'), 'ArrowDown moves active option', active)
        time.sleep(0.6)   # 열림 애니메이션이 끝난 뒤 캡처
        a.screenshot(path=str(out / 'suggest_d1440.png'))
        company.press('Enter')
        ok &= check(company.input_value() == banks[1] and not suggestions(fa), 'Enter picks option', company.input_value())
        company.fill('')
        company.type('헥')
        wait(lambda: suggestions(fa))
        company.press('Escape')
        ok &= check(not suggestions(fa) and company.input_value() == '헥', 'Esc closes, keeps free text')
        company.fill('')
        company.type('헥토')
        wait(lambda: suggestions(fa))
        fa.locator('.lv-suggest:not([hidden]) [role=option]', has_text='헥토파이낸셜').click()
        ok &= check(company.input_value() == '헥토파이낸셜', 'mouse click picks option')
        fa.locator('input[data-lv-focus="title"]').fill('헥토파이낸셜 면접 준비 어떻게 하셨어요')
        fa.locator('textarea[data-lv-focus="body"]').fill('PG 회사라 정산 구조를 물어볼 것 같아요. 준비하신 분 계실까요?')
        fa.locator('.lv-write button[type=submit]').click()
        wait(lambda: fa.evaluate("()=>!!document.querySelector('.lv-detail-title')"))
        rows = db(db_path, "SELECT id, company FROM posts WHERE title LIKE '헥토파이낸셜 면접%'")
        ok &= check(rows and rows[0][1] == '헥토파이낸셜', 'post saved with company', rows)
        post_id = rows[0][0]

        # 1-2. 게시판 검색칸도 기업 추천 (window.COMPICKSuggest 재사용)
        fa.locator('.lv-back').click()
        search = fa.locator('input[data-lv-focus="search"]')
        search.click()
        search.type('헥')
        got = wait(lambda: suggestions(fa, 'search'))
        ok &= check('헥토파이낸셜' in got, "board search '헥' suggestions", got)
        fa.locator('.lv-suggest:not([hidden]) [role=option]', has_text='헥토파이낸셜').click()
        titles = wait(lambda: fa.evaluate("()=>{const t=[...document.querySelectorAll('.lv-card-title')].map(n=>n.textContent);return t.length===1?t:null}"))
        ok &= check(titles == ['헥토파이낸셜 면접 준비 어떻게 하셨어요'], 'picking fills search and filters list', titles)
        ok &= check(fa.evaluate("()=>typeof window.COMPICKSuggest?.attach==='function'"), 'COMPICKSuggest.attach exposed')

        # 2. B 댓글
        b = browser.new_context(viewport={'width': 390, 'height': 844}).new_page()
        b.goto(url)
        fb = app_frame(b)
        time.sleep(2)
        ok &= check(server(fb, 'signup', username='note_bobby', password=PW, nickname='보비').get('ok'), 'B signup')
        res = server(fb, 'add_comment', post_id=post_id, body='저는 결제 흐름을 정리해 갔어요.')
        ok &= check(res.get('ok'), 'B comments')
        b_comment = res['data']['comments'][-1]['id']

        # 3. A 배지 → 클릭 → 글 열림
        fa.evaluate("()=>{COMPICK.go('90:2');COMPICK.render();}")
        t0 = time.time()
        got = wait(lambda: badge(fa) == '1', POLL_WAIT)
        ok &= check(got, 'A badge 1 by polling', f'{time.time() - t0:.0f}s')
        fa.locator('.lv-bell').first.click()
        wait(lambda: fa.evaluate("()=>!!document.querySelector('.lv-notes-item')"))
        text = fa.locator('.lv-notes-item').first.inner_text()
        ok &= check('보비님이 내 글에 댓글을 남겼어요' in text, 'A notice text', text.replace('\n', ' / '))
        time.sleep(0.6)   # 열림 애니메이션이 끝난 뒤 캡처
        a.screenshot(path=str(out / 'notes_open_d1440.png'))
        fa.locator('.lv-notes-item').first.click()
        title = wait(lambda: fa.evaluate("()=>document.querySelector('.lv-detail-title')?.textContent"))
        ok &= check(title == '헥토파이낸셜 면접 준비 어떻게 하셨어요', 'click opens the post', title)
        ok &= check(wait(lambda: badge(fa) == '0'), 'A badge 0 after click')
        ok &= check(wait(lambda: db(db_path, 'SELECT read_at FROM notifications WHERE kind=? AND post_id=?', 'comment', post_id)[0][0]),
                    'DB read_at set')
        a.screenshot(path=str(out / 'post_opened_d1440.png'))

        # 4. A 답글 → B 'reply'
        fa.locator('.lv-comment .lv-link', has_text='답글').first.click()
        fa.locator('textarea[data-lv-focus="reply"]').fill('좋은 팁 고마워요!')
        fa.locator('.lv-compose.reply button[type=submit]').click()
        wait(lambda: fa.evaluate("()=>document.querySelectorAll('.lv-comment.reply').length===1"))
        kinds = db(db_path, 'SELECT n.kind FROM notifications n JOIN users u ON u.id=n.user_id WHERE u.username=?', 'note_bobby')
        ok &= check(kinds == [('reply',)], 'B got reply row', kinds)
        t0 = time.time()
        ok &= check(wait(lambda: badge(fb) == '1', POLL_WAIT), 'B badge 1 by polling', f'{time.time() - t0:.0f}s')
        fb.locator('.lv-bell').first.click()
        wait(lambda: fb.evaluate("()=>!!document.querySelector('.lv-notes-item')"))
        text = fb.locator('.lv-notes-item').first.inner_text()
        ok &= check('앨리스님이 내 댓글에 답글을 남겼어요' in text, 'B notice text', text.replace('\n', ' / '))
        time.sleep(0.6)   # 열림 애니메이션이 끝난 뒤 캡처
        b.screenshot(path=str(out / 'notes_open_m390.png'))
        fb.locator('.lv-notes-all').click()
        ok &= check(wait(lambda: badge(fb) == '0'), "'모두 읽음' clears badge")
        unread = db(db_path, 'SELECT COUNT(*) FROM notifications WHERE read_at IS NULL')[0][0]
        ok &= check(unread == 0, 'no unread rows left', unread)
        fb.locator('.lv-notes-item').first.click()
        title = wait(lambda: fb.evaluate("()=>document.querySelector('.lv-detail-title')?.textContent"))
        ok &= check(title == '헥토파이낸셜 면접 준비 어떻게 하셨어요', 'B (mobile) click opens post', title)
        b.screenshot(path=str(out / 'post_opened_m390.png'))
        fb.evaluate("()=>{COMPICK.go('90:705');COMPICK.render();}")
        time.sleep(1)
        b.screenshot(path=str(out / 'nav_bell_m390.png'))
        _ = b_comment
        browser.close()
    print('E2E', 'PASS' if ok else 'FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1], sys.argv[2], Path(sys.argv[3])))
