/* Keep navigation outside the scrolling content plane, including at mobile widths. */
const MIN_FIT = 0.7;
window.COMPICKScroll = {
  layout({app, root, height, scale, view}) {
    const community = !!root.querySelector('.lv-board');
    const navigation = root.querySelector(':scope > [data-name="Global navigation"]');
    const navHeight = navigation ? navigation.offsetTop + navigation.offsetHeight : 0;
    const children = [...root.children].filter(node => node !== navigation);
    const geometry = children.map(node => ({node, top: node.offsetTop, left: node.offsetLeft, width: node.offsetWidth}));
    const contentBottom = Math.max(height, ...children.map(node => node.offsetTop + Math.max(node.offsetHeight, node.scrollHeight)));
    const frameHeight = Math.max(1, view.height - 2);
    const canvasHeight = frameHeight / scale;
    const scroller = document.createElement('div');
    scroller.className = 'node content-scroll';
    scroller.dataset.nodeId = '__content-scroll';
    scroller.setAttribute('role', 'region');
    scroller.setAttribute('aria-label', '페이지 내용');
    scroller.tabIndex = 0;
    Object.assign(scroller.style, {top: navHeight + 'px', left: '0px', width: '100%', height: Math.max(1, canvasHeight - navHeight) + 'px'});
    const canvas = document.createElement('div');
    canvas.className = 'content-plane';
    canvas.style.height = Math.max(0, contentBottom - navHeight) + 'px';
    geometry.forEach(({node, top, left, width}) => {
      Object.assign(node.style, {position: 'absolute', top: top - navHeight + 'px', left: left + 'px', width: width + 'px'});
      canvas.append(node);
    });
    scroller.append(canvas);
    root.append(scroller);
    root.classList.add('fixed-navigation-layout');
    Object.assign(root.style, {height: canvasHeight + 'px', minHeight: '0px', overflow: 'hidden'});
    if (navigation) Object.assign(navigation.style, {position: 'absolute', top: '0px', zIndex: '100'});
    app.style.height = frameHeight + 'px';
    // 내용 길이가 바뀌어도 배율을 바꾸지 않는다. 넘치는 내용은 안쪽에서 스크롤한다.
    let available = Math.max(1, canvasHeight - navHeight);
    this.syncAvailable = null;
    scroller.classList.remove('fit-locked', 'fit-scaled');
    scroller.style.overflowY = 'auto';
    // 2026-11-01: 기업 탐색은 한 화면에 다 보이게 한다. 목록 칸을 늘 4줄 높이로 고정해 두었으므로(쪽·검색에 따라 높이가 변하지 않음)
    // 넘치는 만큼만 한 번 줄이고, 줄인 뒤에는 안쪽 스크롤을 끈다. 70%보다 더 줄여야 하면 70%에서 멈추고 스크롤을 남긴다.
    // 2026-11-02 윤호 모바일 피드백: 휴대폰에서는 줄이지 않는다. 70%까지 줄어 글자가 작아지고, 줄인 만큼 아래에 빈 스크롤이 남았다
    let fit = 1;
    if (root.classList.contains('cp-explorer') && view.width > 700) {
      // 실제로 그려진 위치로 잰다(여백·테두리까지). 화면 배율(scale)을 나눠 설계 단위로 바꾼다
      const planeTop = canvas.getBoundingClientRect().top;
      // 출처 줄(Page footer)은 화면 맨 아래에 붙도록 따로 배치되므로 빼고 재고, 그 높이만 더한다
      const footer = canvas.querySelector('[data-name^="Page footer"]');
      const drawn = Math.max(0, ...[...canvas.querySelectorAll(':scope > *, :scope > * > *')].filter(n => n !== footer).map(n => n.getBoundingClientRect().bottom));
      const need = (drawn - planeTop) / scale + 16 + (footer ? footer.offsetHeight + 24 : 0);
      fit = need > available ? Math.max(MIN_FIT, available / need) : 1;
      if (fit < 1) Object.assign(canvas.style, {transformOrigin: 'top center', transform: `scale(${fit})`});
      if (fit > MIN_FIT) {
        // 다 들어오면 몇 px 남는 여백 때문에 생기던 작은 스크롤(끝에서 튕김)도 없앤다
        Object.assign(canvas.style, {height: available + 'px'});
        scroller.style.overflowY = 'hidden';
        if (fit < 1) scroller.classList.add('fit-scaled');
        return frameHeight;
      }
    }
    const grow = () => {
      if (!root.isConnected) return;
      const bottom = Math.max(0, ...geometry.map(({node}) => node.offsetTop + Math.max(node.offsetHeight, node.scrollHeight)));
      const next = Math.ceil(Math.max(available, bottom));
      if (canvas.offsetHeight !== next) canvas.style.height = `${next}px`;
      // 배율로 줄였으면(transform은 자리 크기를 줄이지 않는다) 줄어든 만큼 아래 빈 스크롤을 없앤다
      canvas.style.marginBottom = fit < 1 ? `${-Math.floor(next * (1 - fit))}px` : '';
    };
    this.syncAvailable = nextAvailable => {
      available = nextAvailable;
      grow();
    };
    this.observer?.disconnect();
    if (window.ResizeObserver) {
      this.observer = new ResizeObserver(grow);
      geometry.forEach(({node}) => this.observer.observe(node));
    }
    requestAnimationFrame(grow);
    return frameHeight;
  }
};
