/* 5K-B handoff renderer documents; all prose stays in validated report JSON. */
(() => {
  let manifestPromise, latestResult=null, latestFile=null;
  const make=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;};
  // 보고서 HTML을 받아 Shadow DOM에 넣는다. body 규칙은 감싼 칸(.cr-body)에 옮기고, 그림·링크의 상대 주소는 보고서 폴더 기준으로 고친다
  function mountInline(host,src,done,fail){
    fetch(src).then(r=>{if(!r.ok)throw Error('report '+r.status);return r.text();}).then(text=>{
      if(!host.isConnected)return;
      const doc=new DOMParser().parseFromString(text,'text/html'),base=new URL(src,location.href);
      const css=[...doc.querySelectorAll('style')].map(n=>n.textContent).join('\n').replace(/(^|[},;\s])body(?=[\s{:,.#\[])/g,'$1.cr-body').replace(/(^|[},;\s])html(?=[\s{:,.#\[])/g,'$1:host');
      doc.body.querySelectorAll('[src],[href]').forEach(n=>['src','href'].forEach(a=>{const v=n.getAttribute(a);if(v&&!/^(https?:|mailto:|tel:|#|data:|blob:)/i.test(v))n.setAttribute(a,new URL(v,base).href);}));
      const paperCss='.cr-body{display:block;box-sizing:border-box;background:#fff;padding:20px 16px;margin:0}';
      // 다시 HTML 문자열로 넣기 전에 스크립트·on* 속성·javascript: 링크를 지운다(보고서는 서버가 만들지만 한 번 더 막는다)
      doc.body.querySelectorAll('script,iframe,object,embed').forEach(n=>n.remove());
      doc.body.querySelectorAll('*').forEach(n=>[...n.attributes].forEach(a=>{if(/^on/i.test(a.name)||/^\s*javascript:/i.test(a.value))n.removeAttribute(a.name);}));
      host.shadowRoot.innerHTML=`<style>${css}\n${paperCss}</style><div class="cr-body">${doc.body.innerHTML}</div>`;
      done();
    }).catch(()=>{if(host.isConnected)fail();});
  }
  const button=(label,fn,primary=false)=>{const n=make('button','fr-button'+(primary?' fr-button-primary':''),label);n.type='button';n.onclick=fn;return n;};
  function apply(root,report,context,downloadOld){
    root.classList.add('cr-preview');
    const toolbar=root.querySelector('.fr-toolbar'),paper=root.querySelector('.fr-paper');
    if(!toolbar||!paper)return;
    const back=button('← 이전',()=>{COMPICK.back('90:337');COMPICK.save();COMPICK.render();});
    const actions=make('div','cr-actions'),message=make('p','cr-mode','리포트를 불러오고 있습니다.');
    actions.append(back);
    // 2026-10-30 승연: 보고서 위 제목·출처 줄은 뺀다(보고서 안에 이미 있다). 안내 줄은 불러오는 중·오류일 때만 보인다
    toolbar.replaceChildren(actions,message);
    paper.replaceChildren();paper.classList.add('cr-host');
    // 2026-11-03 아이폰 Safari: 8,000px 넘게 늘린 iframe을 스크롤 칸 안에 두면 손가락 스크롤이 iframe에 걸려 페이지가 안 내려가고 버벅였다.
    // 터치 기기에서는 보고서 HTML을 페이지 안(Shadow DOM, 보고서 CSS는 그대로 격리)에 바로 넣는다. 마우스 화면은 지금처럼 iframe
    const inline=window.matchMedia?.('(pointer: coarse)').matches;
    const frame=make(inline?'div':'iframe','cr-document');frame.title=report.card.name+' 기업분석 보고서';
    if(inline){frame.classList.add('cr-inline');frame.setAttribute('role','document');frame.attachShadow({mode:'open'});}
    else{frame.style.visibility='hidden';/* 종이 모양을 입히기 전의 흰 칸·전체 폭 글자가 잠깐 보이지 않게 한다 */frame.setAttribute('scrolling','no');frame.setAttribute('sandbox','allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox');}
    paper.append(frame);
    const latestNews=button('이 기업 최신 뉴스 보기 →',()=>{
      const scroller=root.querySelector('.content-scroll');
      context.user.reportNewsReturn={kind:report.kind,code:report.card.corp_code,name:report.card.name,
        screenId:COMPICK.screenId,scrollTop:scroller?.scrollTop||0};
      context.user.rssCompany=report.kind+':'+report.card.corp_code;context.user.rssScope='all';
      context.user.rssQuery='';context.user.rssPage=0;COMPICK.go('430:96275');COMPICK.save();COMPICK.render();
    });actions.prepend(latestNews);
    let observer;
    const resize=()=>{
      if(!root.isConnected){observer?.disconnect();toolbarObserver?.disconnect();return;}
      const doc=inline?null:frame.contentDocument;if(!inline&&!doc)return;
      frame.style.width='100%';frame.style.transform='none';frame.style.marginLeft='0';
      const height=Math.ceil(inline?(frame.shadowRoot.querySelector('.cr-body')?.offsetHeight||frame.scrollHeight||800):(doc.body?.scrollHeight||800));
      frame.style.height=height+'px';paper.style.height=height+'px';
      const top=toolbar.offsetTop+toolbar.offsetHeight+16;paper.style.top=top+'px';
      const plane=paper.closest('.content-plane');
      if(plane)plane.style.height=Math.ceil(paper.offsetTop+paper.offsetHeight+24)+'px';
    };
    const toolbarObserver=new ResizeObserver(resize);toolbarObserver.observe(toolbar);
    frame.addEventListener('load',()=>{
      if(!frame.getAttribute('src'))return;const doc=frame.contentDocument;if(!doc?.body)return;
      // 2026-11-02 팀 메모: 미리보기가 화면 폭을 가득 채워 읽기 불편했다. PDF와 같은 A4 폭(210mm)·여백(@page 20mm 18mm)의
      // 종이 한 장처럼 가운데 둔다. 좁은 화면(모바일)은 종이 여백 없이 꽉 채운다
      const paperStyle=doc.createElement('style');paperStyle.id='cr-paper-preview';
      paperStyle.textContent='html{background:#efece6}body{box-sizing:border-box;max-width:210mm;margin:24px auto!important;padding:20mm 18mm!important;background:#fff;box-shadow:0 2px 16px rgba(60,50,30,.10)}'
        +'@media(max-width:820px){html{background:#fff}body{max-width:none;margin:0!important;padding:20px 16px!important;box-shadow:none}}';
      doc.head?.append(paperStyle);
      observer=new ResizeObserver(resize);observer.observe(doc.body);requestAnimationFrame(()=>{
        resize();frame.style.visibility='';const restore=context.user.reportNewsRestore;
        if(restore?.code===report.card.corp_code){root.querySelector('.content-scroll')?.scrollTo(0,restore.scrollTop);delete context.user.reportNewsRestore;}
      });
    });
    manifestPromise??=fetch('company-report/manifest.json?v=20261103-align1').then(r=>{if(!r.ok)throw Error('manifest');return r.json();}).catch(e=>{manifestPromise=undefined;throw e;});   // 실패한 결과를 붙잡지 않게(다시 불러오기가 되도록)
    manifestPromise.then(manifest=>{
      if(!root.isConnected)return;
      const item=manifest[report.kind+':'+report.card.corp_code];if(!item)throw Error('report missing');
      message.textContent='';message.hidden=true;
      const status=make('span','cr-pdf-status');status.setAttribute('role','status');
      // 2026-11-03 Vercel 배포(host=static)에는 PDF를 만드는 서버가 없다. 보고서를 새 탭으로 열어 인쇄 → PDF로 저장한다
      const STATIC_HOST=/[?&]host=static\b/.test(location.search);
      const generate=STATIC_HOST?button('보고서 새 탭으로 열기 (인쇄 → PDF 저장) ↗',()=>{
        const w=window.open('company-report/'+item.html+'?v=20261103-align1','_blank');if(w)w.opener=null;
        status.textContent=w?'새 탭에서 인쇄(⌘P / Ctrl+P)를 눌러 PDF로 저장하세요.':'팝업이 막혔어요. 브라우저에서 팝업을 허용해 주세요.';
      },true):button('보고서 PDF 만들기 ↓',()=>{
        status.textContent='PDF 생성 중…';generate.disabled=true;
        downloadOld();
      },true);
      const refresh=()=>{
        // 내려받은 뒤에는 요청 기록이 지워지므로, 'PDF 열기'는 파일 이름의 회사 코드로 이 보고서 것인지 확인한다
        toolbar.querySelector('.cr-pdf-open')?.remove();
        if(latestFile?.filename?.includes('_'+report.card.corp_code+'_')){const open=make('a','cr-pdf-open','PDF 열기');open.href=latestFile.url;open.target='_blank';open.rel='noopener';if(latestFile.url.startsWith('blob:'))open.download=latestFile.filename;open.setAttribute('aria-label','만든 보고서 PDF 열기');toolbar.append(open);}
        const request=context.user.dbPdfRequest;if(latestResult?.token!==request?.token||request?.code!==report.card.corp_code)return;generate.disabled=false;status.textContent=latestResult.error||'PDF 생성 완료';
      };
      window.COMPICKCompanyReport.update=refresh;refresh();actions.prepend(generate);toolbar.append(status);
      const src='company-report/'+item.html+'?v=20261103-align1';
      if(inline)mountInline(frame,src,()=>{observer=new ResizeObserver(resize);observer.observe(frame.shadowRoot.querySelector('.cr-body'));requestAnimationFrame(()=>{
        resize();const restore=context.user.reportNewsRestore;
        if(restore?.code===report.card.corp_code){root.querySelector('.content-scroll')?.scrollTo(0,restore.scrollTop);delete context.user.reportNewsRestore;}
      });},()=>{message.textContent='리포트를 불러오지 못했습니다. 다시 시도해 주세요.';message.hidden=false;});
      else frame.src=src;
      resize();
    }).catch(()=>{if(root.isConnected){message.textContent='리포트를 불러오지 못했습니다. 다시 시도해 주세요.';actions.prepend(button('다시 불러오기',()=>COMPICK.render()));}});
    resize();return true;
  }
  window.COMPICKCompanyReport={apply,deliver(result){if(latestResult?.token===result.token)return;latestResult={token:result.token,error:result.error};this.update?.();},
    // 만든 PDF를 직접 눌러 여는 단추(아이폰 Safari 대비). 새 창에서 PDF가 열리면 공유 → 파일에 저장으로 내려받는다
    ready(file){latestFile=file;this.update?.();}};
})();
