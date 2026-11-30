/* Use the original Figma canvas and navigation. Only data-bearing content is bound here. */
(() => {
  let snapshot=null, context=null, delivered=null, explorerColumnObserver=null,tripDialogUpdater=null;
  const KINDS=['general','finance'];
  const labels=['회사·사업 현황','고용 안정·채용 조건','급여·복리후생','근무지·출퇴근'];
  const missingNames={'회사·사업 현황':'회사·사업','고용 안정·채용 조건':'고용','급여·복리후생':'급여','근무지·출퇴근':'출퇴근'};
  const missingReason=(p,r)=>p.missing.map(name=>r?.kind==='finance'&&name==='고용 안정·채용 조건'?'고용 점수 보류':r?.kind==='finance'&&name==='급여·복리후생'?'급여 추정 자료 없음':missingNames[name]+(name==='근무지·출퇴근'?' 미계산':' 점수 미확인')).join(' · ')||'중요도 설정 필요';
  const metricNames={company:'회사·사업',employment:'고용',pay:'급여',commute:'출퇴근'};
  const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=String(text);return n;};
  const api=()=>window.COMPICK;
  const state=()=>context?.user||user;
  // 내려받기를 끝낸 요청을 상태에서 뺀다(토큰이 같은 때만). 화면이 아직 준비 전이면 다음 receive에서 다시 시도한다
  function clearPdfRequest(token){try{const u=state();if(u?.dbPdfRequest?.token===token){delete u.dbPdfRequest;api()?.save?.();}}catch{}}
  const group=()=>KINDS.includes(state().dbKind)?state().dbKind:'general';
  const reports=(kind=group())=>kind==='all'?KINDS.flatMap(k=>Object.values(snapshot?.[k]||{})):Object.values(snapshot?.[kind]||{});
  /* 2026-11-03 승연: '전체'(업종을 섞은 한 순위)는 없앤다. 업종마다 점수 기준이 달라 같은 업종끼리만 순위를 매긴다. 예전 상태의 'all'은 첫 업종으로 연다 */
  const explorerGroup=()=>KINDS.includes(state().dbExplorerKind)?state().dbExplorerKind:KINDS[0];
  const current=()=>snapshot?.[group()]?.[state().dbSelected]||reports()[0];
  const fmt=(v,unit='',scale=1,d=0)=>v==null?'확인 안 됨':(v/scale).toLocaleString('ko-KR',{minimumFractionDigits:d,maximumFractionDigits:d})+unit;
  const won=v=>{if(v==null)return '확인 안 됨';const man=Math.round(v/1e4),eok=Math.floor(man/1e4),rest=man%1e4;return eok?eok+'억'+(rest?' '+rest.toLocaleString('ko-KR')+'만원':'원'):man.toLocaleString('ko-KR')+'만원';};
  const safeURL=url=>{try{const u=new URL(url);return u.protocol==='https:'?u.href:null;}catch{return null;}};
  const link=(label,url)=>{const a=el('a','',label);const href=safeURL(url);if(href){a.href=href;a.target='_blank';a.rel='noopener noreferrer';}return a;};
  const button=(text,fn,primary=false)=>{const n=el('button','db-button'+(primary?' primary':''),text);n.type='button';n.addEventListener('click',e=>{e.stopPropagation();fn();});return n;};
  function redraw(saveState=true){if(saveState)api().save();api().render();}
  function navigate(id){api().go(id);redraw();}
  function select(report,preview=false){state().dbExplorerSelected=report.kind+':'+report.card.corp_code;rememberScroll();state().dbKind=report.kind;state().dbSelected=report.card.corp_code;navigate(preview?'127:528':'92:3712');}
  function title(kicker,name,note){const box=el('div','db-title');box.append(el('div','db-eyebrow',kicker),el('h1','',name));if(note)box.append(el('p','',note));return box;}
  function panel(name){const box=el('section','db-panel');if(name)box.append(el('h2','',name));return box;}
  function note(text,level='info'){return el('div','db-note '+level,text);}
  function footer(){const n=el('footer','db-footer');n.append(el('span','','COMPICK · 나의 기준으로, 더 나은 선택'),el('span','','공시 DB · 기준 연도와 출처 확인'));return n;}
  function logo(report){const key=JSON.stringify(['공통 기업 로고',40,40]),asset=context.assets[key],img=el('img','db-logo');img.src=typeof asset==='string'?asset:asset?.file||'';img.alt='기업 아이콘';if(report)window.COMPICKLogos?.apply(img,report);return img;}
  function weights(w){return w||labels.map(n=>Number(context.named('입력값/'+n)||0));}
  function personal(report,w){return window.COMPICKScoring.personal(report,weights(w));}
  function table(headers,rows){const wrap=el('div','db-table-wrap'),t=el('table','db-table'),thead=el('thead'),tr=el('tr');headers.forEach(h=>tr.append(el('th','',h)));thead.append(tr);const body=el('tbody');rows.forEach(row=>{const line=el('tr');row.forEach(v=>{const cell=el('td');if(v instanceof Node)cell.append(v);else cell.textContent=v??'확인 안 됨';line.append(cell);});body.append(line);});t.append(thead,body);wrap.append(t);return wrap;}
  // 2026-10-31: 저축은행 기준별 한 줄도 핀테크처럼 실제 공시값을 보여 준다(중앙회 결산공시)
  function bankSummary(report,i){
    const c=report.card,pct=(k,label)=>Number.isFinite(c[k])?label+' '+c[k].toFixed(2)+'%':null;
    if(i===0){const line=[pct('sb_roa','ROA'),pct('sb_bis_ratio','BIS비율'),pct('sb_substandard_ratio','고정이하여신비율')].filter(Boolean).join(', ');return (line||'공시값 확인 안 됨')+' ('+c.fiscal_year+'년 결산공시)';}
    if(i===1){const ref=report.employment_reference,now=ref?.current;return (now?`직원 ${workforceValue(now,'staff')}, 정규직 ${workforceValue(now,'regular')} (${workforcePeriod(now.period)})`:'직원 현황 확인 중')+' · '+employmentScoreText(ref);}
    const pay=report.employment_reference?.pay;
    return pay&&Number.isFinite(pay.estimate_manwon)?`국민연금 기준 추정 연봉 ${pay.estimate_manwon.toLocaleString('ko-KR')}만원 (${String(pay.nps_ym).replace(/^(\d{4})(\d{2})$/,'$1.$2')}) · 공시 평균급여 아님`:'급여 추정 자료 확인 중';
  }
  const employmentScoreText=ref=>Number.isFinite(ref?.employment_score)?'H4 고용 참고점수 '+ref.employment_score.toFixed(1):'고용 점수 보류'+(ref?.score_hold_reason?': '+ref.score_hold_reason:'');
  const workforcePeriod=period=>/^\d{4}-\d{2}-\d{2}$/.test(period||'')?period.slice(0,7).replace('-','.'):'확인 중';
  function workforceValue(observation,key){
    const value=observation?.[key];
    return observation?.status==='collected'&&Number.isFinite(value)?(key==='regular_ratio'?(value*100).toFixed(1)+'%':fmt(value,'명')):'확인 중';
  }
  function workforceDetails(report){
    const ref=report.employment_reference,box=el('section','cp-employment-reference');
    box.append(el('h3','','직원 현황'),el('span','cp-employment-status',employmentScoreText(ref)));
    if(!ref?.current){box.append(el('p','cp-muted',ref?.reason||'직원 현황 자료를 확인 중이에요.'));return box;}
    const before=ref.previous,now=ref.current;
    box.append(table(['항목',workforcePeriod(before?.period),workforcePeriod(now.period)],[['직원 수','staff'],['정규직 수','regular'],['정규직 비율','regular_ratio']].map(([label,key])=>[label,workforceValue(before,key),workforceValue(now,key)])));
    if(ref.change){const signed=v=>(v>0?'+':'')+fmt(v,'명');box.append(el('p','cp-muted',`전년 동기 대비 직원 ${signed(ref.change.staff)} · 정규직 ${signed(ref.change.regular)} (공시값 차이)`));}
    if(ref.history_note)box.append(el('p','cp-muted',ref.history_note));
    box.append(el('p','cp-muted',ref.note),el('p','cp-muted',ref.score_note));
    const source=el('p','cp-employment-source');source.append(link(ref.source?.name||'FISIS 직원 현황',ref.source?.url),el('span','',` · ${workforcePeriod(before?.period)} / ${workforcePeriod(now.period)} 기준일`));box.append(source);
    return box;
  }
  function workforceComparison(reports){
    const box=el('section','db-panel cp-employment-reference cp-employment-compare');
    box.append(el('h2','','직원 현황 비교'),el('p','cp-muted','재무 공시와 기준일이 다른 직원 현황이에요. 각 기준일의 공시값을 함께 확인하세요.'));
    const definitions=[['직원 수','current','staff'],['정규직 수','current','regular'],['정규직 비율','current','regular_ratio'],['전년 직원 수','previous','staff'],['전년 정규직 수','previous','regular'],['전년 정규직 비율','previous','regular_ratio']];
    box.append(table(['항목',...reports.map(publicName)],definitions.map(([label,period,key])=>[label,...reports.map(r=>{const observation=r.employment_reference?.[period];return workforceValue(observation,key)+' ('+workforcePeriod(observation?.period)+')';})])));
    reports.forEach(r=>{const ref=r.employment_reference;if(ref?.history_note)box.append(el('p','cp-muted',publicName(r)+' · '+ref.history_note));});
    box.append(el('p','cp-muted','정규직 비율은 정규직 수 ÷ 직원 수로 계산했어요. 고용 점수는 H4 참고점수이고, 이탈율의 관측 기간은 아직 확인 중이에요.'));
    box.append(el('p','cp-employment-source','팀 공유 FISIS 직원 현황 정리값 · 원공시 재확인 중'),link('원출처: 금융감독원 FISIS','https://fisis.fss.or.kr/'));return box;
  }
  // 2026-11-03 데이터 분석(이시욱·노규진, compick_analysis_1_11) 결과를 '숫자 읽는 법'으로 표시. 판단 단어·인과 표현 없이, 기준 연도와 비교 대상 수를 함께 적는다.
  const BANK_SIZE_MEDIAN={'소형':12.58,'중소형':9.98,'중대형':8.94,'대형':8.76};
  function bankSizeGroup(assets){if(!Number.isFinite(assets))return null;return assets<3380?'소형':assets<6000?'중소형':assets<20000?'중대형':'대형';}
  function readingTips(report){
    const c=report.card||{},box=el('div','cp-reading-tips'),list=el('ul');box.append(el('strong','','숫자 읽는 법'));
    const add=t=>list.append(el('li','',t));
    if(report.kind==='finance'){
      const g=bankSizeGroup(c.sb_total_assets),v=c.sb_substandard_ratio;
      if(g)add(`고정이하여신비율은 작은 은행일수록 높게 분포해요. 이 은행 ${Number.isFinite(v)?v.toFixed(2)+'%':'확인 안 됨'}, 비슷한 규모(${g}) 은행 중앙값 ${BANK_SIZE_MEDIAN[g].toFixed(2)}%. 업권 전체보다 비슷한 규모끼리 비교해 보세요.`);
      add('BIS비율은 규모와 뚜렷한 관계가 없어요. 규모로 짐작하지 말고 은행별 값을 직접 보세요.');
      box.append(list,el('p','cp-muted','2023~2025년 은행별 3년 평균, 79곳을 총자산 4분위(소형 ~3천억 · 중소형 ~6천억 · 중대형 ~2조 · 대형 2조~)로 나눈 값이에요. 상관이며 원인을 뜻하지 않아요.'));
    }else{
      const settle=(report.flags||[]).some(f=>f&&f.flag==='settlement_caution');
      add((settle?'고객 정산금을 맡아 두는 사업이라 부채비율이 높게 나올 수 있어요. ':'')+'부채비율을 비교하기 전에 고객 정산금 등 부채의 구성을 먼저 확인하세요.');
      add('매출과 영업이익은 3년 흐름을 함께 보세요. 매출이 2년 연속 늘어난 19곳 중 영업이익도 연속 증가한 곳은 14곳이에요.');
      add('순이익과 영업활동현금흐름도 함께 보세요. 2025년 흑자 29곳 중 3곳은 영업현금흐름이 마이너스였어요. 차이는 현금흐름표와 주석에서 확인해요.');
      add('수익성과 재무 안정성은 함께 보되, 지표 하나로 회사를 판단하지 마세요.');
      box.append(list,el('p','cp-muted','핀테크·금융IT 34곳의 2023~2025년 공시로 분석한 결과예요. 업계 전체를 대표하지 않고, 상관이며 원인을 뜻하지 않아요.'));
    }
    return box;
  }
  // 2026-11-03 데이터 분석 질문 11(사업보고서 '사업의 내용' 텍스트 군집, similarity_v2: 중복제거 · 낱말 · LSA 12 · k=6) 결과. 참고용 사업 유형으로만 표시.
  const BIZ_TYPES=[['결제·송금',['KG이니시스','KG파이낸셜','갤럭시아머니트리','다날','카카오페이','코나아이','한패스']],['신용정보·평가',['NICE평가정보','고려신용정보','나이스디앤비','머니무브','서울평가정보','이크레더블','한국기업평가']],['보안·인증',['아이티센피엔에스','아톤','이니텍','인지소프트','인포바인','한국정보인증']],['VAN·결제 인프라',['NHN KCP','NICE인프라','나이스정보통신','로지시스','한국정보통신']],['금융 솔루션·정보',['라피치','뱅크웨어글로벌','아이티아이즈','에프앤가이드','핑거']],['금융 데이터 중계·B2B',['더즌','웹케시','쿠콘','헥토파이낸셜']]];
  const BIZ_AFFILIATES=[['이크레더블','한국기업평가'],['KG이니시스','KG파이낸셜'],['웹케시','쿠콘'],['NICE평가정보','나이스디앤비']];
  function businessPeers(report){
    if(report.kind!=='general')return null;const name=report.card?.name,hit=BIZ_TYPES.find(([,m])=>m.includes(name));if(!hit)return null;
    const [type,members]=hit,byName=Object.fromEntries(Object.values(snapshot?.general||{}).map(r=>[r.card.name,r]));
    const box=el('div','cp-biz-peers');box.append(el('strong','',`사업 설명이 비슷한 회사 · 참고용 초안 「${type}」 (${members.length}곳)`));
    const row=el('div','cp-biz-peer-list');
    members.filter(m=>m!==name).forEach(m=>{const affil=BIZ_AFFILIATES.some(p=>p.includes(name)&&p.includes(m));const b=el('button','cp-biz-peer',m+(affil?' · 같은 그룹':''));b.type='button';const r=byName[m];if(r)b.addEventListener('click',()=>{b.closest('dialog')?.close();select(r);});else b.disabled=true;row.append(b);});
    box.append(row,el('p','cp-muted','DART 사업보고서 「사업의 내용」 글로 34곳을 6묶음으로 묶어 본 참고용 초안이에요. 조건을 바꿔 검증하면 일부 회사는 묶음이 자주 바뀌어서 확정 분류가 아니에요. 회사를 고를 때는 사업보고서 원문을 꼭 함께 확인하세요.'));
    return box;
  }
  function latest(report){return Object.fromEntries(report.trend.filter(r=>r.fiscal_year===report.card.fiscal_year).map(r=>[r.metric_key,r]));}
  const bankScore = report => report.card.bank_score_status !== 'withheld' && Number.isFinite(report.card.bank_score) ? report.card.bank_score : null;
  const bankScoreNote = report => bankScore(report) == null ? '비교 보류 · '+(report.card.bank_score_reason || report.card.bank_score_status_text || '점수 산정 자료 확인 중') : '저축은행 점수 · '+bankScore(report).toFixed(1)+' / 100'+(report.card.bank_score_rank_text ? ' · '+report.card.bank_score_rank_text : '');
  function warnings(report){const box=el('div','db-notes');if(report.kind==='finance'){box.append(note('수치는 각 저축은행이 직접 입력한 값이며 금감원·중앙회가 검증하지 않았습니다. 회사·사업 기준 점수는 FISIS 공시로 계산한 저축은행 점수이며 규제 충족 판정은 제공하지 않습니다.'));return box;}report.card.flag_messages.forEach((m,i)=>box.append(note(m,report.card.flag_levels[i])));box.append(el('p','db-muted','영업손실·유동비율·매출 연속 감소 경고 기준은 잠정이에요.'));return box;}
  const find=(root,name)=>root.querySelector(`[data-name="${CSS.escape(name)}"]`);
  const replaceText=(node,text)=>{if(node)node.textContent=text;};
  function own(node,fn){if(!node)return;node.classList.add('interactive');node.setAttribute('role','button');node.tabIndex=0;node.addEventListener('click',e=>{e.preventDefault();e.stopImmediatePropagation();fn();},true);node.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();e.stopImmediatePropagation();fn();}},true);}
  function publicName(r){return r.card.name+(r.kind==='finance'&&!r.card.name.endsWith('저축은행')?'저축은행':'');}
  // 2026-10-31: 저축은행 부제는 '2025 결산공시, 2025 기준'처럼 연도만 겹쳤다. 핀테크(시장 · 업종)처럼 업종과 본점 지역을 보여 준다
  const regionOf=a=>{const t=String(a||'').trim().split(/\s+/);if(!t[0])return '';const first=t[0].replace(/(특별자치시|특별자치도|특별시|광역시)$/,'');return first+(t[1]&&/[시군구]$/.test(t[1])?' '+t[1]:'');};
  function publicNote(r){if(r.kind!=='finance')return `${r.card.market} · ${r.card.industry_name}`;const region=regionOf(r.card.workplace_address);return '저축은행'+(region?` · ${region} 본점`:'');}
  function commonLogo(root,report){root.querySelectorAll('img').forEach(img=>{const asset=context.assets[JSON.stringify(['공통 기업 로고',40,40])];img.src=typeof asset==='string'?asset:asset?.file||img.src;img.alt='기업 아이콘';if(report)window.COMPICKLogos?.apply(img,report);});}
  function selectedList(){const query=(state().dbQuery||'').trim().toLocaleLowerCase(),favorites=!!state().dbFavoritesOnly;
    /* 순위는 업종마다 따로 매긴다(COMPICKScoring.rank). 이름 검색과 관심기업 보기는 모든 업종에서 찾고, 각 회사는 자기 업종 안 순위를 보인다 */
    const byKind=KINDS.map(kind=>window.COMPICKScoring.rank(reports(kind).map(r=>({r,p:personal(r)}))));rankInfo=new Map(byKind.flat().map(x=>[x.r,x]));
    const favoritesKind=favorites&&!query?state().dbFavoritesKind:'';const pool=favoritesKind?byKind[KINDS.indexOf(favoritesKind)]||[]:query||favorites?byKind.flat():byKind[KINDS.indexOf(explorerGroup())]||[];
    return pool.map(x=>x.r).filter(r=>(!favorites||(state().rssFavorites||[]).includes(r.kind+':'+r.card.corp_code))&&(!query||publicName(r).toLocaleLowerCase().includes(query)));}
  let rankInfo=new Map();
  function addCompare(report){
    const old=state().dbCompare||[],same=x=>x.kind===report.kind&&x.code===report.card.corp_code;
    if(old.some(same)){state().dbCompare=old.filter(x=>!same(x));redraw();return;}
    if(old.some(x=>x.kind!==report.kind))return dialog('비교 모델 안내',el('p','','핀테크 및 금융IT와 저축은행은 같은 비교에 넣지 않습니다. 점수를 매기는 공시와 지표가 달라요. 핀테크는 DART 사업보고서 재무 7개 지표, 저축은행은 금감원 FISIS 공시의 수익성·자산건전성·자본적정성·유동성 지표로 계산해서, 같은 점수라도 잣대가 달라요. 비교함을 비운 뒤 다시 선택해 주세요.'));/* 2026-11-02 팀 메모 EXPLORE-02: 막는 이유를 함께 안내 */
    if(old.length>=2)return dialog('비교함 안내',el('p','','두 기업까지 비교할 수 있습니다. 비교함에서 기존 선택을 먼저 비워주세요.'));
    state().dbCompare=[...old,{kind:report.kind,code:report.card.corp_code}];
    // 2026-10-29 팀 피드백: 두 번째를 담아도 바로 비교 화면으로 넘기지 않는다(잘못 누른 경우). 비교함의 '비교 결과 보기'로 이동
    redraw();
  }

  function dialog(name,body){const modal=el('dialog','cp-dialog'),head=el('div','cp-dialog-heading');head.append(el('h2','',name),button('닫기',()=>modal.close()));modal.append(head,body);modal.addEventListener('close',()=>modal.remove());document.body.append(modal);modal.showModal();return modal;}
  function searchForm(onSubmit){const form=el('form','cp-search-form'),input=el('input','cp-search');input.placeholder='기업명 검색';input.setAttribute('aria-label','기업명 검색');input.value=state().dbQuery||'';form.append(input,button('검색',()=>{state().dbQuery=input.value;state().dbPage=0;onSubmit();},true));form.addEventListener('submit',e=>{e.preventDefault();state().dbQuery=input.value;state().dbPage=0;onSubmit();});return form;}
  function sourceRows(report){
    // trend와 metrics에 함께 있는 같은 연도·지표는 산정 기준을 담은 metrics 행을 우선한다.
    const rows=new Map();
    [...(report.trend||[]),...(report.metrics||[])].forEach(m=>rows.set(JSON.stringify([m.metric_key||m.label,m.fiscal_year]),m));
    return [...rows.values()];
  }
  // 2026-10-30 승연: 지표×연도를 세로로 늘어놓아 길고 읽기 어려웠다. 지표 한 줄에 연도를 가로로, 묶음별로 나눠 보인다.
  const SOURCE_GROUPS={general:[['수익성',['op_margin','op_income','net_income','roa']],['재무구조',['debt_ratio','equity_ratio','current_ratio','equity_ratio_ex_settlement']],['성장성',['revenue','revenue_growth','asset_growth']],['현금흐름',['operating_cf','cash_generation']],['재무 규모',['total_assets','total_equity','total_liabilities']]],
    finance:[['수익성',['sb_roa','sb_roe']],['자산건전성',['sb_substandard_ratio','sb_small_loan_delinquency']],['자본적정성',['sb_bis_ratio']],['유동성',['sb_liquidity_ratio','sb_loan_deposit_ratio']],['재무 규모',['sb_total_assets','sb_equity','sb_paid_in_capital','sb_deposits_total','sb_loans_total','sb_small_loan_amount']],['고용·영업',['sb_staff_total','sb_branches','sb_customers']]]};
  function sourcePivot(report){
    const rows=sourceRows(report),years=[...new Set(rows.map(m=>m.fiscal_year).filter(Number.isInteger))].sort();
    const byKey=new Map();rows.forEach(m=>{const k=m.metric_key||m.label;if(!byKey.has(k))byKey.set(k,{label:m.label,years:{}});byKey.get(k).years[m.fiscal_year]=m;});
    const groups=(SOURCE_GROUPS[report.kind]||[]).map(([g,keys])=>[g,keys.filter(k=>byKey.has(k))]).filter(([,keys])=>keys.length);
    const used=new Set(groups.flatMap(([,keys])=>keys)),rest=[...byKey.keys()].filter(k=>!used.has(k));
    if(rest.length)groups.push(['기타',rest]);
    const wrap=el('div','db-table-wrap cp-source-pivot'),t=el('table','db-table'),thead=el('thead'),hr=el('tr');
    ['지표',...years.map(y=>y+'년')].forEach(h=>hr.append(el('th','',h)));thead.append(hr);const body=el('tbody');
    groups.forEach(([g,keys])=>{
      const gr=el('tr','cp-source-group'),gc=el('th',''+'',g);gc.colSpan=years.length+1;gc.scope='rowgroup';gr.append(gc);body.append(gr);
      keys.forEach(k=>{const item=byKey.get(k),line=el('tr'),name=el('th','',item.label);name.scope='row';line.append(name);
        years.forEach(y=>{const m=item.years[y],cell=el('td','',m?(m.display_text||'확인 안 됨'):'–');if(m&&m.status_text&&m.display_text==='확인 안 됨')cell.title=m.status_text;line.append(cell);});body.append(line);});
    });
    t.append(thead,body);wrap.append(t);return wrap;
  }
  function sources(report=current()){
    if(!report)return;
    const box=el('div','cp-source-body');
    box.append(el('p','',report.kind==='finance'?'수치는 각 저축은행이 직접 입력한 값이며 금감원·중앙회가 검증하지 않았습니다. 회사·사업 기준 점수는 FISIS 공시로 계산한 저축은행 점수이며 규제 충족 판정은 제공하지 않습니다.':`${report.card.fiscal_year} DART 별도재무제표(OFS). 점수는 핀테크 34곳을 비교 묶음으로 사용합니다.`));
    if(report.kind==='finance')box.append(el('p','cp-muted',bankScoreNote(report)));
    box.append(sourcePivot(report));
    dialog('자료·산정 기준',box);
  }
  function employees(report=current()){if(!report)return el('div');const c=report.card,box=el('div','cp-employee-body');if(report.kind==='finance'){box.append(table(['항목','공시값'],report.trend.filter(m=>m.fiscal_year===c.fiscal_year&&m.metric_key==='sb_staff_total').map(m=>[m.label,m.display_text])));return box;}box.append(table(['항목','값'],[['직원 수',fmt(c.staff_total,'명')],['정규직',fmt(c.regular,'명')],['계약직',fmt(c.contract,'명')+(c.contract_derived?' (전체-정규직 계산)':'')],['평균근속',fmt(c.avg_tenure_years,'년',1,1)],['직원 1인 평균급여',won(c.avg_salary)],['국민연금 상실률(12개월)',fmt(c.nps_loss_rate_12m,'%',.01,1)]]),el('p','cp-muted',c.salary_note),el('p','cp-muted','국민연금 상실자는 납부예외 등을 포함하며 실제 퇴사자 수와 다릅니다. 집계에는 1개월 시차가 있습니다.'),el('p','cp-muted',`직원·급여 ${c.fiscal_year} 사업보고서 · 접수번호 ${c.rcept_no||'확인 안 됨'} · 국민연금 종료월 ${c.nps_latest_ym||'확인 안 됨'}`));return box;}
  function explorer(root){if(!state().residenceWorkflowV3){state().dbKind='general';state().dbQuery='';state().dbFavoritesOnly=false;state().residenceWorkflowV3=true;}if(!state().explorerAllCategoriesV1){state().dbExplorerKind='all';state().explorerAllCategoriesV1=true;}const explorerKind=explorerGroup(),hasKind=true;const fullList=selectedList(),pageSize=4,pages=Math.max(1,Math.ceil(fullList.length/pageSize)),page=Math.min(pages-1,Math.max(0,Number(state().dbPage)||0)),offset=page*pageSize,list=fullList.slice(offset,offset+pageSize),results=find(root,'Company results'),templates=[...root.querySelectorAll('[data-name="Company results"] > [data-name^="Company "]')];
    root.classList.add('cp-explorer');
    const scroll=el('div','node cp-company-scroll');scroll.dataset.nodeId='__company-scroll';scroll.setAttribute('role','region');scroll.setAttribute('aria-label','맞춤 기업 순위 목록');scroll.tabIndex=0;scroll.addEventListener('scroll',()=>{if(scroll.isConnected)activeScroll['__company-scroll']=scroll.scrollTop;},{passive:true});
    const rows=list.map((r,i)=>{const row=templates[i%templates.length].cloneNode(true);row.querySelectorAll('[data-node-id]').forEach(n=>n.removeAttribute('data-node-id'));row.removeAttribute('data-node-id');row.classList.add('cp-company-row');row.classList.toggle('is-selected',state().dbExplorerSelected===r.kind+':'+r.card.corp_code);row.setAttribute('aria-pressed',String(state().dbExplorerSelected===r.kind+':'+r.card.corp_code));scroll.append(row);return row;});
    templates.forEach(n=>n.remove());
    if(results){const caption=[...results.children].find(n=>n.classList.contains('text')&&n.textContent.includes('프로토타입'));results.insertBefore(scroll,caption||null);if(caption){caption.classList.add('cp-list-count');{const label=KIND_NAMES[explorerKind]||'',mixed=!!((state().dbQuery||'').trim()||state().dbFavoritesOnly),rankedCount=reports(explorerKind).filter(r=>rankInfo.get(r)?.rank).length;replaceText(caption,mixed?`${state().dbFavoritesOnly?'관심기업':'검색 결과'} ${fullList.length}곳 · 순위는 각 업종 안 순위예요`:rankedCount?`${label} ${fullList.length}곳 · 같은 기준으로 비교할 수 있는 ${rankedCount}곳만 순위, 나머지는 '–'`:`${label} ${fullList.length}곳 · 중요도를 고르면 순위가 나와요`);}caption.style.height='auto';caption.style.minHeight='0';}}
    if(pages>1){const pager=el('nav','cp-pager');pager.setAttribute('aria-label','기업 목록 페이지');const go=n=>{state().dbPage=n;activeScroll['__company-scroll']=0;redraw();};const prev=button('‹ 이전',()=>go(page-1));prev.disabled=page===0;pager.append(prev);/* 페이지가 많으면(저축은행 20쪽) 처음·끝·현재 주변만 보이고 나머지는 … (2026-10-29 팀 피드백) */const shownPages=new Set([0,pages-1,page-1,page,page+1].filter(n=>n>=0&&n<pages));let prevShown=-1;for(let n=0;n<pages;n++){if(!shownPages.has(n))continue;if(n>prevShown+1){const gap=el('span','cp-pager-gap','…');gap.setAttribute('aria-hidden','true');pager.append(gap);}prevShown=n;const b=button(String(n+1),()=>go(n));if(n===page){b.classList.add('is-current');b.setAttribute('aria-current','page');}b.setAttribute('aria-label',(n+1)+'페이지');pager.append(b);}const next=button('다음 ›',()=>go(page+1));next.disabled=page===pages-1;pager.append(next);results?.append(pager);}
    const shown=list;state().dbVisible=shown.map(r=>({kind:r.kind,code:r.card.corp_code}));
    const layout=find(root,'Explorer layout');if(layout)layout.classList.add('cp-explorer-layout');
    const sidebarShell=find(root,'나의 점수표와 기준 조정');if(sidebarShell)sidebarShell.classList.add('cp-scorecard-sidebar');

    const pageTitle=find(root,'Page title');if(pageTitle?.lastElementChild)replaceText(pageTitle.lastElementChild,!hasKind?'기업 분류를 선택하고 기업명으로 검색하세요.':explorerKind==='finance'?'저축은행 공시값과 3개년 추이예요.':'개인 점수표와 실제 공시 자료를 함께 확인하세요.');
    const searchBox=find(root,'Search and filters');if(searchBox){const children=[...searchBox.children];if(children[0]){const input=el('input','cp-search');input.type='search';input.value=state().dbQuery||'';input.placeholder='⌕  기업명 검색';input.setAttribute('aria-label','기업명 검색');children[0].replaceChildren(input);children[0].classList.remove('interactive');children[0].classList.add('cp-live-search');children[0].removeAttribute('role');
      const suggestions=el('div','cp-company-suggestions');suggestions.id='cp-company-suggestions';suggestions.setAttribute('role','listbox');suggestions.setAttribute('aria-label','일치하는 기업');suggestions.hidden=true;children[0].append(suggestions);
      input.setAttribute('role','combobox');input.setAttribute('aria-autocomplete','list');input.setAttribute('aria-controls',suggestions.id);input.setAttribute('aria-expanded','false');input.autocomplete='off';
      let matches=[],active=-1;
      const closeSuggestions=()=>{suggestions.hidden=true;input.setAttribute('aria-expanded','false');input.removeAttribute('aria-activedescendant');active=-1;};
      const chooseSuggestion=report=>{state().dbExplorerKind=report.kind;state().dbQuery=input.value;closeSuggestions();select(report);};
      const focusSuggestion=index=>{active=index;[...suggestions.querySelectorAll('[role=option]')].forEach((n,i)=>{n.setAttribute('aria-selected',String(i===active));if(i===active){input.setAttribute('aria-activedescendant',n.id);n.scrollIntoView({block:'nearest'});}});};
      const showSuggestions=()=>{
        const query=input.value.trim().toLocaleLowerCase();state().dbQuery=input.value;active=-1;matches=[];input.removeAttribute('aria-activedescendant');suggestions.replaceChildren();
        if(!query){closeSuggestions();return;}
        const pool=KINDS.flatMap(kind=>reports(kind));
        matches=pool.filter(r=>publicName(r).toLocaleLowerCase().includes(query)&&(!state().dbFavoritesOnly||(state().rssFavorites||[]).includes(r.kind+':'+r.card.corp_code))).sort((a,b)=>publicName(a).localeCompare(publicName(b),'ko'));
        suggestions.hidden=false;input.setAttribute('aria-expanded','true');
        if(!matches.length)suggestions.append(el('p','cp-suggestion-empty','일치하는 기업이 없습니다.'));
        matches.forEach((report,i)=>{const option=button('',()=>chooseSuggestion(report));option.id='cp-company-suggestion-'+i;option.setAttribute('role','option');option.setAttribute('aria-selected','false');option.setAttribute('aria-label',publicName(report));option.tabIndex=-1;option.append(el('strong','',publicName(report)),el('small','',report.kind==='finance'?'저축은행':'핀테크 및 금융IT'));option.addEventListener('pointerdown',event=>event.preventDefault());suggestions.append(option);});
      };
      input.addEventListener('click',e=>e.stopPropagation());input.addEventListener('input',showSuggestions);input.addEventListener('focus',showSuggestions);
      children[0].addEventListener('focusout',event=>{if(!children[0].contains(event.relatedTarget))closeSuggestions();});
      input.addEventListener('keydown',e=>{e.stopPropagation();if(e.isComposing)return;if(e.key==='Escape'){closeSuggestions();return;}if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();if(suggestions.hidden)showSuggestions();if(matches.length)focusSuggestion(active<0?(e.key==='ArrowDown'?0:matches.length-1):(active+(e.key==='ArrowDown'?1:-1)+matches.length)%matches.length);return;}if(e.key==='Enter'){e.preventDefault();if(!suggestions.hidden&&active>=0&&matches[active]){chooseSuggestion(matches[active]);return;}closeSuggestions();state().dbQuery=input.value;state().dbPage=0;activeScroll['__company-scroll']=0;redraw();}});}if(children[1]){/* 11/03 버그점검 4-2: 관심기업 보기·이름 검색은 모든 업종에서 찾으므로 단추에도 '모든 업종'으로 보인다. 업종을 고르면 그 업종 목록으로 돌아간다 */
      const favoritesView=!!state().dbFavoritesOnly,favoritesKind=favoritesView?state().dbFavoritesKind||'':'';/* 11/04: 관심기업 안에서 업종을 고르면 관심기업에 머문다 */children[1].replaceChildren(kindPicker(favoritesView?favoritesKind||'all':explorerKind,key=>{if(favoritesView)state().dbFavoritesKind=key==='all'?'':key;else state().dbExplorerKind=key;if(KINDS.includes(key))state().dbKind=key;state().dbQuery='';state().dbPage=0;state().dbShowCount=0;activeScroll['__company-scroll']=0;redraw();},favoritesView&&favoritesKind?'':(favoritesView||(state().dbQuery||'').trim())?'모든 업종':'',favoritesView));children[1].removeAttribute('role');children[1].classList.add('cp-kind-host');}}
    const sidebar=find(root,'My scorecard summary');if(sidebar){const last=[...sidebar.querySelectorAll('.text')].find(n=>n.textContent.includes('같은 업종')||n.textContent.includes('선택한 업종'));replaceText(last,'회사·사업, 고용, 급여와 출퇴근으로 계산해요.\n미확인 항목은 제외하고 비중을 다시 나눠요.\n일부 자료만 있으면 참고 점수로 표시해요.');}
    rows.forEach((row,i)=>{const r=shown[i];if(!r){row.style.display='none';return;}row.dataset.corpCode=r.card.corp_code;const identity=find(row,'Company identity');if(identity){replaceText(identity.children[0],publicName(r));replaceText(identity.children[1],publicNote(r));identity.setAttribute('aria-label',publicName(r)+' 기업 보고서');identity.querySelectorAll('[role=button]').forEach(n=>n.setAttribute('aria-label',publicName(r)));}const value=find(row,'Personal match'),p=personal(r);if(value){value.style.flexDirection='column';value.style.gap='0';value.style.alignItems='flex-start';[...value.children].forEach(n=>{n.style.minHeight='0';n.style.height='auto';});replaceText(value.children[0],p.score==null?(weights().some(Boolean)?'확인 안 됨':'기준 선택 전'):p.score.toFixed(1));value.title=p.score==null?(weights().some(Boolean)?'계산 보류: '+missingReason(p,r):'내 기준을 고르면 적합도가 나와요'):'내 중요도를 반영한 적합도 · '+(p.partial?'미확인 항목 제외 · 반영 범위 '+Math.round(p.coverage*100)+'%':p.used.length+'가지 기준');if(value.children[1]){value.children[1].style.whiteSpace='pre-line';value.children[1].style.fontSize='11px';}if(value.children[0]){value.children[0].style.fontSize=p.score==null?'15px':'26px';value.children[0].style.width='100%';}replaceText(value.children[1],p.score==null?p.missing.map(name=>missingNames[name]+(name==='근무지·출퇴근'?' 미계산':' 미확인')).join('\n')||'기준 설정 필요':rankInfo.get(r)?.rankNote?rankInfo.get(r).rankNote:p.partial?p.used.length+'개 기준으로 계산':'/ 100');}const rowNumber=[...row.querySelectorAll('.text')].find(n=>/^0[1-3]$/.test(n.textContent));{const info=rankInfo.get(r);replaceText(rowNumber,info?.rank?String(info.rank).padStart(2,'0'):'–');if(rowNumber){rowNumber.title=info?.rank?(KIND_NAMES[r.kind]||'')+' 안 '+info.rank+'위':(info?.rankNote||'순위 없음');rowNumber.setAttribute('aria-label',rowNumber.title);}}row.querySelectorAll('[data-name*="logo"],[data-name*="로고"]').forEach(n=>commonLogo(n,r));const reportButton=row.querySelector('[data-name*="보고서 문서"]'),compareButton=[...row.querySelectorAll('[data-name]')].find(n=>n.dataset.name.includes('비교'));const markSelection=()=>{state().dbExplorerSelected=r.kind+':'+r.card.corp_code;rows.forEach((n,j)=>{const active=shown[j].kind+':'+shown[j].card.corp_code===state().dbExplorerSelected;n.classList.toggle('is-selected',active);n.setAttribute('aria-pressed',String(active));});api().save();};
      row.tabIndex=0;row.setAttribute('role','button');row.setAttribute('aria-label',publicName(r)+' 선택');
      row.addEventListener('click',event=>{if(reportButton?.contains(event.target)||compareButton?.contains(event.target))return;markSelection();select(r);});
      row.addEventListener('keydown',event=>{if(event.target===row&&(event.key==='Enter'||event.key===' ')){event.preventDefault();markSelection();select(r);}});
      own(identity,()=>{markSelection();select(r);});own(reportButton,()=>select(r,true));if(reportButton){reportButton.setAttribute('aria-label',publicName(r)+' 기업 분석 보고서 미리보기');reportButton.title='기업 분석 보고서 미리보기 (기업명을 누르면 상세)';}if(compareButton){const key=r.kind+':'+r.card.corp_code,saved=(state().rssFavorites||[]).includes(key);own(compareButton,()=>{const old=state().rssFavorites||[];state().rssFavorites=saved?old.filter(k=>k!==key):[...new Set([...old,key])];rememberScroll();redraw();});compareButton.classList.add('cp-favorite-button');compareButton.setAttribute('aria-label',publicName(r)+(saved?' 관심기업 해제':' 관심기업 등록'));compareButton.setAttribute('aria-pressed',String(saved));compareButton.title=publicName(r)+(saved?' 관심기업 해제':' 관심기업 등록');const icon=svg('svg',{viewBox:'0 0 24 24',width:24,height:24,'aria-hidden':'true',focusable:'false'});icon.append(svg('path',{d:'M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78Z',fill:saved?'currentColor':'none',stroke:'currentColor','stroke-width':1.8,'stroke-linecap':'round','stroke-linejoin':'round'}));compareButton.replaceChildren(icon);}});if(!list.length){const empty=el('p','cp-muted cp-list-empty',!hasKind?'기업 분류에서 핀테크 및 금융IT 또는 저축은행을 선택해 주세요.':state().dbFavoritesOnly?'선택한 기업 목록에 저장된 관심기업이 없습니다. 하트를 눌러 관심기업을 등록해 주세요.':'검색 결과가 없습니다. 기업명을 확인해 주세요.');scroll.append(empty);}

    const heading=find(root,'Table headings');if(heading)replaceText(find(heading,'비교'),'관심기업');
    explorerColumnObserver?.disconnect();
    if(window.innerWidth>700&&heading){
      root.classList.add('cp-columns-aligned');
      rows.forEach(row=>{const overview=find(row,'Company overview');if(!overview)return;const group=el('div','cp-company-main');[...overview.children].slice(0,3).forEach(n=>group.append(n));overview.prepend(group);});
      const align=()=>{if(rows[0]?.isConnected)heading.style.setProperty('width',rows[0].offsetWidth+'px','important');};explorerColumnObserver=new ResizeObserver(align);explorerColumnObserver.observe(scroll);requestAnimationFrame(align);
    }

    const tray=find(root,'Comparison tray content');if(tray){const text=[...tray.children].find(n=>n.classList.contains('text')),count=(state().rssFavorites||[]).length;replaceText(text,count?`${count}개 관심기업을 저장했어요.`:'하트를 눌러 관심기업을 저장하세요');const toggle=[...tray.children].find(n=>n!==text);if(toggle){replaceText(toggle.querySelector('.text'),state().dbFavoritesOnly?'전체 기업 보기 →':'관심기업 보기 →');own(toggle,()=>{state().dbFavoritesOnly=!state().dbFavoritesOnly;state().dbPage=0;activeScroll['__company-scroll']=0;state().dbQuery='';redraw();});toggle.setAttribute('aria-label',state().dbFavoritesOnly?'전체 기업 보기':'관심기업 보기');toggle.setAttribute('aria-pressed',String(!!state().dbFavoritesOnly));}text?.remove();tray.classList.add('cp-favorites-action-content');tray.parentElement?.classList.add('cp-favorites-actions');}
    /* 2026-11-01: 한 화면에 들어오게 '관심기업 보기'를 페이지 번호 줄 오른쪽으로 올리고, 목록 칸은 늘 4줄 높이로 둔다(마지막 쪽에서 화면 크기가 출렁이지 않게) */
    {const trayBox=find(root,'Comparison tray'),pagerRow=el('div','cp-pager-row'),pagerNav=results?.querySelector(':scope > .cp-pager');if(results&&trayBox){if(pagerNav)pagerRow.append(pagerNav);else pagerRow.append(el('span'));pagerRow.append(trayBox);results.append(pagerRow);}
     const list=results?.querySelector('.cp-company-scroll'),first=list?.firstElementChild;if(list&&first?.offsetHeight){const gap=parseFloat(getComputedStyle(list).rowGap)||0;list.style.minHeight=(first.offsetHeight*4+gap*3)+'px';}}
    if(state().dbFavoritesOnly){if(pageTitle?.children[1])replaceText(pageTitle.children[1],'내 관심기업');replaceText(find(root,'Table headings')?.firstElementChild,'저장한 기업');scroll.setAttribute('aria-label','저장한 관심기업 목록');replaceText(pageTitle?.lastElementChild,'저장한 관심기업만 보여드려요. 뉴스 탭에서도 같은 관심기업의 소식을 확인할 수 있어요.');}

  }
  function criterionValues(report){return window.COMPICKScoring.values(report);}
  function scorecard(root){
    const main=find(root,'Main content'),layout=find(root,'Personal scorecard layout'),detail=find(root,'Scorecard detail'),scored=find(root,'Scored criteria');if(!detail||!scored)return;
    [main,layout,detail,scored].filter(Boolean).forEach(n=>{n.style.height='auto';n.style.minHeight='0';});
    find(root,'Questions to check')?.remove();
    root.classList.add('cp-scorecard-layout');detail.classList.add('cp-scorecard-grid');
    const priorities=find(root,'My priorities');if(priorities)priorities.style.height='auto';
    scored.querySelectorAll('.text').forEach(n=>{if(n.textContent.includes('적합도 ='))n.textContent='적합도 = 확인된 4가지 기준 점수의 중요도 가중평균';});
    const importance=weights(),total=importance.reduce((a,b)=>a+b,0);
    scored.querySelectorAll('[data-name^="Quantitative criterion "]').forEach((row,i)=>{const bar=find(row,'Weight bar');if(bar)bar.style.width=(total?importance[i]/total*100:0)+'%';});
    detail.classList.add('cp-scorecard-with-residence');const commuteSummary=el('div','cp-commute-saved-summary');scored.append(commuteSummary);window.COMPICKCommute?.mountResult(commuteSummary,context);
    const list=reports('general').map(r=>({r,p:personal(r)})).filter(x=>x.p.score!=null).sort((a,b)=>b.p.score-a.p.score);
    const panel=el('section','cp-score-results');panel.dataset.commuteDependent='true';panel.append(el('h2','','기업별 내 적합도'),el('p','cp-muted','출퇴근 점수도 중요도에 따라 합산하며, 미확인 항목은 제외합니다.'));
    if(!list.length)panel.append(el('p','','점수에 반영할 기준의 중요도를 설정해 주세요.'));
    list.slice(0,3).forEach(({r,p},i)=>{const line=el('div','cp-score-result'),rank=el('span','cp-score-rank',String(i+1).padStart(2,'0')),identity=el('div','cp-score-result-identity');rank.setAttribute('aria-label',(i+1)+'위');const heading=el('div','cp-score-result-heading');heading.append(rank,button(r.card.name,()=>select(r)));identity.append(heading,el('small','cp-muted',p.partial?'참고 점수, 반영 범위 '+Math.round(p.coverage*100)+'%, 제외: '+p.missing.map(n=>missingNames[n]).join(', '):'선택한 기준 모두 반영'));const trip=window.COMPICKCommute?.result(r);if(trip?.score!=null)identity.append(el('small','cp-muted',(trip.travel_mode==='car'?'자차':'대중교통')+' 편도 '+trip.minutes+'분, 출퇴근 '+trip.score.toFixed(1)+'점'+(trip.score===0?' (90분 이상 기준)':'')));line.append(identity,el('strong','',p.score.toFixed(1)+'점'));panel.append(line);});
    detail.append(panel);
  }
  function commuteTable(report){
    const body=el('div'),t=window.COMPICKCommute?.details(report);
    body.append(table(['항목','값'],[['거주지',t?.origin&&t.origin!=='미입력'?(t.residence&&t.residence!=='미입력'&&t.residence!==t.origin?t.origin+' ('+t.residence+')':t.origin):'미입력'],['근무지 주소',t?.address],['이동수단',t?.mode],['출발 기준',t?.departure],['편도 소요시간',t?.minutes==null?'미확인':t.minutes+'분'],['출퇴근 점수',t?.score==null?'미확인':t.score.toFixed(1)+' / 100'],['내 출퇴근 중요도',(t?.importance??0)+' / 5']]),el('p','cp-muted','편도 30분 이하 100점, 60분 50점, 90분 이상 0점입니다. 내 점수표와 동일한 조회 결과를 사용합니다. 근거: 대졸 신규입직자는 통근 20분 미만보다 90분 이상일 때 이직의향이 약 2배(배호중, 양은모 2023, 직업능력개발연구 26(1) 표 7). 30분은 전국 평균 편도 통근시간 30.8분(2020 인구주택총조사)에서 가져왔고, 그 사이를 직선으로 깎는 방식은 팀이 정한 규칙이에요.'));
    window.COMPICKCommute?.mountCosts(body,[report.kind+':'+report.card.corp_code]);
    if(report.kind==='finance'&&(!t?.address||t.address==='DB에 주소 없음'))body.append(el('p','cp-muted','현재 수집 자료에 저축은행 근무지 주소가 없어 출퇴근 시간을 조회할 수 없어요.'));
    if(t?.score==null)body.append(button('내 점수표에서 거주지 확인',()=>{document.querySelector('.cp-dialog[open]')?.close();navigate('90:77');}));return body;
  }
  function detail(root){const report=current();if(!report)return;
    find(root,'Five interview questions')?.remove();
    const contents=find(root,'Report contents'),criteria=find(root,'Four quantitative criteria'),layout=find(root,'Report two columns');
    if(contents)Object.assign(contents.style,{height:'auto',minHeight:'0'});
    if(criteria)Object.assign(criteria.style,{width:'100%',maxWidth:'none',flex:'1 1 auto'});
    if(layout)Object.assign(layout.style,{height:'auto',minHeight:'0'});
const c=report.card,p=personal(report);replaceText(root.querySelector('.report-company-name'),publicName(report));replaceText(root.querySelector('.report-company-meta'),publicNote(report)+` · ${c.fiscal_year} 기준`);root.querySelectorAll('.report-company-logo').forEach(img=>{const asset=context.assets[JSON.stringify(['공통 기업 로고',40,40])];img.src=typeof asset==='string'?asset:asset?.file||img.src;img.alt='기업 아이콘';window.COMPICKLogos?.apply(img,report);});const match=find(root,'Overall match');if(match){const chosen=weights().some(Boolean);replaceText(match.children[1],p.score==null?(chosen?'확인 안 됨':'기준 선택 전'):p.score.toFixed(1));if(match.children[1])match.children[1].style.fontSize=p.score==null?'32px':'52px';replaceText(match.children[2],!chosen?'내 기준을 고르면 적합도가 나와요':p.partial?p.used.length+'개 기준 반영 (제외: '+missingReason(p,report)+')':p.used.length+'개 기준 모두 반영');}
    const nums=criterionValues(report),titles=['회사 및 사업 현황','고용 안정 및 채용 조건','급여 및 복리후생','근무지 및 출퇴근'];
    const trip=window.COMPICKCommute?.details(report);
    function criterionDetail(index){
      const body=el('div','cp-criterion-table-body');
      if(index===0){const metrics=report.metrics?.length?report.metrics:report.trend.filter(m=>m.fiscal_year===c.fiscal_year);body.append(table(['항목','값'],metrics.map(m=>[m.label,m.display_text])),el('p','cp-muted',c.fiscal_year+'년 공시 기준, '+(report.kind==='general'?'DART 별도 재무정보':'저축은행 결산공시')));body.append(readingTips(report));const peers=businessPeers(report);if(peers)body.append(peers);}
      if(index===1){
        if(report.kind==='finance')body.append(workforceDetails(report));
        else body.append(table(['항목','값'],[['직원 수',fmt(c.staff_total,'명')],['정규직',fmt(c.regular,'명')],['계약직',fmt(c.contract,'명')+(c.contract_derived?' (전체 직원 수에서 정규직 수를 차감)':'')],['평균근속',fmt(c.avg_tenure_years,'년',1,1)],['국민연금 상실률(12개월)',fmt(c.nps_loss_rate_12m,'%',.01,1)]]),el('p','cp-muted','국민연금 상실자는 납부예외 등을 포함하며 실제 퇴사자 수와 다릅니다. 집계에는 1개월 시차가 있습니다.'));
      }
      if(index===2){
        if(report.kind==='finance'){const pay=report.employment_reference?.pay;body.append(pay&&Number.isFinite(pay.estimate_manwon)?table(['항목','값'],[['국민연금 기준 추정 연봉',pay.estimate_manwon.toLocaleString('ko-KR')+'만원'],['기준월',String(pay.nps_ym).replace(/^(\d{4})(\d{2})$/,'$1.$2')],['비교 대상','저축은행 '+pay.ref_n+'곳']]):el('p','cp-muted','급여 추정 자료를 확인 중이에요.'));if(pay?.note)body.append(el('p','cp-muted',pay.note));}
        else body.append(table(['항목','값'],[['직원 1인 평균급여',won(c.avg_salary)],['급여 집계 기준 연도',c.fiscal_year+'년'],['급여 기준 점수',nums[2]==null?'확인 안 됨':nums[2].toFixed(1)+' / 100']]),el('p','cp-muted',c.salary_note||'직원 1인 평균급여이며 신입 연봉이 아닙니다.'),el('p','cp-reading-tip-line','숫자 읽는 법: 평균급여는 근속이나 회사 규모로 짐작하기 어려워요. 평균근속이 4.7년으로 같은 두 회사도 3,600만원과 8,100만원으로 달랐어요(2025년 34곳). 직무별 처우는 채용 공고와 면접에서 확인하세요.'));
      }
      if(index===3)body.append(commuteTable(report));
      if(index<3){
        /* 저축은행도 같은 기준 점수 표시, 회사·사업 = 저축은행 점수(2026-10-31) */
        if(report.kind==='finance'&&index===0)body.append(el('p','cp-muted','저축은행은 회사·사업 기준 점수로 저축은행 점수를 써요. '+bankScoreNote(report)));
        if(report.kind==='finance'&&index===1)body.append(el('p','cp-muted','고용 점수: '+(nums[1]==null?employmentScoreText(report.employment_reference):'H4 참고점수 '+nums[1].toFixed(1)+' / 100')));
        else if(report.kind==='finance'&&index===2)body.append(el('p','cp-muted','급여 점수: '+(nums[2]==null?'확인 안 됨':nums[2].toFixed(1)+' / 100 (국민연금 기준 추정 연봉, 저축은행 79곳 안 백분위)')));
        else body.append(el('p','cp-muted','기준 점수: '+(nums[index]==null?'확인 안 됨':nums[index].toFixed(1)+' / 100')+' / 공시 기준 연도: '+c.fiscal_year));
      }
      const modal=dialog(titles[index]+' 상세정보',body);if(index===3){const update=()=>body.replaceChildren(commuteTable(report));tripDialogUpdater=update;modal.addEventListener('close',()=>{if(tripDialogUpdater===update)tripDialogUpdater=null;});}
    }
    root.querySelectorAll('[data-name^="Report criterion "]').forEach((row,i)=>{
      row.replaceChildren();row.classList.add('cp-detail-criterion');row.removeAttribute('role');row.removeAttribute('tabindex');Object.assign(row.style,{height:'auto',minHeight:'0',width:'100%'});
      const heading=el('div','cp-detail-criterion-heading'),score=el('div','cp-detail-score');heading.append(el('strong','',titles[i]));score.append(el('strong','',nums[i]==null?(i===3&&trip?.status?.includes('계산 중')?'계산 중':report.kind==='finance'&&i===1?'검증 중':report.kind==='finance'&&i===2?'자료 없음':'확인 필요'):nums[i].toFixed(1)),el('small','',nums[i]==null?'':'/ 100'));
      const toggle=button('상세정보 ▾',()=>criterionDetail(i));toggle.classList.add('report-details-toggle');toggle.setAttribute('aria-label',titles[i]+' 상세정보');heading.append(score,toggle);
      const track=el('div','cp-detail-score-track'),bar=el('div');bar.style.width=(nums[i]??0)+'%';track.append(bar);row.append(heading,track);
      const keyLine=(()=>{const l=latest(report),pick=k=>l[k]?.display_text&&l[k].display_text!=='확인 안 됨'?l[k].label+' '+l[k].display_text:null;const rv=y=>report.trend.find(t=>t.metric_key==='revenue'&&t.fiscal_year===y)?.value,a=rv(c.fiscal_year),b=rv(c.fiscal_year-1),g=a&&b?'매출 증가율 '+((a/b-1)*100).toFixed(1)+'%':null;return [pick('op_margin'),pick('debt_ratio'),g].filter(Boolean).join(', ');})();const summary=report.kind==='finance'&&i<3?bankSummary(report,i):i===0?(keyLine?keyLine+' ('+c.fiscal_year+'년 공시)':c.fiscal_year+'년 공시 기준'):i===1?`직원 ${fmt(c.staff_total,'명')}, 평균근속 ${fmt(c.avg_tenure_years,'년',1,1)}`:i===2?`직원 평균급여 ${won(c.avg_salary)}, 신입 연봉 아님`:trip?.summary||'거주지를 입력하면 자동으로 계산합니다.';
      row.append(el('p','cp-muted cp-detail-criterion-summary',summary));
    });
    const action=find(root,'Report actions');if(action){own(find(action,'기업 분석 보고서'),()=>select(report,true));find(action,'내 점수표 보기')?.remove();
      const compareButton=find(action,'이 기업 비교에 담기 +'),isCompared=(state().dbCompare||[]).some(x=>x.kind===report.kind&&x.code===c.corp_code);
      own(compareButton,()=>addCompare(report));
      if(compareButton){replaceText(compareButton,isCompared?'비교에 담김 ✓':'이 기업 비교에 담기 +');compareButton.setAttribute('aria-label',isCompared?'이 기업 비교에서 빼기':'이 기업 비교에 담기');compareButton.setAttribute('aria-pressed',String(isCompared));}
      if(isCompared){const feedback=el('p','cp-compare-feedback',publicName(report)+' 기업을 비교에 담았습니다. 비교함의 ‘비교 결과 보기’에서 두 기업을 확인해 주세요.');feedback.setAttribute('role','status');feedback.setAttribute('aria-live','polite');compareButton?.after(feedback);}
      own(find(action,'자료·산정 기준 확인'),()=>sources(report));const notice=[...action.children].find(n=>n.classList.contains('text')&&n.textContent.includes('화면 검토용'));if(notice){replaceText(notice,report.kind==='finance'?'공시값은 각 저축은행이 저축은행중앙회에 직접 올린 결산공시예요. 금감원·중앙회가 따로 검증한 값은 아니에요. 회사·사업 점수는 FISIS 공시로 계산한 저축은행 점수예요.':`${c.fiscal_year} DART 별도재무제표. `+(c.flag_messages.length?c.flag_messages.map((m,i)=>({'risk':'[꼭 확인] ','caution':'[잠정 주의] ','info':'[참고] '}[c.flag_levels[i]]||'')+m).join('\n'):'직원 평균급여예요. 신입 초봉이 아니에요.'));notice.style.height='auto';notice.style.minHeight='0';notice.style.whiteSpace='pre-wrap';if(c.flag_levels?.includes('risk'))notice.style.color='#a13628';action.style.height='auto';action.style.minHeight='0';}}
  }
  function svg(tag,attrs,text){const n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const[k,v]of Object.entries(attrs))n.setAttribute(k,v);if(text!==undefined)n.textContent=text;return n;}
  function realBar(card,rows,report){card.replaceChildren();const label=rows[0]?.label||'공시 지표';card.append(el('h3','',label));if(!rows.length){card.append(el('p','cp-muted','자료 없음'));return;}const ratio=report.kind==='general'&&['op_margin','debt_ratio'].includes(rows[0].metric_key),factor=ratio?100:report.kind==='finance'?1:1e-8,unit=ratio?'%':report.kind==='finance'?rows[0].unit:'억 원',values=rows.map(r=>r.value==null?null:r.value*factor),valid=values.filter(v=>v!=null&&Number.isFinite(v)),lo=Math.min(0,...valid),hi=Math.max(0,...valid),span=hi-lo||1,y=v=>138-(v-lo)/span*100,graph=svg('svg',{viewBox:'0 0 360 178',role:'img','aria-label':label+' '+rows.map(r=>r.fiscal_year+'년 '+r.display_text).join(', ')});[lo,(lo+hi)/2,hi].filter((v,i,a)=>a.indexOf(v)===i).forEach(v=>graph.append(svg('line',{x1:48,y1:y(v),x2:353,y2:y(v),stroke:'#e9e7e0'}),svg('text',{x:42,y:y(v)+4,'text-anchor':'end',class:'fr-axis-label'},fmt(v,'',1,Math.abs(v)<10?1:0))));rows.forEach((r,i)=>{const x=78+i*104,v=values[i];if(v!=null){const rect=svg('rect',{x:x-23,y:Math.min(y(v),y(0)),width:46,height:Math.abs(y(v)-y(0)),rx:4,fill:['#d7d1c7','#ffcc00','#ffbc00'][i],class:'fr-animated-bar'});graph.append(rect,svg('text',{x,y:v>=0?y(v)-8:y(v)+14,'text-anchor':'middle',class:'fr-bar-value'},fmt(v,'',1,1)));if(!matchMedia('(prefers-reduced-motion: reduce)').matches)rect.animate([{opacity:0},{opacity:1}],{duration:400,fill:'backwards'});}else graph.append(svg('text',{x,y:87,'text-anchor':'middle',class:'fr-axis-label'},'확인 안 됨'));graph.append(svg('text',{x,y:163,'text-anchor':'middle',class:'fr-year-label'},r.fiscal_year));});card.append(graph,el('p','fr-formula',`단위: ${unit} · ${report.kind==='finance'?'저축은행 결산공시':'DART 별도재무제표'}`));}
  function capitalPie(card,report){const l=latest(report),equity=l.total_equity?.value,liabilities=l.total_liabilities?.value;card.replaceChildren();card.append(el('h3','','자기자본비율'));if(report.kind==='finance'||equity==null||liabilities==null||equity<0||liabilities<0||equity+liabilities<=0){card.append(el('p','cp-muted',equity<0?'자본잠식 · 비율 차트를 표시하지 않습니다.':'자본·부채 원자료가 없어 비율 차트를 표시하지 않습니다.'));return;}const body=el('div','fr-pie-body'),chart=svg('svg',{viewBox:'0 0 150 150',role:'img','aria-label':'자기자본과 부채 비중'}),sum=equity+liabilities,parts=[['자기자본',equity,'#ffbc00'],['부채',liabilities,'#60584c']];let angle=-Math.PI/2;parts.forEach(([name,value,color])=>{const next=angle+value/sum*Math.PI*2;if(value===sum)chart.append(svg('circle',{cx:75,cy:75,r:62,fill:color}));else if(value>0)chart.append(svg('path',{d:`M75 75 L${75+62*Math.cos(angle)} ${75+62*Math.sin(angle)} A62 62 0 ${next-angle>Math.PI?1:0} 1 ${75+62*Math.cos(next)} ${75+62*Math.sin(next)} Z`,fill:color}));angle=next;});const legend=el('div','fr-pie-legend');parts.forEach(([name,value,color])=>{const row=el('div','fr-legend-row'),dot=el('span','fr-dot');dot.style.background=color;row.append(dot,el('span','fr-legend-name',name),el('strong','',fmt(value/sum*100,'%',1,1)));legend.append(row);});body.append(chart,legend);card.append(body,el('p','fr-formula',`${report.card.fiscal_year} 별도 · 자본총계 ÷ (자본총계 + 부채총계)`));}
  function preview(root){const report=current();if(!report)return;if(window.COMPICKCompanyReport?.apply(root,report,context,()=>download(report)))return;const c=report.card,p=personal(report),paper=root.querySelector('.fr-paper');if(!paper)return;const name=paper.querySelector('h1');replaceText(name,publicName(report)+' 기업 분석 보고서');replaceText(paper.querySelector('.fr-meta'),`${c.fiscal_year} · ${report.kind==='finance'?'저축은행 결산공시':'DART 사업보고서 · 별도재무제표(OFS)'}`);paper.querySelectorAll('.fr-company-logo').forEach(img=>{const asset=context.assets[JSON.stringify(['공통 기업 로고',40,40])];img.src=typeof asset==='string'?asset:asset?.file||img.src;img.alt='기업 아이콘';window.COMPICKLogos?.apply(img,report);});const match=paper.querySelector('.fr-match');if(match){replaceText(match.querySelector('strong'),/* 저축은행도 내 적합도(2026-10-31) */p.score==null?'확인 안 됨':p.score.toFixed(1));const strong=match.querySelector('strong');if(strong&&p.score==null)strong.style.fontSize='25px';replaceText(match.querySelector('.fr-match-unit'),p.score==null?'':'/ 100');}replaceText(root.querySelector('.fr-toolbar-title'),'실제 공시 데이터 · 기준 연도와 출처 확인');const downloadButton=root.querySelector('.fr-button-primary');replaceText(downloadButton,'보고서 PDF 다운로드 ↓');own(downloadButton,()=>download(report));const notice=paper.querySelector('.fr-data-notice');if(notice){notice.replaceChildren();if(report.kind==='finance')notice.append(el('p','','각 저축은행 직접 입력값 · 금감원·중앙회 미검증 · 저축은행 점수'));else{notice.append(el('span','fr-example-badge','실제 공시 DB'),el('p','',`${c.fiscal_year} 별도재무제표 · 결측·정책 적용 상태는 자료·산정 기준에서 확인하세요.`));}c.flag_messages?.forEach((msg,i)=>notice.append(el('p',c.flag_levels[i]==='risk'?'cp-risk':'',({'risk':'[꼭 확인] ','caution':'[잠정 주의] ','info':'[참고] '}[c.flag_levels[i]]||'')+msg)));notice.style.flexWrap='wrap';}
    const bars=[...paper.querySelectorAll('.fr-chart-card')],keys=report.kind==='finance'?['sb_total_assets','sb_deposits_total','sb_loans_total']:['revenue','op_income','net_income'];bars.forEach((card,i)=>realBar(card,report.trend.filter(r=>r.metric_key===keys[i]),report));const sectionMeta=paper.querySelector('.fr-section-meta');replaceText(sectionMeta,`${Math.min(...report.trend.map(r=>r.fiscal_year))}~${Math.max(...report.trend.map(r=>r.fiscal_year))} · 공시 원자료`);const pies=[...paper.querySelectorAll('.fr-pie-card')];if(pies[0])capitalPie(pies[0],report);if(pies[1]){pies[1].replaceChildren();pies[1].append(el('h3','','부채구성'));if(report.kind==='general'){pies[1].append(el('p','cp-muted','차입금과 기타부채의 구분 원자료가 없어 구성비를 표시하지 않습니다.'));const m=report.metrics.find(x=>x.metric_key==='debt_ratio');if(m)pies[1].append(el('p','',`부채비율 ${m.display_text}`));}else{const m=latest(report);pies[1].append(el('p','',`BIS 비율 ${m.sb_bis_ratio?.display_text||'확인 안 됨'}`),el('p','',`고정이하여신비율 ${m.sb_substandard_ratio?.display_text||'확인 안 됨'}`));}}
    const score=paper.querySelector('.fr-score-card');if(score){score.replaceChildren();score.append(el('h2','','03  내 점수표 반영 내역'));/* 저축은행도 같은 반영표, 회사·사업 = 저축은행 점수(2026-10-31) */{if(report.kind==='finance')score.append(el('p','cp-muted','회사·사업 기준 점수는 저축은행 점수예요. '+bankScoreNote(report)));const nums=criterionValues(report);score.append(table(['기준','기준 점수','내 비중','총점 기여'],labels.map((label,i)=>[label,fmt(nums[i],'점',1,1),fmt(p.weights[i]*100,'%'),p.weights[i]===0?'반영 안 함':nums[i]==null?'확인 안 됨':fmt(nums[i]*p.weights[i],'점',1,2)])),el('p','cp-muted',p.score==null?'계산 가능한 기준 점수가 없습니다.':`현재 기준 ${p.partial?'참고 ':''}적합도 ${p.score.toFixed(1)}점 · 반영 범위 ${Math.round(p.coverage*100)}%. 확인한 출퇴근 점수도 반영하며 미확인 항목은 제외하고 비중을 다시 나눴습니다.`));}}
    const source=paper.querySelector('.fr-source-card');if(source){source.replaceChildren();source.append(el('h2','','04  자료와 확인 사항'),employees(report),button('전체 재무·출처 보기',()=>sources(report)));}paper.querySelectorAll('.fr-footer span').forEach((n,i)=>replaceText(n,i===0?'COMPICK · 실제 공시 DB 기반':`${c.fiscal_year} 기준 · ${report.kind==='finance'?'저축은행 결산공시':'DART 별도재무제표'}`));paper.querySelectorAll('.fr-mini-badge').forEach(n=>replaceText(n,'공시값'));paper.querySelectorAll('.fr-section-meta').forEach(n=>{if(n.textContent.includes('예시'))replaceText(n,`${c.fiscal_year} 공시 기준`);});window.COMPICKReportFeedback?.apply(root,report,p);
  }
  function compare(root,screen){
    const picked=(state().dbCompare||[]).map(x=>snapshot?.[x.kind]?.[x.code]).filter(Boolean),main=find(root,'Main content');if(!main)return;
    const titleNode=find(main,'Page title'),children=[...main.children];children.filter(x=>x!==titleNode&&x.dataset.name!=='Divider'&&!x.dataset.name?.startsWith('Page footer')).forEach(x=>x.style.display='none');
    root.classList.add('cp-comparison-page');
    // 원본 캔버스의 절대 위치 푸터가 길어진 비교 표의 버튼을 가리지 않게 한다.
    root.querySelectorAll('[data-name^="Page footer"]').forEach(n=>n.style.display='none');
    if(titleNode){const texts=titleNode.querySelectorAll('.text');replaceText(texts[1],picked.length===2?'두 기업을 한눈에 비교하세요':'비교할 기업을 선택하세요');replaceText(texts[2],'같은 항목, 같은 기준으로 공시값을 확인하세요.');}
    const body=el('div','cp-compare-body');Object.assign(body.style,{position:'relative',width:'100%',flexShrink:'0'});
    if(!picked.length)body.append(el('p','','아직 선택한 기업이 없습니다.'),button('기업 탐색으로 →',()=>navigate('90:337'),true));
    else{
      const toolbar=el('div','cp-comparison-toolbar'),toolbarLabel=el('span','',picked.length+'개 기업 비교 중'),toolbarActions=el('div','cp-comparison-tools');toolbarActions.append(button('기업 더 보기',()=>navigate('90:337')),button('비교함 비우기',()=>{state().dbCompare=[];redraw();}));toolbar.append(toolbarLabel,toolbarActions);body.append(toolbar);
      const metrics=picked.map(latest),keys=[...new Set(metrics.flatMap(m=>Object.keys(m)))];
      const wrap=el('div','cp-comparison-matrix'),matrix=el('table','cp-comparison-table'),head=el('thead'),heading=el('tr'),tbody=el('tbody');
      matrix.setAttribute('aria-label','기업 공시값 비교');
      const companyHeading=r=>{
        const cell=el('th','cp-matrix-company'),identity=el('div','cp-matrix-identity'),image=logo(r),copy=el('div');cell.scope='col';
        image.alt=publicName(r)+' 로고';copy.append(el('h2','',publicName(r)),el('small','',r.card.fiscal_year+'년 공시 기준'));identity.append(image,copy);
        cell.append(identity,button('기업 보고서 →',()=>select(r)));return cell;
      };
      const labelHead=el('th','cp-matrix-label-head','비교 항목');labelHead.scope='col';heading.append(labelHead,companyHeading(picked[0]));
      if(picked[1])heading.append(companyHeading(picked[1]));head.append(heading);
      // 2026-10-30 팀 피드백(분류가 이상함): '핵심 지표'에 규모·수익·재무구조가 섞여 있었다. 회사 점수 영역(성장·수익·재무구조·현금)과 같은 이름으로 묶는다.
      // 기본으로는 수익성·재무구조만 펼친다(feedback-v1.js COMPARE_KEY_GROUPS).
      const generalGroups=[['수익성',['op_margin','op_income','net_income','roa']],['재무구조',['debt_ratio','equity_ratio','current_ratio','equity_ratio_ex_settlement']],['성장성',['revenue','revenue_growth','asset_growth']],['현금흐름',['operating_cf','cash_generation']],['재무 규모',['total_assets','total_equity','total_liabilities']]];
      // 2026-10-29 저축은행 비교: 전부 '공시 지표' 한 덩어리였다. 저축은행 점수 v0.2 영역 이름(수익성·자산건전성·자본적정성·유동성)으로 나누고, 임직원수는 고용, 점포수·거래자수는 영업 현황으로 나누며 분류 확인이 필요한 예대율은 '공시 지표'에 남긴다.
      const financeGroups=[['수익성',['sb_roa','sb_roe']],['자산건전성',['sb_substandard_ratio','sb_small_loan_delinquency']],['자본적정성',['sb_bis_ratio']],['유동성',['sb_liquidity_ratio','sb_loan_deposit_ratio']],['재무 규모',['sb_total_assets','sb_equity','sb_paid_in_capital','sb_deposits_total','sb_loans_total','sb_small_loan_amount']],['고용',['sb_staff_total']],['영업 현황',['sb_branches','sb_customers']]];
      const kinds=new Set(picked.map(r=>r.kind)),used=new Set(),groups=[...(kinds.has('general')?generalGroups:[]),...(kinds.has('finance')?financeGroups:[])];
      function appendGroup(name,groupKeys){const present=groupKeys.filter(k=>keys.includes(k)&&!used.has(k));if(!present.length)return;
        const section=el('tr','cp-matrix-group'),title=el('th','',name);title.colSpan=picked.length+1;title.scope='colgroup';section.append(title);tbody.append(section);
        present.forEach(k=>{used.add(k);const row=el('tr'),left=el('td','cp-matrix-value',metrics[0][k]?.display_text??'확인 안 됨'),label=el('th','cp-matrix-label',metrics.find(m=>m[k])?.[k]?.label||k);label.scope='row';if(name==='수익성'||name==='재무구조')row.classList.add('cp-matrix-key-row');row.append(label,left);if(picked[1])row.append(el('td','cp-matrix-value',metrics[1][k]?.display_text??'확인 안 됨'));tbody.append(row);});
      }
      groups.forEach(([name,groupKeys])=>appendGroup(name,groupKeys));appendGroup('공시 지표',keys.filter(k=>!used.has(k)));
      matrix.append(head,tbody);wrap.append(matrix);body.append(wrap);
      if(picked.every(r=>r.kind==='finance'))body.append(workforceComparison(picked));

    }
    main.insertBefore(body,children.find(x=>x.dataset.name==='Divider')||null);main.style.height='auto';main.style.minHeight='0';
  }

  function favoritesNavigation(root,screen){
    const favoritesActive=screen.n.includes('기업 탐색')&&!!state().dbFavoritesOnly;root.classList.toggle('cp-favorites-page',favoritesActive);
    root.querySelectorAll('[data-name="Navigation item / 기업 비교"]').forEach(item=>{
      const heart=svg('svg',{viewBox:'0 0 24 24',width:18,height:18,'aria-hidden':'true',focusable:'false'});
      heart.append(svg('path',{d:'M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78Z',fill:favoritesActive?'currentColor':'none',stroke:'currentColor','stroke-width':1.8,'stroke-linejoin':'round'}));
      item.replaceChildren(heart,el('span','cp-favorites-nav-label','관심기업'));item.classList.add('cp-favorites-nav');item.classList.toggle('ui-nav-current',favoritesActive);
      item.style.background=favoritesActive?'#fff2bd':'transparent';item.style.borderRadius='999px';
      item.setAttribute('aria-label','관심기업');if(favoritesActive)item.setAttribute('aria-current','page');else item.removeAttribute('aria-current');
      own(item,()=>{state().residenceWorkflowV3=true;state().explorerAllCategoriesV1=true;state().dbFavoritesOnly=true;state().dbFavoritesKind='';state().dbQuery='';state().dbPage=0;activeScroll['__company-scroll']=0;navigate('90:337');});
    });
    root.querySelectorAll('[data-name="Navigation item / 기업 탐색"]').forEach(item=>{
      if(screen.n.includes('기업 탐색')){item.style.background=favoritesActive?'transparent':'#fff2bd';item.classList.toggle('ui-nav-current',!favoritesActive);if(favoritesActive)item.removeAttribute('aria-current');}
      own(item,()=>{state().dbFavoritesOnly=false;state().dbQuery='';state().dbPage=0;activeScroll['__company-scroll']=0;navigate('90:337');});
    });
  }

  function homeIntro(root){
    const preview=find(root,'Scorecard preview');if(!preview)return;root.classList.add('cp-home-intro-page');find(root,'Product introduction')?.remove();
    preview.classList.add('cp-home-intro');preview.replaceChildren();preview.removeAttribute('role');preview.removeAttribute('tabindex');
    const heading=el('div','cp-home-intro-heading'),introTop=el('div','cp-home-intro-top');
    const story=button('콕이 이야기 ↗',()=>{
      const body=el('div','cp-kokki-story');body.append(el('span','cp-kokki-story-tag','COMPICK의 기업 탐색 친구'),el('h3','','내게 맞는 회사를 찾으러, 콕!'),el('p','','첫 회사를 찾아 길을 나선 작은 병아리, 콕이. 궁금한 게 많아서 가방에는 늘 신문과 지도, 작은 메모장이 들어 있어요.'),el('p','','어떤 일을 하는 회사인지 공시를 살펴보고, 요즘 소식은 뉴스로 확인하고, 매일 다닐 길도 지도에서 찾아봐요.'),el('p','','콕이는 모은 정보를 한 장의 기업 리포트에 차곡차곡 담아요. 여러분이 자기 기준으로 회사를 고를 수 있도록 곁에서 도와주는 친구랍니다.'),el('strong','','정보는 콕이가 모을게요. 선택은 여러분답게!'));dialog('안녕, 나는 콕이!',body);
    });story.classList.add('cp-kokki-story-link');introTop.append(el('span','cp-home-intro-tag','내 기준으로 찾는 기업, COMPICK'));
    heading.append(introTop,el('h1','','나에게 맞는 회사, 콕!'),el('p','','내가 중요하게 보는 기준으로\n관심 기업을 비교해요.'));
    const scene=window.COMPICKHomeAnimation.create();
    const tools=el('div','cp-home-hero-tools');tools.append(story);
    for(const side of ['left','right']){const city=el('img','cp-home-city cp-home-city-'+side);city.src='illustrations/compick-pixel-city-v1.webp';city.alt='';city.setAttribute('aria-hidden','true');scene.prepend(city);}
    const actions=el('div','cp-home-start-actions');actions.append(button('내 기준으로 기업 찾기 →',()=>navigate('92:3173'),true),button('기업 둘러보기',()=>navigate('90:337')));
    preview.append(tools,heading,actions,scene);
  }
  function annotate(root,screen){favoritesNavigation(root,screen);root.querySelectorAll('[data-name^="Page footer"] p').forEach(p=>{if(p.textContent.includes('화면 검토용 예시'))p.textContent='COMPICK, 나의 기준으로, 더 나은 선택\n기업과 재무는 공시 DB, 뉴스는 RSS, 커뮤니티는 회원 글';});if(screen.n.includes(' · 홈'))homeIntro(root);}

  function download(report=current()){if(!report)return;state().dbPdfRequest={kind:report.kind,code:report.card.corp_code,layout:'5kb',token:Date.now()+'-'+Math.random().toString(36).slice(2)};api().save();}

  // 2026-11-02 승연: 업종 선택칸(기업 탐색·TOP 3)은 회사가 있는 업종만 회사 수와 함께 보여 준다. 업종이 늘면 KIND_NAMES에 이름만 더한다
  const KIND_NAMES={general:'금융서비스 및 IT',finance:'저축은행'};
  function kindOptions(){return KINDS.filter(k=>KIND_NAMES[k]).map(k=>[k,KIND_NAMES[k],reports(k)||[]]).filter(([,,list])=>list.length);}
  // 업종 고르기 단추: 업종이 몇 개든 단추 하나 자리만 쓴다. 누르면 업종 목록이 펼쳐지고, 업종이 많아지면 검색칸이 생긴다
  const KIND_SEARCH_FROM=8;
  function kindPicker(current,onPick,shownLabel,withAll){
    const options=[...(withAll?[['all','모든 업종',[]]]:[]),...kindOptions()],cur=options.find(o=>o[0]===current)||options[0];
    const wrap=el('div','cp-kind-picker'),btn=el('button','cp-kind-button'),panel=el('div','cp-kind-panel'),list=el('div','cp-kind-list');
    btn.type='button';btn.setAttribute('aria-haspopup','listbox');btn.setAttribute('aria-expanded','false');btn.setAttribute('aria-label','업종 고르기, 지금 '+cur[1]);
    btn.append(el('span','cp-kind-label','업종'),el('strong','',shownLabel||cur[1]),el('span','cp-kind-caret'));
    panel.hidden=true;list.setAttribute('role','listbox');list.setAttribute('aria-label','업종');
    let search=null;
    const outside=e=>{if(!wrap.contains(e.target)&&!panel.contains(e.target))close();};
    // 목록은 열려 있는 동안 body에 붙여 화면 기준(fixed)으로 띄운다. overflow:hidden 상자나 다른 쌓임 순서(모바일 기업 목록) 아래로 숨지 않게
    function place(){const r=btn.getBoundingClientRect(),w=panel.offsetWidth;panel.style.top=(r.bottom+6)+'px';panel.style.left=Math.max(8,Math.min(r.right-w,window.innerWidth-w-8))+'px';}
    const onScroll=()=>{const r=btn.getBoundingClientRect();if(!btn.isConnected||r.bottom<0||r.top>window.innerHeight)close();else place();};
    function close(){panel.hidden=true;panel.remove();btn.setAttribute('aria-expanded','false');document.removeEventListener('mousedown',outside,true);window.removeEventListener('scroll',onScroll,true);window.removeEventListener('resize',onScroll);}
    function draw(q){list.replaceChildren();options.filter(([k,label])=>k==='all'||!q||label.includes(q)).forEach(([k,label])=>{const o=el('button','cp-kind-option'+(k===cur[0]?' is-on':''));o.type='button';o.setAttribute('role','option');o.setAttribute('aria-selected',String(k===cur[0]));o.append(el('span','',label));o.addEventListener('click',e=>{e.stopPropagation();close();if(k!==cur[0]||shownLabel)onPick(k);});list.append(o);});}
    function open(){document.body.append(panel);panel.hidden=false;place();btn.setAttribute('aria-expanded','true');document.addEventListener('mousedown',outside,true);window.addEventListener('scroll',onScroll,true);window.addEventListener('resize',onScroll);(search||list.querySelector('.is-on')||list.firstElementChild)?.focus({preventScroll:true});}
    if(options.length>KIND_SEARCH_FROM){search=el('input','cp-kind-search');search.type='search';search.placeholder='업종 이름으로 찾기';search.setAttribute('aria-label','업종 검색');search.addEventListener('input',()=>draw(search.value.trim()));panel.append(search);}
    panel.append(list);draw('');
    btn.addEventListener('click',e=>{e.stopPropagation();panel.hidden?open():close();});
    wrap.addEventListener('click',e=>e.stopPropagation());
    const onKey=e=>{e.stopPropagation();if(e.key==='Escape'&&!panel.hidden){close();btn.focus();}
      if((e.key==='ArrowDown'||e.key==='ArrowUp')&&!panel.hidden){const items=[...list.children],i=items.indexOf(document.activeElement);e.preventDefault();items[(i+(e.key==='ArrowDown'?1:-1)+items.length)%items.length]?.focus();}};
    wrap.addEventListener('keydown',onKey);panel.addEventListener('keydown',onKey);
    panel.addEventListener('click',e=>e.stopPropagation());
    wrap.append(btn);return wrap;
  }
  /* 2026-11-03: 기업 자료는 서버가 써 둔 정적 파일(snapshot/<버전>.json, gzip·캐시)로 받는다. 받으면 금융 분석에도 넘기고 화면을 다시 그린다.
     실패하면 3초 뒤 다시 받는다(자료 없는 화면은 0이나 빈 값을 만들지 않고 그리지 않는다) */
  let snapshotLoading=null,snapshotLatest=null,snapshotTries=0;
  function loadSnapshot(pointer,retry){if(!retry){if(snapshotLatest!==pointer.version)snapshotTries=0;snapshotLatest=pointer.version;}
    if(pointer.version!==snapshotLatest||snapshot?.version===pointer.version||snapshotLoading===pointer.version)return;snapshotLoading=pointer.version;
    fetch(pointer.url,{cache:'force-cache'}).then(r=>{if(!r.ok)throw new Error('snapshot '+r.status);return r.json();}).then(json=>{if(json?.version!==pointer.version)throw new Error('snapshot version');snapshot=json;snapshotLoading=null;window.COMPICKFinancialAnalysis?.receive({data_snapshot:json});(window.COMPICK?.renderQuietly||window.COMPICK?.render)?.();})
      .catch(()=>{snapshotLoading=null;if(++snapshotTries<20)setTimeout(()=>loadSnapshot(pointer,true),Math.min(15000,1500*snapshotTries));});}   // 최대 20번, 점점 천천히. 더 새 버전이 오면 옛 재시도는 멈춘다
  window.COMPICKDataInternals={kindOptions,kindPicker,reports,personal,select,navigate,redraw,current,weights,el,button,find,replaceText,publicName,publicNote,logo,latest:r=>latest(r),state,missingNames,labels,addCompare};
  window.COMPICKData={refreshCommuteDetails(){tripDialogUpdater?.();},available:()=>!!snapshot,version:()=>snapshot?.version||null,
    receive(args){const incoming=args?.data_snapshot;if(incoming?.url)loadSnapshot(incoming);else if(incoming)snapshot=incoming;const r=args?.download;if(r)window.COMPICKCompanyReport?.deliver(r);/* 2026-11-01: 받은 PDF 요청은 지운다. 남겨 두면 새로고침·탭 재접속마다 서버가 같은 PDF를 또 보내 계속 내려받았다 */let seen=delivered;try{seen=seen||sessionStorage.getItem('compick.pdfDelivered');}catch{}if(r?.token&&r.token===seen)clearPdfRequest(r.token);if(r?.base64&&r.token!==seen)try{delivered=r.token;try{sessionStorage.setItem('compick.pdfDelivered',r.token);}catch{}clearPdfRequest(r.token);const bytes=Uint8Array.from(atob(r.base64),c=>c.charCodeAt(0)),url=URL.createObjectURL(new Blob([bytes],{type:'application/pdf'})),a=el('a');a.href=url;a.download=r.filename;document.body.append(a);a.click();a.remove();/* 2026-11-03: 아이폰 Safari는 탭 없이 시작한 내려받기를 막을 수 있어, 같은 PDF를 직접 누르는 'PDF 열기' 단추로도 준다 */window.COMPICKCompanyReport?.ready?.({token:r.token,url:r.url||url,filename:r.filename});setTimeout(()=>URL.revokeObjectURL(url),600000);}catch(e){window.COMPICKCompanyReport?.deliver({token:r.token,error:'PDF 파일을 열지 못했어요. 다시 만들어 주세요.'});}},
    search(query){state().dbQuery=query.trim();state().dbPage=0;api().go('90:337');},download,
    applyScores(w){if(!context)return false;const rows=selectedList().slice(0,3),fixtures=['가온케미칼','한빛소재','새봄화학'],sum=w.reduce((a,b)=>a+b,0);fixtures.forEach((name,i)=>{const r=rows[i],p=r?personal(r,w):{score:null},text=p.score==null?'확인 안 됨':p.score.toFixed(1);context.set('내기준점수/'+name,text);context.set('feedback/report/header/'+i,'나의 기준 적합도 '+text);context.set('feedback/report/total/'+i,text);for(let j=0;j<4;j++)context.set('feedback/report/contribution/'+i+'/'+j,r&&criterionValues(r)[j]!=null?fmt(criterionValues(r)[j]*p.weights[j],'점',1,2):'확인 안 됨');});context.set('개인순위순서','ABC');context.set('개인배점요약',labels.map((name,i)=>name+' '+Math.round(w[i]/sum*100)+'%').join(' · '));context.set('feedback/report/formula','적합도 = 확인된 기준 점수 × 나의 중요도 비중. 미확인 항목은 제외하고 비중을 다시 나눕니다. 출퇴근도 중요도에 따라 합산합니다.');return true;},
    preview(w){if(!context)return [];return reports('general').map(r=>({name:r.card.name,score:personal(r,w.slice(0,4)).score})).filter(r=>r.score!=null).sort((a,b)=>b.score-a.score).slice(0,3);},
    enhance(root,screen,ctx){if(!snapshot)return;context=ctx;annotate(root,screen);const n=screen.n;if(n.includes('개인 점수표'))scorecard(root);else if(n.includes('기업 탐색'))explorer(root);else if(n.includes('기업 분석 보고서 미리보기'))preview(root);else if(n.includes(' · 기업 보고서'))detail(root);else if(n.includes('비교함')||n.includes('기업 비교 분석'))compare(root,screen);else if(/도구 · (search|industry|empty)|검색 결과/.test(n)){const main=find(root,'Main content');if(main){[...main.children].filter(n=>n.dataset.name!=='Page title').forEach(n=>n.style.display='none');const search=searchForm(()=>{api().go('90:337');redraw();});search.className='cp-search-form';search.style.position='relative';main.append(search);main.style.height='auto';}}else if(n.includes('도구 · evidence')){const feedback=find(root,'Feedback content');if(feedback)feedback.style.display='none';const main=find(root,'Main content');if(main){[...main.children].filter(x=>x.dataset.name!=='Page title').forEach(x=>x.style.display='none');const body=el('div','cp-extra-content');body.append(el('p','',`${current().card.fiscal_year} 공시 DB · 결측·면제·정책 적용 상태와 원문 출처를 확인할 수 있습니다.`),button('지표별 출처·산식 보기',()=>sources(),true));main.append(body);main.style.height='auto';}}else if(n.includes('급여와 보상 확인')||n.includes('통근 조건 설정')){const feedback=find(root,'Feedback content');if(feedback)feedback.style.display='none';const main=find(root,'Main content');if(main){const data=el('div','cp-extra-content');data.append(n.includes('급여')?employees():button('출퇴근 시간과 점수 확인',()=>window.COMPICKCommute?.open(current(),ctx),true),button('기업 보고서로',()=>select(current())));main.append(data);main.style.height='auto';}}window.COMPICKCommute?.enhance(root,screen,current(),ctx);},
  };
})();
