"""Amended filing source acquisition, with no network and no database."""
import io,json,zipfile
from urllib.parse import urlparse,parse_qs
from collection_v15 import Client,collect,make_plan

CO='00000001'

def test_new_collection_explicitly_requests_complete_annual_revision_list():
 plan=make_plan([CO],2024,as_of='20251025')
 req=next(r for r in plan['requests'] if r['endpoint']=='list.json')
 assert req['params']['last_reprt_at']=='N'
 assert req['params']['pblntf_detail_ty']=='A001'


def scenario(tmp_path,*,explicit_document=False,fetch_documents=True,unicode_title=False):
 names=['사업보고서 (2024.12)','[기재정정]사업보고서 (2024.12)','[첨부추가]사업보고서 (2024.12)',
        '사업보고서제출기한연장신고서 (2024.12)','반기보고서 (2025.06)','사업보고서 (2023.12)']
 if unicode_title:names[0]='사업보고서 (２０２４．１２)'
 receipts=[f'2025031800000{i}' for i in range(1,7)]
 rows=[{'corp_code':CO,'rcept_no':rc,'rcept_dt':'20250318','report_nm':name} for rc,name in zip(receipts,names)]
 requests=[{'endpoint':'list.json','params':{'corp_code':CO,'bgn_de':'20250101','end_de':'20251025','last_reprt_at':'N','pblntf_detail_ty':'A001','page_no':1,'page_count':100},'raw_path':f'list/{CO}_2024_page1.json','purpose':'Complete revision chain'}]
 if explicit_document:requests.insert(0,{'endpoint':'document.xml','params':{'rcept_no':receipts[0]},'raw_path':f'document/{receipts[0]}.zip','purpose':'Explicit original archive'})
 plan={'requests':requests,'target_fiscal_year':2024,'fetch_documents':fetch_documents}
 calls=[]
 def transport(url):
  parsed=urlparse(url);params=parse_qs(parsed.query);endpoint=parsed.path.rsplit('/',1)[-1]
  calls.append((endpoint,params.get('rcept_no',[None])[0]))
  if endpoint=='list.json':return json.dumps({'status':'000','page_no':1,'page_count':100,'total_count':len(rows),'total_page':1,'list':rows}).encode()
  receipt=params['rcept_no'][0];blob=io.BytesIO()
  with zipfile.ZipFile(blob,'w') as z:z.writestr(receipt+'.xml',b'<DOCUMENT>Test acquisition only</DOCUMENT>')
  return blob.getvalue()
 client=Client('test-only',max_requests=10,interval=0,transport=transport)
 result=collect(plan,tmp_path/'collection',client)
 return plan,calls,receipts,result,transport


def test_collect_original_corrected_and_attachment_archives_but_not_other_reports(tmp_path):
 _,calls,receipts,result,_=scenario(tmp_path)
 assert [rc for endpoint,rc in calls if endpoint=='document.xml']==receipts[:3]
 assert result['network_requests_in_this_run']==4
 for rc in receipts[:3]:assert (tmp_path/f'collection/raw/document/{rc}/{rc}.xml').is_file()


def test_explicit_source_and_discovered_revision_never_duplicate_document_request(tmp_path):
 _,calls,receipts,result,_=scenario(tmp_path,explicit_document=True)
 assert [rc for endpoint,rc in calls if endpoint=='document.xml'].count(receipts[0])==1
 assert result['network_requests_in_this_run']==4


def test_explicit_no_documents_mode_does_not_start_unrequested_archive_requests(tmp_path):
 _,calls,_,result,_=scenario(tmp_path,fetch_documents=False)
 assert calls==[('list.json',None)] and result['network_requests_in_this_run']==1


def test_resume_verifies_existing_revision_archives_without_refreshing_or_repeating_requests(tmp_path):
 plan,_,_,_,transport=scenario(tmp_path)
 def no_network(_):raise AssertionError('Resume must not refresh an immutable successful snapshot')
 client=Client('test-only',max_requests=10,interval=0,transport=no_network)
 result=collect(plan,tmp_path/'collection',client,resume=True)
 assert result['network_requests_in_this_run']==0


def test_fullwidth_unicode_annual_title_uses_same_classifier_as_revision_auditor(tmp_path):
 _,calls,receipts,_,_=scenario(tmp_path,unicode_title=True)
 assert receipts[0] in [rc for endpoint,rc in calls if endpoint=="document.xml"]
