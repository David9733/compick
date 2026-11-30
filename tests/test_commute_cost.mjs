// 월 통근비 수식·경계값·계정 격리·UI 동기화. 외부 길찾기 호출 없이 실제 모듈을 실행한다.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {createRequire} from 'node:module';
const require=createRequire(import.meta.url);
const {calculate,compareCosts,createStore,resolvedItem,storageKey,entryKey}=require('../frontend/commute-cost.js');
let count=0;const test=(name,fn)=>{fn();count++;console.log('ok',name);};
const car={mode:'car',days:20,distance_km:10,efficiency:10,fuelPrice:2000,parking:50000};
test('사용자 예시: 교통비 66,000원, 주유비 80,000원, 합계 130,000원/210,000원 및 차액 80,000원',()=>{
 assert.equal(calculate({mode:'transit',fare:1500,days:22}).total,66000);
 const a=calculate(car),b=calculate({...car,distance_km:20});
 assert.equal(a.monthlyDistance,400);assert.equal(a.fuel,80000);assert.equal(a.total,130000);assert.equal(b.total,210000);
 assert.deepEqual(compareCosts(a,b),{status:'complete',difference:80000,cheaper:0});
 assert.equal(compareCosts(a,a).difference,0);assert.equal(compareCosts(a,a).cheaper,null);
});
test('내부값을 반올림하지 않고 마지막 표시에서만 반올림할 수 있도록 보존',()=>{
 const a=calculate({...car,distance_km:10.345,efficiency:12.3,fuelPrice:1753.7,days:21,parking:12345.67});
 const expected=10.345*2*21/12.3*1753.7+12345.67;
 assert.equal(a.total,expected);assert.notEqual(a.total,Math.round(a.total));
 assert.equal(calculate({mode:'transit',fare:1500.25,days:3}).total,9001.5);
});
test('0일은 운행비 0원, 정액 주차비 유지: 누락 운행정보 면제',()=>{
 assert.equal(calculate({mode:'transit',days:0}).total,0);
 const a=calculate({mode:'car',days:0,parking:50000});assert.equal(a.fuel,0);assert.equal(a.total,50000);
 assert.equal(calculate({mode:'car',days:0,parking:0}).total,0);
 assert.deepEqual(calculate({mode:'car',days:0}).missing,['월 주차비']);
 assert.equal(calculate({...car,days:0,efficiency:0}).status,'invalid');
});
test('월 출근일은 0~31 정수, 필수 정보의 빈 값은 0으로 바꾸지 않음',()=>{
 for(const days of [-1,1.2,32,Infinity,NaN,'','잘못된값',null])assert.notEqual(calculate({...car,days}).status,'complete');
 assert.equal(calculate({...car,days:31}).status,'complete');
 assert.deepEqual(calculate({mode:'transit',days:22}).missing,['편도 교통요금']);
 assert.equal(calculate({mode:'transit',days:22,fare:0}).total,0);
 assert.equal(calculate({...car,parking:''}).status,'missing');
});
test('음수·잘못된 숫자·0 연비·무한대·불리언과 계산 오버플로 차단',()=>{
 for(const bad of [0,-1,Infinity,NaN,true,'Infinity','12원','1e3','  '])assert.notEqual(calculate({...car,efficiency:bad}).status,'complete');
 for(const field of ['fare','distance_km','parking','fuelPrice']){
  const base=field==='fare'?{mode:'transit',days:22,fare:1500}:car;
  for(const bad of [-1,Infinity,NaN,true,'abc'])assert.equal(calculate({...base,[field]:bad}).status,'invalid');
 }
 assert.equal(calculate({...car,distance_km:Number.MAX_VALUE,fuelPrice:Number.MAX_VALUE}).status,'invalid');
});
test('조회 중에는 비용과 차액을 확정값으로 반환하지 않음',()=>{
 const pending=calculate({...car,pending:true});assert.equal(pending.status,'pending');assert.equal(pending.total,null);
 assert.equal(compareCosts(pending,calculate(car)).status,'pending');
 assert.equal(compareCosts(calculate({...car,parking:''}),calculate(car)).difference,null);
});
const item=(key='A',routeKey='역1|회사1|자차',more={})=>({key,name:key+'기업',routeKey,mode:'car',route:{distance_km:10,minutes:45},...more});
const memory=()=>{const entries=new Map();return {entries,getItem:k=>entries.get(k)??null,setItem:(k,v)=>entries.set(k,v)};};
test('직접 입력과 자동 조회값 전환, 자동 미확인을 0으로 승격하지 않음',()=>{
 const s=createStore(memory()),i=item();
 assert.equal(resolvedItem(i,s.data).sources.distance_km,'auto');assert.equal(resolvedItem(i,s.data).input.distance_km,10);
 s.setOverride(i,'distance_km','12.345');assert.equal(resolvedItem(i,s.data).input.distance_km,'12.345');
 assert.equal(resolvedItem(i,s.data).sources.distance_km,'manual');
 assert.equal(resolvedItem({...i,route:{distance_km:15}},s.data).input.distance_km,'12.345');
 s.resetOverride(i,'distance_km');assert.equal(resolvedItem({...i,route:{distance_km:15}},s.data).input.distance_km,15);
 for(const distance_km of [null,undefined,-1,Infinity,true])assert.equal(resolvedItem({...i,route:{distance_km}},s.data).sources.distance_km,'unknown');
 assert.equal(resolvedItem({...i,route:{distance_km:0}},s.data).sources.distance_km,'auto');
});
test('출발지·근무지·이동수단 identity 변경은 이전 요금·거리·주차 직접 입력을 재사용하지 않음',()=>{
 const s=createStore(memory()),i=item();for(const field of ['distance_km','fare','parking'])s.setOverride(i,field,'123');
 for(const j of [item('A','역2|회사1|자차'),item('A','역1|회사2|자차'),item('B'),item('A',i.routeKey,{mode:'transit'})]){
  const r=resolvedItem(j,s.data);assert.notEqual(r.input.distance_km,'123');assert.notEqual(r.input.fare,'123');assert.equal(r.input.parking,'');
 }
});
test('새로고침 복원 및 A→B→익명 계정 격리, 새 계정은 22일·빈 연비/유가로 시작',()=>{
 const m=memory(),s=createStore(m,'A'),i=item();s.setCommon('days','20');s.setCommon('efficiency','10');s.setOverride(i,'parking','50000');
 const restored=createStore(m,'A');assert.equal(restored.data.common.days,'20');assert.equal(resolvedItem(i,restored.data).input.parking,'50000');
 s.switchOwner('B');assert.equal(s.data.common.days,'22');assert.equal(s.data.common.efficiency,'');assert.equal(resolvedItem(i,s.data).input.parking,'');
 s.setCommon('days','18');s.switchOwner(null);assert.equal(s.data.common.days,'22');s.switchOwner('A');assert.equal(s.data.common.days,'20');
 assert.notEqual(storageKey('A'),storageKey('B'));assert.equal(m.entries.has(storageKey(null)),false);
});
test('손상되거나 조작된 저장값을 자동 비용으로 오인하지 않으며 저장 실패를 표시',()=>{
 const m=memory();m.entries.set(storageKey(null),'{broken');const s=createStore(m);assert.equal(s.data.common.days,'22');assert.ok(s.warning);
 s.setCommon('efficiency','Infinity');assert.equal(calculate({...car,efficiency:s.data.common.efficiency}).status,'invalid');
 const fail=createStore({getItem:()=>null,setItem:()=>{throw Error('quota');}});fail.setCommon('days','20');assert.match(fail.warning,/저장 공간/);
 assert.equal(entryKey(item()),entryKey(item()));assert.notEqual(entryKey(item()),entryKey(item('A','새 경로')));
});

class Element{
 constructor(tag,doc){this.tagName=tag.toUpperCase();this.doc=doc;this.children=[];this.attrs={};this.dataset={};this.events={};this.value='';this.hidden=false;this.isConnected=true;this._text='';this.validity={badInput:false};}
 set textContent(v){this._text=String(v);this.children=[];} get textContent(){return this._text+this.children.map(x=>x.textContent??String(x)).join('');}
 append(...nodes){this.children.push(...nodes);}replaceChildren(...nodes){this._text='';this.children=nodes;}setAttribute(k,v){this.attrs[k]=String(v);}addEventListener(type,fn){(this.events[type]??=[]).push(fn);}contains(node){return this===node||this.children.some(x=>x instanceof Element&&x.contains(node));}
 setCustomValidity(v){this.validationMessage=v;}all(){return [this,...this.children.filter(x=>x instanceof Element).flatMap(x=>x.all())];}
 fire(type){for(const fn of this.events[type]||[])fn({target:this});}focus(){this.doc.activeElement=this;}
}
function uiSetup(){
 const m=memory(),listeners={},doc={activeElement:null,createElement(tag){return new Element(tag,this);}},calls=[];
 const contexts={A:item(),B:item('B','역1|회사B|자차',{route:{distance_km:20,minutes:60}})};
 const w={document:doc,localStorage:m,COMPICKLive:{account:{id:'A'}},COMPICKCommute:{travelMode:'car',costContext:key=>contexts[key]},COMPICK:{save(){calls.push('save');},calculate(){calls.push('calculate');},render(){calls.push('render');},requestCommute(){calls.push('API');}},addEventListener(type,fn){(listeners[type]??=[]).push(fn);}};
 const ctx=vm.createContext({window:w,console,module:undefined});vm.runInContext(fs.readFileSync(new URL('../frontend/commute-cost.js',import.meta.url),'utf8'),ctx);
 const host=new Element('div',doc);w.COMPICKCommuteCosts.mount(host,{items:Object.values(contexts),comparison:true});
 const nodes=()=>host.all(),field=(key,company)=>nodes().find(n=>n.tagName==='INPUT'&&n.dataset.costField===key&&n.dataset.costCompany===company);
 const enter=(key,v,company)=>{const n=field(key,company);n.value=String(v);n.focus();n.fire('input');return n;};
 const account=id=>{w.COMPICKLive.account=id==null?null:{id};for(const fn of listeners['compick:account']||[])fn({detail:w.COMPICKLive.account});};
 return {w,host,doc,calls,contexts,m,nodes,field,enter,account};
}
// 2026-10-30 화면은 입력칸 없이 '월 예상 통근비' 한 줄만 보여 준다(월 22일, 자차는 연비 12km/L·휘발유 1,700원/L 가정)
test('한 줄 요약: 자차는 경로 거리로 월 예상 주유비를 100원 단위로 보여 주고 가정을 적음',()=>{
 const t=uiSetup();
 assert.match(t.host.textContent,/A기업 · 월 예상 주유비 약 62,300원/);assert.match(t.host.textContent,/B기업 · 월 예상 주유비 약 124,700원/);assert.match(t.host.textContent,/계산용 가정값/);
 assert.match(t.host.textContent,/편도 10km × 왕복 × 22일/);assert.match(t.host.textContent,/연비 12km\/L/);assert.match(t.host.textContent,/점수에는 반영하지 않아요/);
 assert.equal(t.nodes().filter(n=>n.tagName==='INPUT').length,0,'입력칸이 없다');assert.deepEqual(t.calls,[]);
});
// 2026-11-02 오피넷 전국 평균 유가가 오면 1,700원 가정값 대신 그 값과 기준일을 쓴다
test('오피넷 유가: 받은 휘발유 가격(원 단위 반올림)으로 계산하고 출처와 기준일을 적음',()=>{
 const t=uiSetup();t.w.COMPICKCommute.fuel={price:1855.56,trade_date:'2026-11-02',status:'live'};
 t.w.COMPICKCommuteCosts.mount(t.host,{items:Object.values(t.contexts),comparison:true});
 assert.match(t.host.textContent,/A기업 · 월 예상 주유비 약 68,100원/);assert.match(t.host.textContent,/휘발유 1,856원\/L\(오피넷 전국 평균 11월 2일 기준\)/);
 assert.match(t.host.textContent,/연비 12km\/L\(공식 평균이 아닌 계산용 가정값\)/);assert.match(t.host.textContent,/차량과 주행 환경에 따라 달라질 수 있어요/);assert.doesNotMatch(t.host.textContent,/1,700원/);
});
test('대중교통은 경로 요금으로 계산하고, 요금이 없으면 0원으로 만들지 않고 계산하지 않았다고 알림',()=>{
 const t=uiSetup();
 t.contexts.A={...t.contexts.A,mode:'transit',route:{fare:1500,minutes:45}};t.contexts.B={...t.contexts.B,mode:'transit',routeKey:'역1|회사B|대중',route:{minutes:50}};
 t.w.COMPICKCommuteCosts.mount(t.host,{items:Object.values(t.contexts),comparison:true});
 assert.match(t.host.textContent,/A기업 · 월 예상 교통비 약 66,000원/);assert.match(t.host.textContent,/편도 1,500원 × 왕복 × 22일/);
 assert.match(t.host.textContent,/B기업 · 월 예상 통근비: 경로 요금 정보가 없어 계산하지 않았어요/);assert.doesNotMatch(t.host.textContent,/B기업 · 월 예상 교통비 약 0원/);
});
test('조회 중에는 금액을 확정하지 않고 계산 중으로 표시',()=>{
 const t=uiSetup();t.contexts.A={...t.contexts.A,pending:true};t.w.COMPICKCommuteCosts.refresh();
 assert.match(t.host.textContent,/A기업 · 월 예상 통근비 계산 중/);assert.doesNotMatch(t.host.textContent,/A기업 · 월 예상 주유비/);
});
console.log(`COMMUTE COST: ${count}/${count} passed`);
