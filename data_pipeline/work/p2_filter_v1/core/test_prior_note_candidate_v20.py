import copy,json,re,tempfile,shutil,unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent/'filter'))
import prior_note_candidate_v20 as m
class GuardTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.raw=m.PKG/'data/sample49_raw';cls.pub=m.PKG/'supplemental_v20/debt';cls.a=m.load_source(cls.raw,'00125725',2024);cls.b=m.load_source(cls.raw,'00125725',2023)
 def test_actual_candidate_and_raw_dash_preserved(self):
  p=m.inspect(self.raw,self.pub,'00125725');self.assertEqual(p['value'],0);self.assertEqual(p['explicit_target_note_proof']['gross_debt_cell']['text'],'-');self.assertFalse(p['eligible_for_promotion']);self.assertEqual(p['period_comparison']['compared_concepts'],35)
 def test_all_three_prior_periods_required(self):
  b=copy.deepcopy(self.b);b['source']=b['source'].replace('1,320,007,538','1,320,007,539',1)
  with self.assertRaisesRegex(ValueError,'all_periods_binding'):m.bs_period(b,2022)
 def test_untyped_period_header_mismatch(self):
  b=copy.deepcopy(self.b);start=b['source'].find('ACLASS="{XBRL}BS_S"');end=b['source'].find('</TABLE-GROUP>',start);b['source']=b['source'][:start]+b['source'][start:end].replace('2022.12.31 현재','2021.12.31 현재',1)+b['source'][end:]
  with self.assertRaisesRegex(ValueError,'header_years'):m.bs_period(b,2022)
 def test_untyped_label_not_matched_by_values_only(self):
  b=copy.deepcopy(self.b);start=b['source'].find('ACLASS="{XBRL}BS_S"');end=b['source'].find('</TABLE-GROUP>',start);b['source']=b['source'][:start]+b['source'][start:end].replace('유동재고자산','다른자산',1)+b['source'][end:]
  with self.assertRaisesRegex(ValueError,'all_periods_binding'):m.bs_period(b,2022)
 def test_typed_OFS_context_change(self):
  b=copy.deepcopy(self.a);start=b['source'].find('ACLASS="{XBRL}BS_S"');end=b['source'].find('</TABLE-GROUP>',start);b['source']=b['source'][:start]+b['source'][start:end].replace('BPFY2022eFY_ifrs-full_ConsolidatedAndSeparateFinancialStatementsAxis_ifrs-full_SeparateMember','BPFY2022eFY_ifrs-full_ConsolidatedAndSeparateFinancialStatementsAxis_ifrs-full_ConsolidatedMember',1)+b['source'][end:]
  with self.assertRaisesRegex(ValueError,'OFS_extra_dimension'):m.bs_period(b,2022)
 def test_explicit_no_restatement_claim_required(self):
  b=copy.deepcopy(self.a);b['source']=b['source'].replace('1. 재무제표 재작성','1. 재무제표 다른사항',1)
  with self.assertRaisesRegex(ValueError,'no_restatement_claim'):m.no_restatement_claim(b)
 def test_public_receipt_hash_tamper(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);receipt=self.b['source_receipt']
   for suffix in ['.html','.request.json']:shutil.copy2(self.pub/(receipt+suffix),p/(receipt+suffix))
   f=p/(receipt+'.request.json');d=json.loads(f.read_text());d['sha256']='0'*64;f.write_text(json.dumps(d))
   with self.assertRaisesRegex(ValueError,'family_request_hash'):m.family_check(p,'00125725',receipt)
 def test_request_scope_tamper(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);(p/'fs').mkdir();name='00125725_2023_OFS'
   for suffix in ['.json','.request.json']:shutil.copy2(self.raw/'fs'/(name+suffix),p/'fs'/(name+suffix))
   f=p/'fs'/(name+'.request.json');d=json.loads(f.read_text());d['request']['params']['fs_div']='CFS';f.write_text(json.dumps(d))
   with self.assertRaisesRegex(ValueError,'request_scope_or_hash'):m.request_check(p,'00125725',2023)
 def test_raw_cell_changes_are_period_conflict(self):
  a=copy.deepcopy(self.a);groups=re.findall(r'<TABLE-GROUP\b[^>]*ACLASS="\{XBRL\}BS_S"[^>]*>[\s\S]*?</TABLE-GROUP>',a['source']);g=m.ET.fromstring(groups[0])
  target=next(x for x in g.iter() if x.get('ACODE')=='ifrs-full_Assets' and x.get('ACONTEXT','').startswith('BPFY2022'))
  target.text=str(m.number(''.join(target.itertext()))+1);a['source']=a['source'].replace(groups[0],m.ET.tostring(g,encoding='unicode'))
  p=m.compare_period(a,self.b,2022);self.assertEqual(p['status'],'HOLD');self.assertEqual(p['numeric_changes'][0]['concept'],'ifrs-full_Assets')
 def test_contradictory_positive_restatement_disclosure(self):
  a=copy.deepcopy(self.a);a['source']+='<P>전기오류를 수정하여 재무제표를 재작성하였습니다.</P>'
  with self.assertRaisesRegex(ValueError,'conflicting_positive_restatement'):m.no_restatement_claim(a)
 def test_historical_correction_claim_not_current(self):
  a=copy.deepcopy(self.a);claim=next(x[0] for x in re.finditer(r'<P\b[^>]*>([\s\S]*?)</P>',a['source']) if '1.재무제표재작성해당사항없습니다.' in m.norm(m.clean(x[1])))
  a['source']=a['source'].replace(claim,'<CORRECTION>'+claim+'</CORRECTION>',1)
  with self.assertRaisesRegex(ValueError,'no_restatement_claim'):m.no_restatement_claim(a)
 def test_other_section_claim_not_financial_matters(self):
  a=copy.deepcopy(self.a);a['source']=a['source'].replace('AASSOCNOTE="D-0-3-8-0"','AASSOCNOTE="D-0-3-9-0"',1)
  with self.assertRaisesRegex(ValueError,'current_financial_matters_section'):m.no_restatement_claim(a)
 def test_explicit_withdrawal_banner_even_with_new_hash(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);receipt=self.b['source_receipt']
   for suffix in ['.html','.request.json']:shutil.copy2(self.pub/(receipt+suffix),p/(receipt+suffix))
   h=p/(receipt+'.html');h.write_text(h.read_text()+'<div class="warning">본 보고서는 철회되었습니다.</div>');f=p/(receipt+'.request.json');d=json.loads(f.read_text());d['sha256']=m.sha(h.read_bytes());f.write_text(json.dumps(d))
   with self.assertRaisesRegex(ValueError,'explicit_withdrawal_notice'):m.family_check(p,'00125725',receipt)
 def test_unrelated_topic_not_applicable_is_not_restatement_claim(self):
  a=copy.deepcopy(self.a);claim=next(x[0] for x in re.finditer(r'<P\b[^>]*>([\s\S]*?)</P>',a['source']) if '1.재무제표재작성해당사항없습니다.' in m.norm(m.clean(x[1])))
  a['source']=a['source'].replace(claim,'<P>1.재무제표재작성</P><P>2.합병에관한사항</P><P>해당사항없습니다.</P>',1)
  with self.assertRaisesRegex(ValueError,'no_restatement_claim'):m.no_restatement_claim(a)
if __name__=='__main__':unittest.main(verbosity=2)
