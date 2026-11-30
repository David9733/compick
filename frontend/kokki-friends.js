/* 2026-10-31: 사이트 안내 캐릭터를 콕이로 통일한다. */
(function () {
  'use strict';
  function decorate() {
    const app = document.getElementById('app');
    if (!app) return;
    const host = app.querySelector('.cp-list-empty, .rss-empty, .lv-empty:has(.lv-empty-title)') ||
      Array.from(app.querySelectorAll('.cp-compare-body > p')).find(p => p.textContent.trim() === '아직 선택한 기업이 없습니다.');
    if (!host || host.querySelector('.fb-kokki, .km-mood')) return;
    const img = document.createElement('img');
    img.className = 'fb-kokki fb-kokki-empty';
    img.src = 'illustrations/kokki/kokki-curious.png';
    img.alt = ''; img.setAttribute('aria-hidden', 'true'); img.decoding = 'async';
    img.addEventListener('error', () => { img.style.display = 'none'; }, {once: true});
    host.prepend(img);
  }
  function start() {
    const app = document.getElementById('app'); if (!app) return;
    new MutationObserver(decorate).observe(app, {childList: true, subtree: true});
    decorate();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, {once: true});
  else start();
})();
