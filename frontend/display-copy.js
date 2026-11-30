/* Presentation copy only: keep model keys, state, URLs and data attributes intact. */
(() => {
  const pairs={
    '급여·복리후생':'급여 및 복리후생','급여·복지':'급여 및 복지',
    '회사·사업':'회사 및 사업','고용 안정·채용 조건':'고용 안정 및 채용 조건',
    '근무지·출퇴근':'근무지 및 출퇴근','조직문화·구성원':'조직문화 및 구성원',
    '근무 조건·워라밸':'근무 조건 및 워라밸','직무·성장 기회':'직무 및 성장 기회',
    '핀테크·금융IT':'핀테크 및 금융IT','자료·산정 기준':'자료 및 산정 기준',
    '자료 안내·유의사항':'자료 안내 및 유의사항','공시·공개 자료':'공시 및 공개 자료',
    '공시·보도':'공시 및 보도',
    // 2026-10-30 리뷰: 분석 창에서 '·'가 ', '로 바뀌어 두 항목처럼 읽혔다
    '현금·이익 차이':'현금과 이익의 차이','이익·현금':'이익과 현금','금리차·대손':'금리차와 대손','운용·조달':'운용과 조달',
    'COMPICK · FINANCIAL DATA':'COMPICK FINANCIAL DATA',
    // DB 라벨 맞춤법(총자산이익율·자기자본이익율)은 화면에서만 바로잡는다. DB는 적재 코드에서 고칠 것(2026-10-30)
    '총자산이익율':'총자산이익률','자기자본이익율':'자기자본이익률'
  };
  const format=text=>{for(const [from,to] of Object.entries(pairs))text=text.split(from).join(to);return text.replace(/\s*·\s*/g,', ');};
  function apply(root=document.body){
    const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);let node;
    while((node=walker.nextNode())){
      if(!(node.nodeValue.includes('·')||node.nodeValue.includes('이익율'))||node.parentElement?.closest('script,style,textarea,.rss-chip,.lv-card-title,.lv-detail-title,.lv-body,.lv-preview,.lv-comment-body,.lv-company,.lv-nick,.lv-notes-item'))continue;  // 2026-10-30: 사용자가 쓴 글·닉네임은 그대로 둔다
      const option=node.parentElement?.closest('option');
      if(option&&!option.hasAttribute('value'))option.setAttribute('value',option.value);
      node.nodeValue=format(node.nodeValue);
    }
    root.querySelectorAll('[title],[placeholder],[alt]').forEach(element=>{
      for(const attr of ['title','placeholder','alt']){const value=element.getAttribute(attr);if(value?.includes('·'))element.setAttribute(attr,format(value));}
    });
  }
  new MutationObserver(()=>apply()).observe(document.body,{subtree:true,childList:true,characterData:true});
  window.COMPICKCopy={format,apply};apply();
})();
