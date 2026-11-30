/* Personal fit uses the importance-weighted mean of verified scores, including commute. */
(() => {
  const labels=['회사·사업 현황','고용 안정·채용 조건','급여·복리후생','근무지·출퇴근'];
  function values(report,commute){
    const c=report.card;
    const trip=commute===undefined?window.COMPICKCommute?.result(report)?.score:commute;
    // 2026-10-31: 저축은행도 핀테크처럼 개인 적합도를 낸다. 은행 점수(보류 제외)를 회사 칸에 쓴다
    // 2026-11-01: 고용 칸은 H4 참고점수(보류 은행은 빈칸), 급여 칸은 국민연금 추정 연봉 백분위
    if(report.kind==='finance'){const ref=report.employment_reference;return [(c.bank_score_status!=='withheld'&&Number.isFinite(c.bank_score))?c.bank_score:null,ref?.employment_score??null,ref?.pay?.score??null,trip??null];}
    return [c.company_score,c.employment_score,c.pay_score,trip??null];
  }
  function personal(report,importance,commute){
    const scores=values(report,commute),selected=labels.map((_,i)=>Math.max(0,Number(importance[i])||0));
    const valid=scores.map((v,i)=>selected[i]>0&&typeof v==='number'&&Number.isFinite(v)&&v>=0&&v<=100);
    const total=selected.reduce((a,b)=>a+b,0),observed=selected.reduce((a,w,i)=>a+(valid[i]?w:0),0);
    const weights=selected.map((w,i)=>observed&&valid[i]?w/observed:0);
    const missing=labels.filter((_,i)=>selected[i]>0&&!valid[i]);
    const heldOut=labels.filter((_,i)=>valid[i]&&isPartialScore(report,i));
    return {score:!observed?null:scores.reduce((s,v,i)=>s+(valid[i]?v*selected[i]:0),0)/observed,weights,missing,coverage:total?observed/total:0,partial:missing.length>0,used:labels.filter((_,i)=>valid[i]),excluded:missing,heldOut,values:scores};
  }
  // 2026-11-02 승연: DB가 '부분 점수(순위 제외)'로 둔 기준 점수(예: 고용 요소 2개만 있는 회사)는 내 점수에는 참고로 넣되 순위는 매기지 않는다
  function isPartialScore(report,i){
    if(report.kind==='finance')return false;
    const key=['company_status','employment_status','pay_status'][i];
    return !!key&&report.card[key]==='scored_partial';
  }
  // 순위는 같은 조건으로 비교할 수 있는 회사에만 매긴다: 점수가 있고, 부분 점수 기준이 없고, 다른 회사들이 가진 기준을 모두 가진 회사.
  // 나머지는 점수순으로 아래에 두고 rank는 null(화면에서 '–', 이유는 rankNote)
  function rank(items){
    const scored=items.filter(x=>x.p.score!=null),most=Math.max(0,...scored.map(x=>x.p.used.length));
    const ok=x=>x.p.score!=null&&!x.p.heldOut.length&&x.p.used.length===most;
    const byScore=(a,b)=>(b.p.score??-Infinity)-(a.p.score??-Infinity)||a.r.card.name.localeCompare(b.r.card.name,'ko');
    const ranked=items.filter(ok).sort(byScore).map((x,i)=>({...x,rank:i+1,rankNote:''}));
    const rest=items.filter(x=>!ok(x)).sort((a,b)=>(a.p.score==null)-(b.p.score==null)||byScore(a,b)).map(x=>({...x,rank:null,rankNote:rankNote(x.p,most)}));
    return [...ranked,...rest];
  }
  function rankNote(p,most){
    if(p.score==null)return '';
    if(p.heldOut.length)return p.heldOut.map(n=>n.split('·')[0].split(' ')[0]).join('·')+' 부분 점수 · 순위 제외';
    if(p.used.length<most)return p.missing.map(n=>n.split('·')[0].split(' ')[0]).join('·')+' 자료 없음 · 순위 제외';
    return '';
  }
  function prepareModel(model){
    const destinations=new Set(model.screens.filter(s=>/ · 내 기준 [5-7] · /.test(s.n)).map(s=>s.id));
    const replacements=[['7가지 중요도','4가지 중요도'],['7가지 기준','4가지 기준'],['7가지 질문','4가지 질문'],['4가지 기준은 적합도 점수에,\n3가지 기준은 확인할 질문에 반영돼요.','회사와 사업, 고용, 급여, 출퇴근을\n나의 중요도에 맞춰 반영해요.'],['4개 기준 점수','확인된 기준 점수']];
    function visit(n,screen){
      if(n.n==='Questions to check'){n.visible=false;n.boundVariables={};}
      if(n.n==='Criteria navigation')n.children=n.children.filter(c=>!/^0[5-7]\s/.test(c.n));
      if(n.text){let text=n.text;for(const[a,b]of replacements)text=text.replaceAll(a,b);if(/ · 내 기준 [1-4] · /.test(screen.n))text=text.replace(/0([1-4]) \/ 07/g,'0$1 / 04');if(text!==n.text){n.text=text;delete n.segments;}}
      if(n.n==='Question actions'&&screen.n.includes(' · 내 기준 4 · ')){
        const last=n.children.at(-1);last.n='내 점수표 보기 →';last.reactions=[{trigger:{type:'ON_CLICK'},actions:[{type:'CALCULATE_SCORECARD'}]}];
        function rename(x){if(x.text){x.text='내 점수표 보기 →';delete x.segments;}x.children?.forEach(rename);}rename(last);
      }
      n.children?.forEach(c=>visit(c,screen));
    }
    // 2026-11-02: 처음 들어오면 중요도가 미리 골라져 있지 않게 한다(디자인 원본의 예시값 4·3·5·2를 0으로). 사용자가 고른 값은 저장된 상태가 덮어쓴다
    // 디자인 원본의 예시 비중(36%·29%…)도 지운다. 사용자가 기준을 고르면 calculate()가 다시 채운다
    const blank={'개인배점요약':'아직 고른 기준이 없어요'};
    model.variables.forEach(v=>{
      const set=x=>Object.keys(v.values).forEach(k=>{v.values[k]=x;});
      if(/^입력값\//.test(v.name)&&v.type==='FLOAT')set(0);
      else if(/^중요도\//.test(v.name)&&v.type==='STRING')set('-');
      else if(/^개인배점\/\d$/.test(v.name))set('-');
      else if(/^점수표문구\/\d$/.test(v.name))set(String(Object.values(v.values)[0]).replace(/\s+\d+%$/,'   -'));
      else if(blank[v.name])set(blank[v.name]);
    });
    model.screens.forEach(s=>visit(s,s));return destinations;
  }
  // 기준을 하나도 고르지 않았을 때 비중 문구를 비운다(저장된 예전 예시값이 남아 있어도 지운다)
  function blankLabels(set,named){
    for(let i=0;i<4;i++){set('개인배점/'+i,'-');const t=String(named('점수표문구/'+i)||'');set('점수표문구/'+i,t.replace(/\s+(\d+%|-)$/,'')+'   -');}
    set('개인배점요약','아직 고른 기준이 없어요');
    labels.forEach(n=>set('중요도/'+n,'-'));
  }
  window.COMPICKScoring={personal,values,rank,prepareModel,labels,blankLabels};
})();
