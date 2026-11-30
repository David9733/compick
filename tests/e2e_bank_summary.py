"""전용 임시 서버에서 은행·일반기업 탭 전환과 은행 보류 안내를 확인한다.

실회원 DB가 없는 COMPICK_RUNTIME_DIR 전용 서버를 사용한다.
.venv/bin/python tests/e2e_bank_summary.py http://127.0.0.1:8571
"""
import sys

from playwright.sync_api import sync_playwright

from capture_screens import app_frame


def main(url):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={'width': 1440, 'height': 810})
        page.goto(url)
        frame = app_frame(page)
        frame.evaluate("() => {user.dbFavoritesOnly=false;user.dbQuery='';COMPICK.go('90:337');COMPICK.save();COMPICK.render();}")
        frame.locator('.cp-model-select').select_option('finance')
        summary = frame.locator('[data-name="My scorecard summary"]')
        assert '내 중요도와 별개' in summary.inner_text()
        assert '수익성 15%' in summary.inner_text() and '자산건전성 40%' in summary.inner_text()
        assert '남은 비중으로 계산' not in summary.inner_text()
        assert summary.locator('svg').count() == 0, '개인 중요도 그래프가 남아 있음'
        assert summary.locator('.tf-compare').count() == 1
        frame.locator('.cp-model-select').select_option('general')
        assert '내 중요도와 별개' not in summary.inner_text()
        assert '선택 기준' in summary.inner_text()
        assert summary.locator('.tf-compare').count() == 1
        frame.locator('.cp-model-select').select_option('finance')
        assert '내 중요도와 별개' in summary.inner_text()
        assert summary.locator('.tf-compare').count() == 1
        print('PASS 은행 설명·중요도 그래프 제거·일반 탭 복원·비교함 단일 표시')
        held = frame.evaluate("() => COMPICKDataInternals.reports('finance').find(r => r.card.bank_score_status !== 'scored')?.card.corp_code")
        if held:
            frame.evaluate("code => {user.dbKind='finance';user.dbSelected=code;COMPICK.go('92:3712');COMPICK.save();COMPICK.render();}", held)
            text = frame.locator('.km-talk').inner_text()
            assert '비교 보류' in text and '자료가 모자라' not in text, text
            assert '30%' in text, text
            print('PASS 보류 은행의 실제 사유 표시')
        browser.close()


if __name__ == '__main__':
    main(sys.argv[1])
