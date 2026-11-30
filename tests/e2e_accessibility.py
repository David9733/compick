"""임시 COMPICK 서버의 메뉴·중요도 키보드 접근성을 실제 렌더링에서 검증한다."""
import re
import sys

from playwright.sync_api import sync_playwright, expect

from capture_screens import app_frame


def main(url):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={'width': 1440, 'height': 810})
        page.goto(url)
        frame = app_frame(page)
        for name in ['내 점수표', '기업 탐색', '뉴스', '커뮤니티']:
            frame.evaluate("() => {COMPICK.go('90:2');COMPICK.render();}")
            menu = frame.locator(f'[data-name="Navigation item / {name}"]')
            expect(menu).to_have_attribute('aria-label', name)
            assert menu.locator('[role="button"],button,a[href],[tabindex="0"]').count() == 0, name
            menu.focus()
            menu.press('Enter')
            expect(frame.locator('.screen')).to_have_attribute('data-name', re.compile('개인 점수표' if name == '내 점수표' else name))
            print('PASS 메뉴 단일 포커스·읽기 이름·Enter:', name)
        frame.evaluate("() => {COMPICK.go('92:3173');COMPICK.render();}")
        choices = frame.locator('[data-name="Importance choices"] > [role="button"]')
        assert choices.count() == 6
        for i in range(6):
            expect(choices.nth(i)).to_have_attribute('aria-label', f'회사·사업 현황 중요도 {i}')
        choice = frame.get_by_role('button', name='회사·사업 현황 중요도 2', exact=True)
        choice.focus()
        choice.press('Space')
        expect(choice).to_have_attribute('aria-pressed', 'true')
        assert frame.evaluate("() => Number(named('입력값/회사·사업 현황'))") == 2
        print('PASS 기준 화면 중요도 읽기 이름·Space 선택')
        frame.evaluate("() => {COMPICK.go('90:77');COMPICK.render();}")
        buttons = frame.locator('.dp-imp-btn')
        assert buttons.count() == 24
        for label in buttons.evaluate_all('(nodes) => nodes.map(n => n.getAttribute("aria-label"))'):
            assert ' 중요도 ' in label and label[-1] in '012345', label
        target = frame.get_by_role('radio', name='급여 및 복리후생 중요도 3', exact=True)
        target.focus()
        target.press('Tab')
        focused = frame.evaluate("() => {const n=document.activeElement;const c=getComputedStyle(n);return {label:n.getAttribute('aria-label'),color:c.outlineColor,width:c.outlineWidth};}")
        assert focused['color'] == 'rgb(115, 83, 0)' and focused['width'] == '2px', focused
        print('PASS 점수표 중요도 읽기 이름·2px 포커스 대비')
        browser.close()


if __name__ == '__main__':
    main(sys.argv[1])
