"""실제 Streamlit iframe의 금융 분석 수정 사항과 네 탭을 검증·캡처한다.

  .venv/bin/python tests/verify_financial_analysis_modal.py http://127.0.0.1:8611 /tmp/fa_fix
"""
import json
from pathlib import Path
import re
import sys

from playwright.sync_api import expect, sync_playwright

from capture_screens import app_frame
from check_word_breaks import PROBE

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from financial_analysis import load_financial_analysis


def focus_wrap(frame, page):
    dialog = frame.locator('.fa-dialog')
    # Test both collapsed and expanded disclosures: their source links change the end.
    for expanded in (False, True):
        dialog.locator('details').evaluate_all('(ns, open) => ns.forEach(n => n.open = open)', expanded)
        dialog.locator('.fa-close').focus()
        page.keyboard.press('Shift+Tab')
        assert frame.evaluate("() => document.activeElement !== document.querySelector('.fa-close') && !!document.activeElement.closest('.fa-dialog')")
        page.keyboard.press('Tab')
        expect(dialog.locator('.fa-close')).to_be_focused()
        # Start at the final visible source link or disclosure summary.
        last = dialog.locator('.fa-sources a').last if expanded else dialog.locator('summary').last
        last.focus()
        page.keyboard.press('Tab')
        expect(dialog.locator('.fa-close')).to_be_focused()
        page.keyboard.press('Shift+Tab')
        expect(last).to_be_focused()
    dialog.locator('details').evaluate_all('(ns) => ns.forEach(n => n.open = false)')


def main(url, out):
    out.mkdir(parents=True, exist_ok=True)
    data = load_financial_analysis()
    sbi = next(b for b in data['finance']['banks'] if b['name'] == 'SBI')
    held = next(b for b in data['finance']['banks'] if b['years'][-1]['status'] == 'withheld')
    errors, breaks = [], []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            for width in (1440, 390):
                page = browser.new_page(viewport={'width': width, 'height': 1000})
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto(url)
                frame = app_frame(page)
                frame.evaluate("() => { user.dbKind='general'; user.dbSelected='00634728'; COMPICK.go('92:3712'); COMPICK.render(); }")
                expect(frame.locator('.fa-entry')).to_have_count(1)
                frame.locator('.fa-entry').focus()
                frame.evaluate("window.COMPICKFinancialAnalysis.open('general','00634728')")
                dialog = frame.locator('.fa-dialog')
                expect(dialog).to_be_visible()
                for tab in ('general', 'finance', 'change', 'business'):
                    frame.locator('#fa-tab-' + tab).click()
                    frame.locator('#fa-year').select_option('2025')
                    if tab in ('finance', 'change'):
                        frame.locator('#fa-company').select_option(sbi['code'])
                    if tab == 'general':
                        expect(dialog.locator('.fa-scatter-point')).to_have_count(34)
                        count = dialog.locator('.fa-scatter-edge').count()
                        expect(dialog.locator('.fa-axis-note')).to_have_text(f'축 밖 {count}곳, 아래 표에서 확인')
                        edge = dialog.locator('[data-fa-code="00978075"]')
                        expect(edge).to_have_class('fa-scatter-point fa-scatter-edge')
                        expect(edge).to_have_attribute('x', '57')
                        expect(edge).to_have_attribute('aria-label', re.compile('-571.42%.*-513.12%'))
                        assert '-571.42' in dialog.locator('table').first.text_content()
                        for year in ('2023', '2024', '2025'):
                            frame.locator('#fa-year').select_option(year)
                            expect(dialog.locator('[data-fa-code="00978075"]')).to_have_attribute('x', '57')
                    elif tab == 'change':
                        expect(dialog.locator('.fa-rounding-note')).to_be_visible()
                        assert '0.01점' in dialog.locator('.fa-rounding-note').inner_text()
                    elif tab == 'business':
                        expect(dialog.locator('.fa-waterfall-amount')).to_have_count(8)
                        amounts = dialog.locator('.fa-waterfall').first.locator('.fa-waterfall-amount').all_text_contents()
                        assert amounts == ['143.3억원', '+15.1억원', '-8.9억원', '149.4억원'], amounts
                    focus_wrap(frame, page)
                    # Expand all tables and sources for the word-break probe.
                    dialog.locator('details').evaluate_all('(ns) => ns.forEach(n => n.open = true)')
                    hits = frame.evaluate(PROBE.replace('createTreeWalker(document.body,', "createTreeWalker(document.querySelector('.fa-dialog'),"))
                    breaks.extend({'width': width, 'tab': tab, **hit} for hit in hits)
                    assert dialog.evaluate('(n) => n.scrollWidth <= n.clientWidth + 1')
                    dialog.locator('details').evaluate_all('(ns) => ns.forEach(n => n.open = false)')
                    dialog.evaluate('(n) => n.scrollTop = 0')
                    page.screenshot(path=str(out / f'financial_{tab}_{width}.png'))
                    print('PASS', width, tab, 'focus wrap, word breaks', len(hits), flush=True)
                for tab in ('finance', 'change'):
                    frame.locator('#fa-tab-' + tab).click()
                    frame.locator('#fa-company').select_option(held['code'])
                    notice = dialog.locator('.fa-notice').first.inner_text()
                    assert notice.count('비교 보류') == 1 and notice.endswith('.'), notice
                dialog.press('Escape')
                expect(frame.locator('.fa-dialog')).to_have_count(0)
                expect(frame.locator('.fa-entry')).to_be_focused()
                page.close()
        finally:
            browser.close()
    assert not errors, errors
    assert not breaks, json.dumps(breaks, ensure_ascii=False)
    print('PASS: 4 tabs × 2 widths, iframe focus wrap/Escape/return, outliers, amounts, rounding, withheld text')


if __name__ == '__main__':
    main(sys.argv[1], Path(sys.argv[2] if len(sys.argv) > 2 else '/tmp/fa_fix'))
