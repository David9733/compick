"""분리 runtime 임시 서버의 금융분석 모달을 실제 브라우저에서 검증한다.

.venv/bin/python tests/e2e_financial_analysis.py http://127.0.0.1:8572 <capture_dir>
읽기 전용 화면 검증이며 가입·로그인·글쓰기·공시 DB 변경은 하지 않는다.
"""
import json
from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))  # 서버 코드
from financial_analysis import load_financial_analysis
from capture_screens import app_frame
from check_word_breaks import PROBE

A, B = '00634728', '00260745'


def navigate(frame, screen):
    frame.evaluate("screen => {user.dbKind='general';user.dbSelected='00634728';user.dbCompare=[{kind:'general',code:'00634728'},{kind:'general',code:'00260745'}];COMPICK.go(screen);COMPICK.save();COMPICK.render();}", screen)


def open_entry(frame, screen, width=None, issues=None):
    navigate(frame, screen)
    entry = frame.locator('.fa-entry')
    expect(entry).to_have_count(1)
    if issues is not None:
        broken = frame.evaluate(PROBE)
        issues.extend({'width': width, 'screen': screen, **hit} for hit in broken)
        print('ENTRY WORD BREAKS', width, screen, len(broken), flush=True)
    entry.click()
    expect(frame.locator('.fa-dialog[open]')).to_have_count(1)
    return frame.locator('.fa-dialog')


def close(frame):
    frame.locator('.fa-dialog').press('Escape')
    expect(frame.locator('.fa-dialog')).to_have_count(0)
    expect(frame.locator('.fa-entry')).to_be_focused()


def inspect(frame, width, tab, issues):
    modal = frame.locator('.fa-dialog')
    # 원문 출처와 산점도 대안 표도 펼쳐 줄바꿈을 검사한다.
    modal.locator('details').evaluate_all('(ns) => ns.forEach(n => n.open = true)')
    broken = frame.evaluate(PROBE)
    if broken:
        issues.extend({'width': width, 'tab': tab, **hit} for hit in broken)
    box = modal.evaluate('(n) => ({client:n.clientWidth, scroll:n.scrollWidth})')
    assert box['scroll'] <= box['client'] + 1, (width, tab, box)
    assert frame.evaluate('() => document.body.scrollWidth <= window.innerWidth + 1')
    assert '패키지 기록 시점' in modal.inner_text()
    assert '원문 수집 시각이나 실시간 갱신 시각과는 달라요' in modal.inner_text()
    print('PASS', width, tab, '단어 줄바꿈', len(broken), '수평 넘침 없음', flush=True)


def main(url, out):
    out.mkdir(parents=True, exist_ok=True)
    analysis = load_financial_analysis()
    lapichi = next(c for c in analysis['general']['companies'] if c['name'] == '라피치')
    expected = {c['name'] for c in analysis['general']['companies'] if c['industry'] == lapichi['industry']
                and any(y['year'] == 2025 and y['net_margin'] is not None and y['cash_margin'] is not None for y in c['years'])}
    sbi = next(c for c in analysis['finance']['banks'] if c['name'] == 'SBI')
    held = next(c for c in analysis['finance']['banks'] if c['years'][-1]['status'] == 'withheld')
    issues, errors = [], []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width in [390, 1440]:
            context = browser.new_context(viewport={'width': width, 'height': 900})
            page = context.new_page()
            page.on('pageerror', lambda err: errors.append(str(err)))
            page.goto(url)
            frame = app_frame(page)
            # 기존 탐색·상세·보고서·비교 네 진입점이 모두 실제 클릭 가능한지 확인한다.
            for screen in ['90:337', '92:3712', '127:528', '92:4558']:
                open_entry(frame, screen, width, issues)
                close(frame)
                print('PASS', width, '진입점', screen, 'Escape·초점 복귀', flush=True)
            open_entry(frame, '90:337')
            frame.locator('#fa-tab-general').click()
            frame.locator('#fa-year').select_option('2025')
            frame.locator('#fa-company').select_option(lapichi['code'])
            original = frame.evaluate("() => JSON.stringify({importance:['회사·사업 현황','고용 안정·채용 조건','급여·복리후생','근무지·출퇴근'].map(n=>COMPICK.named('입력값/'+n)),compare:user.dbCompare,scores:COMPICKDataInternals.reports('all').map(r=>[r.kind,r.card.corp_code,r.card.company_score,r.card.employment_score,r.card.pay_score,r.card.bank_score])})")
            assert frame.locator('.fa-scatter-point').count() == 34
            frame.locator('#fa-scope').select_option('industry')
            assert frame.locator('.fa-scatter-point').count() == len(expected)
            scatter = frame.locator('.fa-panel > .fa-card').first
            names = set(scatter.locator('tbody tr th').all_text_contents())
            assert names == expected, (names, expected)
            assert f'{len(expected)}곳' in scatter.inner_text()
            assert '전체 업종을 대표하지 않아요' in scatter.inner_text()
            assert '순이익은 양수이고 영업활동현금흐름은 음수예요' in frame.locator('.fa-panel').inner_text()
            after = frame.evaluate("() => JSON.stringify({importance:['회사·사업 현황','고용 안정·채용 조건','급여·복리후생','근무지·출퇴근'].map(n=>COMPICK.named('입력값/'+n)),compare:user.dbCompare,scores:COMPICKDataInternals.reports('all').map(r=>[r.kind,r.card.corp_code,r.card.company_score,r.card.employment_score,r.card.pay_score,r.card.bank_score])})")
            assert original == after, '표시 필터가 기존 중요도·점수·비교함을 바꿈'
            inspect(frame, width, 'general', issues)
            page.screenshot(path=str(out / f'financial_general_{width}.png'))
            frame.locator('#fa-scope').select_option('all')
            assert frame.locator('.fa-scatter-point').count() == 34
            frame.locator('#fa-tab-general').focus()
            frame.locator('#fa-tab-general').press('ArrowRight')
            expect(frame.locator('#fa-tab-finance')).to_have_attribute('aria-selected', 'true')
            frame.locator('#fa-company').select_option(sbi['code'])
            assert '77' in frame.locator('.fa-panel').inner_text()
            inspect(frame, width, 'finance', issues)
            page.screenshot(path=str(out / f'financial_finance_{width}.png'))
            frame.locator('#fa-tab-finance').press('ArrowRight')
            expect(frame.locator('#fa-tab-change')).to_have_attribute('aria-selected', 'true')
            assert frame.locator('.fa-contribution').count() == 4
            text = frame.locator('.fa-panel').inner_text()
            for value in ['0.56', '0.80', '+0.24%p', '-18.18점']:
                assert value in text, value
            inspect(frame, width, 'change', issues)
            page.screenshot(path=str(out / f'financial_change_{width}.png'))
            frame.locator('#fa-year').select_option('2023')
            assert frame.locator('.fa-contribution').count() == 0
            frame.locator('#fa-year').select_option('2025')
            frame.locator('#fa-company').select_option(held['code'])
            assert frame.locator('.fa-contribution').count() == 0
            assert '비교 보류' in frame.locator('.fa-panel').inner_text()
            page.screenshot(path=str(out / f'financial_withheld_{width}.png'))
            close(frame)
            context.close()
        browser.close()
    assert not issues, json.dumps(issues, ensure_ascii=False)
    assert not errors, errors
    print('E2E PASS: 8개 진입점, 3탭×2폭, 동일업종 표시필터·n·원점수 불변, 첫연도·보류, 키보드·출처·줄바꿈·넘침', flush=True)


if __name__ == '__main__':
    main(sys.argv[1], Path(sys.argv[2]))
