/* 2026-10-29 열린 탭에 옛 화면이 남는 문제: Streamlit은 화면 틀(iframe)을 탭을 새로 고칠 때까지 그대로 쓴다.
   서버가 보내는 ui_version(index.html 해시)이 처음 본 값과 달라지면 한 번만 새로 고친다. 상태는 COMPICK.save로 이미 저장돼 있다. */
(() => {
  let first = null, reloading = false;
  window.addEventListener('message', ev => {
    if (ev.data?.type !== 'streamlit:render' || reloading) return;
    const v = ev.data.args?.ui_version;
    if (!v) return;
    if (first == null) { first = v; return; }
    if (v !== first) {
      reloading = true;
      try { window.COMPICK?.save?.(); } catch (err) { /* 저장 실패해도 새로 고침은 한다 */ }
      setTimeout(() => location.reload(), 300);
    }
  });
})();
