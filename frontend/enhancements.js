'use strict';
const reportDetailsOpen=Object.create(null);
function enhanceScreen(root,screen,context){
  if(window.COMPICKNews?.enhance(root,screen))return true;
  if(enhanceFinancialReport(root,screen,context))return true;
  enhanceNewsFeed(root,context);
  enhanceCommunityFeed(root,context);
  if(window.COMPICKSelfAssessment?.enhance(root,screen))return true;
  const assessmentConnected=window.COMPICKSelfAssessment?.annotate(root,screen)||false;
  root.querySelectorAll('[data-name^="Basket company "]').forEach(row=>{
    const details=[...row.children].find(child=>child.children.length===2&&context.companies.includes(child.firstElementChild?.textContent));
    if(!details)return;
    const name=details.firstElementChild;
    if(details.style.flexDirection==='row')Object.assign(name.style,{width:'88px',minWidth:'88px',flex:'0 0 88px'});
    details.lastElementChild.style.fontVariantNumeric='tabular-nums';
  });
  root.querySelectorAll('[data-name="Table headings"]').forEach(row=>{
    const title=[...row.children].find(child=>child.textContent==='맞춤 기업 순위');
    if(!title)return;
    const inset=parseFloat(row.style.paddingLeft)||0;
    const width=parseFloat(title.style.width);
    row.style.paddingLeft='0px';
    if(Number.isFinite(width))title.style.width=(width+inset)+'px';
  });
  root.querySelectorAll('[data-name="Question actions"]').forEach(row=>{
    row.style.justifyContent='space-between';
    const next=row.lastElementChild;
    if(next)next.style.marginLeft='auto';
  });
  const company=context.companies.find(name=>screen.n.includes(' · '+name+' · 기업 보고서'));
  if(!company)return assessmentConnected;
  root.classList.add('company-report');
  const identityRow=root.querySelector('[data-name="Report identity"]');
  const identity=identityRow?.firstElementChild;
  if(identity){
    const logoKey=JSON.stringify([company==='가온케미칼'?'가온케미칼 실제 로고':'공통 기업 로고',40,40]);
    const logoAsset=context.assets[logoKey];
    const label=document.createElement('div');label.className='report-company-label';
    const eyebrow=document.createElement('div');eyebrow.className='report-company-eyebrow';eyebrow.textContent='기업 상세';
    const name=document.createElement('h1');name.className='report-company-name';name.textContent=company;
    label.append(eyebrow,name);
    const explorer=context.model.screens.find(s=>s.id==='90:337');
    const walk=n=>[n,...(n.children||[]).flatMap(walk)];
    const profile=explorer&&walk(explorer).find(n=>n.n==='Company identity'&&n.children?.some(c=>c.text===company));
    const description=profile?.children?.find(c=>c.t==='TEXT'&&c.text&&c.text!==company)?.text;
    if(description){const meta=document.createElement('div');meta.className='report-company-meta';meta.textContent=description;label.append(meta);}
    identity.replaceChildren();identity.classList.add('report-company-identity');
    Object.assign(identity.style,{display:'flex',flexDirection:'row',alignItems:'center',gap:'14px',height:'auto',minHeight:'96px',overflow:'visible'});
    if(logoAsset){const logo=document.createElement('img');logo.src=typeof logoAsset==='string'?logoAsset:logoAsset.file;logo.width=40;logo.height=40;logo.alt=company+' 로고';logo.className='report-company-logo';identity.append(logo);}
    identity.append(label);
  }
  const chart=root.querySelector('[data-name="내 선택 기준 비율"]');
  if(chart)chart.remove();
  const overview=root.querySelector('[data-name="Company report overview"]');
  if(overview){
    [...overview.children].filter(child=>child.dataset.name==='Divider'||(child.classList.contains('text')&&child.textContent.includes('%'))).forEach(child=>child.remove());
    overview.style.height='auto';
  }
  const score=root.querySelector('[data-name="Overall match"]');
  if(score){
    const desktop=identityRow?.style.flexDirection==='row';
    Object.assign(score.style,{width:desktop?'300px':'100%',height:'auto',minHeight:'0',flex:'0 0 auto',alignSelf:desktop?'center':'stretch',marginLeft:desktop?'auto':'0',gap:'6px'});
    const [title,value,note]=score.children;
    if(title)Object.assign(title.style,{fontSize:desktop?'16px':'15px',lineHeight:'1.5',height:'auto',minHeight:'0'});
    if(value)Object.assign(value.style,{fontSize:desktop?'52px':'42px',lineHeight:'1.15',height:'auto',minHeight:'0',fontVariantNumeric:'tabular-nums'});
    if(note)Object.assign(note.style,{fontSize:'14px',lineHeight:'1.5',height:'auto',minHeight:'0'});
    if(identityRow)identityRow.style.alignItems=desktop?'center':'stretch';
  }
  const panel=root.querySelector('[data-name="Four quantitative criteria"]');
  if(panel){
    panel.querySelectorAll('[data-name^="Report criterion "]').forEach((criterion,index)=>{
      if(index!==0)return;
      const heading=criterion.querySelector('[data-name="Criterion heading"]');
      const track=criterion.querySelector('[data-name="Weight track"]');
      if(!heading||!track)return;
      const content=document.createElement('div');content.className='report-details-body';
      content.id='report-details-'+context.companies.indexOf(company)+'-'+index;
      content.style.gap=criterion.style.gap||'8px';
      [...criterion.children].filter(child=>child!==heading&&child!==track).forEach(child=>content.append(child));
      const row=document.createElement('div');row.className='report-criterion-heading';
      Object.assign(heading.style,{flex:'1 1 220px',width:'auto',minWidth:'0'});
      const key=company+':'+index;
      const expanded=reportDetailsOpen[key]===true;
      const toggle=document.createElement('button');toggle.type='button';toggle.className='report-details-toggle';
      toggle.textContent=expanded?'상세정보 접기 ▴':'상세정보 ▾';toggle.setAttribute('aria-expanded',String(expanded));toggle.setAttribute('aria-controls',content.id);
      toggle.addEventListener('click',event=>{event.stopPropagation();const commit=()=>{reportDetailsOpen[key]=!expanded;context.onToggle();};if(window.COMPICKMotion)window.COMPICKMotion.toggleDisclosure(toggle,content,commit);else commit();});
      row.append(heading,toggle);content.hidden=!expanded;
      criterion.replaceChildren(row,track,content);
      criterion.style.height='auto';criterion.style.minHeight='0';
    });
    panel.style.height='auto';panel.style.minHeight='0';panel.classList.add('report-details-panel');
  }
  const main=root.querySelector('[data-name="Main content"]');
  if(main){main.style.height='auto';main.style.minHeight='0';}
  return true;
}
