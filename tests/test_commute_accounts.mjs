// 실제 commute 모듈의 계정 이벤트, 지연 응답, 로컬 복원 및 표시를 외부 API와 함께 검사한다.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const KEY='compick-private-commute-v1', ownerKey=id=>KEY+':account:'+encodeURIComponent(String(id));
class Element{
 constructor(tag){this.tagName=tag.toUpperCase();this.children=[];this.attrs={};this.className='';this.style={};this.isConnected=true;this.open=false;this._text='';this.classList={add:()=>{},toggle:()=>{}};}
 set textContent(v){this._text=String(v);this.children=[];}get textContent(){return this._text+this.children.map(x=>x.textContent??String(x)).join('');}
 append(...xs){this.children.push(...xs);}replaceChildren(...xs){this._text='';this.children=xs;}insertBefore(x,b){const i=this.children.indexOf(b);this.children.splice(i<0?this.children.length:i,0,x);}setAttribute(k,v){this.attrs[k]=String(v);}removeAttribute(k){delete this.attrs[k];}addEventListener(){}focus(){}remove(){}showModal(){this.open=true;}close(){this.open=false;}
 querySelectorAll(s){return this.children.filter(x=>x instanceof Element).flatMap(x=>[x,...x.querySelectorAll('*')]).filter(x=>s==='*'||(s.startsWith('.')?x.className.split(' ').includes(s.slice(1)):x.tagName===s.toUpperCase()));}querySelector(s){return this.querySelectorAll(s)[0]||null;}
}
const point=name=>({name,description:name+' 주변',x:127,y:37.5});
const row=name=>({key:'general:1',name:'테스트 기업',origin_name:name,address:'기업 주소',rule_version:'v1',minutes:45,score:75,travel_mode:'transit'});
const cache=name=>JSON.stringify({version:1,origin:name,point:point(name),travelMode:'transit',results:{'general:1':row(name)}});
function setup(saved={},initial=null){
 const entries=new Map(Object.entries(saved)),listeners=new Map(),timers=new Map(),requests=[],origins=[],body=new Element('body');let nextTimer=1;
 const window={COMPICKLive:{account:initial},COMPICK:{requestCommute:r=>requests.push(r),calculate(){},render(){},save(){}},addEventListener(k,fn){const a=listeners.get(k)||[];a.push(fn);listeners.set(k,a);},dispatchEvent(ev){for(const fn of listeners.get(ev.type)||[])fn(ev);}};
 const document={body,createElement:t=>new Element(t),createElementNS:(_ns,t)=>new Element(t),querySelectorAll:()=>[],addEventListener(){}};
 const context=vm.createContext({window,document,console,Date,Math,Option:function(t,v){const e=new Element('option');e.textContent=t;e.value=v;return e;},CustomEvent:class{constructor(type,init){this.type=type;this.detail=init.detail;}},Event:class{constructor(type){this.type=type;}},localStorage:{getItem:k=>entries.get(k)??null,setItem:(k,v)=>entries.set(k,v),removeItem:k=>entries.delete(k)},setTimeout:(fn,ms)=>{const id=nextTimer++;timers.set(id,{fn,ms});return id;},clearTimeout:id=>timers.delete(id)});
 const src=fs.readFileSync(new URL('../frontend/commute.js',import.meta.url),'utf8').replace(/\}\)\(\);\s*$/,`window.__commute={submit,startAutomatic,read:()=>({origin,choices,originIndex,results,pending,requestToken,autoQueue,autoRunning,needsResume,privateOwner}),prepareAuto:()=>{lookupToken='fixture-token';needsResume=false;consent=true;}};})();`);
 vm.runInContext(src,context);
 window.addEventListener('compick:origin',e=>origins.push(e.detail));
 const account=a=>{window.COMPICKLive.account=a;window.dispatchEvent({type:'compick:account',detail:a});};
 const ui=()=>{window.COMPICKCommute.open(null,{named:()=>2,user:{}});return body.children.at(-1);};
 return {window,api:window.COMPICKCommute,internal:window.__commute,entries,timers,requests,origins,account,ui};
}
let count=0;function test(name,fn){fn();count++;console.log('ok',name);}
test('기존 익명 캐시와 첫 null 이벤트를 보존하고 로그인 시 회원으로 복사하지 않음',()=>{
 const t=setup({[KEY]:cache('익명역')});t.account(null);assert.equal(t.internal.read().origin,'익명역');
 t.account({id:1,home_area:'서울역'});assert.equal(t.ui().querySelector('input').value,'서울역');assert.equal(t.api.result({kind:'general',card:{corp_code:'1'}}),undefined);
 assert.equal(JSON.parse(t.entries.get(KEY)).origin,'익명역');assert.equal(t.entries.has(ownerKey(1)),false);assert.equal(t.origins.length,0);
});
test('A→B→로그아웃에서 상세 위치와 경로를 각 소유자에게만 복원',()=>{
 const t=setup({[KEY]:cache('익명역'),[ownerKey(1)]:cache('A 상세주소'),[ownerKey(2)]:cache('B 상세주소')});
 t.account({id:1,home_area:'서울역'});assert.equal(t.ui().querySelector('input').value,'A 상세주소');assert.equal(t.api.result({kind:'general',card:{corp_code:'1'}}).origin_name,'A 상세주소');
 t.account({id:2,home_area:'강남역'});assert.equal(t.ui().querySelector('input').value,'B 상세주소');assert.doesNotMatch(t.ui().textContent,/A 상세주소/);
 t.account(null);assert.equal(t.ui().querySelector('input').value,'익명역');assert.equal(t.origins.length,0,'전환 중 이전 user-sync 계정으로 이벤트를 보내지 않음');
});
test('B 캐시가 없으면 B의 DB 출발지를 표시하며 A 경로를 비움',()=>{
 const t=setup({[ownerKey(1)]:cache('A 상세주소')});t.account({id:1});t.account({id:2,home_area:'강남역'});
 assert.equal(t.internal.read().origin,'강남역');assert.equal(t.internal.read().choices.length,0);assert.equal(t.api.measured().length,0);assert.equal(t.origins.length,0);
});
test('기억된 로그인 새로고침도 회원 캐시만 복원하고 익명 캐시를 승계하지 않음',()=>{
 const initial=setup({[KEY]:cache('익명역'),[ownerKey(1)]:cache('A 상세주소')},{id:1});assert.equal(initial.internal.read().origin,'A 상세주소');
 const resumed=setup({[KEY]:cache('익명역'),[ownerKey(1)]:cache('A 상세주소')});resumed.account(null);resumed.account({id:1});assert.equal(resumed.internal.read().origin,'A 상세주소');
});
test('이전 계정의 조회 응답은 새 계정의 대기 요청·결과를 덮어쓰지 않음',()=>{
 const t=setup();t.account({id:1,home_area:'서울역'});t.internal.submit('lookup');const old=t.requests.at(-1);
 t.account({id:2,home_area:'강남역'});t.internal.submit('lookup');const current=t.requests.at(-1);
 assert.equal(t.api.receive({commute_response:{token:old.token,op:'lookup',choices:[point('서울역')],rows:[row('서울역')]}}),false);assert.equal(t.internal.read().pending,true);assert.equal(t.internal.read().origin,'강남역');assert.equal(t.api.measured().length,0);
 assert.equal(t.api.receive({commute_response:{token:current.token,op:'lookup',choices:[point('강남역')],lookup_token:'B-token'}}),true);
 assert.equal(JSON.parse(t.entries.get(ownerKey(2))).point.name,'강남역');assert.equal(t.entries.has(ownerKey(1)),false);
});
test('이전 계정의 자동 경로 큐와 예약된 후속 요청을 취소',()=>{
 const t=setup({[ownerKey(1)]:cache('서울역')});t.account({id:1});
 t.api.receive({commute_config:{api_ready:true,rule:{version:'v1'},companies:{'general:1':{key:'general:1',kind:'general',address:'기업 주소'},'general:2':{key:'general:2',kind:'general',address:'다른 주소'}}}});
 t.internal.prepareAuto();t.api.mountResult(new Element('section'),{named:()=>2});assert.equal(t.internal.read().autoRunning,true);
 const scheduled=[...t.timers.values()].filter(x=>x.ms===0);assert.equal(scheduled.length,1);
 t.account({id:2,home_area:'강남역'});for(const timer of scheduled)timer.fn();assert.equal(t.requests.length,0);assert.equal(t.internal.read().autoQueue.length,0);assert.equal(t.internal.read().autoRunning,false);
});
test('계정별 지우기는 익명 및 다른 회원 캐시를 지우지 않음',()=>{
 const t=setup({[KEY]:cache('익명역'),[ownerKey(1)]:cache('서울역'),[ownerKey(2)]:cache('강남역')});t.account({id:1});t.internal.submit('clear');
 t.api.receive({commute_response:{token:t.requests.at(-1).token,op:'clear',cleared:true}});
 assert.equal(t.entries.has(ownerKey(1)),false);assert.equal(t.entries.has(ownerKey(2)),true);assert.equal(t.entries.has(KEY),true);
});
test('비용 컨텍스트는 구버전 최상위 자동 요금을 복원하며 시간·점수를 바꾸지 않음',()=>{
 const t=setup({[KEY]:cache('서울역')});
 const r=t.internal.read().results['general:1'];r.fare=1500;r.modes={transit:{minutes:45}};
 const before=JSON.stringify(r),cost=t.api.costContext('general:1');
 assert.equal(cost.route.fare,1500);assert.equal(cost.route.minutes,45);assert.equal(cost.mode,'transit');assert.equal(JSON.stringify(r),before);
});
test('비용 경로 identity는 출발지 좌표·근무지·이동수단 변경을 구분함',()=>{
 const t=setup({[KEY]:cache('서울역')});
 const cfg={api_ready:false,rule:{version:'v1'},companies:{'general:1':{key:'general:1',kind:'general',address:'기업 주소'}}};
 t.api.receive({commute_config:cfg});const a=t.api.costContext('general:1').routeKey;
 t.internal.read().choices[0].x+=.01;const b=t.api.costContext('general:1').routeKey;assert.notEqual(a,b);
 cfg.companies['general:1'].address='바뀐 근무지';const c=t.api.costContext('general:1').routeKey;assert.notEqual(b,c);
 t.api.setTravelMode('car');assert.notEqual(c,t.api.costContext('general:1').routeKey);assert.equal(t.api.costContext('general:1').route.fare,null);
});
test('자동 경로 대기·조회 중인 기업은 비용도 계산 중으로 표시함',()=>{
 const t=setup({[KEY]:cache('서울역')});
 t.api.receive({commute_config:{api_ready:true,rule:{version:'v1'},companies:{'general:1':{key:'general:1',kind:'general',address:'기업 주소'},'general:2':{key:'general:2',kind:'general',address:'다른 주소'}}}});
 t.internal.prepareAuto();t.api.mountResult(new Element('section'),{named:()=>2});assert.equal(t.api.costContext('general:2').pending,true);
 [...t.timers.values()].find(x=>x.ms===0).fn();assert.equal(t.api.costContext('general:2').pending,true);
});
test('계정에 저장한 출발지는 출퇴근 창을 열지 않아도 자동으로 찾아 첫 결과로 계산을 시작함 (2026-10-30)',()=>{
 const t=setup({});
 t.api.receive({commute_config:{api_ready:true,rule:{version:'v1'},companies:{'general:1':{key:'general:1',kind:'general',address:'기업 주소'}}}});
 t.account({id:7,home_area:'역삼역'});
 for(const timer of [...t.timers.values()].filter(x=>x.ms===30))timer.fn();
 const req=t.requests.at(-1);assert.equal(req.op,'lookup');assert.equal(req.origin,'역삼역');assert.equal(req.consent,true);
 assert.equal(t.api.receive({commute_response:{token:req.token,op:'lookup',choices:[point('역삼역'),point('역삼동')],lookup_token:'H-token'}}),true);
 assert.equal(t.internal.read().originIndex,0,'첫 검색 결과를 출발지로 고름');
});
console.log(`${count}/${count} passed`);
