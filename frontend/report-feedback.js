/* Feedback stages 1–2: compact summaries, vertical sections and progressive disclosure. */
(() => {
  let observer;
  const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;};
  function disclosure(label,children){const d=el('details','rf-details'),summary=el('summary','',label),body=el('div','rf-detail-body');body.append(...children);d.append(summary,body);return d;}
  function sourceLink(row){const raw=row?.source_url;if(!raw)return null;try{const url=new URL(raw);if(url.protocol!=='https:')return null;const a=el('a','rf-source','공시 원문 ↗');a.href=url.href;a.target='_blank';a.rel='noopener noreferrer';return a;}catch{return null;}}
  const explanations={revenue:'매출액은 해당 연도에 발생한 매출 규모입니다.',op_income:'영업이익은 본업에서 발생한 이익 또는 손실입니다.',net_income:'당기순이익은 영업 외 손익과 세금 등을 반영한 최종 손익입니다.',sb_total_assets:'총자산은 저축은행이 보유한 자산의 규모입니다.',sb_deposits_total:'수신은 예금 등으로 조달한 자금의 규모입니다.',sb_loans_total:'여신은 대출 등으로 운용한 자금의 규모입니다.'};
  function apply(root,report,personal){
    const paper=root.querySelector('.fr-paper');if(!paper)return;root.classList.add('rf-compact-report');observer?.disconnect();
    const grid=paper.querySelector('.fr-trend-grid'),keys=report.kind==='finance'?['sb_total_assets','sb_deposits_total','sb_loans_total']:['revenue','op_income','net_income'];
    if(grid){
      const cards=[...grid.children],section=grid.parentElement,heading=section.querySelector('h2');if(heading)heading.textContent='01  최근 재무 요약';
      const overview=el('div','rf-metric-summary');
      keys.forEach((key,i)=>{const rows=report.trend.filter(r=>r.metric_key===key).sort((a,b)=>a.fiscal_year-b.fiscal_year),latest=rows.at(-1),first=rows[0],line=el('div','rf-metric-row'),name=el('span','',latest?.label||cards[i]?.querySelector('h3')?.textContent||'공시 지표');
        const value=el('strong','',latest?.display_text||'자료 확인 중');line.append(name,value);overview.append(line);
        if(cards[i]){const description=el('p','rf-chart-description',(explanations[key]||'연도별 공시값입니다.')+' '+(rows.length?`${first.fiscal_year}년 ${first.display_text} → ${latest.fiscal_year}년 ${latest.display_text}.`:''));cards[i].append(description);const a=sourceLink(latest);if(a)cards[i].append(a);}
      });
      section.insertBefore(overview,grid);const details=disclosure('자세히 보기 · 3개년 그래프와 설명',[grid]);section.append(details);
    }
    const pieGrid=paper.querySelector('.fr-pie-grid');if(pieGrid){const section=pieGrid.parentElement;section.append(disclosure('자세히 보기 · 자본·부채 공시값',[pieGrid]));}
    const score=paper.querySelector('.fr-score-card');if(score){const children=[...score.children].filter(n=>n.tagName!=='H2');score.append(el('p','rf-summary-text',personal.score==null?'현재 계산 가능한 적합도 점수가 없습니다.':`${personal.partial?'참고 ':''}적합도 ${personal.score.toFixed(1)}점 · 선택한 중요도 중 ${Math.round(personal.coverage*100)}% 반영`),disclosure('자세히 보기 · 기준별 점수와 반영 비중',children));}
    const source=paper.querySelector('.fr-source-card');if(source){source.append(disclosure('자세히 보기 · 고용·급여 자료와 출처',[...source.children].filter(n=>n.tagName!=='H2')));}
    const notice=paper.querySelector('.fr-data-notice');if(notice){const wrapper=disclosure('자료 안내·유의사항 확인',[...notice.childNodes]);wrapper.classList.add('rf-common-notice');notice.replaceWith(wrapper);}
    function height(){const plane=paper.closest('.content-plane');if(!plane)return;plane.style.height=(Math.max(0,...[...plane.children].map(n=>n.offsetTop+Math.max(n.scrollHeight,n.offsetHeight)))+24)+'px';}
    observer=new ResizeObserver(height);observer.observe(paper);paper.querySelectorAll('details').forEach(d=>d.addEventListener('toggle',height));
  }
  window.COMPICKReportFeedback={apply};
})();
