"""화면에 보이는 문구를 화면별로 모은다 (문구 검토용).

  .venv/bin/python tests/collect_copy.py http://127.0.0.1:8520 <out.txt>

데이터에서 온 값(회사명, 숫자, 기사 제목)도 섞여 나오므로, 고칠 대상은 사람이 고른다.
"""
import sys
import time

from playwright.sync_api import sync_playwright

from capture_screens import A, B, SCREENS, app_frame

TEXTS = r"""
() => {
  const seen = new Set(), out = [];
  const walker = document.createTreeWalker(document.querySelector('#app'), NodeFilter.SHOW_TEXT);
  let n;
  while ((n = walker.nextNode())) {
    const t = n.nodeValue.replace(/\s+/g, ' ').trim();
    if (!t || seen.has(t)) continue;
    const el = n.parentElement, cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || el.closest('[aria-hidden="true"]')) continue;
    seen.add(t); out.push(t);
  }
  return out;
}
"""


def main(url: str, dst: str) -> None:
    lines = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={'width': 1440, 'height': 810})
        page.goto(url)
        frame = app_frame(page)
        time.sleep(2)
        extra = [('11_compare_box_status', "user.dbCompare=[{kind:'general',code:'%s'},{kind:'general',code:'%s'}];COMPICK.go('90:77')" % (A, B))]
        for name, js in SCREENS + extra:
            frame.evaluate(js + ';COMPICK.render();')
            time.sleep(1.5)
            lines.append('### ' + name)
            lines.extend(frame.evaluate(TEXTS))
        browser.close()
    with open(dst, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    print('lines', len(lines), '->', dst)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
