/* Motion remains independent of the source layout and score calculations. */
(() => {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  const ease = 'cubic-bezier(.22,1,.36,1)';
  let previousScreen, previousWidth, pendingClose;
  function mobileNavigation(root, screen) {
    if (!screen.n.startsWith('M')) return;
    // 커뮤니티는 메뉴에서 이동한다. 모바일 머리에는 로고·로그인·메뉴만 둔다.
    root.querySelectorAll('[data-name="Global navigation"] [data-name="Navigation item / 커뮤니티"]').forEach(n => n.remove());
    if (!screen.n.endsWith('도구 · menu')) return;
    const panel = root.querySelector('[data-name="Dialog panel"]');
    if (!panel) return;
    const community = panel.querySelector('[data-name="Menu / 커뮤니티"]');
    if (community) { community.textContent = '커뮤니티'; community.setAttribute('aria-label', '커뮤니티'); }
    const labels = new Set(['홈', '내 점수표', '기업 탐색', '기업 비교', '커뮤니티', '뉴스']);
    [...panel.children].filter(n => labels.has(n.textContent.trim())).forEach(n => {
      n.classList.remove('ui-accent', 'ui-nav-current');
      n.classList.add('ui-mobile-menu-item');
      n.setAttribute('aria-label', n.textContent.trim());
    });
  }
  function applyReferenceStyle(app, root, screen) {
    root.classList.add('lovable-ui');
    app.style.background = app.style.background.replaceAll('#f7f8fa', '#fbfaf7').replaceAll('rgb(247, 248, 250)', 'rgb(251, 250, 247)');
    const section = root.classList.contains('cp-favorites-page') ? '기업 비교' : /성향|적성|흥미|직업가치관/.test(screen.n) ? '성향 분석' : /커뮤니티|게시글|댓글/.test(screen.n) ? '커뮤니티' : /뉴스|기사/.test(screen.n) ? '뉴스' : /내 기준|개인 점수표|중요도/.test(screen.n) ? '내 점수표' : /비교/.test(screen.n) ? '기업 비교' : /기업|검색|급여|통근|출퇴근/.test(screen.n) ? '기업 탐색' : '';
    root.querySelectorAll('[data-name]').forEach(node => {
      const style = getComputedStyle(node), bg = style.backgroundColor;
      if (bg === 'rgb(247, 248, 250)') node.classList.add('ui-canvas');
      if (parseFloat(style.borderRadius) >= 10 && node.offsetWidth > 120 && node.offsetHeight > 50 && bg === 'rgb(255, 255, 255)' && !node.closest('.interactive')) node.classList.add('ui-card');
      if (bg === 'rgb(255, 188, 0)' || bg === 'rgb(255, 192, 0)') node.classList.add('ui-accent');
      if (node.dataset.name.startsWith('Navigation item / ')) {
        node.classList.add('ui-nav-item');
        if (node.dataset.name === 'Navigation item / ' + section) { node.classList.add('ui-nav-current'); node.setAttribute('aria-current', 'page'); }
      }
    });
  }
  const animate = (node, frames, duration = 300) => {
    if (reduce.matches) return null;
    return node.animate(frames, {duration, easing: ease});
  };
  window.COMPICKMotion = {
    prepare(app) {
      // A navigation during a disclosure animation must not reopen the old page.
      if (pendingClose) { pendingClose.cancel(); pendingClose = null; }
      const root = app.querySelector('.screen');
      const focused = document.activeElement?.closest('[data-node-id]');
      return {
        focusId: focused?.dataset.nodeId,
        disclosureOpen: root?.querySelector('.report-details-toggle')?.getAttribute('aria-expanded') === 'true',
        bars: new Map([...app.querySelectorAll('[data-name="Weight bar"]')].map(n => [n.dataset.nodeId, n.getBoundingClientRect().width]))
      };
    },
    finish(app, root, before, {screen, viewport}) {
      mobileNavigation(root, screen);
      applyReferenceStyle(app, root, screen);
      const navigation = previousScreen !== screen.id && previousWidth === viewport.width;
      const first = previousScreen === undefined;
      // 11/04: 화면 전체를 투명도 0에서 올리면 보고서에 들어갈 때 한 번 깜박인다. 보고서 화면은 바로 보여 준다
      const steady = /기업 보고서|기업 분석 보고서 미리보기/.test(screen.n);
      previousScreen = screen.id;
      previousWidth = viewport.width;
      root.querySelectorAll('.interactive').forEach(node => {
        if (node.parentElement?.closest('.interactive')) return;
        const style = getComputedStyle(node);
        node.classList.add(parseFloat(style.borderRadius) >= 6 ? 'motion-action' : 'motion-link');
      });
      if ((navigation || first) && !steady) {
        animate(root, [{opacity: 0}, {opacity: 1}], 260);
        const panels = [...root.querySelectorAll('[data-name]')].filter(node => {
          const style = getComputedStyle(node);
          return parseFloat(style.borderRadius) >= 12 && node.offsetWidth > 200 && node.offsetHeight > 60 && !node.closest('.interactive');
        });
        panels.slice(0, 10).forEach((node, index) => {
          if (panels.some(parent => parent !== node && parent.contains(node))) return;
          if (!reduce.matches) node.animate([{opacity: 0, translate: '0 9px'}, {opacity: 1, translate: '0 0'}], {duration: 340, delay: Math.min(index * 25, 100), easing: ease, fill: 'backwards'});
        });
      }
      root.querySelectorAll('[data-name="Weight bar"]').forEach(node => {
        const width = node.getBoundingClientRect().width;
        const old = before?.bars.get(node.dataset.nodeId);
        if ((navigation || first) && !steady || old !== undefined && Math.abs(old - width) > 1) {
          node.style.transformOrigin = 'left center';
          animate(node, [{scale: `${old === undefined ? 0 : old / Math.max(width, 1)} 1`}, {scale: '1 1'}], 420);
        }
      });
      const body = root.querySelector('.report-details-body');
      if (body && !body.hidden && !before?.disclosureOpen && !navigation) {
        const height = body.scrollHeight;
        body.style.overflow = 'hidden';
        const motion = animate(body, [{height: '0px', opacity: 0}, {height: height + 'px', opacity: 1}], 260);
        const restore = () => { body.style.overflow = ''; };
        if (motion) motion.finished.then(restore, restore); else restore();
      }
      if (!navigation && before?.focusId) {
        const target = root.querySelector(`[data-node-id="${CSS.escape(before.focusId)}"]`);
        if (target?.matches('[tabindex],input,textarea,button')) target.focus({preventScroll: true});
      }
    },
    toggleDisclosure(button, body, commit) {
      if (body.hidden || reduce.matches) { commit(); return; }
      if (pendingClose) return;
      body.getAnimations().forEach(animation => animation.finish());
      body.style.overflow = 'hidden';
      button.disabled = true;
      pendingClose = animate(body, [{height: body.scrollHeight + 'px', opacity: 1}, {height: '0px', opacity: 0}], 220);
      const closing = pendingClose;
      closing.finished.then(() => { if (pendingClose === closing) { pendingClose = null; commit(); } }, () => { button.disabled = false; body.style.overflow = ''; });
    }
  };
})();
