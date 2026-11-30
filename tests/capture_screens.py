"""COMPICK 화면 캡처 (디자인 리뷰용). 실행 중인 앱 주소와 저장 폴더를 받는다.

  .venv/bin/python tests/capture_screens.py http://127.0.0.1:8520 <out_dir>

화면 이동은 앱의 COMPICK.go(screenId)를 쓴다. 모바일 크기에서는 앱이 짝 화면(M ·)으로 바꾼다.
"""
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

VIEWPORTS = {'d1440': (1440, 810), 'd1280': (1280, 720), 'm390': (390, 844)}
A, B = '00634728', '00260745'  # 이크레더블, 서울평가정보 (회사 점수 1·2위)
SCREENS = [
    ('01_home', "COMPICK.go('90:2')"),
    ('02_criteria1', "COMPICK.go('92:3173')"),
    ('03_criteria4', "COMPICK.go('92:3404')"),
    ('04_scorecard', "COMPICK.go('90:77')"),
    ('05_explorer', "user.dbFavoritesOnly=false;COMPICK.go('90:337')"),
    ('06_favorites', "user.dbFavorites=['general:%s','general:%s'];user.dbFavoritesOnly=true;COMPICK.go('90:337')" % (A, B)),
    ('07_compare', "user.dbCompare=[{kind:'general',code:'%s'},{kind:'general',code:'%s'}];COMPICK.go('92:4558')" % (A, B)),
    ('08_report', "user.dbKind='general';user.dbSelected='%s';COMPICK.go('92:3712')" % A),
    ('09_news', "COMPICK.go('430:96275')"),
    ('10_community', "COMPICK.go('382:89315')"),
]


def app_frame(page):
    for _ in range(60):
        for f in page.frames:
            try:
                if f.evaluate('!!window.COMPICK'):
                    return f
            except Exception:
                pass
        time.sleep(0.5)
    raise RuntimeError('COMPICK frame not found')


def main(url: str, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for vp, (w, h) in VIEWPORTS.items():
            page = browser.new_page(viewport={'width': w, 'height': h}, device_scale_factor=1)
            page.goto(url)
            frame = app_frame(page)
            time.sleep(2)
            for name, js in SCREENS:
                frame.evaluate(js + ';COMPICK.save&&COMPICK.save();COMPICK.render();')
                time.sleep(1.2)
                page.screenshot(path=str(out / f'{name}_{vp}.png'), full_page=(vp == 'm390'))
            page.close()
        browser.close()
    print('saved', len(list(out.glob('*.png'))), 'screens to', out)


if __name__ == '__main__':
    main(sys.argv[1], Path(sys.argv[2]))
