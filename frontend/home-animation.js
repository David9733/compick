/* Home hero: 콕이가 내 기준(회사·사업, 고용, 급여, 출퇴근)으로 A사와 B사를 저울에 올려 비교한다.
   Keep the intro timeline across Streamlit redraws; replay only on request. Scores are illustrative. */
(() => {
  // Two scenes alternate: compare (new) then report (previous intro). Each holds its final frame before the next.
  const SCENES=[{name:'compare',duration:8000},{name:'report',duration:5400}];
  const HOLD=2600;
  const CYCLE=SCENES.reduce((sum,scene)=>sum+scene.duration+HOLD,0);
  const CANVAS={w:400,h:230,maxScale:1.2};
  // Same line icons as the scorecard criteria rows.
  const ICONS={
    company:'M4 21V5l7-3v19M11 21V9l9 3v9M2 21h20M7 8h1M7 12h1M7 16h1M14 14h1M17 14h1M14 17h1M17 17h1',
    employment:'M12 3l7 3v5c0 4.5-3 8.2-7 10-4-1.8-7-5.5-7-10V6l7-3zM9 12l2 2 4-4',
    pay:'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM7.5 8l2 8 2.5-6 2.5 6 2-8M7 11h10M7 13.5h10',
    commute:'M7 4h10a2 2 0 0 1 2 2v9a3 3 0 0 1-3 3H8a3 3 0 0 1-3-3V6a2 2 0 0 1 2-2zM5 11h14M8.5 15h.01M15.5 15h.01M8 18l-2 3M16 18l2 3'
  };
  // Order of appearance. side = the pan the card lands in; score = that side's sample score.
  const CARDS=[
    {key:'company',label:'회사·사업',side:'a',score:82},
    {key:'employment',label:'고용',side:'b',score:79},
    {key:'pay',label:'급여',side:'a',score:75},
    {key:'commute',label:'출퇴근',side:'a',score:88}
  ];
  let cycleStart=null;  // survives Streamlit redraws so the loop resumes where it was
  let pinnedScene=0;    // scene shown statically under reduced motion
  const element=(tag,cls,text)=>{const node=document.createElement(tag);node.className=cls;if(text)node.textContent=text;return node;};
  const icon=path=>{const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),p=document.createElementNS(ns,'path');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');p.setAttribute('d',path);svg.append(p);return svg;};
  const hidden=node=>{node.setAttribute('aria-hidden','true');return node;};
  const image=(cls,src)=>{const img=hidden(element('img',cls));img.alt='';img.src=src;img.draggable=false;return img;};

  function building(side,label){
    const wrap=hidden(element('div','hc-bld hc-bld-'+side));
    wrap.append(image('hc-bld-art','illustrations/compare/building-'+side+'.svg'),element('span','hc-tag',label));
    return wrap;
  }
  function pan(side){
    const node=hidden(element('div','hc-pan hc-pan-'+side));
    node.append(element('span','hc-pan-hook'),element('span','hc-pan-rig'),element('span','hc-pan-dish'));
    CARDS.filter(c=>c.side===side).forEach((c,stack)=>{
      const card=element('div','hc-card hc-card-'+c.key);card.style.setProperty('--stack',stack);
      card.append(icon(ICONS[c.key]),element('span','hc-card-label',c.label),element('span','hc-card-score',String(c.score)));
      node.append(card);
    });
    return node;
  }
  function scale(){
    const group=hidden(element('div','hc-scale'));
    const beam=element('div','hc-beam');beam.append(pan('a'),pan('b'));
    group.append(element('span','hc-base'),element('span','hc-post'),beam,element('span','hc-pivot'));
    return group;
  }
  function fitCanvas(picture,canvas){
    const apply=()=>{const w=picture.clientWidth,h=picture.clientHeight;if(!w||!h)return;canvas.closest('.cp-kokki-scene').style.setProperty('--hc-s',Math.min(w/CANVAS.w,h/CANVAS.h,CANVAS.maxScale).toFixed(3));};
    apply();
    if('ResizeObserver' in window)new ResizeObserver(apply).observe(picture);
  }

  function comparePicture(){
    const picture=element('div','cp-kokki-picture hc-pic-compare');picture.setAttribute('role','img');
    picture.setAttribute('aria-label','콕이가 회사·사업, 고용, 급여, 출퇴근 네 가지 기준을 저울에 올려 A사와 B사를 비교하고, 내 기준으로는 A사가 더 맞는다고 알려 줍니다.');
    const canvas=element('div','hc-canvas');
    const walker=hidden(element('div','hc-walk'));walker.append(element('div','cp-kokki-sprite hc-walk-body'));
    const bubble=hidden(element('div','hc-bubble'));bubble.append(element('span','','내 기준으로는'),element('strong','','A사가 더 맞아요!'));
    const chip=hidden(element('div','hc-chip','비교 결과'));
    canvas.append(hidden(element('span','hc-ground')),
      building('a','A사'),building('b','B사'),scale(),walker,image('hc-point','illustrations/kokki/kokki-point.png'),bubble,chip);
    [1,2,3].forEach(i=>canvas.append(hidden(element('span','hc-spark hc-spark-'+i,'✦'))));
    picture.append(canvas);
    return {picture,canvas};
  }
  // The previous intro (콕이 collects 공시·뉴스·지도 cards into a report); styled by data-bridge.css.
  function reportPicture(){
    const picture=element('div','cp-kokki-picture hc-pic-report');picture.setAttribute('role','img');picture.setAttribute('aria-label','콕이가 기업 공시, 뉴스, 출퇴근 카드 세 장을 모아 기업 리포트를 완성합니다.');
    const guide=hidden(element('div','cp-kokki-guide'));guide.append(element('div','cp-kokki-sprite cp-kokki-chick'));
    picture.append(guide);
    ['company','news','map'].forEach(kind=>{const card=hidden(element('div','cp-kokki-card cp-kokki-card-'+kind));card.append(element('div','cp-kokki-sprite cp-kokki-'+kind));picture.append(card);});
    picture.append(hidden(element('div','cp-kokki-sprite cp-kokki-report')),hidden(element('div','cp-kokki-complete','리포트 완성!')));
    [1,2,3].forEach(i=>picture.append(hidden(element('span','cp-kokki-spark cp-kokki-spark-'+i,'✦'))));
    return picture;
  }
  // One shared pixel skyline behind both scenes. Inlined so lit windows can twinkle (off under reduced motion).
  let skylineText=null;
  const SKYLINES=['wide','narrow'];
  function skyline(){
    const sky=hidden(element('div','hc-sky'));
    [1,2,3].forEach(i=>sky.append(image('hc-cloud hc-cloud-'+i,'illustrations/compare/cloud.svg')));
    skylineText=skylineText||Promise.all(SKYLINES.map(name=>fetch('illustrations/compare/skyline-'+name+'.svg?v=20261029-sky3').then(r=>r.ok?r.text():Promise.reject(new Error('skyline '+r.status)))));
    // Without the skyline the scene stays readable on the plain cream backdrop, so a failed load only drops decoration.
    skylineText.then(texts=>texts.forEach((text,i)=>{const layer=element('div','hc-skyline hc-skyline-'+SKYLINES[i]);layer.innerHTML=text;sky.prepend(layer);}),()=>{skylineText=null;sky.classList.add('is-plain');});
    return sky;
  }
  const sceneStart=index=>SCENES.slice(0,index).reduce((sum,scene)=>sum+scene.duration+HOLD,0);
  function phaseAt(now){
    let t=(now-cycleStart)%CYCLE;
    for(let index=0;index<SCENES.length;index++){const span=SCENES[index].duration+HOLD;if(t<span)return {index,elapsed:t,span};t-=span;}
    return {index:0,elapsed:0,span:SCENES[0].duration+HOLD};
  }

  window.COMPICKHomeAnimation={create(){
    const stage=element('div','cp-kokki-scene cp-hero-cmp');
    const compare=comparePicture(),report=reportPicture();
    stage.append(skyline(),compare.picture,report);
    const dots=element('div','hc-dots');dots.setAttribute('role','group');dots.setAttribute('aria-label','장면 선택');
    const dotButtons=SCENES.map((scene,index)=>{const dot=element('button','hc-dot');dot.type='button';dot.setAttribute('aria-label',(index+1)+'번째 장면: '+(scene.name==='compare'?'두 회사 비교':'기업 리포트'));dots.append(dot);return dot;});
    const reduced=()=>window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let shown={index:-1,status:''},timer=null;
    const show=(index,elapsed,status)=>{
      const restart=status==='playing'&&(index!==shown.index||shown.status!=='playing'||elapsed<50);
      stage.dataset.scene=SCENES[index].name;
      dotButtons.forEach((dot,i)=>dot.setAttribute('aria-current',i===index?'true':'false'));
      if(restart||index!==shown.index){stage.classList.remove('is-playing','is-complete');stage.style.setProperty('--hero-elapsed',(-elapsed/1000)+'s');void stage.offsetWidth;}
      else stage.classList.remove('is-playing');
      stage.classList.add(status==='playing'?'is-playing':'is-complete');
      shown={index,status};
    };
    const tick=()=>{
      clearTimeout(timer);timer=null;
      if(!stage.isConnected&&stage.classList.contains('is-ready'))return;  // a newer stage replaced this one
      if(reduced()){show(pinnedScene,SCENES[pinnedScene].duration,'complete');return;}
      const now=Date.now(),{index,elapsed,span}=phaseAt(now),duration=SCENES[index].duration;
      const playing=elapsed<duration;
      show(index,elapsed,playing?'playing':'complete');
      timer=setTimeout(tick,Math.max(30,(playing?duration:span)-elapsed+20));
    };
    const jump=index=>{pinnedScene=index;cycleStart=Date.now()-sceneStart(index);shown={index:-1,status:''};tick();};
    dotButtons.forEach((dot,index)=>dot.addEventListener('click',event=>{event.stopPropagation();jump(index);}));
    stage.append(dots);
    // Do not begin an empty animation while the sprite image is still loading.
    const preload=element('img','cp-kokki-preload');preload.alt='';preload.setAttribute('aria-hidden','true');
    const ready=()=>{if(!stage.isConnected||stage.classList.contains('is-ready'))return;fitCanvas(compare.picture,compare.canvas);if(cycleStart===null)cycleStart=Date.now();stage.classList.add('is-ready');tick();};
    preload.onload=()=>requestAnimationFrame(ready);
    preload.onerror=()=>{stage.replaceChildren(element('p','cp-kokki-load-note','A사와 B사를 회사·사업, 고용, 급여, 출퇴근 기준으로 비교해요'));stage.classList.add('is-ready','is-complete');};
    preload.src='illustrations/compick-animation-sprites-v1.webp';stage.append(preload);
    if(preload.complete&&preload.naturalWidth)requestAnimationFrame(ready);
    return stage;
  }};
})();
