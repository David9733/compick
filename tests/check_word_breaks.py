"""단어 중간에서 줄이 끊긴 글자를 찾는다 (2026-10-29 승연: '한국기업평/가' 같은 줄바꿈 금지).

  .venv/bin/python tests/check_word_breaks.py http://127.0.0.1:8520

화면 10개 + 기업 상세(일반·저축은행) × 1440·1280·390. 띄어쓰기로 나눈 한 어절이 두 줄 이상에 걸치면 실패.
40자가 넘는 토큰(주소, 링크)은 뺀다. 실패가 하나라도 있으면 종료 코드 1.
"""
import json
import sys
import time

from playwright.sync_api import sync_playwright

from capture_screens import SCREENS, VIEWPORTS, app_frame

EXTRA = [('11_detail_general', "user.dbKind='general';user.dbSelected='00159342';COMPICK.go('92:3712')"),
         ('12_detail_bank', "user.dbKind='finance';user.dbSelected='fb232';COMPICK.go('92:3712')")]

PROBE = r"""
() => {
  const out = [], walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const el = n.parentElement;
    if (!el || !n.nodeValue.trim()) continue;
    const cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || cs.display === 'none' || el.closest('[aria-hidden="true"],script,style,svg')) continue;
    const re = /[^\s…·ㆍ\u200b\/]+/g; let m;
    while ((m = re.exec(n.nodeValue))) {
      const word = m[0];
      if (word.length < 2 || word.length > 40) continue;
      const r = document.createRange(); r.setStart(n, m.index); r.setEnd(n, m.index + word.length);
      const tops = [...new Set([...r.getClientRects()].filter(x => x.width > 0.5).map(x => Math.round(x.top / 3)))];
      if (tops.length > 1) {
        const b = el.getBoundingClientRect();
        out.push({word, tag: el.tagName.toLowerCase(), cls: String(el.className || '').slice(0, 60),
                  name: (el.closest('[data-name]') || {}).dataset?.name || '', width: Math.round(b.width)});
      }
    }
  }
  return out;
}
"""


def main(url: str) -> int:
    problems = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for vw, vh in VIEWPORTS.values():
            page = browser.new_page(viewport={'width': vw, 'height': vh})
            page.goto(url)
            frame = app_frame(page)
            time.sleep(2)
            for name, js in list(SCREENS) + EXTRA:
                frame.evaluate('() => { %s; COMPICK.save(); COMPICK.render(); }' % js)
                time.sleep(2.2)
                for hit in frame.evaluate(PROBE):
                    problems.append({'screen': name, 'viewport': vw, **hit})
            page.close()
        browser.close()
    seen = set()
    for x in problems:
        key = (x['screen'], x['viewport'], x['word'], x['cls'])
        if key in seen:
            continue
        seen.add(key)
        print(json.dumps(x, ensure_ascii=False))
    print('word breaks:', len(seen))
    return 1 if seen else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8520'))
