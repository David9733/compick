/* Keep Streamlit's same-origin host URL and application navigation in sync. */
(() => {
  const fields=['dbKind','dbExplorerKind','dbSelected','dbQuery','dbFavoritesOnly','dbCompare','rssCompany','rssScope','rssQuery','rssPage','communitySort'];
  let host=window, initialized=false,pending=false,index=0,last=null,restoring=false,scrollTimer=0;
  const clearScrollTimer=()=>{if(scrollTimer){clearTimeout(scrollTimer);scrollTimer=0;}};
  try{if(window.parent!==window&&window.parent.location.origin===location.origin)host=window.parent;}catch{}
  const clone=value=>JSON.parse(JSON.stringify(value));
  const valid=s=>s?.app==='compick'&&s.version===1&&typeof s.screenId==='string';
  function url(screen){const u=new URL(host.location.href);u.hash='compick='+encodeURIComponent(screen);return u.href;}
  function snapshot(){const route={};for(const key of fields)if(user[key]!==undefined)route[key]=clone(user[key]);return {app:'compick',version:1,index,screenId,route,values:clone(values),scroll:clone(activeScroll),stack:[...history]};}
  function write(replace,s){const other=host.history.state||{};host.history[replace?'replaceState':'pushState']({...other,compick:s},'',url(s.screenId));}
  function restore(s){if(!valid(s)||!screenById[s.screenId])return false;clearScrollTimer();restoring=true;index=s.index;screenId=paired(s.screenId);history=[...(s.stack||[])];for(const key of fields)delete user[key];Object.assign(user,clone(s.route||{}));const importance={};for(const name of categories.slice(0,4)){const id=byName['입력값/'+name];if(id&&values[id]!==undefined)importance[id]=values[id];}values={...values,...clone(s.values||{}),...importance};calculate();activeScroll=clone(s.scroll||{});last=s;save();render();restoring=false;return true;}
  const onPop=event=>{const s=event.state?.compick;if(valid(s))restore(s);};
  host.addEventListener('popstate',onPop);
  window.addEventListener('pagehide',()=>{if(scrollTimer&&last){clearTimeout(scrollTimer);scrollTimer=0;write(true,last);}host.removeEventListener('popstate',onPop);});
  document.addEventListener('scroll',e=>{if(!initialized||restoring||pending||!last)return;const t=e&&e.target;if(t&&t.classList&&t.classList.contains('node')&&t.dataset&&t.dataset.nodeId){if(t.scrollTop)activeScroll[t.dataset.nodeId]=t.scrollTop;else delete activeScroll[t.dataset.nodeId];}else return;last={...last,scroll:{...activeScroll}};clearScrollTimer();scrollTimer=setTimeout(()=>{scrollTimer=0;if(!initialized||restoring||pending||!last)return;write(true,last);},250);},{capture:true,passive:true});
  function previousControl(){let b=document.getElementById('compick-previous');if(!b){b=document.createElement('button');b.id='compick-previous';b.type='button';b.textContent='← 이전';b.setAttribute('aria-label','이전 화면으로');b.onclick=()=>{COMPICK.back();COMPICK.save();COMPICK.render();};document.body.append(b);}b.disabled=!(index>0||history.length);}
  window.COMPICKBrowser={
    init(){if(initialized)return;initialized=true;const saved=host.history.state?.compick;if(valid(saved)&&screenById[saved.screenId]){restore(saved);return;}index=0;last=snapshot();write(true,last);},
    leave(){clearScrollTimer();if(!initialized||restoring)return;rememberScroll();if(last){last={...last,scroll:clone(activeScroll)};write(true,last);}},
    go(push,changed){if(initialized&&!restoring&&push&&changed)pending=true;},
    back(){clearScrollTimer();if(initialized&&index>0){pending=false;host.history.back();return true;}return false;},
    commit(){clearScrollTimer();if(!initialized||restoring){previousControl();return;}if(pending){index++;pending=false;last=snapshot();write(false,last);}else{last=snapshot();write(true,last);}previousControl();}
  };
})();
