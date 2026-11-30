/* 기업 뉴스 화면. 서버(news_service.NewsStore.page)가 거르기·정렬·10개 자르기를 하고, 이 파일은 필터를 보내고 받은 한 쪽을 그린다. */
(() => {
  let payload=null;
  const related={};let wantRelated='';
  const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;};
  const redraw=()=>{rememberScroll();COMPICK.save();COMPICK.render();};
  const button=(label,fn,primary=false)=>{const n=el('button','sa-button'+(primary?' sa-primary':''),label);n.type='button';n.onclick=fn;return n;};
  const link=(label,url)=>{const a=el('a','rss-link',label);try{const u=new URL(url);if(!['https:','http:'].includes(u.protocol))return a;a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';}catch{}return a;};
  /* 2026-10-29 팀: 처음 10개, 다음 쪽을 누르면 다음 10개. 전체 기사를 받지 않고 user.rssRequest(JSON)에 필터를 실어 보낸다.
     서버가 같은 n(요청 번호)을 filters.nonce로 돌려주면 그 요청의 답이다. */
  const POLL_MS=4000, DAY=86400000, PERIODS=[[7,'7일'],[30,'30일'],[365,'1년']], SORTS=[['new','최신순'],['old','오래된순']];
  const TOPIC_ORDER=['earnings','product','deal','people','risk','market','csr','other'];  // 2026-10-29 구직자 관점 순서, 기타도 맨 뒤에 보인다
  const ID=/^[0-9a-f]{24}$/;
  let pollTimer=null, jumpTop=false;
  const periodLabel=d=>(PERIODS.find(p=>p[0]===d)||[0,d+'일'])[1];
  function sent(){try{const v=JSON.parse(user.rssRequest||'');return v&&typeof v==='object'?v:null;}catch{return null;}}
  const isPending=()=>{const s=sent();return !!s&&(!payload||payload.filters?.nonce!==s.n);};
  // 화면 상태 -> 서버로 보낼 필터. 서버(parse_filters)와 같은 규칙으로 다듬어 같은지 비교한다
  function wanted(){
    const keys=payload?new Set(payload.companies.map(c=>c.key)):null,topics=payload?.topics||{};
    const days=Number(user.rssDays);
    return {scope:['all','favorites','saved'].includes(user.rssScope)?user.rssScope:'all',
      company:typeof user.rssCompany==='string'&&(!keys||keys.has(user.rssCompany))?user.rssCompany:'',
      favorites:[...new Set((user.rssFavorites||[]).filter(k=>typeof k==='string'&&(!keys||keys.has(k))))].slice(0,500),
      saved:[...new Set((user.rssSaved||[]).filter(id=>typeof id==='string'&&ID.test(id)))].slice(0,500),
      topic:typeof user.rssTopic==='string'&&(!payload||topics[user.rssTopic])?user.rssTopic:'',
      days:PERIODS.some(p=>p[0]===days)?days:30,query:String(user.rssQuery||'').trim().slice(0,50).toLowerCase(),
      sort:user.rssSort==='old'?'old':'new',page:Math.max(0,Math.min(500,Math.floor(Number(user.rssPage)||0)))};
  }
  const FIELDS=['scope','company','favorites','saved','topic','days','query','sort','page'];
  const same=(a,b)=>!!a&&!!b&&FIELDS.every(k=>JSON.stringify(a[k])===JSON.stringify(b[k]));
  function request(){user.rssRequest=JSON.stringify({...wanted(),...(wantRelated?{related:wantRelated}:{}),n:Date.now().toString(36)+'-'+Math.random().toString(36).slice(2,8)});COMPICK.save();}
  const when=iso=>{if(!iso)return '날짜 미표시';const d=new Date(iso),m=Math.round((Date.now()-d)/60000);if(m<60)return Math.max(1,m)+'분 전';if(m<1440)return Math.round(m/60)+'시간 전';if(m<1440*7)return Math.round(m/1440)+'일 전';return d.toLocaleDateString('ko-KR',{...(d.getFullYear()!==new Date().getFullYear()?{year:'numeric'}:{}),month:'long',day:'numeric'});};
  const dayLabel=iso=>{if(!iso)return '날짜 미표시';const d=new Date(iso),t=new Date();t.setHours(0,0,0,0);const diff=Math.floor((t-new Date(d.getFullYear(),d.getMonth(),d.getDate()))/DAY);if(diff===0)return '오늘';if(diff===1)return '어제';return d.toLocaleDateString('ko-KR',{...(d.getFullYear()!==t.getFullYear()?{year:'numeric'}:{}),month:'long',day:'numeric',weekday:'short'});};
  function counted(label,n){const f=document.createDocumentFragment();f.append(label,el('span','rss-n',String(n)));return f;}
  function chip(label,active,fn,cls=''){const b=button('',fn);b.replaceChildren(label);b.className='rss-chip'+(active?' is-active':'')+(cls?' '+cls:'');b.setAttribute('aria-pressed',active?'true':'false');return b;}
  function poll(){if(pollTimer)return;pollTimer=setTimeout(()=>{pollTimer=null;if(!isPending()){request();COMPICK.render();}},POLL_MS);}
  function segmented(cls,label,options,current,key){const box=el('div','rss-period '+cls);box.setAttribute('role','group');box.setAttribute('aria-label',label);options.forEach(([v,l])=>box.append(chip(l,current===v,()=>set(key,v))));return box;}
  function set(k,v){user[k]=v;user.rssPage=0;request();redraw();}
  function goPage(n){user.rssPage=n;jumpTop=true;request();redraw();}
  // 이전 / 1 … 4 5 6 … 20 / 다음 (기업 탐색 화면과 같은 모양)
  function pager(page,pages){
    const nav=el('nav','rss-pager');nav.setAttribute('aria-label','기사 목록 페이지');
    const prev=button('‹ 이전',()=>goPage(page-1));prev.disabled=page===0;nav.append(prev);
    const shown=new Set([0,pages-1,page-1,page,page+1].filter(n=>n>=0&&n<pages));let last=-1;
    for(let n=0;n<pages;n++){if(!shown.has(n))continue;if(n>last+1){const gap=el('span','rss-pager-gap','…');gap.setAttribute('aria-hidden','true');nav.append(gap);}last=n;
      const b=button(String(n+1),()=>goPage(n));b.setAttribute('aria-label',(n+1)+'페이지');if(n===page){b.classList.add('is-current');b.setAttribute('aria-current','page');}nav.append(b);}
    const next=button('다음 ›',()=>goPage(page+1));next.disabled=page>=pages-1;nav.append(next);return nav;
  }
  function build(main){
    main.replaceChildren();main.classList.add('self-assessment','rss-news');Object.assign(main.style,{display:'block',height:'auto',minHeight:'0',flex:'0 0 auto',overflow:'visible'});
    const head=el('header','sa-heading rss-head');head.append(el('h1','','기업 뉴스'),el('p','sa-muted',`${({7:'최근 7일',30:'최근 30일',365:'최근 1년'})[Number(user.rssDays)]||'최근 30일'}, 제목에 기업 이름이 나온 기사만 모았어요.`));main.append(head);
    const origin=user.reportNewsReturn;
    if(origin&&['general','finance'].includes(origin.kind)&&origin.code){
      const back=button('← '+origin.name+' 보고서로 돌아가기',()=>{
        user.dbKind=origin.kind;user.dbSelected=origin.code;user.reportNewsRestore={code:origin.code,scrollTop:origin.scrollTop};
        delete user.reportNewsReturn;COMPICK.back(origin.screenId||'127:528');redraw();
      });back.classList.add('rss-report-back');main.append(back);
    }
    const pending=isPending();
    // 다른 화면(기업 보고서·뒤로 가기)이 필터를 바꿨거나 예전 형식 요청이면 새로 요청한다
    if(!pending&&!same(wanted(),sent()))queueMicrotask(()=>{if(!isPending()&&!same(wanted(),sent())){request();COMPICK.render();}});
    if(!payload){const p=el('p','sa-disclaimer','기사를 불러오고 있어요…');p.setAttribute('role','status');main.append(p);return;}
    const prog=payload.progress||{done:1,total:1,failed:0,running:false},loading=prog.running||prog.done<prog.total;
    if(loading)poll();
    const companies=payload.companies,byKey=new Map(companies.map(c=>[c.key,c])),favorites=user.rssFavorites||[],saved=user.rssSaved||[],topics=payload.topics||{};
    const want=wanted(),scope=want.scope,days=want.days,topic=want.topic,company=want.company;
    const perCompany=payload.company_counts||{},counts=payload.topic_counts||{};
    // 탭
    const nav=el('nav','sa-tabs');nav.setAttribute('aria-label','뉴스 범위');[['all','전체'],['favorites','관심 기업'+(favorites.length?' '+favorites.length:'')],['saved','저장한 기사'+(saved.length?' '+saved.length:'')]].forEach(([v,label])=>{const b=button(label,()=>set('rssScope',v));b.classList.toggle('is-active',scope===v);nav.append(b);});main.append(nav);
    const layout=el('div','rss-layout'),side=el('aside','sa-card rss-sidebar'),content=el('section','rss-content');
    // 옆 칸: 기업 고르기, 검색, 많이 나온 기업
    const label=el('label','rss-label','기업'),select=el('select','rss-select');select.setAttribute('aria-label','뉴스 기업 선택');const all=el('option','','전체 기업');all.value='';select.append(all);
    [['general','핀테크·금융IT'],['finance','저축은행']].forEach(([kind,name])=>{const g=el('optgroup');g.label=name;companies.filter(c=>c.kind===kind).forEach(c=>{const o=el('option','',c.name+(perCompany[c.key]?` (${perCompany[c.key]})`:''));o.value=c.key;g.append(o);});select.append(g);});
    select.value=company;select.onchange=()=>set('rssCompany',select.value);label.append(select);side.append(label);
    // 2026-10-29 기업 이름 한 글자부터 찾기 (live-community.js의 공용 COMPICKSuggest). 목록은 그대로 두고 위에 찾기 칸을 붙인다
    if(window.COMPICKSuggest){const find=el('input','rss-select rss-company-find');find.type='search';find.placeholder='기업 이름으로 찾기';find.setAttribute('aria-label','뉴스 기업 이름으로 찾기');
      const pool=companies.map(c=>({name:c.name,key:c.key,meta:(c.kind==='finance'?'저축은행':'핀테크·금융IT')+(perCompany[c.key]?` · ${perCompany[c.key]}건`:'')}));
      label.insertBefore(find,select);
      window.COMPICKSuggest.attach(find,{source:q=>window.COMPICKSuggest.match(q,pool,8),onPick:item=>set('rssCompany',item.key),label:'뉴스 기업 찾기'});}
    if(company){const fav=favorites.includes(company);side.append(button(fav?'♥ 관심 기업 해제':'♡ 관심 기업에 추가',()=>{user.rssFavorites=fav?favorites.filter(k=>k!==company):[...favorites,company];if(scope==='favorites')user.rssPage=0;request();redraw();},!fav));}
    const form=el('form','rss-search'),search=el('input','rss-select');search.type='search';search.placeholder='제목 검색';search.setAttribute('aria-label','기사 제목 검색');search.maxLength=50;search.value=user.rssQuery||'';form.onsubmit=e=>{e.preventDefault();set('rssQuery',search.value.slice(0,50));};form.append(search);side.append(form);
    // 새로 고침: 서버가 뒤에서 모은 최신 기사로 이 쪽을 다시 받는다
    const refresh=button(pending?'불러오는 중…':'새로 고침',()=>{if(!isPending()){Object.keys(related).forEach(k=>delete related[k]);request();COMPICK.render();}});refresh.classList.add('rss-refresh');refresh.disabled=pending;side.append(refresh);
    const top=Object.entries(perCompany).filter(([k])=>byKey.has(k)).sort((a,b)=>b[1]-a[1]).slice(0,8);
    if(top.length){const box=el('div','rss-top');box.append(el('h2','','기사가 많은 기업'));const ol=el('ol');top.forEach(([k,n])=>{const li=el('li'),b=button(byKey.get(k).name,()=>set('rssCompany',k));b.className='rss-top-name'+(k===company?' is-active':'');li.append(b,el('span','rss-top-n',n+'건'));ol.append(li);});box.append(ol);side.append(box);}
    // 본문 위: 주제 칩 (개수는 서버가 범위·기업·기간·검색으로 거른 뒤 센 값), 기간·정렬
    const filters=el('div','rss-filters');
    const tchips=el('div','rss-chips');tchips.setAttribute('aria-label','주제');tchips.append(chip(counted('전체',payload.base_total??0),!topic,()=>set('rssTopic','')));
    TOPIC_ORDER.filter(k=>counts[k]||topic===k).forEach(k=>tchips.append(chip(counted(topics[k],counts[k]||0),topic===k,()=>set('rssTopic',topic===k?'':k))));requestAnimationFrame(()=>tchips.classList.toggle('is-overflow',tchips.scrollWidth>tchips.clientWidth+1));
    const controls=el('div','rss-controls');controls.append(segmented('rss-sort','정렬',SORTS,want.sort,'rssSort'));
    if(scope!=='saved')controls.append(segmented('rss-days','기간',PERIODS,days,'rssDays'));
    filters.append(tchips,controls);content.append(filters);
    const list=el('div','rss-list');list.setAttribute('aria-busy',pending?'true':'false');if(pending)list.classList.add('is-busy');
    const items=payload.items||[],total=payload.total||0;
    if(loading&&!total&&!(payload.base_total)){const p=el('p','sa-disclaimer','기사를 모으고 있어요. 잠시만 기다려 주세요.');p.setAttribute('role','status');list.append(p);}
    else if(prog.failed){list.append(el('p','sa-disclaimer',`${prog.failed}개 기업은 이번에 기사를 받지 못해 지난번 결과를 보여 줘요.`));}
    if(!items.length&&!(loading&&!total)){const empty=el('section','sa-card rss-empty');const name=company?byKey.get(company).name:'';
      empty.append(el('h2','',scope==='saved'?'저장한 기사가 없어요':scope==='favorites'&&!favorites.length?'관심 기업이 없어요':'기사가 없어요'),
        el('p','sa-muted',scope==='saved'?'기사 오른쪽 책갈피를 누르면 여기에 모여요. 1년이 지난 기사는 목록에서 빠져요.':scope==='favorites'&&!favorites.length?'왼쪽에서 기업을 고르고 관심 기업에 추가해 보세요.':name?`최근 ${periodLabel(days)} 동안 제목에 ${name}이(가) 나온 기사가 없어요.`:'조건을 바꿔 보세요.'));list.append(empty);}
    if(total)list.append(el('p','sa-muted rss-count',`${total}건 중 ${payload.page*payload.page_size+1}–${payload.page*payload.page_size+items.length}번째`));
    let lastDay=null;
    items.forEach(a=>{
      const d=dayLabel(a.published_at);if(d!==lastDay){list.append(el('h3','rss-day',d));lastDay=d;}
      const c=el('article','sa-card rss-article'),meta=el('div','rss-meta');
      if(a.topic&&a.topic!=='other'&&topics[a.topic])meta.append(el('span','rss-topic rss-t-'+a.topic,topics[a.topic]));meta.append(el('span','',a.source),el('span','',when(a.published_at)));
      const ids=[a.id,...(a.also||[]).map(x=>x.id)].filter(Boolean),isSaved=ids.some(id=>saved.includes(id));
      const star=button('',()=>{user.rssSaved=isSaved?saved.filter(id=>!ids.includes(id)):[...saved,a.id];if(scope==='saved')request();redraw();});star.innerHTML='<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path d="M6 3h12v18l-6-4.5L6 21z" fill="'+(isSaved?'currentColor':'none')+'" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg>';star.className='rss-star'+(isSaved?' is-active':'');star.setAttribute('aria-label',isSaved?'저장 취소':'기사 저장');star.title=isSaved?'저장 취소':'기사 저장';
      const h=el('h2');h.append(link(String(a.title||'').replace(/([ㆍ·\/])/g,'$1\u200b').replace(/([A-Za-z0-9])-([A-Za-z0-9])/g,'$1\u2011$2'),a.url));
      const row=el('div','rss-title-row');row.append(h);
      const tags=el('span','rss-tags');(a.companies||[]).forEach(k=>{if(!byKey.has(k))return;tags.append(button(byKey.get(k).name,()=>set('rssCompany',k)));});meta.append(tags,star);
      c.append(meta,row);
      if(a.also?.length){const more=el('details','rss-also');more.append(el('summary','',`같은 소식 ${a.also.length}건 더`));a.also.forEach(x=>{const p=el('p');p.append(link(x.source+' · '+x.title,x.url));more.append(p);});more.ontoggle=fit;c.append(more);}
      list.append(c);});
    content.append(list);
    if((payload.pages||1)>1)content.append(pager(payload.page,payload.pages));
    const stamp=payload.fetched_at?new Date(payload.fetched_at).toLocaleString('ko-KR',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'}):'';
    content.append(el('p','sa-muted rss-foot',`${stamp?stamp+' 기준 · ':''}Google 뉴스 검색 결과의 제목과 링크예요. 내용은 원문에서 확인하고, 이름이 같은 다른 회사 기사가 섞일 수 있어요.`));
    layout.append(side,content);main.append(layout);
    if(jumpTop&&!pending){jumpTop=false;requestAnimationFrame(()=>content.scrollIntoView({block:'start'}));}
    function fit(){const plane=main.closest('.content-plane');if(plane)plane.style.height=Math.max(...[...plane.children].map(n=>n.offsetTop+Math.max(n.scrollHeight,n.offsetHeight)))+'px';}
  }
  window.COMPICKNews={
    // 기업 상세의 '최근 소식': 서버가 이 기업 최근 30일 기사 몇 건만 따로 돌려준다 (목록 한 쪽과 섞지 않는다)
    related(key){if(related[key])return related[key];wantRelated=key;return null;},
    ensure(){if(wantRelated&&!isPending()){request();return true;}return false;},
    prepare(screen,model,view){
      if(view.width>700||!screen.n.includes('뉴스'))return screen;
      const s=structuredClone(screen),mobile=model.screens.find(n=>n.n==='M · 홈');
      s.n='M'+s.n.slice(1);s.w=390;s.children[0]=structuredClone(mobile.children.find(n=>n.n==='Global navigation'));
      const viewport=s.children.find(n=>n.n==='News scroll viewport');viewport.w=390;viewport.y=72;viewport.paddingLeft=20;viewport.paddingRight=20;
      const main=viewport.children.find(n=>n.n==='News main content');main.w=350;main.x=20;
      return s;
    },
    receive(args){
      const r=args?.news_response;if(!r||!Array.isArray(r.items))return false;
      const s=sent();
      // 빠르게 조건을 바꾼 뒤 늦게 도착한 이전 응답은 현재 목록에 덮어쓰지 않는다.
      if(s?.n&&r.filters?.nonce!==s.n)return false;
      const changed=!payload||payload.filters?.nonce!==r.filters?.nonce||payload.fetched_at!==r.fetched_at||JSON.stringify(payload.progress)!==JSON.stringify(r.progress);
      payload=r;
      if(r.related?.key){related[r.related.key]={items:r.related.items||[],fetched_at:r.fetched_at};if(wantRelated===r.related.key)wantRelated='';}
      // 서버가 모르는 기업이라 related를 안 줬으면 빈 결과로 기억한다 (다시 요청하며 맴돌지 않게)
      if(s?.related&&r.filters?.nonce===s.n&&!r.related){related[s.related]={items:[],fetched_at:r.fetched_at};if(wantRelated===s.related)wantRelated='';}
      // 서버가 마지막 쪽으로 줄였으면 화면과 저장 상태의 쪽 번호도 맞춘다.
      if(s&&r.filters?.nonce===s.n&&typeof r.page==='number'&&r.page!==s.page){user.rssPage=r.page;user.rssRequest=JSON.stringify({...s,page:r.page});COMPICK.save();}
      return changed;
    },
    enhance(root,screen){const main=root.querySelector('[data-name="News main content"]');if(!main){
      if(screen.n.endsWith('도구 · menu')){const panel=root.querySelector('[data-name="Dialog panel"]');if(panel){const b=button('뉴스',()=>{COMPICK.go('430:96275');COMPICK.save();COMPICK.render();});b.classList.add('rss-menu-button');panel.append(b);panel.style.height='auto';panel.parentElement.style.height='auto';return true;}}
      return false;
    }const parent=main.parentElement;Object.assign(parent.style,{height:'auto',minHeight:'0',overflow:'visible',flex:'0 0 auto'});build(main);root.querySelectorAll('[data-name^="Page footer"]').forEach(p=>p.style.display='none');return true;}
  };
})();
