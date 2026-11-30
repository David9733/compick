"""11/04 로컬 시험에서 나온 화면 문제의 회귀 방지. 실행: .venv/bin/python -m pytest tests/test_local_feedback.py -q"""
from pathlib import Path

FRONT = Path(__file__).resolve().parents[1] / 'frontend'


def read(name):
    return (FRONT / name).read_text(encoding='utf-8')


def test_news_reply_fills_only_the_news_box_on_company_detail():
    assert 'COMPICKDetailNews' in read('team-fixes-1029.js')
    assert 'COMPICKDetailNews?.fill()' in read('app.js')


def test_commute_reply_for_other_company_does_not_redraw_company_detail():
    assert 'otherCompanyCommute' in read('app.js')


def test_industry_picker_stays_inside_favorites():
    bridge = read('data-bridge.js')
    assert 'dbFavoritesKind' in bridge
    assert "state().dbFavoritesOnly=false;state().dbExplorerKind=key" not in bridge


def test_report_screens_skip_whole_screen_fade():
    # 화면 전체를 투명도 0에서 다시 보이게 하면 보고서 진입 때 한 번 깜박인다
    source = read('experience.js')
    assert "const steady = /기업 보고서|기업 분석 보고서 미리보기/.test(screen.n)" in source
    assert 'if ((navigation || first) && !steady) {' in source


def test_report_iframe_stays_hidden_until_paper_style_is_applied():
    source = read('company-report.js')
    assert "frame.style.visibility='hidden'" in source
    assert "if(!frame.getAttribute('src'))return;" in source
    assert "frame.style.visibility='';" in source
