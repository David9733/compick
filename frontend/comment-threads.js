'use strict';
function commentTotal(comments){return comments.reduce((n,c)=>n+1+commentTotal(c.replies||[]),0)}
function enhanceCommentThreads(root,context){
 const panel=root.querySelector('[data-name="Comments"]');if(!panel)return;
 const postKey=context.named('community/detail/title');if(!postKey)return;
 const user=context.user;user.commentThreads=user.commentThreads||{};user.commentDrafts=user.commentDrafts||{};user.replyDrafts=user.replyDrafts||{};
 if(!user.commentThreads[postKey]){
  const samples=[...panel.querySelectorAll('[data-name="Existing replies"] > [data-name^="Reply "]')].map((node,i)=>({id:'sample-'+i,author:node.querySelector('[data-name^="Reply author"]')?.textContent||'익명',body:node.querySelector('[data-name^="Reply body"]')?.textContent||'',liked:false,likes:0,replies:[]}));
  const previous=user.comments?.[postKey]||panel.querySelector('[data-name="My registered comment"] [data-name="My comment"]')?.textContent;
  if(previous)samples.push({id:'migrated-comment',author:'나 · 방금 전',body:previous,own:true,liked:false,likes:0,replies:[]});
  user.commentThreads[postKey]={comments:samples};
  if(user.commentDraft&&user.commentDrafts[postKey]===undefined)user.commentDrafts[postKey]=user.commentDraft;
 }
 const thread=user.commentThreads[postKey];
 const selected=Array.from({length:5},(_,i)=>i).find(i=>context.named('community/selected/'+i));
 function syncCount(){const count=commentTotal(thread.comments);context.set('community/detail/count','댓글 '+count);if(selected!==undefined){context.set('community/commentCount/'+selected,'댓글 '+count);context.set('community/stats/'+selected,'공감 '+(context.named('community/likeLabel/'+selected)||0)+' · 댓글 '+count)}return count}
 function commit(){syncCount();context.onChange()}
 function newComment(body){user.nextCommentId=Number(user.nextCommentId||0)+1;return{id:'local-'+user.nextCommentId,author:'나 · 방금 전',body,own:true,liked:false,likes:0,replies:[]}}
 function button(text,className,click){const b=feedElement('button',className,text);b.type='button';if(click)b.addEventListener('click',e=>{e.stopPropagation();click()});return b}
 function compose(parent){
  const reply=!!parent,key=reply?postKey+'::'+parent.id:postKey,drafts=reply?user.replyDrafts:user.commentDrafts;
  const form=feedElement('form',reply?'comment-compose reply-compose':'comment-compose comment-main-form');
  const input=feedElement('textarea','thread-comment-input');input.setAttribute('aria-label',reply?'답글 입력':'댓글');input.placeholder=reply?'답글을 입력해주세요.':'댓글을 입력해주세요.';input.value=drafts[key]||'';input.required=true;input.maxLength=5000;input.rows=2;
  input.addEventListener('input',()=>{drafts[key]=input.value;input.setCustomValidity('')});input.addEventListener('keydown',e=>e.stopPropagation());
  const row=feedElement('div','comment-compose-actions');
  if(reply)row.append(button('취소','reply-cancel-button',()=>{user.replyTarget=null;context.onChange()}));
  const submit=feedElement('button','thread-submit-button','등록');submit.type='submit';submit.setAttribute('aria-label',reply?'답글 등록':'등록');row.append(submit);form.append(input,row);
  form.addEventListener('submit',e=>{e.preventDefault();e.stopPropagation();const body=input.value.trim();input.setCustomValidity(body?'':(reply?'답글':'댓글')+'을 입력해주세요.');if(!form.reportValidity())return;const c=newComment(body);if(parent)parent.replies.push(c);else thread.comments.push(c);drafts[key]='';user.commentDraft='';user.replyTarget=null;commit()});
  return form;
 }
 function renderComment(comment,depth=0){
  comment.replies=comment.replies||[];const item=feedElement('article','thread-comment'+(comment.own?' thread-comment-own':''));item.dataset.commentId=comment.id;item.dataset.depth=String(depth);
  const author=feedElement('div','thread-comment-author',comment.author),body=feedElement('p','thread-comment-body',comment.body);if(comment.own)body.dataset.name='My comment';
  const actions=feedElement('div','thread-comment-actions');
  const heart=button(undefined,'comment-heart-button',()=>{comment.liked=!comment.liked;comment.likes=Math.max(0,Number(comment.likes||0)+(comment.liked?1:-1));commit()});heart.setAttribute('aria-label',(depth?'답글':'댓글')+' 공감 '+Number(comment.likes||0));heart.setAttribute('aria-pressed',String(!!comment.liked));heart.title='공감';heart.append(communityHeart(!!comment.liked),feedElement('span','',String(comment.likes||0)));
  const reply=button('답글','comment-reply-button',()=>{user.replyTarget={postKey,id:comment.id};context.onChange();requestAnimationFrame(()=>document.querySelector('.reply-compose textarea')?.focus({preventScroll:true}))});
  actions.append(heart,reply);item.append(author,body,actions);
  if(user.replyTarget?.postKey===postKey&&user.replyTarget.id===comment.id)item.append(compose(comment));
  if(comment.replies.length){const replies=feedElement('div','comment-replies');for(const c of comment.replies)replies.append(renderComment(c,depth+1));item.append(replies)}
  return item;
 }
 panel.classList.add('thread-comment-section');Object.assign(panel.style,{height:'auto',minHeight:'0',overflow:'visible'});panel.replaceChildren();
 const heading=feedElement('h2','thread-comment-heading','댓글 '+syncCount());heading.setAttribute('aria-live','polite');panel.append(heading);
 const list=feedElement('div','thread-comment-list');for(const c of thread.comments)list.append(renderComment(c));panel.append(list,compose(null));
}
