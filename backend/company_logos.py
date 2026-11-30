"""Local, provenance-recorded company brand assets shared by screen and PDF."""
import base64,json,mimetypes
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]  # 앱 루트 (backend/ 한 단계 위)
MANIFEST=ROOT/'frontend/company-logos/manifest.json'
def logo_record(report):
    return json.loads(MANIFEST.read_text(encoding='utf-8')).get(report['kind']+':'+report['card'].get('corp_code',''),{})
def attach_company_logo(data,report,embedded=False):
    rec=logo_record(report)
    if rec.get('status')!='verified':return data
    path=MANIFEST.parent/rec['file']
    uri='../company-logos/'+rec['file']
    if embedded:uri='data:'+ (mimetypes.guess_type(path.name)[0] or 'image/png')+';base64,'+base64.b64encode(path.read_bytes()).decode()
    data['meta']['company_logo_uri']=uri
    data['meta']['company_logo_source']=rec['page_url']
    data['meta']['company_logo_background']=rec.get('background','#ffffff')
    return data
