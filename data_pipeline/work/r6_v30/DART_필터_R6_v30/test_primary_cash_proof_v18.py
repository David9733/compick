import copy,json,pathlib,re,tempfile,unittest
from primary_cash_proof_v18 import prove,extract_OFS_interest_policy,scan
BASE=pathlib.Path(__file__).resolve().parent/'data/sample49_raw'
REC={'00125725':'20250514000482','00128032':'20250328001724','00139083':'20250328001069','00144252':'20250320001552','00153861':'20250814003344','00486370':'20250320001322','00540571':'20250319000751','00763701':'20250616000276','01344336':'20250320001651'}
class Proof(unittest.TestCase):
 def call(self,code='00763701',transform=lambda x:x,fs_transform=lambda x:x):
  receipt=REC[code];source=(BASE/'document'/receipt/(receipt+'.xml')).read_text();fs=json.loads((BASE/'fs'/f'{code}_2024_OFS.json').read_text())
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d)/receipt/(receipt+'.xml');p.parent.mkdir();p.write_text(transform(source));return prove(p,fs_transform(fs),code,2024)
 def test_real_classification_requires_explicit_policy(self):
  for c in REC:
   if c=='00540571':continue
   with self.subTest(c=c):
    result=self.call(c);self.assertEqual(result['status'],'verified_all_three' if c in ['00128032','00144252'] else 'partial_or_unverified');self.assertTrue(result['raw_missing_preserved'])
    for period in result['periods'].values():self.assertEqual(period['residual'],0)
 def test_removed_financing_policy_cannot_verify_by_arithmetic(self):
  r=self.call('00128032',transform=lambda s:s.replace('당사는 이자의 지급을 재무활동현금흐름으로 분류하고 있습니다.','당사는 이자의 지급에 관한 분류를 별도로 명시하지 않습니다.'))
  self.assertEqual(r['status'],'partial_or_unverified')
  self.assertTrue(all(x['operating_interest_addback'] is None for x in r['periods'].values()))
 def test_consolidated_policy_cannot_substitute_OFS_policy(self):
  r=self.call('00128032',transform=lambda s:s.replace('당사는 이자의 지급을 재무활동현금흐름으로 분류하고 있습니다.','당사의 분류는 명시하지 않습니다.'))
  self.assertEqual(r['status'],'partial_or_unverified')
 def test_blank_tax_does_not_imply_unknown_interest_zero(self):
  r=self.call('00540571');self.assertEqual(r['status'],'partial_or_unverified');self.assertIsNone(r['periods']['2022']['operating_interest_addback'])
 def test_primary_observation_is_not_zeroed(self):
  r=self.call();self.assertEqual(r['periods']['2024']['operating_interest_addback'],187499998);self.assertEqual(r['periods']['2024']['raw_interest_paid_operating'],187499998)
 def test_blank_raw_stays_missing(self):
  r=self.call();self.assertIsNone(r['periods']['2023']['raw_interest_paid_operating']);self.assertIsNone(r['periods']['2023']['operating_interest_addback']);self.assertEqual(r['periods']['2023']['candidate_separately_disclosed_adjustment'],0)
 def test_wrong_company(self):self.assertEqual(self.call(transform=lambda s:s.replace('AREGCIK="00763701"','AREGCIK="00000000"'))['status'],'unverified')
 def test_wrong_receipt(self):
  def f(fs):
   for r in fs['list']:r['rcept_no']='20250101000000'
   return fs
  self.assertEqual(self.call(fs_transform=f)['reason'],'primary_api_metadata_mismatch')
 def test_wrong_year(self):
  def f(fs):
   for r in fs['list']:r['bsns_year']='2023'
   return fs
  self.assertEqual(self.call(fs_transform=f)['reason'],'primary_api_metadata_mismatch')
 def test_wrong_unit(self):self.assertEqual(self.call(transform=lambda s:s.replace('(단위 : 원)','(단위 : 백만원)'))['status'],'unverified')
 def test_wrong_context(self):self.assertEqual(self.call(transform=lambda s:s.replace('PFY2023dFY_','PFY2022dFY_'))['status'],'unverified')
 def test_consolidated_cannot_replace_separate(self):self.assertEqual(self.call(transform=lambda s:s.replace('SeparateMember','ConsolidatedMember'))['status'],'unverified')
 def test_misclassified_payment_name(self):self.assertEqual(self.call(transform=lambda s:s.replace('이자지급(영업)','이자지급(재무활동)'))['reason'],'combined_or_misnamed_interest_payment')
 def test_combined_tax_interest(self):self.assertEqual(self.call(transform=lambda s:s.replace('이자지급(영업)','이자와 법인세 지급(영업)'))['reason'],'combined_or_misnamed_interest_payment')
 def test_api_primary_conflict(self):
  def f(fs):
   for r in fs['list']:
    if r['account_id']=='ifrs-full_InterestPaidClassifiedAsOperatingActivities':r['frmtrm_amount']='42'
   return fs
  self.assertEqual(self.call(fs_transform=f)['periods']['2023']['status'],'primary_api_component_conflict')
 def test_changed_total_rejects(self):self.assertEqual(self.call(transform=lambda s:s.replace('29,071,369,636','29,071,369,637'))['status'],'unverified')
 def test_two_unknown_siblings_cancel_zero_rejected(self):
  def f(s):
   # Insert explicit top-level unclassified +100/-100 siblings into every CF
   # section; their net zero cannot establish known classification.
   injected=''
   for name,value in [('UnknownPlus','100'),('UnknownMinus','(100)')]:
    injected+='<TR><TE ENG="　'+name+'">'+name+'</TE>'
    for prefix,year in [('C',2024),('P',2023),('BP',2022)]:injected+='<TE ACODE="entity00763701_'+name+'" ACONTEXT="'+prefix+'FY'+str(year)+'dFY_ifrs-full_ConsolidatedAndSeparateFinancialStatementsAxis_ifrs-full_SeparateMember" ADECIMAL="0">'+value+'</TE>'
    injected+='</TR>'
   # Before the table's investing total, exactly after operating body.
   return re.sub(r'(<TR\b[^>]*>\s*<TE ENG="Cash flows from \(used in\) investing activities")',lambda m:injected+m[0],s)
  r=self.call(transform=f);self.assertEqual(r.get('reason'),'unrecognized_top_level_sibling')
 def test_extra_dimension_context_rejected(self):self.assertEqual(self.call(transform=lambda s:s.replace('SeparateMember"','SeparateMember_entity_ProductAxis_entity_ProductMember"'))['status'],'unverified')
 def test_scale_attribute_rejected(self):self.assertEqual(self.call(transform=lambda s:s.replace('ADECIMAL="0"','ADECIMAL="3"'))['reason'],'unsupported_numeric_sign_or_scale_attributes')
 def test_sign_attribute_rejected(self):self.assertEqual(self.call(transform=lambda s:s.replace('ADECIMAL="0"','ADECIMAL="0" ANEGATED="true"'))['reason'],'unsupported_numeric_sign_or_scale_attributes')
 def test_other_component_api_conflict_rejected(self):
  def f(fs):
   for r in fs['list']:
    if r['sj_div']=='CF' and r['account_id']=='ifrs-full_InterestReceivedClassifiedAsOperatingActivities':r['frmtrm_amount']='42'
   return fs
  self.assertEqual(self.call(fs_transform=f)['periods']['2023']['status'],'primary_api_component_conflict')
 def test_unknown_api_currency(self):
  def f(fs):
   for r in fs['list']:r['currency']='USD'
   return fs
  self.assertEqual(self.call(fs_transform=f)['reason'],'primary_api_metadata_mismatch')
 def test_subsidiary_policy_is_not_company_policy(self):
  r=self.call('00128032',transform=lambda s:s.replace('당사는 이자의 지급을 재무활동현금흐름으로 분류하고 있습니다.','종속회사는 이자의 지급을 재무활동현금흐름으로 분류하고 있습니다.'))
  self.assertEqual(r['status'],'partial_or_unverified')
 def test_policy_change_in_prior_report_blocks_comparative_zero(self):
  import csv
  root=pathlib.Path(__file__).resolve().parent/'data/sample49_raw'
  cc='00128032'
  with tempfile.TemporaryDirectory() as d:
   dest=pathlib.Path(d)
   for year in [2024,2023]:
    fs=json.loads((root/'fs'/f'{cc}_{year}_OFS.json').read_text());rec=fs['list'][0]['rcept_no'];p=dest/'document'/rec/(rec+'.xml');p.parent.mkdir(parents=True)
    body=(root/'document'/rec/(rec+'.xml')).read_text()
    if year==2023:body=body.replace('당사는 이자의 지급을 재무활동현금흐름으로 분류하고 있습니다.','당사는 이자의 지급을 영업활동현금흐름으로 분류하고 있습니다.')
    p.write_text(body);(dest/'fs').mkdir(exist_ok=True);(dest/'fs'/f'{cc}_{year}_OFS.json').write_text(json.dumps(fs))
   csvpath=dest/'cash.csv'
   with csvpath.open('w') as stream:
    writer=csv.DictWriter(stream,fieldnames=['corp_code','financial_receipt','all_three_year_operating_interest_basis_verified']);writer.writeheader();writer.writerow({'corp_code':cc,'financial_receipt':REC[cc],'all_three_year_operating_interest_basis_verified':'False'})
   out=scan(dest,csvpath,dest/'out.json')[0]
   self.assertEqual(out['status'],'partial_or_unverified');self.assertIsNone(out['periods']['2023']['operating_interest_addback']);self.assertEqual(out['periods']['2023']['status'],'policy_continuity_unverified')
 def test_materialized_false_ready_regression_corpus(self):
  import hashlib
  base=pathlib.Path(__file__).parent/'adversarial_corpus'
  manifest=json.loads((base/'manifest.json').read_text())
  self.assertGreaterEqual(len(manifest['cases']),6)
  for case in manifest['cases']:
   with self.subTest(case=case['case_id']):
    source=base/case['xml_file'];api=base/case['api_file']
    self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),case['fixture_xml_sha256'])
    self.assertEqual(hashlib.sha256(api.read_bytes()).hexdigest(),case['fixture_api_sha256'])
    result=prove(source,json.loads(api.read_text()),case['corp_code'],case['fiscal_year'])
    if case.get('expected_conflict_reason'):
     self.assertTrue(result.get('reason')==case['expected_conflict_reason'] or result.get('periods',{}).get('2024',{}).get('status')==case['expected_conflict_reason'])
    for period in case['expected_blocked_periods']:
     state=result.get('periods',{}).get(period,{})
     # A future regression promoting arithmetic-only zero to READY must fail.
     self.assertFalse(state.get('verified',False))
     self.assertIsNone(state.get('operating_interest_addback'))
    self.assertNotEqual(result['status'],'verified_all_three')
 def test_scan_unknown_year_has_no_recovery(self):
  import csv
  with tempfile.TemporaryDirectory() as d:
   out=pathlib.Path(d)/'out.json';csvpath=pathlib.Path(d)/'cash.csv'
   rec=REC['00128032']
   with csvpath.open('w') as stream:
    writer=csv.DictWriter(stream,fieldnames=['corp_code','financial_receipt','all_three_year_operating_interest_basis_verified']);writer.writeheader();writer.writerow({'corp_code':'00128032','financial_receipt':rec,'all_three_year_operating_interest_basis_verified':'False'})
   root=pathlib.Path(__file__).resolve().parent/'data/sample49_raw'
   result=scan(root,csvpath,out,fiscal_year=2025)
   self.assertEqual(result[0]['status'],'source_unavailable')
 def test_separate_current_policy_change_paragraph_blocks(self):
  note='<P>당기부터 이자지급의 분류방법을 변경하였습니다.</P>'
  r=self.call('00128032',transform=lambda s:s.replace('당사는 이자의 지급을 재무활동현금흐름으로 분류하고 있습니다.</P>','당사는 이자의 지급을 재무활동현금흐름으로 분류하고 있습니다.</P>'+note))
  self.assertEqual(r['status'],'partial_or_unverified')
  self.assertTrue(all(not state['verified'] and state['operating_interest_addback'] is None for state in r['periods'].values()))
 def test_separate_past_operating_policy_blocks(self):
  note='<P>이자지급의 현금흐름 분류는 전기에는 영업이었습니다.</P>'
  r=self.call('00128032',transform=lambda s:s.replace('당사는 이자의 지급을 재무활동현금흐름으로 분류하고 있습니다.</P>','당사는 이자의 지급을 재무활동현금흐름으로 분류하고 있습니다.</P>'+note))
  self.assertEqual(r['status'],'partial_or_unverified')
 def test_future_unapplied_IFRS18_does_not_change_current_policy(self):
  note='<P>미적용 기준서 IFRS18에 따라 2027년부터 이자지급 현금흐름 분류방법이 변경될 예정이며 조기적용하지 않았습니다.</P>'
  r=self.call('00128032',transform=lambda s:s.replace('당사는 이자의 지급을 재무활동현금흐름으로 분류하고 있습니다.</P>','당사는 이자의 지급을 재무활동현금흐름으로 분류하고 있습니다.</P>'+note))
  self.assertEqual(r['status'],'verified_all_three')
 def test_api_OCF_conflict_has_exact_affected_period(self):
  def f(fs):
   for row in fs['list']:
    if row['sj_div']=='CF' and row['account_id']=='ifrs-full_CashFlowsFromUsedInOperatingActivities':row['thstrm_amount']='42'
   return fs
  result=self.call(fs_transform=f)
  self.assertEqual(result['reason'],'primary_api_operating_total_conflict')
  self.assertEqual(result['conflicting_periods'],['2024'])
  self.assertEqual(result['operating_total_conflicts'][0]['primary_amount_KRW'],63477449719)
  self.assertEqual(result['operating_total_conflicts'][0]['api_amount_KRW'],42)
 def test_review_all_checks_previously_complete_companies(self):
  import csv
  root=pathlib.Path(__file__).resolve().parent/'data/sample49_raw'
  with tempfile.TemporaryDirectory() as d:
   path=pathlib.Path(d)/'cash.csv'
   with path.open('w') as stream:
    writer=csv.DictWriter(stream,fieldnames=['corp_code','financial_receipt','all_three_year_operating_interest_basis_verified']);writer.writeheader();writer.writerow({'corp_code':'00763701','financial_receipt':REC['00763701'],'all_three_year_operating_interest_basis_verified':'True'})
   self.assertEqual(scan(root,path,pathlib.Path(d)/'skipped.json'),[])
   result=scan(root,path,pathlib.Path(d)/'all.json',review_all=True)
   self.assertEqual(len(result),1);self.assertEqual(result[0]['corp_code'],'00763701')
 def test_incomplete_document_not_accepted(self):self.assertEqual(self.call(transform=lambda s:s[:s.find('<DOCUMENT-NAME')])['status'],'unverified')
if __name__=='__main__':unittest.main()
