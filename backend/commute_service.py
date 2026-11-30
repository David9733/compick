"""Session-only commute routing. Only public workplace defaults are loaded from the handoff DB."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.parse import quote
import json,math,os,re
from functools import lru_cache
import analytics_db
import commute_transport as transport
import commute_cache
ROOT=Path(__file__).resolve().parents[1]  # 앱 루트 (backend/ 한 단계 위)
SOURCE=ROOT/'db/commute_workplaces.json'
WORKPLACE_DB=ROOT/'db/compick_general_p2_fy2025.duckdb'

@lru_cache(maxsize=2)
def _workplaces(db_version):
    with analytics_db.connect(WORKPLACE_DB) as db:
        cur=db.execute('select * from workplaces');columns=[c[0] for c in cur.description]
        return {r[0]:dict(zip(columns,r)) for r in cur.fetchall()}
def load_workplaces():return _workplaces(analytics_db.version_token(WORKPLACE_DB))
# 저축은행 본점 주소 (DB 2.10.0, 2026-10-31): 중앙회 「저축은행 찾기」 본점. 테이블이 없는 예전 DB면 빈 값.
BANK_DB=ROOT/'db/compick_finance_fsb_3y.duckdb'
@lru_cache(maxsize=2)
def _bank_workplaces(db_version):
    with analytics_db.connect(BANK_DB) as db:
        if not db.execute("select count(*) from information_schema.tables where table_schema=current_schema() and table_name='bank_workplaces'").fetchone()[0]:return {}
        cur=db.execute('select * from bank_workplaces');columns=[c[0] for c in cur.description]
        return {r[0]:dict(zip(columns,r)) for r in cur.fetchall()}
def load_bank_workplaces():return _bank_workplaces(analytics_db.version_token(BANK_DB)) if analytics_db.available(BANK_DB) else {}
def _bank_place(w):
    if not w or w.get('address_status')!='found' or not w.get('address_raw'):return {}
    # 도로명 없이 건물 이름만 있는 곳(동양: 신동해빌딩 1,2,3층)은 함께 받은 지번 주소를 쓴다
    if not re.search(r'[로길동리]\s*\d',w['address_raw']) and w.get('address_jibun'):w={**w,'address_raw':w['address_jibun']}
    # 중앙회 주소는 '중흥로321', '세종대로 39,10층'처럼 붙여 쓴 곳이 있어 띄운 다음 DART 주소와 같은 규칙으로 다듬는다
    spaced=re.sub(r'(\d)번지',r'\1',re.sub(r'([로길])(\d)',r'\1 \2',re.sub(r',(?=\S)',', ',w['address_raw'])))
    if transport.address_problem(spaced):
        return {'address_clean':'','address_raw':w['address_raw'],'address_status':'needs_manual','source':'첨부 DB, 저축은행중앙회 본점 주소(번지 없음)'}
    return {'address_clean':transport.clean_address(spaced),'address_raw':w['address_raw'],'address_status':'auto','source':'첨부 DB, 저축은행중앙회 본점 주소'}

def load_settings():return json.loads(SOURCE.read_text(encoding='utf-8'))
def api_key():
    try:return transport.load_key(ROOT/'.env')
    except transport.CommuteError:
        try:
            import streamlit as st
            return str(st.secrets.get('KAKAO_REST_API_KEY','')).strip()
        except Exception:return ''
def catalog(snapshot):
    workplaces=load_workplaces();banks=load_bank_workplaces();out={}
    location_file=ROOT/'db/commute_company_locations.json'
    locations=json.loads(location_file.read_text(encoding='utf-8')) if location_file.exists() else {}
    for kind,reports in snapshot.items():
        if kind not in ('general','finance'):continue
        for code,r in reports.items():
            c=r['card'];w=workplaces.get(code,{}) if kind=='general' else _bank_place(banks.get(code))
            out[kind+':'+code]={'key':kind+':'+code,'kind':kind,'code':code,'name':c['name']+('저축은행' if kind=='finance' and not c['name'].endswith('저축은행') else ''),'address':w.get('address_clean',''),'raw_address':w.get('address_raw',''),'address_source':w.get('source','첨부 DB, DART 공시 본사 주소') if w else '첨부 DB에 주소 없음','address_status':w.get('address_status','missing')}
    for company_key,c in out.items():
        location=locations.get(company_key,{})
        if location.get('address')!=c['address'] or '오류' in location:continue
        try:point=_point(location,c['name'])
        except (ValueError,KeyError,TypeError):continue
        c.update(x=point['x'],y=point['y'],api_address=location['찾은주소'],location_source='카카오맵 주소검색 API',map_url=f"https://map.kakao.com/link/map/{quote(c['name'],safe='')},{point['y']},{point['x']}")
    return out
def public_config(snapshot):return {'companies':catalog(snapshot),'rule':load_settings()['rule'],'api_ready':bool(api_key())}
def score(minutes,full=None,zero=None):
    r=load_settings()['rule'];a=r['full_min'] if full is None else full;b=r['zero_min'] if zero is None else zero
    if minutes is None:return None
    if isinstance(minutes,bool) or not isinstance(minutes,(int,float)) or not math.isfinite(minutes) or minutes<0:raise ValueError('편도 시간은 0 이상 유한한 숫자여야 합니다.')
    if not 0<=a<b:raise ValueError('점수 기준이 올바르지 않습니다.')
    return round(100*max(0,min(1,(b-minutes)/(b-a))),1)
def _point(d,label):
    x,y=float(d['x']),float(d['y'])
    if not(124<=x<=132 and 33<=y<=39):raise ValueError('국내 위치를 선택해 주세요.')
    return {'x':x,'y':y,'name':label}
def search_origin(text,key,get=transport.http_get,suggestions=False):
    problem=transport.origin_problem(text) if not suggestions else ('주소나 장소 이름을 두 글자 이상 입력해 주세요.' if len(text.strip())<2 else None)
    if problem:raise ValueError(problem)
    candidates=[];query=transport.search_text(text)  # 동·호수·층은 떼고 찾는다(2026-10-30)
    for path in ('address','keyword'):
        code,j=get('/v2/local/search/'+path+'.json',{'query':query,'size':10},key)
        if code!=200:raise ValueError(transport.reason(code,j))
        for d in j.get('documents',[]):
            allowed=d.get('address_type') in ('REGION','ROAD','REGION_ADDR','ROAD_ADDR') if path=='address' else True  # 상세 주소·건물 이름도 출발지로 받는다(2026-10-30)
            if not allowed:continue
            label=d.get('address_name') if path=='address' else d.get('place_name')
            try:p=_point(d,label)
            except (ValueError,KeyError,TypeError):continue
            p['description']=d.get('road_address_name') or d.get('address_name') or label
            if not any(abs(q['x']-p['x'])<0.00001 and abs(q['y']-p['y'])<0.00001 for q in candidates):candidates.append(p)
    station_names=re.findall(r'[가-힣A-Za-z0-9]+역',text)
    if station_names and not suggestions:
        station=station_names[-1]
        exact=[p for p in candidates if p['name'].split()[0]==station]
        if exact:
            grouped={}
            for point in sorted(exact,key=lambda p:len(p['name'])):
                grouped.setdefault(point['description'],point)
            candidates=list(grouped.values())
    if not candidates:raise ValueError('주소나 장소를 찾지 못했어요. 시·구 이름을 함께 넣어 주세요. (예: 서울 마포구 월드컵북로 396)')
    return candidates[:10]
def route_url(origin,dest):
    def part(p):return quote(p['name'],safe='')+f",{p['y']},{p['x']}"
    return 'https://map.kakao.com/link/by/traffic/'+part(origin)+'/'+part(dest)
def process(request,session,snapshot,key=None,get=transport.http_get):
    """상세 주소·개인 근무지는 디스크에 쓰지 않는다. 역·동 단위 출발지의 대중교통 시간만 commute_cache에 저장한다(2026-10-28)."""
    token=str(request.get('token',''))[:120];reply={'token':token,'op':request.get('op')}
    try:
        if request.get('op')=='clear':session.clear();return dict(reply,cleared=True)
        companies=catalog(snapshot);op=request.get('op');rows=[]
        if op in ('lookup','suggest'):
            if request.get('consent') is not True:raise ValueError('카카오 검색 전송 안내를 확인해 주세요.')
            text=str(request.get('origin','')).strip()[:100];actual_key=key or api_key()
            if not actual_key:raise ValueError('카카오 키가 없어 출발지를 찾을 수 없어요. 앱 폴더의 .env 파일에 KAKAO_REST_API_KEY=키 를 넣고 앱을 다시 실행해 주세요.')
            choices=search_origin(text,actual_key,get,suggestions=op=='suggest')
            session.clear();session.update(origin_text=text,choices=choices,lookup_token=token)
            return dict(reply,choices=choices,lookup_token=token)
        if op=='resume':
            if request.get('consent') is not True:raise ValueError('주소 복원 요청을 확인해 주세요.')
            text=str(request.get('origin','')).strip()[:100];point=request.get('saved_origin') or {}
            expected=_point(point,str(point.get('name','')))
            actual_key=key or api_key()
            if not actual_key:raise ValueError('길찾기 API가 설정되지 않았습니다.')
            matches=search_origin(text,actual_key,get,suggestions=True)
            match=next((p for p in matches if abs(p['x']-expected['x'])<0.00002 and abs(p['y']-expected['y'])<0.00002),None)
            if not match:raise ValueError('저장된 거주지 주소를 다시 검색해 선택해 주세요.')
            session.clear();session.update(origin_text=text,choices=[match],lookup_token=token)
            return dict(reply,restored=True,choices=[match],lookup_token=token)
        if op not in ('route','manual'):raise ValueError('지원하지 않는 요청입니다.')
        targets=request.get('targets')
        if not isinstance(targets,list) or len(targets)!=1:raise ValueError('출퇴근을 확인할 기업 1곳을 선택해 주세요.')
        if len({t.get('key') for t in targets})!=len(targets):raise ValueError('같은 기업을 중복 선택할 수 없습니다.')
        for t in targets:
            if t.get('key') not in companies:raise ValueError('기업을 다시 선택해 주세요.')
        travel_mode=request.get('travel_mode','transit')
        if travel_mode not in ('transit','car'):raise ValueError('대중교통 또는 자차를 선택해 주세요.')
        departure_time=request.get('departure_time') if travel_mode=='car' else None
        if departure_time is not None:
            try:departure=datetime.strptime(departure_time,'%Y%m%d%H%M').replace(tzinfo=ZoneInfo('Asia/Seoul'))
            except (ValueError,TypeError):raise ValueError('출발 날짜와 시각을 확인해 주세요.')
            if departure<=datetime.now(ZoneInfo('Asia/Seoul')):raise ValueError('자차 출발 날짜와 시각은 현재 이후로 선택해 주세요.')
        origin=None;actual_key=key or api_key()
        origin_text=str(request.get('origin','')).strip()
        if op=='manual':
            problem=transport.origin_problem(origin_text)
            if problem:raise ValueError(problem)
        if op=='route':
            if request.get('consent') is not True:raise ValueError('카카오 경로 조회 전송 안내를 확인해 주세요.')
            if not actual_key:raise ValueError('카카오 REST API 키가 아직 설정되지 않았습니다.')
            if request.get('lookup_token')!=session.get('lookup_token'):raise ValueError('출발지를 다시 찾아 선택해 주세요.')
            index=request.get('origin_index')
            if isinstance(index,bool) or not isinstance(index,int) or not 0<=index<len(session.get('choices',[])):raise ValueError('검색된 출발지를 선택해 주세요.')
            origin=session['choices'][index]
        if op=='route' and request.get('force_refresh') is True:
            session.pop('route',None);session.pop('driving_routes',None)
        for t in targets:
            c=companies[t['key']];address=c['address'];source=c['address_source']
            row={'key':t['key'],'name':c['name'],'address':address,'address_source':source,'score':None,'minutes':None,'fare':None,'distance_m':None,'distance_km':None,'source':'직접 입력' if op=='manual' else '카카오 대중교통 경로','queried_at':datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y-%m-%d %H:%M KST'),'rule_version':load_settings()['rule']['version'],'travel_mode':travel_mode,'departure_time':departure_time,'time_basis':'선택한 출발 시각 예상' if departure_time else '출발 시각 미반영' if travel_mode=='transit' else '조회 시점 교통상황'}
            if not address:
                row['error']='첨부 DB에 기업 주소가 없어 자동 조회할 수 없습니다.';rows.append(row);continue
            if op=='manual':
                minutes=t.get('minutes');row.update(minutes=minutes,score=score(minutes),origin_name=origin_text)
                if minutes is None:raise ValueError('확인한 편도 소요시간을 입력해 주세요.')
            else:
                d={'x':c['x'],'y':c['y'],'찾은주소':c['api_address']} if c.get('api_address') else transport.geocode_company(address,actual_key,session.setdefault('destinations',{}),get)
                if '오류' in d:row['error']='DB 기업 주소를 카카오맵에서 확인하지 못했습니다. '+d['오류']
                else:
                    dest=_point(d,c['name']);row.update(resolved_address=d['찾은주소'],origin_name=origin['name'],directions_url=route_url(origin,dest),map_url=f"https://map.kakao.com/link/map/{quote(c['name'],safe='')},{dest['y']},{dest['x']}")
                    r=commute_cache.transit(origin,dest,actual_key,session,get,transport.transit) if travel_mode=='transit' or request.get('include_modes') is True else {'분':None}
                    # 카카오 대중교통은 시외 구간에 NO_RESULTS를 준다(서울-부산 등). 결과가 비지 않게 자차 길찾기로 계산하고 화면에 밝힌다(11/04)
                    if travel_mode=='transit' and r.get('오류')==transport.ROUTE_STATUS['NO_RESULTS']:
                        car=transport.driving(origin,dest,actual_key,session,get)
                        if car.get('minutes') is not None:
                            r={'분':car['minutes'],'종류':'자차 대체'}
                            row.update(source=car.get('source','카카오모빌리티 자동차 길찾기')+' (대중교통 경로가 없어 자차로 계산)',transit_fallback=True,time_basis='대중교통 경로 없음 · 자차 기준',distance_m=car.get('distance_m'),distance_km=car.get('distance_km'))
                    if '오류' in r:row['error']=r['오류']
                    else:
                        row['queried_at']=r.get('조회시각',row['queried_at'])+' KST' if r.get('조회시각') else row['queried_at']
                        minutes=r.get('분');row.update(minutes=minutes,score=score(minutes),transfers=r.get('환승'),fare=transport.nonnegative_number(r.get('요금')),route_type=r.get('종류'))
            if op=='route' and (request.get('include_modes') is True or travel_mode=='car') and row.get('resolved_address'):
                row['modes']={
                    'transit':{'minutes':row['minutes'],'fare':row['fare'],'source':row['source'] if row.get('transit_fallback') else '카카오 대중교통 경로','error':row.get('error')},
                    'car':transport.driving(origin,dest,actual_key,session,get,departure_time=departure_time),
                }
                chosen=row['modes'][travel_mode]
                distance_m=transport.nonnegative_number(chosen.get('distance_m'))
                row.update(travel_mode=travel_mode,minutes=chosen.get('minutes'),score=score(chosen.get('minutes')),source=chosen.get('source',''),
                           fare=transport.nonnegative_number(chosen.get('fare')),
                           distance_m=distance_m,distance_km=distance_m/1000 if distance_m is not None else None)
                row.pop('error',None)
                if chosen.get('error'):row['error']=chosen['error']
                row['directions_url']=route_url(origin,dest).replace('/traffic/','/car/') if travel_mode=='car' else route_url(origin,dest)
            rows.append(row)
        return dict(reply,rows=rows)
    except (ValueError,KeyError,TypeError,transport.CommuteError) as exc:
        return dict(reply,error=str(exc) if isinstance(exc,(ValueError,transport.CommuteError)) else '입력값을 확인해 주세요.')
    except Exception:return dict(reply,error='경로 조회에 실패했습니다. 잠시 후 다시 시도하거나 소요시간을 직접 입력해 주세요.')
