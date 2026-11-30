"""화면에서 잘려서 못 보는 내용이 있는지 검사한다 (2026-10-29 승연: 화면 고정이어도 내용은 다 볼 수 있어야 함).

  .venv/bin/python tests/check_clipping.py http://127.0.0.1:8520

화면 10개 × 1440×810, 1280×720, 390×844에서 확인한다.
1. 내용 영역(.content-scroll)이 넘치는데 스크롤이 막혀 있으면 실패.
2. overflow가 hidden/clip인 상자에서 글자가 있는 자식이 상자 밖으로 4px 넘게 나가면 실패.
   (한 줄 말줄임 '…'과 막대그래프처럼 글자 없는 장식, 닫힌 <details>, 안쪽 스크롤 영역은 제외: 사용자가 열거나 스크롤해서 볼 수 있음)
실패가 하나라도 있으면 종료 코드 1.
"""
import json
import sys
import time

from playwright.sync_api import sync_playwright

from capture_screens import SCREENS, VIEWPORTS, app_frame

PROBE = r"""
() => {
  const out = [];
  const sc = document.querySelector('.content-scroll');
  if (sc) {
    const st = getComputedStyle(sc);
    const over = sc.scrollHeight - sc.clientHeight;
    if (over > 4 && !['auto', 'scroll'].includes(st.overflowY)) out.push({kind: 'scroll-locked', over});
    // reachability: after scrolling to the end, the lowest text must sit inside the visible area
    sc.scrollTop = sc.scrollHeight;
    const view = sc.getBoundingClientRect();
    let low = null;
    const folded = t => { const d = t.closest('details:not([open])'); return d && !t.closest('summary'); };
    const innerScroll = t => { for (let e = t.parentElement; e && e !== sc; e = e.parentElement) { const o = getComputedStyle(e).overflowY; if (o === 'auto' || o === 'scroll') return true; } return false; };
    for (const t of sc.querySelectorAll('*')) {
      if (![...t.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
      if (folded(t) || innerScroll(t)) continue;  // closed <details> and inner scroll areas are reachable by the user
      const r = t.getBoundingClientRect();
      if (r.height && (!low || r.bottom > low.r.bottom)) low = {r, text: t.textContent.trim().slice(0, 30)};
    }
    if (low && low.r.bottom > view.bottom + 4) out.push({kind: 'unreachable-bottom', by: Math.round(low.r.bottom - view.bottom), text: low.text});
    sc.scrollTop = 0;
  }
  const name = el => (el.getAttribute('data-name') || el.className || el.tagName).toString().slice(0, 60);
  for (const el of document.querySelectorAll('#app *')) {
    const st = getComputedStyle(el);
    if (!['hidden', 'clip'].includes(st.overflowY) && !['hidden', 'clip'].includes(st.overflow)) continue;
    if (el.classList.contains('content-scroll') || el.querySelector('.content-scroll')) continue;  // the screen frame: its inner scroller is checked below
    if (st.textOverflow === 'ellipsis' || st.whiteSpace === 'nowrap') continue;
    if (el.clientHeight < 24 || el.getClientRects().length === 0) continue;
    const box = el.getBoundingClientRect();
    let worst = 0, sample = '';
    for (const child of el.querySelectorAll('*')) {
      if (!child.childNodes.length || ![...child.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
      if (child.closest('details:not([open])') && !child.closest('summary')) continue;
      let hidden = false;  // mid-animation or hidden text (opacity 0, visibility hidden) is not seen by the user
      for (let e = child; e && e !== el; e = e.parentElement) { const cs = getComputedStyle(e); if (cs.opacity === '0' || cs.visibility === 'hidden') { hidden = true; break; } }
      if (hidden) continue;
      const r = child.getBoundingClientRect();
      if (r.width === 0 || r.height === 0) continue;
      const below = r.bottom - box.bottom, right = r.right - box.right;
      const d = Math.max(below, right);
      if (d > worst) { worst = d; sample = child.textContent.trim().slice(0, 30); }
    }
    if (worst > 4) out.push({kind: 'text-clipped', box: name(el), by: Math.round(worst), text: sample});
  }
  return out;
}
"""


def main(url: str) -> int:
    bad = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for vp, (w, h) in VIEWPORTS.items():
            page = browser.new_page(viewport={'width': w, 'height': h})
            page.goto(url)
            frame = app_frame(page)
            time.sleep(2)
            for name, js in SCREENS:
                frame.evaluate(js + ';COMPICK.save&&COMPICK.save();COMPICK.render();')
                time.sleep(1.2)
                for issue in frame.evaluate(PROBE):
                    bad.append({'screen': name, 'viewport': vp, **issue})
            page.close()
        browser.close()
    seen = set()
    for b in bad:
        key = (b['screen'], b['viewport'], b['kind'], b.get('box'))
        if key not in seen:
            seen.add(key)
            print(json.dumps(b, ensure_ascii=False))
    print('clipping issues:', len(seen))
    return 1 if seen else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
