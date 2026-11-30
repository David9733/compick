/* Official Work24 test companion. Explanations/examples are COMPICK editorial content. */
(() => {
  const GUIDE='https://www.work.go.kr/consltJobCarpa/jobPsyExamNew/popup/adult/popExamAnne.do?tabId=aduNew&tabIdx=detail&popNo=7';
  const WORK24='https://www.work24.go.kr/wk/r/c/1000/jobPsyExamList.do';
  const factors=[
    {name:'언어력',count:43,meaning:'단어의 뜻과 글의 내용을 정확하게 이해하는 능력이에요.',use:'채용공고의 조건이나 업무 문서의 핵심을 읽는 장면을 떠올려 보세요.',types:[
      ['어휘력','단어의 의미와 단어 사이의 관계를 이해하는지 살펴봐요.','서로 비슷한 뜻을 가진 단어를 구별하는 방식입니다.','‘신중하다’를 설명하는 말로 ‘충분히 생각하고 조심스럽게 판단하다’를 떠올려 볼 수 있어요.'],
      ['문장독해력','글에 명시된 내용과 문장 사이의 연결을 파악하는지 살펴봐요.','글을 읽고 핵심, 조건, 글에서 알 수 있는 사실을 구별합니다.','“신청은 금요일까지이며 서류가 모두 도착해야 접수된다”에서 기한과 접수 조건을 따로 정리해 보세요.']]},
    {name:'수리력',count:26,meaning:'수로 표현된 문제를 계산하고 표·그래프의 정보를 읽는 능력이에요.',use:'매출 증감이나 비용, 인원 같은 수치 자료를 확인하는 장면과 연결해 보세요.',types:[
      ['계산능력','기본 연산을 이용해 수량 관계를 다루는지 살펴봐요.','필요한 수치와 연산을 구별해 계산하는 유형입니다.','한 상자에 8개씩 3상자가 있으면 전체 수량은 8×3으로 생각할 수 있어요.'],
      ['자료해석력','표·그래프에 담긴 수치의 의미를 읽는지 살펴봐요.','단위, 기준 시점, 항목 간 차이를 확인하는 유형입니다.','매출이 100에서 120으로 바뀌었다면 증가액 20과 증가율 20%를 구별해 보세요.']]},
    {name:'추리력',count:27,meaning:'주어진 정보에서 관계와 규칙을 찾아 논리적으로 추론하는 능력이에요.',use:'데이터의 패턴을 찾거나 조건에 맞는 결론을 검토하는 장면을 떠올려 보세요.',types:[
      ['수열추리력 1','숫자가 나열된 순서에서 규칙을 찾는지 살펴봐요.','앞뒤 숫자의 관계를 비교해 빈자리에 맞는 수를 생각합니다.','3, 6, 9, 12처럼 일정한 수만큼 커지는 관계를 찾아보는 예시예요.'],
      ['수열추리력 2','숫자 사이의 관계를 추론하는 또 하나의 하위검사예요.','검사 1과 2의 구체적인 제시 방식과 응답 방법은 공식 검사 화면의 지시를 확인하세요.','2, 4, 8, 16에서 인접한 수의 관계를 비교해 볼 수 있어요. 이 예시는 공식 검사 2의 출제 형식을 재현한 것이 아닙니다.'],
      ['도형추리력','도형 사이에서 바뀌는 규칙을 파악하는지 살펴봐요.','모양·방향·개수 등의 변화를 관찰하는 유형입니다.','화살표가 위→오른쪽→아래로 바뀌면 회전 방향의 규칙을 생각해 볼 수 있어요.']]},
    {name:'공간지각력',count:25,meaning:'물체의 위치·방향을 파악하고 회전하거나 합친 모습을 머릿속에 그리는 능력이에요.',use:'도면이나 부품 배치, 공간의 구조를 이해하는 장면과 연결해 보세요.',types:[
      ['조각맞추기','나뉜 조각과 전체 모양의 관계를 파악하는지 살펴봐요.','조각을 옮기거나 돌렸을 때 완성되는 형태를 생각합니다.','같은 크기의 직각삼각형 두 개를 붙여 정사각형이 되는 모습을 상상해 보세요.'],
      ['그림맞추기','그림의 부분과 전체, 방향 관계를 이해하는지 살펴봐요.','부분을 재배열하거나 방향을 바꾼 모습을 판단합니다.','지도 조각의 도로가 맞닿도록 방향과 위치를 바꾸는 장면을 떠올려 보세요.']]},
    {name:'사물지각력',count:30,meaning:'대상 사이의 같은 점과 다른 점을 빠르고 정확하게 구별하는 능력이에요.',use:'품목 코드 대조나 문서의 작은 차이를 찾는 장면과 연결해 보세요.',types:[
      ['사물지각력','여러 대상의 모양이나 표시를 비교하는 능력을 살펴봐요.','비슷한 대상 사이에서 차이를 놓치지 않는지 확인하는 유형입니다.','AB731과 AB713을 비교하면 마지막 두 숫자의 순서가 다르다는 것을 찾을 수 있어요.']]},
    {name:'상황판단력',count:45,meaning:'문제나 갈등이 있는 상황에서 더 적절한 대응을 판단하는 능력이에요.',use:'동료·고객과의 문제에서 어떤 대응을 선택할지 생각해 보세요.',types:[
      ['상황판단력','주어진 상황에서 여러 대응의 적절성을 판단하는지 살펴봐요.','상황의 조건과 관련된 사람들을 고려해 대안을 비교합니다.','납기 지연이 예상되는 상황에서 영향을 확인하고 담당자와 조율하는 등 가능한 대응을 비교해 보세요. 실제 검사의 정답 기준을 설명하는 예시는 아닙니다.']]},
    {name:'기계능력',count:15,meaning:'기계가 작동하는 방식과 물체의 움직임 원리를 이해하는 능력이에요.',use:'장치·도구·설비의 움직임을 이해하는 장면과 연결해 보세요.',types:[
      ['기계능력','장치의 구조와 움직임의 관계를 파악하는지 살펴봐요.','물체에 작용하는 힘이나 작동 원리를 생각하는 유형입니다.','맞물린 톱니바퀴 한 개가 시계 방향으로 돌면 옆 톱니는 반대 방향으로 도는 원리를 떠올려 보세요.']]},
    {name:'집중력',count:45,meaning:'방해되는 자극이 있어도 주의를 유지하며 과제를 처리하는 능력이에요.',use:'반복되는 자료 확인에서도 정확성을 유지하는 장면을 떠올려 보세요.',types:[
      ['집중력','관련 없는 자극 속에서도 필요한 정보에 주의를 유지하는지 살펴봐요.','주어진 기준을 유지하면서 반복적인 과제를 처리하는 유형입니다.','여러 기호가 섞인 줄에서 지정된 기호만 찾아 표시하는 장면을 생각해 보세요.']]},
    {name:'색채지각력',count:20,meaning:'색을 구분하고 두 색을 섞었을 때의 색을 추론하는 능력이에요.',use:'색상 차이나 색 조합을 다루는 작업과 연결해 보세요.',types:[
      ['색혼합','색을 혼합했을 때 생기는 결과를 추론하는지 살펴봐요.','어떤 색 혼합 조건인지 공식 지시를 먼저 읽어야 합니다.','물감과 빛은 혼합 원리가 달라요. 예를 들어 빨강과 초록 빛을 합치는 장면과 물감을 섞는 장면을 구별해 보세요.'],
      ['색구분','색의 차이를 구별하는지 살펴봐요.','비슷해 보이는 색 사이의 차이를 관찰하는 유형입니다.','같은 파랑 계열이라도 밝기와 선명도가 다른 두 색을 비교하는 장면을 떠올려 보세요.']]},
    {name:'문제해결능력',count:13,meaning:'문제를 분석하고 의사결정을 거쳐 실행할 수 있는 해결책을 찾는 능력이에요.',use:'원인 파악부터 대안 검토·실행 계획까지 이어지는 과정을 생각해 보세요.',types:[
      ['문제해결능력','문제의 조건을 정리하고 해결 방안을 판단하는지 살펴봐요.','목표·제약·대안의 효과를 종합해 보는 유형입니다.','주문 오류가 늘었다면 발생 단계와 원인을 확인하고, 가능한 개선안을 비교한 뒤 실행 방법을 정해 보세요.']]},
    {name:'사고유창력',count:2,meaning:'제한된 시간에 서로 다른 아이디어를 여러 개 떠올리는 능력이에요.',use:'해결책이나 기획안을 여러 방향으로 발상하는 장면과 연결해 보세요.',types:[
      ['사고유창력','주어진 조건에서 다양한 생각을 만들어 내는지 살펴봐요.','한 가지 생각에 머무르지 않고 다른 가능성을 떠올리는 유형입니다.','빈 상자를 수납함·전시 받침·고양이 놀이 공간 등으로 활용하는 아이디어를 생각해 볼 수 있어요. 공식 채점 기준이나 출제 문항은 아닙니다.']]}
  ];
  let page='intro';
  const opened=new Set();
  const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;};
  function redraw(reset=false){if(reset)delete activeScroll['__content-scroll'];else rememberScroll();COMPICK.render();}
  function button(label,action,primary=false){const b=el('button',primary?'sa-button sa-primary':'sa-button',label);b.type='button';b.addEventListener('click',action);return b;}
  function link(label,url,primary=false){const a=el('a',primary?'sa-button sa-primary':'sa-button',label+' ↗');a.href=url;a.target='_blank';a.rel='noopener noreferrer';return a;}
  function card(title,text){const n=el('section','sa-card');n.append(el('h2','',title));if(text)n.append(el('p','sa-muted',text));return n;}
  function details(id,title){const d=el('details','sa-method');d.open=opened.has(id);const s=el('summary','',title);s.addEventListener('click',e=>{e.preventDefault();if(opened.has(id))opened.delete(id);else opened.add(id);redraw();});d.append(s);return d;}
  function switchPage(next){page=next;redraw(true);}
  function intro(main){
    const hero=card('성인용 직업적성검사','내가 잘할 수 있는 일을 탐색하기 위해, 직업 수행에 필요한 여러 능력을 살펴보는 고용노동부·한국고용정보원의 검사입니다.');
    const facts=el('div','sa-facts');[['검사 대상','만 18세 이상'],['소요 시간','약 80분 · 시간 제한 있음'],['검사 구성','11개 적성요인'],['이용 요금','무료']].forEach(([a,b])=>{const f=el('div','sa-fact');f.append(el('span','sa-muted',a),el('strong','',b));facts.append(f);});hero.append(facts,link('고용24에서 검사하기',WORK24,true),link('공식 검사 안내',GUIDE),el('p','sa-muted','고용24 목록에서 ‘성인용 직업적성검사’를 찾아 ‘검사 실시’를 눌러 주세요. 로그인 등 응시 절차는 공식 사이트의 안내를 따릅니다.'));main.append(hero);
    const grid=el('div','sa-grid'),before=card('응시 전 준비','충분한 시간을 확보하고 방해받지 않는 환경에서 시작해 주세요.');
    const list=el('ol','sa-steps');['PC에서 공식 검사 안내를 확인해 주세요.','각 하위검사의 설명·연습과 제한 시간을 먼저 읽어 주세요.','실제 문항의 응답 방식과 사용 가능한 도구는 공식 지시를 따라 주세요.','검사 후 공식 결과표에서 적성요인별 점수와 추천 직업을 확인해 주세요.'].forEach(t=>list.append(el('li','',t)));before.append(list);
    const after=card('검사로 알 수 있는 것','11개 능력의 상대적인 수준과 적성에 맞는 직업분야를 살펴볼 수 있어요.');after.append(el('p','','적성은 ‘할 수 있는 능력’, 흥미는 ‘하고 싶은 일’, 가치관은 ‘중요하게 여기는 조건’과 관련돼요. 직업을 선택할 때 함께 살펴보세요.'),button('결과표 읽는 방법',()=>switchPage('results')));grid.append(before,after);main.append(grid);
    main.append(el('p','sa-disclaimer','COMPICK에서는 공식 사이트로 연결해 응시합니다. 아래 설명과 예시는 검사 이해를 돕기 위해 작성했으며, 실제 검사 문항·정답·채점을 제공하는 서비스는 아닙니다.'));
  }
  function factorPage(main){
    main.append(el('p','sa-muted','요인 카드를 펼치면 의미와 하위검사를 볼 수 있어요. 업무 장면은 이해를 돕는 COMPICK의 예시입니다.'));
    const grid=el('div','sa-grid sa-factor-grid');factors.forEach((f,i)=>{const c=el('section','sa-card'),d=details('factor-'+i,`${String(i+1).padStart(2,'0')}  ${f.name} · ${f.count}문항`);d.append(el('p','',f.meaning),el('p','sa-muted','하위검사: '+f.types.map(t=>t[0]).join(' · ')),el('p','',f.use),button('이 요인의 문항 유형 보기',()=>{page='items';opened.add('items-'+i);redraw(true);}));c.append(d);grid.append(c);});main.append(grid);
  }
  function itemPage(main){
    main.append(el('p','sa-disclaimer','공식 검사 구성에 맞춘 17개 하위검사의 설명입니다. 개별 출제 문항의 전문이나 문항별 해설은 포함하지 않으며, 실제 문제와 응답 방법은 고용24 검사 화면에서 확인합니다. 모든 예시는 COMPICK이 별도로 만든 이해용 예시입니다.'));
    factors.forEach((f,i)=>{const c=el('section','sa-card'),d=details('items-'+i,`${f.name} · ${f.count}문항 · ${f.types.map(t=>t[0]).join(' / ')}`);f.types.forEach(([name,purpose,method,example])=>{const box=el('article','sa-question-note');box.append(el('h3','',name),el('p','',purpose),el('p','sa-muted',method),el('strong','sa-example-label','COMPICK 이해용 예시'),el('p','',example));d.append(box);});c.append(d);main.append(c);});
  }
  function resultPage(main){
    const c=card('공식 결과표, 이렇게 읽어보세요','공식 사이트에서 응시를 마친 뒤 결과표를 기준으로 확인해 주세요. COMPICK은 검사 결과를 자동으로 조회하거나 저장하지 않습니다.');
    [['01 · 변환점수','평균 100을 기준으로 비교하는 점수예요. 정답률이나 100점 만점 점수가 아니므로, 100점을 넘어도 이상한 것이 아닙니다.'],['02 · 백분위와 수준','백분위는 비교 집단 안의 상대적 위치예요. 공식 결과표는 최상·상·중상·중하·하·최하의 6단계 수준도 제공합니다. 정확한 점수와 수준은 본인의 결과표에서 확인하세요.'],['03 · 요인별 프로파일','잘 나온 요인뿐 아니라 희망 직업에서 중요한 요인을 함께 보세요. 한 요인의 점수로 전체 능력이나 취업 가능성을 판단하지 마세요.'],['04 · 추천 직업·희망 직업 비교','추천 직업과 본인의 희망 직업은 다를 수 있어요. 직업별로 중요한 요인을 살펴보고, 실제 업무·경험·흥미·가치관을 함께 검토하세요.']].forEach(([a,b])=>{const box=el('div','sa-question-note');box.append(el('h3','',a),el('p','',b));c.append(box);});c.append(link('공식 결과 예시 보기',GUIDE.replace('tabIdx=detail','tabIdx=example')));main.append(c);
    const next=card('기업 탐색에 활용하기','관심 직무가 어떤 능력을 요구하는지 채용공고와 실제 업무에서 확인해 보세요.');next.append(el('p','','예를 들어 자료 분석 업무라면 수리력·추리력이 쓰이는 구체적인 과제를, 문서 중심 업무라면 언어력이 쓰이는 문서의 종류를 확인할 수 있어요. 이는 탐색을 위한 질문이며, 특정 직무에 대한 적합 판정은 아닙니다.'),el('p','sa-muted','적성검사 점수를 기업 점수나 회사 선택 중요도로 자동 환산하지 않습니다. 기업 선택 기준은 내 점수표에서 직접 검토해 주세요.'),button('기업 탐색하기',()=>{COMPICK.go('90:337');COMPICK.save();COMPICK.render();},true));main.append(next);
  }
  function build(main){
    main.replaceChildren();main.classList.add('self-assessment');Object.assign(main.style,{display:'block',height:'auto',minHeight:'0',overflow:'visible'});
    const head=el('header','sa-heading');head.append(el('div','sa-eyebrow','COMPICK CAREER · 고용24 직업심리검사'),el('h1','','성향 분석'),el('p','sa-muted','직업적성검사로 나의 능력을 이해하고, 관심 직무를 더 구체적으로 살펴봐요.'));main.append(head);
    const nav=el('nav','sa-tabs');nav.setAttribute('aria-label','직업적성검사 안내 메뉴');[['intro','검사 안내'],['factors','적성요인의 의미'],['items','문항 유형별 설명'],['results','결과 해석 안내']].forEach(([id,label])=>{const b=button(label,()=>switchPage(id));b.classList.toggle('is-active',page===id);if(page===id)b.setAttribute('aria-current','page');nav.append(b);});main.append(nav);
    ({intro,factors:factorPage,items:itemPage,results:resultPage})[page](main);
    const source=el('footer','sa-sources');source.append(el('p','sa-muted','출처: 고용24(워크넷) 성인용 직업적성검사 공식 안내·결과 예시. 구성 확인: 2026.10.27. 요인 의미는 쉽게 풀어 썼으며, 문항 유형의 보충 설명과 업무 장면은 COMPICK이 작성했습니다.'),link('공식 안내 원문',GUIDE));main.append(source);
  }
  window.COMPICKSelfAssessment={enhance(root){const main=root.querySelector('[data-name="Career main content"]');if(!main)return false;build(main);return true;},annotate(){return false;},factors};
})();
