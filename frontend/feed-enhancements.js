'use strict';
function feedElement(tag,className,text){const n=document.createElement(tag);if(className)n.className=className;if(text!==undefined)n.textContent=text;if(tag==='button')n.addEventListener('keydown',e=>e.stopPropagation());return n;}
function feedSortControls(label,options,selected,choose){
 const group=feedElement('div','feed-sort-controls');group.setAttribute('role','group');group.setAttribute('aria-label',label);
 for(const [value,text]of options){const b=feedElement('button','feed-sort-button',text);b.type='button';b.setAttribute('aria-pressed',String(selected===value));b.addEventListener('click',e=>{e.stopPropagation();choose(value)});group.append(b)}return group;
}
function enhanceNewsFeed(root,context){
 root.querySelectorAll('[data-name^="Save news / "]').forEach(node=>{const i=node.dataset.name.match(/\d+$/)?.[0];node.classList.add('news-save-button');node.textContent=context.named('news/saveLabel/'+i)||'기사 저장';node.setAttribute('aria-label',node.textContent)});
 const feeds=root.querySelectorAll('[data-name="News grouped feed"]');if(!feeds.length)return;
 const sort=context.user.newsSort==='views'?'views':'latest',records=new Map(context.newsArticles.map(n=>[String(n.id),n]));
 const count=record=>Number(record.viewCount||0)+Number(context.user.newsViewCounts?.[record.id]||0);
 const compare=(a,b)=>sort==='views'?count(b)-count(a)||Date.parse(b.publishedAt)-Date.parse(a.publishedAt):Date.parse(b.publishedAt)-Date.parse(a.publishedAt)||String(a.id).localeCompare(String(b.id));
 for(const feed of feeds){
  const toolbar=feed.querySelector('[data-name="News list toolbar"]');
  if(toolbar){const controls=feedElement('div','news-sort-area');controls.append(feedSortControls('뉴스 정렬',[['latest','최신순'],['views','조회순']],sort,value=>{context.user.newsSort=value;context.onChange()}));toolbar.append(controls);Object.assign(toolbar.style,{justifyContent:'space-between',height:'auto',minHeight:'36px',flexWrap:'wrap',gap:'12px'});toolbar.querySelectorAll('[data-name^="News view / "]').forEach(n=>{if(!n.textContent.trim())n.textContent=n.dataset.name.endsWith('saved')?'저장한 기사':'전체 기사'})}
  const categories=[...feed.children].filter(n=>n.dataset.name?.startsWith('News category /'));
  for(const category of categories){
   const rows=[...category.children].filter(n=>n.dataset.name?.startsWith('News article /'));
   const entries=rows.map(node=>({node,record:records.get(node.dataset.name.match(/News article \/ (\d+)/)?.[1])})).filter(e=>e.record);
   entries.sort((a,b)=>compare(a.record,b.record));
   for(const {node,record}of entries){
    node.classList.add('news-article-card');node.dataset.articleId=record.id;node.dataset.publishedAt=record.publishedAt;node.dataset.views=String(count(record));node.setAttribute('aria-label',record.company+' '+record.title);
    const company=feedElement('div','news-company',record.company),title=feedElement('h3','news-article-title',record.title),meta=feedElement('div','news-article-meta');
    const stamp=record.publishedAt.slice(0,16).replace('T',' ').replaceAll('-','.');
    meta.append(feedElement('span','news-article-source',record.source+' · '+stamp+' · 조회 '+count(record).toLocaleString('ko-KR')),feedElement('span','news-article-open','기사 미리보기 →'));
    node.replaceChildren(company,title,meta);category.append(node);
   }
   const caption=category.querySelector('[data-name="Company news count"]');if(caption)caption.remove();
   category.dataset.newsSort=sort;
  }
  const ordered=categories.filter(c=>c.querySelector('[data-article-id]')).sort((a,b)=>compare(records.get(a.querySelector('[data-article-id]').dataset.articleId),records.get(b.querySelector('[data-article-id]').dataset.articleId)));
  const empty=feed.querySelector(':scope > [data-name="Saved news empty state"]');for(const category of ordered)feed.insertBefore(category,empty||null);
 }
 root.querySelectorAll('[data-name="News source status"]').forEach(n=>{n.textContent='기사·조회수는 화면 검토용 예시입니다.\n실제 뉴스는 데이터 연결 후 제공됩니다.'});
}
function communityHeart(active){const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('width','16');svg.setAttribute('height','16');svg.setAttribute('aria-hidden','true');const path=document.createElementNS(svg.namespaceURI,'path');path.setAttribute('d','M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1.1-1.1a5.5 5.5 0 0 0-7.8 7.8l1.1 1.1L12 21l7.8-7.5 1.1-1.1a5.5 5.5 0 0 0-.1-7.8Z');path.setAttribute('fill',active?'currentColor':'none');path.setAttribute('stroke','currentColor');path.setAttribute('stroke-width','1.8');svg.append(path);return svg;}
function enhanceCommunityFeed(root,context){
 const likeCount=i=>Number(context.named('community/likeLabel/'+i)||0),liked=i=>!!context.named('community/liked/'+i);
 const walk=n=>[n,...(n.children||[]).flatMap(walk)];
 const source=context.model.screens.find(n=>n.id==='382:89316');
 const reactions=new Map((source?walk(source):[]).filter(n=>/^Like \/ \d+$/.test(n.n)).map(n=>[n.n.match(/\d+$/)[0],n.reactions?.find(r=>r.trigger?.type==='ON_CLICK')?.actions]));
 function fillLike(node,i){node.classList.add('community-like-button');node.setAttribute('aria-label','공감 '+likeCount(i));node.setAttribute('aria-pressed',String(liked(i)));node.replaceChildren(communityHeart(liked(i)),feedElement('span','', '공감 '+likeCount(i)));}
 root.querySelectorAll('[data-name^="Like / "]').forEach(node=>fillLike(node,node.dataset.name.match(/\d+$/)[0]));
 root.querySelectorAll('[data-name^="Save / "]').forEach(node=>{const i=node.dataset.name.match(/\d+$/)[0];node.classList.add('community-save-button');node.textContent=context.named('community/saveLabel/'+i)||'스크랩';node.setAttribute('aria-label',node.textContent)});
 root.querySelectorAll('[data-name^="Submit comment / "]').forEach(node=>{node.classList.add('comment-submit-button');node.textContent='등록';node.setAttribute('aria-label','등록')});
 enhanceCommentThreads(root,context);
 const sort=context.user.communitySort==='likes'?'likes':'latest';
 root.querySelectorAll('[data-name="Sort controls"]').forEach(node=>{node.replaceChildren(feedSortControls('게시물 정렬',[['latest','최신순'],['likes','공감순']],sort,value=>{context.user.communitySort=value;context.onChange()}));Object.assign(node.style,{width:'max-content',minWidth:'136px',height:'36px'})});
 root.querySelectorAll('[data-name="Post list / Latest"]').forEach(list=>{
  const rows=[...list.children].filter(n=>/^Post \/ \d+$/.test(n.dataset.name||'')),rank=i=>i==='4'?-1:Number(i);
  rows.sort((a,b)=>{const x=a.dataset.name.match(/\d+$/)[0],y=b.dataset.name.match(/\d+$/)[0];return(sort==='likes'?likeCount(y)-likeCount(x):0)||rank(x)-rank(y)});
  const empty=list.querySelector(':scope > [data-name="Saved posts empty state"]');
  for(const row of rows){const thread=context.user.commentThreads?.[row.querySelector('[data-name="Title"]')?.textContent];if(thread){const stats=row.querySelector('[data-name="Stats"]');if(stats)stats.textContent='댓글 '+commentTotal(thread.comments)}}
  for(const row of rows){const i=row.dataset.name.match(/\d+$/)[0];row.classList.add('community-post-card');row.dataset.postIndex=i;row.dataset.likes=String(likeCount(i));const meta=row.querySelector('[data-name="Meta row"]'),stats=meta?.querySelector('[data-name="Stats"]');if(stats){const comments=(stats.textContent.match(/댓글\s*\d+/)||[])[0]||'댓글 0',button=feedElement('button','');button.type='button';fillLike(button,i);button.addEventListener('click',e=>{e.stopPropagation();if(reactions.get(i)){context.actions(reactions.get(i));context.onChange()}});stats.replaceChildren(button,feedElement('span','community-comment-count',comments));stats.classList.add('community-post-reactions');Object.assign(meta.style,{height:'auto',minHeight:'32px'});}list.insertBefore(row,empty||null);}
 });
}
