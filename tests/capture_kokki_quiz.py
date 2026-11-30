"""8581 임시 서버의 콕이 교실 UI·키보드·게스트 저장·줄바꿈 검사 및 캡처.

COMPICK_RUNTIME_DIR=$(mktemp -d) .venv/bin/streamlit run app.py --server.port 8581 --server.headless true
.venv/bin/python tests/capture_kokki_quiz.py http://127.0.0.1:8581 output/kokki-quiz
회원 생성/변경 요청은 보내지 않는다. app_frame은 공통 iframe 헬퍼를 사용한다.
"""
from pathlib import Path
import json
import sys
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright, expect
from capture_screens import app_frame
from check_word_breaks import PROBE


def open_entry(frame, width, screen):
    """위 메뉴의 '재무 교실' 입구 (2026-10-30: 홈·점수표 버튼 대신 메뉴). 모바일은 메뉴 창 안."""
    frame.evaluate(f"COMPICK.go('{screen}'); COMPICK.render()")
    if width < 700:
        frame.locator('[data-name="Navigation item / 메뉴"]').first.click()
    entry = frame.locator('.kq-entry')
    expect(entry).to_have_count(1)
    return entry


def main(url, output):
    if urlparse(url).port != 8581:
        raise ValueError('이 검사는 8581 임시 서버만 사용합니다.')
    output.mkdir(parents=True, exist_ok=True)
    checks, breaks = [], []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            for width, height in ((1440, 900), (390, 844)):
                page = browser.new_page(viewport={'width': width, 'height': height}, device_scale_factor=1)
                errors = []
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.goto(url)
                frame = app_frame(page)
                frame.wait_for_function('!!window.COMPICKKokkiQuiz && COMPICKDataInternals.reports("general").length === 34')
                entry = open_entry(frame, width, '90:2')
                entry.click()
                modal = frame.locator('.kq-dialog')
                expect(modal).to_be_visible()
                expect(modal.locator('.kq-card:not(.kq-basic)')).to_have_count(18)
                frame.wait_for_function('Array.from(document.querySelectorAll(".kq-kokki")).every(i => i.complete)')
                page.screenshot(path=str(output / f'cards-{width}.png'))
                assert frame.evaluate('document.querySelector(".kq-dialog").scrollWidth <= document.querySelector(".kq-dialog").clientWidth')
                for hit in frame.evaluate(PROBE.replace('document.body', 'document.querySelector(".kq-dialog")')):
                    breaks.append({'viewport': width, 'state': 'cards', **hit})
                modal.locator('.kq-close').focus()
                page.keyboard.press('Shift+Tab')
                assert frame.evaluate('document.activeElement.classList.contains("kq-panel")')
                page.keyboard.press('Tab')
                assert frame.evaluate('document.activeElement.classList.contains("kq-close")')
                modal.locator('#kq-tab-cards').focus()
                page.keyboard.press('ArrowRight')
                expect(modal.locator('#kq-tab-quiz')).to_have_attribute('aria-selected', 'true')
                modal.get_by_role('button', name='퀴즈 시작', exact=True).click()
                for i in range(5):
                    expect(modal.locator('.kq-step')).to_have_text(f'문제 {i + 1} / 5')
                    expect(modal.locator('.kq-option')).to_have_count(4)
                    modal.locator('.kq-option').first.click()
                    expect(modal.locator('.kq-feedback')).to_be_visible()
                    expect(modal.locator('.kq-option:disabled')).to_have_count(4)
                    if i == 0:
                        frame.wait_for_function('document.querySelector(".kq-feedback img").complete')
                        page.screenshot(path=str(output / f'feedback-{width}.png'))
                    for hit in frame.evaluate(PROBE.replace('document.body', 'document.querySelector(".kq-dialog")')):
                        breaks.append({'viewport': width, 'state': f'question-{i + 1}', **hit})
                    modal.get_by_role('button', name='결과 보기' if i == 4 else '다음 문제', exact=True).click()
                expect(modal.locator('h3')).to_contain_text('5문제 중')
                page.screenshot(path=str(output / f'result-{width}.png'))
                if frame.evaluate('window.COMPICKLive.account === null'):
                    assert frame.evaluate('JSON.parse(localStorage.getItem("compick.kokki.quiz.v1")).length') == 5
                modal.get_by_role('button', name='새 문제로 다시 풀기', exact=True).click()
                expect(modal.locator('.kq-step')).to_have_text('문제 1 / 5')
                page.keyboard.press('Escape')
                expect(frame.locator('.kq-dialog')).to_have_count(0)
                assert frame.evaluate('document.activeElement.classList.contains("kq-entry")')
                open_entry(frame, width, '90:77').click()
                expect(frame.locator('.kq-dialog')).to_be_visible()
                page.keyboard.press('Escape')
                frame.evaluate('COMPICKFinancialAnalysis.open("general", COMPICKDataInternals.reports("general")[0].card.corp_code)')
                frame.get_by_role('button', name='용어 카드로 배우기', exact=True).click()
                expect(frame.locator('.kq-card:not(.kq-basic)')).to_have_count(18)
                page.screenshot(path=str(output / f'analysis-entry-{width}.png'))
                page.keyboard.press('Escape')
                expect(frame.locator('.fa-dialog')).to_be_visible()
                assert frame.evaluate('document.activeElement.classList.contains("kq-analysis-link")')
                page.keyboard.press('Escape')
                assert not errors, errors
                checks.append({'viewport': width, 'cards': 18, 'questions': 5, 'entries': 'menu+analysis', 'keyboard': 'pass', 'guest_storage': 'pass', 'page_errors': errors})
                page.close()
        finally:
            browser.close()
    report = {'checks': checks, 'word_breaks': breaks}
    (output / 'verification.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    assert not breaks, breaks
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8581',
         Path(sys.argv[2] if len(sys.argv) > 2 else 'output/kokki-quiz'))
