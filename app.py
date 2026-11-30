"""COMPICK's original design, with the attached DB supplied to its HTML component."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent / 'backend'))  # 서버 코드는 backend/ (2026-10-30 폴더 정리)
import base64
import hashlib
import json
import os
import tempfile
import time
import streamlit as st
import streamlit.components.v1 as components
from data_reports import load_catalog
from financial_analysis import load_financial_analysis
from report_pdf import build_pdf
from news_rss import company_catalog
from news_service import NewsStore
from runtime_paths import runtime_file
import commute_service
import fuel_price
import community_service
import rag_service

ROOT=Path(__file__).resolve().parent
st.set_page_config(page_title='COMPICK, 나의 기준으로, 더 나은 선택',layout='wide',initial_sidebar_state='collapsed')
st.markdown('''<style>
html,body,[data-testid="stApp"],[data-testid="stAppViewContainer"]{background:#fbfaf7}
[data-testid="stHeader"],[data-testid="stToolbar"],[data-testid="stStatusWidget"],footer,#MainMenu,[data-testid="stSidebar"]{display:none!important}
[data-testid="stMainBlockContainer"]{padding:0!important;max-width:none!important}
[data-testid="stVerticalBlock"]{gap:0!important}
[data-testid="stElementContainer"]{margin:0!important}
[data-testid="stMain"],[data-testid="stMainBlockContainer"],[data-testid="stVerticalBlock"],[data-testid="stElementContainer"]{min-width:0!important;max-width:100%!important}
[data-testid="stMain"]{overflow:hidden}
iframe{border:0;display:block;width:100%!important;max-width:100%!important;min-width:0!important}
</style>''',unsafe_allow_html=True)

@st.cache_data(show_spinner=False)
def snapshot(version):
    # Cached only by the source fingerprint. Refresh these stateless read-only
    # providers on a cache miss even when the long-running server kept imports.
    import importlib
    import employment_reference
    import data_reports as report_data
    importlib.reload(employment_reference)
    report_data=importlib.reload(report_data)
    result={'version':version,'general':{},'finance':{},'database_info':report_data.database_info(),
            'financial_analysis':load_financial_analysis()}
    for kind in ('general','finance'):
        # 2026-11-03 속도: DB를 한 번만 열어 전체를 읽는다(순서·내용은 예전 load_report 반복과 같음)
        result[kind]=report_data.load_all_reports(kind)
    # Normalize database scalar types for the component's JSON transport.
    return json.loads(json.dumps(result,ensure_ascii=False,default=str))

# 2026-11-02: 저축은행 고용·급여도 DB에서 읽으므로, DB 파일이 바뀌면(시각) 자료를 다시 만든다
fingerprint=hashlib.sha256(b''.join(str(p.stat().st_mtime_ns).encode() for p in sorted((ROOT/'db').glob('*.duckdb')))+b''.join((ROOT/name).read_bytes() for name in ['db/import_manifest.json','backend/data_reports.py','backend/compick_data.py','backend/financial_analysis.py','backend/employment_reference.py']) + b''.join(p.read_bytes() for p in sorted((ROOT/'report_inputs/employment').glob('*.json')))).hexdigest()
data=snapshot(fingerprint)
def _publish_static(folder,name,payload):
    """정적 파일(기업 자료·PDF)을 한 번 써 둔다. 세션(스레드)마다 다른 임시 이름으로 써서 동시에 써도 엉키지 않는다.
    이미 있으면 시각만 갱신해(정리 대상에서 빠지게) 그대로 쓰고, 하루 넘게 안 쓰인 다른 파일만 지운다. 쓰지 못하면 OSError"""
    folder.mkdir(exist_ok=True)
    target=folder/name
    if target.exists():
        os.utime(target)
        return target
    fd,tmp=tempfile.mkstemp(dir=folder,suffix='.tmp')
    try:
        with os.fdopen(fd,'wb') as out:
            out.write(payload)
        os.replace(tmp,target)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    for old in folder.glob('*'+target.suffix):
        if old!=target and time.time()-old.stat().st_mtime>86400:
            old.unlink(missing_ok=True)
    return target
def snapshot_url(version):
    # 2026-11-03 승연(시연 부하): 기업 자료(약 3.8MB)를 접속마다 실시간 연결로 보내지 않고, 버전 이름의 정적 파일로 써 둔다.
    # 화면이 이 파일을 받는다(gzip 압축, 브라우저 캐시). 사람마다 다른 내용은 없다(공시 자료만)
    payload=json.dumps(data,ensure_ascii=False,separators=(',',':')).encode('utf-8')
    return 'snapshot/'+_publish_static(ROOT/'frontend'/'snapshot',f'{version[:16]}.json',payload).name
try:
    data_pointer={'version':fingerprint,'url':snapshot_url(fingerprint)}
except OSError:
    data_pointer=data   # 폴더에 쓸 수 없으면(읽기 전용 설치 등) 예전처럼 자료를 직접 보낸다. 화면은 둘 다 받는다
def pdf_url(pdf_data):
    # 2026-11-03 아이폰 Safari: 화면 안에서 만든 임시 파일(blob)은 열리지 않았다. 만든 PDF를 내용 해시 이름의 정적 파일로 두고 주소를 준다.
    # 공시 자료로 만든 보고서라 사람마다 다른 내용은 없다
    digest=hashlib.sha256(pdf_data).hexdigest()[:20]
    return 'pdf/'+_publish_static(ROOT/'frontend'/'pdf',f'{digest}.pdf',pdf_data).name
cached_pdf=st.cache_data(show_spinner=False)(build_pdf)
@st.cache_data(show_spinner=False)
def cached_company_pdf(report, renderer_version):
    # renderer_version이 바뀌어 캐시가 비면, 오래 켜 둔 서버도 고친 렌더러를 다시 읽는다 (2026-11-01 쪽나눔 수정)
    import importlib
    import company_report.v2_html
    import company_report_service
    importlib.reload(company_report.v2_html)
    return importlib.reload(company_report_service).build_company_pdf(report)

renderer_version=hashlib.sha256(b''.join(p.read_bytes() for p in [*sorted((ROOT/'company_report').glob('*.py')), ROOT/'backend/build_company_reports.py', ROOT/'backend/company_report_service.py', ROOT/'backend/workforce_enrichment.py', ROOT/'backend/company_logos.py', ROOT/'frontend/company-logos/manifest.json', *sorted((ROOT/'report_inputs').rglob('*.json'))])).hexdigest()
state=st.session_state.get('prototype_state') or {}
request=(state.get('user') or {}).get('dbPdfRequest')
response=None
@st.cache_resource(show_spinner=False)
def news_store(version):
    # 회사별 Google 뉴스 검색(최근 1년). 뒤에서 30분마다 오래된 회사만 다시 받고, 화면은 받은 만큼 바로 보여 준다.
    companies=company_catalog({kind:load_catalog(kind) for kind in ('general','finance')})
    store=NewsStore(companies,runtime_file('news_cache.json'))
    store.start_background()
    return store

news_request=(state.get('user') or {}).get('rssRequest')
# rssRequest는 화면이 보낸 필터 JSON. 서버가 거르고 잘라 한 쪽(10개)만 내려보낸다 (news_service.page가 입력 검사)
news_response=news_store(fingerprint).page(news_request) if isinstance(news_request,str) else None
if isinstance(request,dict) and request.get('kind') in ('general','finance'):
    kind=request['kind'];code=request.get('code')
    if code in data[kind]:
        try:
            pdf_data = cached_company_pdf(data[kind][code], renderer_version) if request.get('layout') == '5kb' else cached_pdf(data[kind][code])
            filename=f'COMPICK_{code}_{data[kind][code]["card"]["fiscal_year"]}.pdf'
            response={'token':request.get('token'),'filename':filename,
                      'base64':base64.b64encode(pdf_data).decode('ascii')}
            try:
                response['url']=pdf_url(pdf_data)   # 아이폰용 'PDF 열기' 주소. 못 쓰면 자동 내려받기만
            except OSError:
                pass
        except Exception:
            response={'token':request.get('token'), 'error':'PDF 생성에 실패했습니다. 잠시 후 다시 시도해 주세요.'}

prototype=components.declare_component('compick_prototype',path=str(ROOT/'frontend'))
# 화면 파일 버전: 서버가 새 화면을 갖게 되면 열린 탭이 한 번 새로 고친다(frontend/ui-refresh.js)
ui_version=hashlib.sha256((ROOT/'frontend'/'index.html').read_bytes()).hexdigest()[:16]
# 기업 자료 자체는 정적 파일(snapshot_url)로 받고, 실시간 연결로는 위치와 버전만 보낸다
result=prototype(ui_version=ui_version,initial_state=state,data_snapshot=data_pointer,download=response,news_response=news_response,commute_config={**commute_service.public_config(data),'fuel':fuel_price.current()},commute_response=st.session_state.get('commute_response'),
                 server_response=st.session_state.get('server_response'),account=community_service.account(st.session_state),key='compick',default=None)
if isinstance(result,dict):
    commute_request=result.get('commute_request')
    # server_request can carry passwords, so it is never kept in prototype_state.
    server_request=result.get('server_request')
    result={k:v for k,v in result.items() if k not in ('commute_request','server_request')}
    handled=False
    if isinstance(commute_request,dict) and commute_request.get('token') and commute_request['token']!=st.session_state.get('commute_handled'):
        private=st.session_state.setdefault('private_commute',{})
        st.session_state['commute_response']=commute_service.process(commute_request,private,data)
        st.session_state['commute_handled']=commute_request['token']
        handled=True
    if isinstance(server_request,dict) and server_request.get('token') and server_request['token']!=st.session_state.get('server_handled'):
        # 2026-11-01 「콕이에게 물어보기」 RAG 챗봇은 rag_service로 보낸다 (work/rag_v1/CONTRACT.md 2절)
        if server_request.get('action')=='rag_ask':st.session_state['server_response']=rag_service.handle(server_request,st.session_state,data)
        else:st.session_state['server_response']=community_service.handle(server_request,st.session_state)
        st.session_state['server_handled']=server_request['token']
        handled=True
    if handled:
        st.session_state['prototype_state']=result
        st.rerun()
if isinstance(result,dict) and result!=state:
    st.session_state['prototype_state']=result
    # A component event is consumed in the next render so its requested PDF is returned.
    if ((result.get('user') or {}).get('dbPdfRequest')!=request
            or (result.get('user') or {}).get('rssRequest')!=news_request):st.rerun()
