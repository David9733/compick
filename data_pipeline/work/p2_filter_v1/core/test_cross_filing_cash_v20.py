import copy,hashlib,json,re,shutil,sys
from pathlib import Path
import pytest
BASE=Path(__file__).resolve().parent;ROOT=BASE
sys.path.insert(0,str(BASE));sys.path.insert(0,str(BASE/'filter'))
import cross_filing_cash_v20 as c
RAW=BASE/'data/sample49_raw'
RECORDS=json.loads((BASE/'verification/history_v19/filter_candidates_v19_baseline.json').read_text())
SUP=BASE/'supplemental_v20/cash'

def case(tmp_path):
 manifest=json.loads((SUP/'manifest.json').read_text());entry=next(r for r in manifest['reports'] if r['corp_code']=='00763701');manifest['reports']=[entry]
 for kind in ['main','cf','bs','notes']:
  source=SUP/entry[kind]['file'];dest=tmp_path/entry[kind]['file'];dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,dest);shutil.copy2(source.with_suffix('.request.json'),dest.with_suffix('.request.json'))
 (tmp_path/'manifest.json').write_text(json.dumps(manifest));return manifest,copy.deepcopy(RECORDS)

def mutate(tmp,manifest,kind,fn,rebind=True):
 spec=manifest['reports'][0][kind];p=tmp/spec['file'];p.write_text(fn(p.read_text()))
 if rebind:
  spec['sha256']=c.sha(p.read_bytes());r=json.loads(p.with_suffix('.request.json').read_text());r['sha256']=spec['sha256'];p.with_suffix('.request.json').write_text(json.dumps(r))
 (tmp/'manifest.json').write_text(json.dumps(manifest))

def literal_change(s,value):
 rr=[r for r in re.findall(r'<TR\b[^>]*>[\s\S]*?</TR>',s,re.I) if '이자지급(영업)' in r];assert len(rr)==1
 row=rr[0];new,count=re.subn(r'(<TD\b[^>]*>)\s*0\s*(</TD>)(?=\s*</TR>)',lambda m:m[1]+value+m[2],row,flags=re.I);assert count==1
 return s.replace(row,new)

def reasons(out):
 return '|'.join([r.get('reason','')+'|'+ '|'.join(p.get('reason','') for p in r.get('periods',[])) for r in out['report_reviews']])

def test_actual_sources_yield_three_candidates_without_mutation():
 before=json.dumps(RECORDS,sort_keys=True)
 o=c.propose(RAW,RECORDS,SUP);assert len(o['candidate_changes'])==3
 vals={r['field']:r['proposed_value'] for r in o['candidate_changes']}
 assert vals['operating_interest_adjustment_2023']==0
 assert vals['ocf_preinterest_2023_krw']==29071369636
 assert abs(vals['ocf_asset_ratio_preinterest_2023']-0.08412853234904928)<1e-15
 proof=o['candidate_changes'][0]['proof'];assert proof['original_observed_CF_rows_verified']==33;assert len(proof['explicit_aliases_review_required'])==4
 assert proof['old_interest_literal']=='' and proof['observed_new_interest_literal']=='0'
 assert json.dumps(RECORDS,sort_keys=True)==before
 assert not o['source_readiness_approved'] and not o['database_creation_allowed']

@pytest.mark.parametrize('value,why',[('', 'new_operating_interest_blank_or_wrong_sign'),('1','new_operating_interest_blank_or_wrong_sign'),('(1)','new_CF_identity_does_not_reconcile'),('-','new_operating_interest_blank_or_wrong_sign')])
def test_blank_dash_positive_and_unreconciled_literal_are_not_zero(tmp_path,value,why):
 m,r=case(tmp_path);mutate(tmp_path,m,'cf',lambda s:literal_change(s,value));o=c.propose(RAW,r,tmp_path)
 assert not o['candidate_changes'];assert why in reasons(o)

def test_hash_mismatch_blocks_even_a_true_zero(tmp_path):
 m,r=case(tmp_path);mutate(tmp_path,m,'cf',lambda s:s+'\n ',False);o=c.propose(RAW,r,tmp_path)
 assert not o['candidate_changes'];assert 'supplement_cf_hash_mismatch' in reasons(o)

@pytest.mark.parametrize('mutation',['method','final_origin'])
def test_actual_HTTP_method_and_final_origin_bound(tmp_path,mutation):
 m,r=case(tmp_path);p=tmp_path/m['reports'][0]['cf']['file'];req=p.with_suffix('.request.json');d=json.loads(req.read_text())
 if mutation=='method':d['request']['method']='POST'
 else:d['final_url']='https://example.invalid/wrong-source'
 req.write_text(json.dumps(d));o=c.propose(RAW,r,tmp_path)
 assert not o['candidate_changes'];assert 'supplement_actual_HTTP_method_or_final_origin_mismatch' in reasons(o)

def test_company_binding_replayed_not_manifest_only(tmp_path):
 m,r=case(tmp_path);mutate(tmp_path,m,'main',lambda s:s.replace("openCorpInfoNew('00763701'","openCorpInfoNew('00125725'"));o=c.propose(RAW,r,tmp_path)
 assert not o['candidate_changes'];assert 'supplement_main_company_mismatch' in reasons(o)

def test_explicit_withdrawal_banner_blocks(tmp_path):
 m,r=case(tmp_path)
 def f(s):
  # DART's script templates also contain a literal <body>; append outside all
  # scripts so the mutation is an actual visible banner, not template text.
  return s+'<div>본 보고서는 철회되었습니다</div>'
 mutate(tmp_path,m,'main',f);o=c.propose(RAW,r,tmp_path)
 assert not o['candidate_changes'];assert 'supplement_main_explicit_withdrawal_banner' in reasons(o)

def test_script_template_withdrawal_text_is_not_actual_banner(tmp_path):
 m,r=case(tmp_path);mutate(tmp_path,m,'main',lambda s:s+'<script>var template="본 보고서는 철회되었습니다";</script>');o=c.propose(RAW,r,tmp_path)
 assert len(o['candidate_changes'])==3

def test_later_family_body_blocks_old_supplement(tmp_path):
 m,r=case(tmp_path)
 def f(s):return re.sub(r'(<select\b[^>]*id="family"[^>]*>)',lambda x:x[1]+'<option value="rcpNo=20261025000001">2026.10.25 [기재정정]사업보고서</option>',s,count=1)
 mutate(tmp_path,m,'main',f);o=c.propose(RAW,r,tmp_path);assert not o['candidate_changes'];assert 'supplement_not_latest_asof_family_body' in reasons(o)

@pytest.mark.parametrize('kind',['cf','bs'])
def test_KRW_thousand_unit_is_not_silently_KRW(tmp_path,kind):
 m,r=case(tmp_path);mutate(tmp_path,m,kind,lambda s:s.replace('단위 : 원','단위 : 천원',1));o=c.propose(RAW,r,tmp_path)
 assert not o['candidate_changes'];assert 'scope_or_KRW' in reasons(o)

@pytest.mark.parametrize('kind',['cf','bs'])
def test_ordered_year_headers_not_just_year_membership(tmp_path,kind):
 m,r=case(tmp_path)
 def f(s):
  # Change the printed annual headings while retaining every numeric data cell.
  head,sep,tail=s.partition("<TABLE border='1'");assert sep
  head=head.replace('2024.','2099.').replace('2023.','2024.').replace('2099.','2023.')
  return head+sep+tail
 mutate(tmp_path,m,kind,f);o=c.propose(RAW,r,tmp_path);assert not o['candidate_changes'];assert 'ordered_annual_header' in reasons(o)

@pytest.mark.parametrize('kind',['cf','bs'])
def test_numeric_column_term_header_order(tmp_path,kind):
 m,r=case(tmp_path)
 def f(s):
  a=re.search(r'<THEAD>[\s\S]*?</THEAD>',s,re.I);assert a
  changed=re.sub(r'제\s*25\s*기','제99기',a[0]);changed=re.sub(r'제\s*24\s*기','제25기',changed);changed=changed.replace('제99기','제24기')
  return s.replace(a[0],changed,1)
 mutate(tmp_path,m,kind,f);o=c.propose(RAW,r,tmp_path);assert not o['candidate_changes'];assert 'numeric_column_header_order' in reasons(o)

def test_scope_title_not_invented_from_filename(tmp_path):
 m,r=case(tmp_path);m['reports'][0]['cf']['node']['text']='2-4. 연결 현금흐름표';(tmp_path/'manifest.json').write_text(json.dumps(m));o=c.propose(RAW,r,tmp_path)
 assert not o['candidate_changes'];assert 'supplement_node_not_in_bound_main' in reasons(o)

def test_manifest_declared_scope_cannot_conflict_with_physical_source(tmp_path):
 m,r=case(tmp_path);m['reports'][0]['fs_div']='CFS';(tmp_path/'manifest.json').write_text(json.dumps(m));o=c.propose(RAW,r,tmp_path)
 assert not o['candidate_changes'];assert 'supplement_report_year_scope_or_cutoff' in reasons(o)

def test_duplicate_interest_row_blocks(tmp_path):
 m,r=case(tmp_path)
 def f(s):
  rows=[x for x in re.findall(r'<TR\b[^>]*>[\s\S]*?</TR>',s,re.I) if '이자지급(영업)' in x];assert len(rows)==1
  return s.replace(rows[0],rows[0]+rows[0])
 mutate(tmp_path,m,'cf',f);o=c.propose(RAW,r,tmp_path);assert not o['candidate_changes'];assert 'new_unique_explicit_operating_interest_required' in reasons(o)

def test_identity_without_explicit_interest_row_is_not_enough(tmp_path):
 m,r=case(tmp_path)
 def f(s):
  rows=[x for x in re.findall(r'<TR\b[^>]*>[\s\S]*?</TR>',s,re.I) if '이자지급(영업)' in x];assert len(rows)==1
  return s.replace(rows[0],'')
 mutate(tmp_path,m,'cf',f);o=c.propose(RAW,r,tmp_path);assert not o['candidate_changes'];assert 'new_unique_explicit_operating_interest_required' in reasons(o)

def test_canonical_ready_average_is_recomputed_from_raw(tmp_path):
 m,r=case(tmp_path);t=next(x for x in r if x['corp_code']=='00763701');t['derived_cash']['average_assets_2023_krw']['value']+=1;o=c.propose(RAW,r,tmp_path)
 assert not o['candidate_changes'];assert 'canonical_mean_assets_not_fresh_original_BS_average' in reasons(o)

def test_canonical_ready_OCF_must_match_fresh_bound_CF(tmp_path):
 m,r=case(tmp_path);t=next(x for x in r if x['corp_code']=='00763701');t['derived_cash']['ocf_2023_krw']['value']+=1;o=c.propose(RAW,r,tmp_path)
 assert not o['candidate_changes'];assert 'canonical_OCF_not_verified_same_period' in reasons(o)

def test_actual_wrong_CFS_2023_interest_is_different():
 raw=(BASE/'supplemental_v20/cash_counterexamples/20260319001380/23.html').read_text();assert '41,634,570' in raw
 right=(SUP/'00763701/20260319001380/68.html').read_text();assert '이자지급(영업)' in right
 # Separate and consolidated observations are never merged.
 assert not re.fullmatch(r'4-\d+\.\s*현금흐름표','2-4. 연결 현금흐름표')
