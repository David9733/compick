/* User-requested commute persistence is isolated from public prototype state. */
(()=>{
 let config={companies:{},rule:{full_min:30,zero_min:90},api_ready:false},context=null,modal=null,pending=false,message='',origin='',consent=false,mode='route',choices=[],originIndex=-1,lookupToken='',requestToken='',selected=[],drafts={},results={},timer=null,inlineHost=null,companyKind='general',selectionInitialized=false,travelMode='transit',questionHost=null,resultHost=null,autoQueue=[],autoKey='',autoTotal=0,autoCompleted=0,autoRunning=false,lookupDebounce=null,requestOrigin='',requestMode='transit',questionInput=null,questionCandidates=null,questionStatus=null,continueAfterLookup=false,forceRefresh=false,locationMenuOpen=false,locationActive=-1,criteriaObserver=null,locationOutsideBound=false,departureDate=nextDepartureDate(),departureClock='07:00',needsResume=false,requestDeparture='';
 // 익명 캐시는 이전 키를 보존하고, 회원의 상세 위치·경로는 회원 키 안에서만 복원한다.
 const PRIVATE_KEY='compick-private-commute-v1';
 let activeRouteKeys=[];
 function refreshCosts(){window.COMPICKCommuteCosts?.refresh();}
 function costContext(key){
   const row=results[key],company=config.companies[key],point=choices[originIndex];
   const mode=row?.travel_mode==='car'?'car':row?.travel_mode==='transit'?'transit':travelMode;
   const metric=row?.modes?.[mode]||row||{},finite=v=>typeof v==='number'&&Number.isFinite(v)&&v>=0?v:null;
   const sameMode=(row?.travel_mode||'transit')===mode;
   const meters=finite(metric.distance_m)??(sameMode?finite(row?.distance_m):null);
   const distance=finite(metric.distance_km)??(sameMode?finite(row?.distance_km):null)??(meters==null?null:meters/1000);
   const destination=company?.api_address||company?.address||row?.address||'';
   // API 요청 토큰은 재조회마다 달라지므로 경로의 실제 조건으로 직접 입력값을 구분한다.
   const carDeparture=row?(row.departure_time||'now'):departureDate.replaceAll('-','')+departureClock.replace(':','');
   const routeKey=JSON.stringify([point?[point.x,point.y]:origin.trim(),destination,mode,mode==='car'?carDeparture:'']);
   return {key,name:company?.name||row?.name||key,mode,routeKey,
     route:{fare:mode==='transit'?(finite(metric.fare)??(sameMode?finite(row?.fare):null)):null,distance_km:mode==='car'?distance:null,minutes:finite(metric.minutes)},
     pending:pending&&activeRouteKeys.includes(key)||autoRunning&&autoQueue.includes(key)};
 }
 function appendCosts(host,keys=[],comparison=false){
   if(!window.COMPICKCommuteCosts||!host)return;
   const box=e('section','cm-cost-slot');host.append(box);
   window.COMPICKCommuteCosts.mount(box,{items:keys.map(costContext),comparison});
 }
 let privateOwner=window.COMPICKLive?.account?.id==null?null:String(window.COMPICKLive.account.id),accountEpoch=0,requestEpoch=0,silentPrivate=false;
 function privateKey(){return privateOwner==null?PRIVATE_KEY:PRIVATE_KEY+':account:'+encodeURIComponent(privateOwner);}
 function queueAutomatic(){const epoch=accountEpoch;setTimeout(()=>{if(epoch===accountEpoch)nextAutomatic();},0);}
 function nextDepartureDate(){const date=new Date(Date.now()+9*3600000);if(date.getUTCHours()>=7)date.setUTCDate(date.getUTCDate()+1);while([0,6].includes(date.getUTCDay()))date.setUTCDate(date.getUTCDate()+1);return date.toISOString().slice(0,10);}
 function departureKey(){return travelMode==='car'?departureDate.replaceAll('-','')+departureClock.replace(':',''):'';}
 function announceOrigin(){if(silentPrivate)return;const point=choices[originIndex];window.dispatchEvent(new CustomEvent('compick:origin',{detail:point?{name:point.name,mode:travelMode}:null}));}
 function persistPrivate(silent=false){if(!silent)announceOrigin();const point=choices[originIndex];try{if(!point){localStorage.removeItem(privateKey());return;}localStorage.setItem(privateKey(),JSON.stringify({version:1,origin,point,travelMode,departureDate,departureClock,results,savedAt:new Date().toISOString()}));}catch{message='브라우저 저장 공간을 확인해 주세요. 새로고침 후 복원이 제한됩니다.';}}
 function restorePrivate(){try{const saved=JSON.parse(localStorage.getItem(privateKey())||'null'),point=saved?.point;if(saved?.version!==1||!point||!Number.isFinite(point.x)||!Number.isFinite(point.y)||point.x<124||point.x>132||point.y<33||point.y>39)return;origin=String(saved.origin||point.name||'').slice(0,100);choices=[point];originIndex=0;travelMode=saved.travelMode==='car'?'car':'transit';departureDate=/^\d{4}-\d{2}-\d{2}$/.test(saved.departureDate||'')?saved.departureDate:nextDepartureDate();departureClock=/^\d{2}:\d{2}$/.test(saved.departureClock||'')?saved.departureClock:'07:00';results=Object.fromEntries(Object.entries(saved.results||{}).filter(([key,r])=>r&&r.key===key&&Number.isFinite(r.minutes)&&r.minutes>=0&&Number.isFinite(r.score)&&r.score>=0&&r.score<=100));consent=true;needsResume=true;}catch{}}
 function ensureResume(){if(!needsResume||pending||!config.api_ready||!window.COMPICK)return;submit('resume');}
 restorePrivate();
 let lastHome=String(window.COMPICKLive?.account?.home_area||'').trim();
 function switchAccount(account){
   const next=account?.id==null?null:String(account.id),home=String(account?.home_area||'').trim();
   // 2026-10-30 승연 제보: 같은 계정에서 출발지만 바꾸면 예전 출발지 결과가 그대로였다. 출발지가 바뀌면 다시 계산한다
   if(next===privateOwner){if(next!=null&&home!==lastHome){lastHome=home;homeChanged(home);}return;}
   lastHome=home;
   // 이 이벤트는 user-sync의 계정 갱신보다 먼저 실행된다. 전환 중 origin 이벤트를 보내지 않는다.
   silentPrivate=true;persistPrivate(true);privateOwner=next;accountEpoch++;
   clearTimeout(timer);clearTimeout(lookupDebounce);timer=null;lookupDebounce=null;
   pending=false;requestToken='';requestOrigin='';requestDeparture='';requestMode='transit';activeRouteKeys=[];
   origin='';choices=[];originIndex=-1;lookupToken='';drafts={};results={};consent=false;needsResume=false;
   selected=[];selectionInitialized=false;companyKind='general';mode='route';travelMode='transit';
   departureDate=nextDepartureDate();departureClock='07:00';message='';continueAfterLookup=false;forceRefresh=false;
   autoQueue=[];autoKey='';autoTotal=0;autoCompleted=0;autoRunning=false;locationMenuOpen=false;locationActive=-1;resultEditing=false;
   restorePrivate();if(!origin&&next!=null)origin=String(account.home_area||'').slice(0,100);autoLookupTried='';autoFromAccount=false;setTimeout(maybeAccountLookup,30);
   draw();window.COMPICKData?.refreshCommuteDetails?.();window.COMPICK?.calculate();silentPrivate=false;
 }
 window.addEventListener('compick:account',event=>switchAccount(event.detail));
 const e=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;};
 const btn=(text,fn,primary=false)=>{const n=e('button','cm-button'+(primary?' primary':''),text);n.type='button';n.disabled=pending;n.onclick=fn;return n;};
 function input(label,value,change,type='text'){const box=e('label','cm-field'),n=e('input');box.append(e('span','',label));n.type=type;n.value=value??'';n.autocomplete='off';n.disabled=pending;n.setAttribute('aria-label',label);if(type==='number'){n.min='0';n.step='0.1';}n.oninput=()=>change(n.value);box.append(n);return box;}
 function check(text,value,change){const l=e('label','cm-check'),n=e('input');n.type='checkbox';n.checked=!!value;n.disabled=pending;n.onchange=()=>change(n.checked);l.append(n,e('span','',text));return l;}
 function anchor(label,url){const a=e('a','cm-button',label);a.href=url;a.target='_blank';a.rel='noopener noreferrer';return a;}
 function draft(key){return drafts[key]??=( {minutes:''} );}
 function invalidate(key){autoKey='';autoQueue=[];autoRunning=false;if(key)delete results[key];else results={};message='';modal?.querySelector('.cm-results')?.remove();modal?.querySelector('[role=alert]')?.remove();inlineHost?.querySelector('.cm-inline-results')?.remove();document.querySelectorAll('[data-commute-dependent]').forEach(n=>{n.replaceChildren(e('p','cm-muted','조건이 변경되었습니다. 출퇴근 점수를 다시 계산하면 점수표와 순위에 반영됩니다.'));});persistPrivate();refreshCosts();}
 function submit(op){
   if(pending)return;
   if(op!=='clear'&&!origin.trim()){message='출발지 주소나 건물·역 이름을 입력해 주세요.';draw();return;}
   if(op==='route'&&(originIndex<0||!lookupToken)){message='출발지를 검색한 뒤 정확한 위치를 선택해 주세요.';draw();return;}
   const targets=selected.slice(0,1).map(key=>({key,minutes:draft(key).minutes===''?null:Number(draft(key).minutes)}));
   if(['route','manual'].includes(op)&&!targets.length){message='희망 또는 관심기업을 선택해 주세요.';draw();return;}
   if(['lookup','suggest','resume','route'].includes(op))consent=true;
   requestEpoch=accountEpoch;requestOrigin=origin;requestMode=travelMode;requestDeparture=departureKey();activeRouteKeys=op==='route'?targets.map(t=>t.key):[];requestToken=Date.now()+'-'+Math.random().toString(36).slice(2);pending=true;message='';
   clearTimeout(timer);timer=setTimeout(()=>{if(pending){pending=false;requestToken='';message='조회가 지연되고 있습니다. 잠시 후 다시 시도해 주세요.';draw();}},180000);
   window.COMPICK.requestCommute({token:requestToken,op,origin,consent,lookup_token:lookupToken,origin_index:originIndex,include_modes:true,travel_mode:travelMode,departure_time:departureKey()||undefined,saved_origin:op==='resume'?choices[originIndex]:undefined,targets});if(['lookup','suggest'].includes(op)&&questionHost?.isConnected)refreshLocationCandidates();else draw();
 }
 function summary(row){return row?.score==null?(row?.error||'소요시간 확인 필요'):`${row.transit_fallback?'자차 ':''}편도 ${row.minutes.toLocaleString('ko-KR')}분, 출퇴근 ${row.score.toFixed(1)}점`+(row.score===0?' (90분 이상 기준)':'');}
 function draw(){
   if(questionHost?.isConnected)drawQuestion();if(resultHost?.isConnected)drawResult();
   if(inlineHost?.isConnected)drawInline();
   refreshCosts();if(!modal?.open)return;modal.replaceChildren();const head=e('div','cm-heading');const close=btn('닫기',()=>modal.close());close.disabled=false;head.append(e('h2','','나의 출퇴근 확인'),close);modal.append(head);
   modal.append(e('p','cm-muted','거주지를 입력하고 기업을 선택하면 DB 주소로 편도 대중교통과 자차 시간을 조회합니다. 선택한 이동수단의 시간으로 점수를 계산합니다.'));
   const methods=e('div','cm-methods');for(const [v,t]of [['route','자동 길찾기'],['manual','소요시간 직접 입력']]){const b=btn(t,()=>{mode=v;message='';draw();});b.setAttribute('aria-pressed',String(mode===v));methods.append(b);}modal.append(methods);
   const field=input('출발지 (집 주소, 주변 건물, 역)',origin,v=>{origin=v;choices=[];originIndex=-1;lookupToken='';invalidate();});field.querySelector('input').placeholder='예: 서울 마포구 월드컵북로 396, 래미안 아파트, 강남역';field.querySelector('input').maxLength=100;modal.append(field,e('small','cm-muted','도로명·지번 주소나 아파트·건물 이름도 찾을 수 있어요. 입력한 주소는 서버에 저장하지 않고 이 브라우저에만 남아요.'));
   if(mode==='route'){
     modal.append(e('p','cm-residence-status','검색 시 입력한 위치와 기업 주소로 카카오 길찾기를 조회합니다.'));
     if(!config.api_ready)modal.append(e('p','cm-notice','자동 길찾기 연결 준비 중입니다. 소요시간 직접 입력도 이용할 수 있습니다.'));
     modal.append(btn(pending?'조회 중…':'출발지 찾기',()=>submit('lookup')));
     if(choices.length){const l=e('label','cm-field');l.append(e('span','','검색된 출발지 선택'));const select=e('select');select.setAttribute('aria-label','검색된 출발지 선택');select.disabled=pending;select.append(new Option('지역과 역을 확인하고 선택하세요',''));choices.forEach((c,i)=>select.append(new Option(c.name+' — '+c.description,i)));select.value=originIndex<0?'':String(originIndex);select.onchange=()=>{originIndex=select.value===''?-1:Number(select.value);invalidate();};l.append(select);modal.append(l);}
   }
   const companies=e('section','cm-targets');companies.append(e('h3','','관심기업 1곳 선택'),companySelectors());
   const key=selected[0],c=config.companies[key];if(c){companies.append(e('p','cm-address',c.api_address||c.address||'첨부 DB에 주소 없음'));if(mode==='manual')companies.append(input(c.name+' 편도 소요시간(분)',draft(key).minutes,v=>{draft(key).minutes=v;invalidate(key);},'number'));if(c.address)companies.append(anchor('기업 위치 지도에서 보기',c.map_url||'https://map.kakao.com/link/search/'+encodeURIComponent(c.address)));}modal.append(companies);
   modal.append(btn(pending?'계산 중…':mode==='route'?'선택한 이동수단으로 점수 계산':'입력한 시간으로 점수 계산',()=>submit(mode),true));
   if(message){const p=e('p','cm-error',message);p.setAttribute('role','alert');modal.append(p);}
   const done=selected.map(k=>results[k]).filter(Boolean);
   if(done.length){const section=e('section','cm-results');section.setAttribute('aria-live','polite');section.append(e('h3','','출퇴근 결과'),e('p','cm-muted','출퇴근 중요도에 따라 내 점수표, 맞춤 기업 순위와 적합도에 합산합니다.'));
     for(const row of done){const card=e('div','cm-result');card.append(e('h4','',row.name),e('strong','cm-score',summary(row)),e('p','cm-muted',row.error||`${row.origin_name||origin} → ${row.resolved_address||row.address}`));
       if(row.score!=null)card.append(e('progress'));const bar=card.querySelector('progress');if(bar){bar.max=100;bar.value=row.score;bar.setAttribute('aria-label',row.name+' 출퇴근 점수');}
       card.append(e('p','cm-muted',row.source+', '+row.address_source),e('p','cm-muted',row.queried_at));
       if(row.transfers!=null||row.fare!=null)card.append(e('p','cm-muted',`${row.transfers??'미확인'}회 환승, ${row.fare==null?'요금 미확인':row.fare.toLocaleString('ko-KR')+'원'}`));
       if(row.directions_url)card.append(anchor('카카오맵에서 '+(row.travel_mode==='car'?'자차':'대중교통')+' 길찾기',row.directions_url));section.append(card);
     }modal.append(section);
   }else modal.append(e('p','cm-example','계산 예시: 편도 45분이면 75점입니다. 실제 조회 결과가 아닙니다.'));
   appendCosts(modal,selected);
   const details=e('details','cm-guide');details.append(e('summary','','점수 기준과 안내'));details.append(e('p','',`편도 ${config.rule.full_min}분 이하 100점, 60분 50점, ${config.rule.zero_min}분 이상 0점입니다. 중간 시간은 직선으로 계산합니다.`),e('p','','30분과 90분 경계, 직선 감점은 첨부 자료의 팀 설계값이며 논문에서 검증된 효용 점수는 아닙니다.'),e('p','','대중교통과 자차는 각 API가 반환한 빠른 경로 기준입니다. 출근 시각 예약, KTX와 SRT 통근은 지원하지 않습니다. 실제 교통 상황에 따라 시간이 달라질 수 있습니다.'),e('p','','출퇴근 점수는 선택한 중요도만큼 적합도에 반영합니다. 입력 변경 시 이전 결과는 다시 계산해야 합니다. 경로를 찾지 못하면 0점 대신 확인 필요로 표시합니다.'));
   modal.append(details,btn('출발지와 결과 지우기',()=>{origin='';choices=[];originIndex=-1;lookupToken='';drafts={};results={};consent=false;message='';submit('clear');}));
 }
 function companySelectors(){
   const row=e('div','cm-company-selectors'),kind=e('select'),company=e('select');
   kind.setAttribute('aria-label','출퇴근 기업 구분');kind.append(new Option('핀테크','general'),new Option('저축은행','finance'));kind.value=companyKind;kind.disabled=pending;
   kind.onchange=()=>{companyKind=kind.value;selected=[];message='';selectionInitialized=true;draw();};
   company.setAttribute('aria-label','출퇴근 관심기업 선택');company.append(new Option('기업 선택 (1곳)',''));
   Object.values(config.companies).filter(c=>c.kind===companyKind).sort((a,b)=>a.name.localeCompare(b.name,'ko')).forEach(c=>company.append(new Option(c.name,c.key)));
   company.value=selected[0]||'';company.disabled=pending;company.onchange=()=>{selected=company.value?[company.value]:[];travelMode=results[company.value]?.travel_mode||travelMode;message='';selectionInitialized=true;draw();};row.append(kind,company);return row;
 }
 function ensureSelection(){
   if(selectionInitialized)return;selectionInitialized=true;
   const favorite=(context?.user?.rssFavorites||[]).find(k=>config.companies[k]);
   if(favorite){selected=[favorite];companyKind=config.companies[favorite].kind;}
   else if(['general','finance'].includes(context?.user?.dbKind))companyKind=context.user.dbKind;
 }
 function open(report,ctx){
   context=ctx||context;ensureSelection();if(report){selected=[report.kind+':'+report.card.corp_code];companyKind=report.kind;}
   if(!modal){modal=e('dialog','cm-dialog');modal.setAttribute('aria-label','나의 출퇴근 확인');document.body.append(modal);modal.onclose=()=>{window.COMPICK?.calculate();window.COMPICK?.render();};}
   if(!modal.open)modal.showModal();draw();
 }
 function chooseTravelMode(value){
   travelMode=value;const r=results[selected[0]],m=r?.modes?.[value];
   if(m){r.minutes=m.minutes??null;r.score=m.minutes==null?null:Math.round(1000*Math.max(0,Math.min(1,(config.rule.zero_min-m.minutes)/(config.rule.zero_min-config.rule.full_min))))/10;r.travel_mode=value;r.fare=m.fare??null;r.distance_m=m.distance_m??null;r.distance_km=m.distance_km??null;r.source=m.source;r.error=m.error||'';if(r.directions_url)r.directions_url=r.directions_url.replace(/\/(traffic|car)\//,value==='car'?'/car/':'/traffic/');window.COMPICK?.calculate();window.COMPICK?.render();}
   persistPrivate();draw();
 }
 function drawInline(){
   const host=inlineHost;if(!host?.isConnected)return;host.classList.add('cm-compact');host.replaceChildren();
   const place=e('label','cm-compact-field'),locationRow=e('div','cm-location-row');place.append(e('span','',choices.length?'출발지 선택':'출발지 (집 주소, 주변 건물, 역)'));
   if(choices.length){
     const select=e('select');select.setAttribute('aria-label','검색된 출발지 선택');select.append(new Option('정확한 출발지를 선택하세요',''));choices.forEach((c,i)=>select.append(new Option(c.name+' — '+c.description,i)));select.value=originIndex<0?'':String(originIndex);select.disabled=pending;select.onchange=()=>{originIndex=select.value===''?-1:Number(select.value);invalidate();draw();};locationRow.append(select,btn('변경',()=>{choices=[];originIndex=-1;lookupToken='';invalidate();draw();}));
   }else{
     const field=e('input');field.type='text';field.value=origin;field.autocomplete='off';field.maxLength=100;field.placeholder='예: 월드컵북로 396, 래미안 아파트, 강남역';field.setAttribute('aria-label','출발지 주소나 장소');field.disabled=pending;field.oninput=()=>{origin=field.value;choices=[];originIndex=-1;lookupToken='';invalidate();};field.onkeydown=ev=>{if(ev.key==='Enter'){ev.preventDefault();submit('lookup');}};locationRow.append(field,btn(pending?'조회 중…':'검색',()=>submit('lookup')));
   }place.append(locationRow);host.append(place);
   host.append(e('p','cm-residence-status','검색 시 입력한 위치와 기업 주소로 카카오 길찾기를 조회합니다.'));
   const companyField=e('div','cm-compact-field');companyField.append(e('span','','관심기업 1곳'),companySelectors());host.append(companyField);
   const c=config.companies[selected[0]],address=e('div','cm-compact-address',c?(c.api_address||c.address||'첨부 DB에 주소 없음'):'기업 주소는 DB에서 자동으로 불러옵니다.');address.title=address.textContent;host.append(address);
   const r=results[selected[0]];
   const actions=e('div','cm-compact-actions');actions.append(btn(pending?'계산 중…':'출퇴근 계산',()=>submit('route'),true));
   const scoreBox=e('div','cm-highlight-score');scoreBox.append(e('span','','출퇴근 점수'),e('strong','',r?.score==null?'—점':r.score.toFixed(1)+'점'));actions.append(scoreBox);host.append(actions);
   const modes=e('div','cm-travel-modes');modes.setAttribute('aria-label','이동수단별 편도 소요시간');
   for(const [key,label]of [['transit','대중교통'],['car','자차']]){const box=btn('',()=>chooseTravelMode(key)),value=r?.modes?.[key]?.minutes??(!r?.modes&&key==='transit'?r?.minutes:null);box.classList.add('cm-travel-mode');box.setAttribute('aria-label',label+' 시간으로 점수 계산');box.setAttribute('aria-pressed',String(travelMode===key));box.append(e('span','',label+(travelMode===key?' ✓':'')),e('strong','',value==null?(r?'조회 불가':'조회 전'):value.toLocaleString('ko-KR')+'분'));modes.append(box);}host.insertBefore(modes,actions);
   const feedback=e('div','cm-compact-feedback');feedback.setAttribute('aria-live','polite');
   if(message){feedback.append(e('span','cm-error-text',message));feedback.setAttribute('role','alert');}
   else if(r){if(r.error)feedback.append(e('span','cm-error-text',r.error));else feedback.append(e('span','cm-muted',r.transit_fallback?'대중교통 경로가 없어 자차 편도로 적합도에 반영':(travelMode==='car'?'자차':'대중교통')+' 편도 기준으로 적합도에 반영'));if(r.directions_url)feedback.append(anchor('길찾기 ↗',r.directions_url));}
   else feedback.append(e('span','cm-muted','거주지 검색 후 기업을 선택해 계산하세요.'));
   host.append(feedback);
   appendCosts(host,selected);
   const foot=e('div','cm-compact-footer');foot.append(e('small','','점수 기준 30분 이하 100점 / 60분 50점 / 90분 이상 0점'));
   const footActions=e('div','cm-footer-actions');footActions.append(btn('상세 기준',()=>open(null,context)),btn('초기화',()=>{origin='';choices=[];originIndex=-1;lookupToken='';drafts={};results={};consent=false;selected=[];selectionInitialized=true;message='';submit('clear');}));foot.append(footActions);host.append(foot);
 }
 // 2026-10-30 승연: 계정에 출발지를 저장해 두었으면 출퇴근 창을 열지 않아도 그 위치(검색 첫 결과)로 자동 계산한다.
 // 계정에 출발지를 저장한 것을 길찾기 사용 동의로 본다. 다른 곳을 고르려면 출퇴근 창에서 바꾼다.
 let autoFromAccount=false,autoLookupTried='';
 function maybeAccountLookup(){
   const home=String(window.COMPICKLive?.account?.home_area||'').trim();
   if(!home||pending||choices.length||!config.api_ready||autoLookupTried===home)return;
   autoLookupTried=home;origin=home.slice(0,100);consent=true;autoFromAccount=true;submit('lookup');
 }
 // 계정 출발지가 바뀌면 예전 출발지로 찾은 후보·결과를 버리고 새 출발지로 다시 계산한다.
 function homeChanged(home){
   accountEpoch++;
   clearTimeout(timer);clearTimeout(lookupDebounce);pending=false;requestToken='';activeRouteKeys=[];
   choices=[];originIndex=-1;lookupToken='';results={};autoQueue=[];autoRunning=false;message='';
   origin=home.slice(0,100);autoLookupTried='';autoFromAccount=false;persistPrivate();
   draw();window.COMPICKData?.refreshCommuteDetails?.();window.COMPICK?.calculate();
   if(home)maybeAccountLookup();
 }
 function finishResidenceQuestion(){continueAfterLookup=false;if(window.COMPICK?.calculate()){window.COMPICK.go('90:77');window.COMPICK.render();}}
 function selectLocation(index){
   originIndex=index;locationMenuOpen=false;locationActive=-1;invalidate();refreshLocationCandidates();
   if(continueAfterLookup)finishResidenceQuestion();
   else if(resultEditing){resultEditing=false;startAutomatic();window.COMPICK.save();window.COMPICK.render();}
 }
 function highlightLocation(index){
   locationActive=index;questionCandidates.querySelectorAll('[role=option]').forEach((option,i)=>{option.setAttribute('aria-selected',String(index===i));if(index===i){questionInput.setAttribute('aria-activedescendant',option.id);option.scrollIntoView({block:'nearest'});}});
 }
 function refreshLocationCandidates(){
   if(!questionHost?.isConnected||!questionCandidates)return;
   questionCandidates.replaceChildren();questionCandidates.classList.toggle('is-open',locationMenuOpen&&choices.length>0);questionInput.setAttribute('aria-expanded',String(locationMenuOpen&&choices.length>0));questionInput.removeAttribute('aria-activedescendant');
   if(locationMenuOpen&&choices.length){
     choices.forEach((place,i)=>{const option=btn('',()=>selectLocation(i));option.disabled=false;option.id='cm-location-option-'+i;option.setAttribute('role','option');option.setAttribute('aria-selected',String(i===locationActive));option.setAttribute('aria-label',place.name+' '+place.description);option.tabIndex=-1;
       const title=e('strong'),query=origin.trim(),at=place.name.toLocaleLowerCase().indexOf(query.toLocaleLowerCase());if(at>=0&&query){title.append(document.createTextNode(place.name.slice(0,at)),e('mark','',place.name.slice(at,at+query.length)),document.createTextNode(place.name.slice(at+query.length)));}else title.textContent=place.name;
       option.append(title,e('span','',place.description));option.addEventListener('pointerdown',event=>event.preventDefault());questionCandidates.append(option);});
   }else if(originIndex>=0&&choices[originIndex])questionCandidates.append(e('strong','cm-resolved-address',choices[originIndex].description));
   /* 11/04: design-polish가 지우는 안내 문구를 넣으면 상태 줄이 통째로 사라져 오류가 안 보였다. 줄은 오류가 있을 때만 쓴다. */
   questionStatus.textContent=message;questionStatus.hidden=!message;
   questionStatus.className='cm-error-text';
 }
 function scheduleLocationLookup(){
   clearTimeout(lookupDebounce);if(origin.trim().length<2)return;
   lookupDebounce=setTimeout(()=>{if(pending)return;if(questionHost?.isConnected)submit('suggest');},350);
 }
 function drawQuestion(){
   const host=questionHost;if(!host?.isConnected)return;host.replaceChildren();const savedHome=window.COMPICKLive?.account?.home_area,prefilled=!origin.trim()&&savedHome;if(prefilled)origin=String(savedHome).slice(0,100);
   const wrap=e('div','cm-residence-search'),label=e('label','cm-residence-field'),row=e('div','cm-residence-row');label.append(e('span','','거주지 주소 또는 가까운 역'));
   const input=e('input');questionInput=input;input.value=origin;input.placeholder='주소 또는 장소 이름 입력';input.setAttribute('aria-label','거주지 주소 또는 가까운 역');input.setAttribute('role','combobox');input.setAttribute('aria-autocomplete','list');input.setAttribute('aria-controls','cm-location-options');input.autocomplete='off';input.maxLength=100;
   input.oninput=()=>{origin=input.value;choices=[];originIndex=-1;lookupToken='';locationMenuOpen=true;locationActive=-1;invalidate();refreshLocationCandidates();scheduleLocationLookup();};
   input.onfocus=()=>{if(choices.length){locationMenuOpen=true;refreshLocationCandidates();}};
   input.onkeydown=event=>{event.stopPropagation();if(event.isComposing)return;if(event.key==='Escape'){locationMenuOpen=false;refreshLocationCandidates();return;}if(event.key==='ArrowDown'||event.key==='ArrowUp'){event.preventDefault();if(choices.length){locationMenuOpen=true;refreshLocationCandidates();highlightLocation(locationActive<0?(event.key==='ArrowDown'?0:choices.length-1):(locationActive+(event.key==='ArrowDown'?1:-1)+choices.length)%choices.length);}return;}if(event.key==='Enter'){event.preventDefault();clearTimeout(lookupDebounce);if(locationMenuOpen&&locationActive>=0)selectLocation(locationActive);else submit('suggest');}};
   row.append(input);label.append(row);wrap.append(label);host.append(wrap);
   questionCandidates=e('div','cm-location-candidates');questionCandidates.id='cm-location-options';questionCandidates.setAttribute('role','listbox');questionCandidates.setAttribute('aria-label','관련 주소 목록');wrap.append(questionCandidates);
   wrap.addEventListener('focusout',event=>{if(wrap.isConnected&&event.relatedTarget&&!wrap.contains(event.relatedTarget)){locationMenuOpen=false;refreshLocationCandidates();}});
   host.append(e('p','cm-residence-status','입력한 위치와 기업 주소로 카카오 길찾기를 조회합니다.'));
   const modes=e('div','cm-residence-modes');for(const [key,title]of [['transit','대중교통'],['car','자차']]){const button=btn(title,()=>{if(travelMode!==key){travelMode=key;if(key==='car'&&new Date(departureDate+'T'+departureClock+':00+09:00')<=new Date())departureDate=nextDepartureDate();invalidate();persistPrivate();draw();}});button.setAttribute('aria-pressed',String(travelMode===key));modes.append(button);}host.append(modes);
   if(travelMode==='car'){const departure=e('div','cm-departure-fields');for(const [kind,title,value]of [['date','출발 날짜',departureDate],['time','출발 시각',departureClock]]){const label=e('label');label.append(e('span','',title));const field=e('input');field.type=kind;field.value=value;field.setAttribute('aria-label',title);if(kind==='time')field.step='1800';field.onchange=()=>{if(kind==='date')departureDate=field.value;else departureClock=field.value;invalidate();persistPrivate();};label.append(field);departure.append(label);}host.append(departure,e('small','cm-residence-status','선택한 출발 시각의 예상 교통상황으로 계산합니다.'));}
   else host.append(e('small','cm-residence-status','대중교통 API는 출발 시각을 지정할 수 없어 시간 미반영으로 표시합니다.'));
   questionStatus=e('p','cm-residence-status');questionStatus.setAttribute('aria-live','polite');host.append(questionStatus);refreshLocationCandidates();
   // 2026-10-29 로그인 v1: 회원가입 때 저장한 출발지(역, 동 단위)를 쓴다. 비로그인은 그대로 직접 입력.
   const saved=window.COMPICKLive?.account?.home_area;
   if(saved){const note=e('p','cm-residence-status lv-home-note');
     if(prefilled){note.textContent='내 계정에 저장한 출발지 「'+saved+'」를 넣어 두었어요. 아래 목록에서 맞는 곳을 골라 주세요.';}
     else if(origin.trim()!==saved){note.textContent='저장한 출발지: '+saved+' ';const use=btn('이걸로 바꾸기',()=>{input.value=saved;input.dispatchEvent(new Event('input'));input.focus();});use.className='lv-link';note.append(use);}
     if(note.textContent)host.insertBefore(note,wrap.nextSibling);}
   else if(window.COMPICKLive&&!window.COMPICKLive.account){const note=e('p','cm-residence-status lv-home-note','로그인하면 출발지를 저장해 두고 다음부터 바로 쓸 수 있어요. ');const go=btn('로그인',()=>window.COMPICKLive.openLogin());go.className='lv-link';note.append(go);host.insertBefore(note,wrap.nextSibling);}
   appendCosts(host);
 }
 let resultEditing=false;
 function drawResult(){
   const host=resultHost;if(!host?.isConnected)return;host.replaceChildren();
   const saved=choices[originIndex];host.append(e('strong','cm-summary-title','출퇴근 반영'));
   if(saved){
     const place=e('p','cm-summary-origin'),pin=document.createElementNS('http://www.w3.org/2000/svg','svg');
     pin.setAttribute('viewBox','0 0 24 28');pin.setAttribute('class','cm-location-pin');pin.setAttribute('aria-hidden','true');pin.setAttribute('focusable','false');
     const shape=document.createElementNS('http://www.w3.org/2000/svg','path');shape.setAttribute('d','M12 1a9 9 0 0 0-9 9c0 6.4 9 14 9 14s9-7.6 9-14a9 9 0 0 0-9-9Zm0 13a4 4 0 1 1 0-8 4 4 0 0 1 0 8Z');shape.setAttribute('fill','currentColor');
     const ring=document.createElementNS('http://www.w3.org/2000/svg','ellipse');ring.setAttribute('cx','12');ring.setAttribute('cy','25');ring.setAttribute('rx','7');ring.setAttribute('ry','2');ring.setAttribute('fill','none');ring.setAttribute('stroke','currentColor');ring.setAttribute('stroke-width','1.5');
     pin.append(shape,ring);place.append(pin,e('span','',saved.name));host.append(place);
     if(saved.description&&saved.description!==saved.name)host.append(e('p','cm-summary-address',saved.description));
     host.append(e('p','cm-summary-departure',travelMode==='car'?'자차 / '+departureDate+' '+departureClock+' 출발':'대중교통 / 출발 시각 미반영'));
   }
   else host.append(e('p','cm-summary-origin','거주지를 입력하면 출퇴근 점수도 반영합니다.'));
   const importanceOff=Number(context?.named?.('입력값/근무지·출퇴근')||0)===0;
   const count=Object.values(results).filter(r=>r.score!=null).length;
   const status=e('p','cm-residence-status',importanceOff?'중요도 0: 적합도 점수에 반영하지 않습니다.':!config.api_ready?'길찾기 API 미연결: 자동 조회할 수 없습니다.':autoRunning?'출퇴근 계산 중 '+autoCompleted+' / '+autoTotal+'곳':message||(!saved?'거주지 미입력: 출퇴근 점수 제외':autoKey?'조회 '+autoCompleted+' / '+autoTotal+'곳, 점수 반영 '+count+'곳':'기업별 출퇴근 시간을 계산합니다.'));
   status.setAttribute('aria-live','polite');host.append(status);
   host.append(e('small','cm-summary-rule','편도 30분 이하 100점 / 60분 50점 / 90분 이상 0점'));
   const actions=e('div','cm-summary-actions');
   if(!autoRunning&&!importanceOff&&config.api_ready&&saved&&Object.values(config.companies).some(c=>c.address&&results[c.key]?.score==null))actions.append(btn('미확인 기업 다시 계산',()=>{autoKey='';forceRefresh=true;startAutomatic();draw();}));
   // 2026-10-29 (승연): 기준 4 화면으로 보내지 않고, 점수표 안에서 입력한 출발지를 그대로 보여 주고 바로 고친다
   actions.append(btn(resultEditing?'닫기':saved?'출발지 수정':'출발지 입력',()=>{resultEditing=!resultEditing;draw();if(resultEditing)questionInput?.focus();}));host.append(actions);
   if(resultEditing){const editor=e('section','cm-residence-question cm-inline-residence');host.append(editor);questionHost=editor;drawQuestion();}

 }
 function nextAutomatic(){
   if(pending||!autoRunning)return;
   const key=autoQueue.shift();if(!key){autoRunning=false;forceRefresh=false;draw();window.COMPICK?.calculate();/* 열린 보고서 iframe은 다시 그리지 않는다(11/04 깜박임) */if(!document.querySelector('.cr-document'))window.COMPICK?.render();return;}
   requestEpoch=accountEpoch;requestOrigin=origin;requestMode=travelMode;requestDeparture=departureKey();activeRouteKeys=[key];requestToken=Date.now()+'-'+Math.random().toString(36).slice(2);pending=true;message='';
   clearTimeout(timer);timer=setTimeout(()=>{if(pending){pending=false;autoRunning=false;autoQueue=[];requestToken='';message='출퇴근 조회가 지연되어 중단되었습니다. 거주지 설정을 확인하고 다시 시도해 주세요.';draw();}},180000);
   window.COMPICK.requestCommute({token:requestToken,op:'route',origin,consent,lookup_token:lookupToken,origin_index:originIndex,travel_mode:travelMode,departure_time:departureKey()||undefined,force_refresh:forceRefresh,targets:[{key}]});draw();
 }
 function startAutomatic(){
   if(needsResume){ensureResume();return;}if(pending||originIndex<0||!lookupToken||!consent||!config.api_ready||Number((context||window.COMPICK)?.named?.('입력값/근무지·출퇴근')||0)===0)return;
   const key=lookupToken+':'+originIndex+':'+travelMode+':'+departureKey();if(key===autoKey)return;
   // 2026-10-31: 저축은행도 근무지 주소가 생겨 핀테크와 똑같이 자동 계산한다
   autoKey=key;autoQueue=Object.values(config.companies).filter(c=>c.address&&results[c.key]?.score==null).map(c=>c.key);autoTotal=Object.values(config.companies).filter(c=>c.address).length;autoCompleted=autoTotal-autoQueue.length;autoRunning=autoQueue.length>0;if(autoRunning)queueAutomatic();
 }
 function tripDetails(report){
   const key=report.kind+':'+report.card.corp_code,row=results[key],company=config.companies[key],importance=Number(context?.named?.('입력값/근무지·출퇴근')||0);
   const status=row?.score!=null?'계산 완료':row?.error||(!choices[originIndex]?'거주지 주소를 선택해 주세요.':!company?.address?'DB에 기업 주소가 없어 조회할 수 없습니다.':!config.api_ready?'길찾기 API 연결을 확인해 주세요.':importance===0?'출퇴근 중요도가 0으로 설정되어 있습니다.':autoRunning?'기업별 출퇴근 계산 중입니다.':message||'출퇴근 계산이 필요합니다.');
   return {origin:choices[originIndex]?.name||'미입력',residence:choices[originIndex]?.description||'미입력',address:row?.resolved_address||company?.api_address||company?.address||'DB에 주소 없음',mode:(row?.travel_mode||travelMode)==='car'?'자차':'대중교통',minutes:row?.minutes??null,score:row?.score??null,status,importance,queried_at:row?.queried_at||'조회 전',departure:row?.departure_time?(row.departure_time.slice(0,4)+'-'+row.departure_time.slice(4,6)+'-'+row.departure_time.slice(6,8)+' '+row.departure_time.slice(8,10)+':'+row.departure_time.slice(10,12)):travelMode==='car'?departureDate+' '+departureClock:'출발 시각 미반영',time_basis:row?.time_basis||(travelMode==='transit'?'출발 시각 미반영':'선택한 출발 시각 예상'),summary:row?summary(row):status};
 }
 window.COMPICKCommute={costContext,get fuel(){return config.fuel||null;},mountCosts:appendCosts,setTravelMode(mode){if((mode==='transit'||mode==='car')&&mode!==travelMode){travelMode=mode;invalidate();draw();}},get travelMode(){return travelMode;},open,summary,details:tripDetails,mountResult(host,ctx){context=ctx;resultHost=host;maybeAccountLookup();startAutomatic();drawResult();},mount(host,ctx){context=ctx;inlineHost=host;ensureSelection();drawInline();},measured:()=>Object.keys(results).filter(k=>results[k].score!=null),result:r=>results[r.kind+':'+r.card.corp_code],receive(args){if(args?.commute_config){config=args.commute_config;setTimeout(maybeAccountLookup,30);results=Object.fromEntries(Object.entries(results).filter(([k,r])=>config.companies[k]?.address===r.address&&r.rule_version===config.rule.version&&(r.travel_mode||'transit')===travelMode&&(r.departure_time||'')===departureKey()));}const r=args?.commute_response;if(!r||r.token!==requestToken||!pending||requestEpoch!==accountEpoch)return false;pending=false;clearTimeout(timer);message=r.error||'';if(r.op==='resume'&&r.error)needsResume=false;if(requestOrigin!==origin||requestMode!==travelMode||requestDeparture!==departureKey()){message='';scheduleLocationLookup();return false;}if(r.choices){choices=r.choices;lookupToken=r.lookup_token;originIndex=r.restored?0:r.op==='suggest'?-1:choices.length===1?0:-1;if(autoFromAccount&&r.op==='lookup'&&choices.length){originIndex=0;autoFromAccount=false;setTimeout(()=>{startAutomatic();draw();},0);}if(r.restored)needsResume=false;locationMenuOpen=r.op==='suggest';locationActive=-1;}if(r.rows){r.rows.forEach(row=>{results[row.key]=row;});window.COMPICKData?.refreshCommuteDetails?.();}if(autoRunning){if(r.error){autoRunning=false;autoQueue=[];}else{autoCompleted++;queueAutomatic();}}if(r.cleared){needsResume=false;try{localStorage.removeItem(privateKey());}catch{}message='입력값과 결과를 지웠습니다.';}else persistPrivate();if(['lookup','suggest'].includes(r.op)&&questionHost?.isConnected){refreshLocationCandidates();if(continueAfterLookup&&originIndex>=0)finishResidenceQuestion();if(r.error)continueAfterLookup=false;return false;}draw();return true;},enhance(root,screen,report,ctx){context=ctx;const name=screen.n;ensureResume();if(!locationOutsideBound){locationOutsideBound=true;document.addEventListener('pointerdown',event=>{if(questionHost?.isConnected&&!questionHost.contains(event.target)){locationMenuOpen=false;refreshLocationCandidates();}},true);}criteriaObserver?.disconnect();if(/ · 내 기준 [1-4] · /.test(name)){root.classList.add('cm-criteria-screen');const nav=root.querySelector('[data-name="Criteria navigation"]'),card=root.querySelector('[data-name="Criterion question"]');if(nav&&card){const size=()=>{nav.style.setProperty('--criteria-menu-height',(card.offsetHeight/2)+'px');};criteriaObserver=new ResizeObserver(size);criteriaObserver.observe(card);size();}}if(name.includes('기업 탐색')||name.includes(' · 기업 보고서'))startAutomatic();if(name.includes(' · 내 기준 4 · ')){const question=root.querySelector('[data-name="Criterion question"]');if(question){const host=e('section','cm-residence-question');questionHost=host;question.insertBefore(host,question.querySelector('[data-name="Importance choices"]'));question.querySelectorAll('[data-name]').forEach(n=>{if(n.dataset.name.startsWith('사업장 위치'))n.remove();});drawQuestion();const next=root.querySelector('[data-name="Question actions"]')?.lastElementChild;next?.addEventListener('click',event=>{if(origin.trim()&&originIndex<0){event.preventDefault();event.stopImmediatePropagation();continueAfterLookup=true;clearTimeout(lookupDebounce);if(!pending)submit('suggest');locationMenuOpen=true;refreshLocationCandidates();}},true);}}
   if(name.includes(' · 기업 보고서')){
     const costHost=root.querySelector('[data-name="Report criterion 3"]');if(costHost)appendCosts(costHost,[report.kind+':'+report.card.corp_code]);
     const key=report.kind+':'+report.card.corp_code,index=autoQueue.indexOf(key);if(index>0){autoQueue.splice(index,1);autoQueue.unshift(key);}
   }
   if(name.includes('비교함')||name.includes('기업 비교 분석')){
     const body=root.querySelector('.cp-compare-body'),items=(ctx?.user?.dbCompare||[]).slice(0,2);
     // 2026-10-30 승연: 비교 화면 표 아래에 따로 붙은 통근비 줄은 뺀다(출퇴근 결과 아래에서만 보여 준다)
   }

 }};
})();
