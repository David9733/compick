"""Portable actual49 admission tests plus specific stale/tamper regressions."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest
import uuid

import employee_admission_v19 as admission
import employee_header_grid_v19 as producer

HERE = Path(__file__).resolve().parent
BUNDLE = HERE if (HERE/'data/sample49_raw').exists() else HERE/'admission_bundle'
RAW = BUNDLE/'data/sample49_raw'
MANIFEST = BUNDLE/'employee_review_manifest_v19.json'


class AdmissionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = producer.read_json(BUNDLE/'baseline49.json')
        cls.manifest = producer.read_json(MANIFEST)
        cls.result = admission.apply(RAW, cls.records, MANIFEST)
        cls.fresh_scan = producer.scan(RAW, cls.records)
        cls.before = {r['corp_code']:r for r in cls.records}
        cls.after = {r['corp_code']:r for r in cls.result['records']}

    def mutated_manifest(self, transform):
        payload = copy.deepcopy(self.manifest); transform(payload)
        path = BUNDLE/('mutation_'+uuid.uuid4().hex+'.json')
        path.write_text(json.dumps(payload,ensure_ascii=False)); self.addCleanup(path.unlink)
        return path

    def rejects(self, transform, expected, records=None):
        result = admission.apply(RAW, records or self.records, self.mutated_manifest(transform))
        self.assertEqual('BLOCK',result['report']['admission_gate'])
        self.assertEqual(0,result['report']['promotion_count'])
        self.assertIn(expected,{i['code'] for i in result['report']['integrity_issues']})
        self.assertEqual('BLOCK',result['report']['database_gate'])
        return result

    def test_actual13_direct_admissions_only_and_DB_block(self):
        report=self.result['report']; self.assertEqual('PASS_REVIEW_BOUND_DIRECT_COUNTS_ONLY',report['admission_gate'])
        self.assertEqual(13,report['promotion_count']); self.assertEqual([],report['integrity_issues'])
        expected={(e['corp_code'],e['field']):e['value'] for e in self.manifest['candidate_proofs']}
        got={(e['corp_code'],e['field']):e['value'] for e in report['promotions']}
        self.assertEqual(expected,got); self.assertFalse(report['whole_pipeline_completeness_claimed'])
        self.assertEqual('BLOCK',report['database_gate']); self.assertFalse(report['database_created'])

    def test_explicit_zero_promoted_from_literal_not_missing(self):
        c=self.after['00359580']['employee']['emp_contract']
        self.assertEqual(0,c['value']); self.assertEqual('0',c['provenance']['observation']['raw'])
        self.assertEqual('explicit_numeric_zero',c['provenance']['observation']['kind'])

    def test_ten_original_dash_contracts_never_filled(self):
        for code in ['00125725','00158963','00264671','00365758','00407285','00447487','00492894','00540571','00543107','01505186']:
            self.assertIsNone(self.after[code]['employee']['emp_contract']['value'],code)

    def test_actual_Remed_general_joiner_leaver_note_holds_all_three_counts(self):
        q=next(q for q in self.result['report']['quality'] if q['corp_code']=='01275665')
        self.assertIn('중도 입ㆍ퇴사자',' '.join(q['notes']))
        self.assertTrue(any(i['code']=='point_in_time_population_scope_unresolved' for i in q['holds']))
        self.assertEqual(set(admission.COUNT_FIELDS),set(q['held_fields']))
        for field,raw_value in [('emp_regular',94),('emp_contract',7),('emp_total',104)]:
            self.assertIsNone(self.after['01275665']['employee'][field]['value'])
            self.assertEqual('conflict',self.after['01275665']['employee'][field]['status'])
            self.assertEqual(raw_value,q['observations'][field][0]['value'])
        self.assertEqual(94,self.after['01275665']['employee']['emp_regular']['provenance']['original_cell']['value'])
        self.assertEqual(104,self.after['01275665']['employee']['emp_total']['provenance']['original_cell']['value'])

    def test_actual_Icomponent_salary_only_leavers_do_not_hold_snapshot_count(self):
        q=next(q for q in self.result['report']['quality'] if q['corp_code']=='00407285')
        self.assertIn('퇴사자',' '.join(q['notes']))
        self.assertFalse(any(i['code']=='point_in_time_population_scope_unresolved' for i in q['holds']))
        self.assertEqual(123,self.after['00407285']['employee']['emp_total']['value'])
        self.assertEqual(123,self.after['00407285']['employee']['emp_regular']['value'])

    def test_actual_Noul_unlocalized_relation_holds_three_counts(self):
        q=next(q for q in self.result['report']['quality'] if q['corp_code']=='01494118')
        self.assertEqual(set(admission.COUNT_FIELDS),set(q['held_fields']))
        for field in admission.COUNT_FIELDS:self.assertIsNone(self.after['01494118']['employee'][field]['value'])
        self.assertEqual(151,self.after['01494118']['employee']['emp_total']['provenance']['original_cell']['value'])
        self.assertEqual(23,self.after['01494118']['employee']['emp_contract']['provenance']['original_cell']['value'])

    def test_existing_conflicts_salary_tenure_and_nonemployee_data_unchanged(self):
        for old,new in zip(self.records,self.result['records']):
            self.assertEqual({k:v for k,v in old.items() if k!='employee'}, {k:v for k,v in new.items() if k!='employee'})
            for field,cell in old['employee'].items():
                if cell['status'] in {'conflict','quarantined'} or field in {'salary_disclosed','tenure_disclosed'}:
                    self.assertEqual(cell,new['employee'][field])

    def test_review_unsupported_layout_explicit_not_approval(self):
        self.assertEqual([{'corp_code':'00152729','code':'employee_leading_scope_anchor_unsupported','detail':''}],self.result['report']['quality_unsupported'])
        q=next(q for q in self.result['report']['quality'] if q['corp_code']=='00152729')
        self.assertFalse(q['classification_derivatives_allowed'])

    def test_scope_note_fragment_coordinates_preserve_ambiguous_prefix(self):
        q=next(q for q in self.result['report']['quality'] if q['corp_code']=='01275665')
        text=(RAW/q['source_binding']['xml_path']).read_bytes().decode('utf-8-sig')
        evidence=next(e for e in q['note_source_evidence'] if '중도' in e['retained_employee_note'])
        fragment=text[evidence['source_char_start']:evidence['source_char_end']]
        self.assertEqual(evidence['source_fragment_sha256'],producer.sha(fragment.encode()))
        self.assertNotIn('미등기임원보수현황',producer.norm(evidence['retained_employee_note']))
        self.assertEqual('TABLE',evidence['block_kind'])
        self.assertIn('주) 상기 내용',evidence['physical_block_text'])

    def test_pinned_manifest_is_portable_relative_paths_only(self):
        for path in [self.manifest['raw_relative_path'],self.manifest['producer']['path'],self.manifest['expected_universe']['path'],self.manifest['independent_review']['path'],self.manifest['independent_source_inventory']['path']]:
            self.assertFalse(Path(path).is_absolute()); self.assertNotIn('..',Path(path).parts)
        serialized=json.dumps(self.manifest,ensure_ascii=False)
        self.assertNotIn('/Users/',serialized); self.assertNotIn('work/v18',serialized)

    def test_proof_and_output_roundtrip_stable(self):
        self.assertEqual(self.result,json.loads(json.dumps(self.result,ensure_ascii=False)))

    def test_true_completed_flag_cannot_override_bad_proof(self):
        self.rejects(lambda m:(m.update(independent_review_completed=True),m['candidate_proofs'][0].update(candidate_sha256='0'*64)),
                     'employee_candidate_proof_SHA_or_declared_evidence_mismatch')

    def test_producer_SHA_tamper_has_specific_error(self):
        self.rejects(lambda m:m['producer'].update(sha256='0'*64),'employee_producer_code_SHA_mismatch')

    def test_admission_code_SHA_tamper_has_specific_error(self):
        self.rejects(lambda m:m.update(admission_code_sha256='0'*64),'employee_admission_code_SHA_mismatch')

    def test_independent_review_SHA_tamper_has_specific_error(self):
        self.rejects(lambda m:m['independent_review'].update(sha256='0'*64),'independent_review_artifact_SHA_mismatch')

    def test_review_inventory_SHA_tamper_has_specific_error(self):
        self.rejects(lambda m:m['independent_source_inventory'].update(sha256='0'*64),'independent_source_inventory_SHA_mismatch')

    def test_universe_SHA_tamper_has_specific_error(self):
        self.rejects(lambda m:m['expected_universe'].update(sha256='0'*64),'expected_universe_SHA_mismatch')

    def test_source_manifest_SHA_tamper_has_specific_error(self):
        self.rejects(lambda m:m['source_manifest'].update(sha256='0'*64),'employee_source_manifest_SHA_mismatch')

    def test_source_manifest_filecount_tamper_has_specific_error(self):
        self.rejects(lambda m:m['source_manifest'].update(file_count=1079),'employee_source_manifest_SHA_mismatch')

    def test_baseline_reason_tamper_has_specific_error(self):
        records=copy.deepcopy(self.records);records[0]['employee']['salary_disclosed']['reason']='forged reason'
        self.rejects(lambda m:None,'employee_baseline_semantic_SHA_mismatch',records)

    def test_declared_candidate_value_tamper_has_specific_error(self):
        self.rejects(lambda m:m['candidate_proofs'][0].update(value=0),'employee_candidate_proof_SHA_or_declared_evidence_mismatch')

    def test_declared_company_proof_tamper_has_specific_error(self):
        self.rejects(lambda m:m['candidate_proofs'][0].update(company_proof_sha256='0'*64),'employee_candidate_proof_SHA_or_declared_evidence_mismatch')

    def test_declared_source_fragment_tamper_has_specific_error(self):
        self.rejects(lambda m:m['candidate_proofs'][0].update(source_cell_sha256='0'*64),'employee_candidate_proof_SHA_or_declared_evidence_mismatch')

    def test_declared_quality_errorreason_tamper_has_specific_error(self):
        forged=copy.deepcopy(self.fresh_scan['proofs']);next(p for p in forged if p['corp_code']=='01494118')['reason']='ready_no_error'
        self.rejects(lambda m:m.update(all_company_quality_proofs_sha256=admission.digest(forged)),
                     'employee_quality_proof_SHA_or_errorreason_mismatch')

    def test_declared_candidate_extra_source_claim_not_ignored(self):
        self.rejects(lambda m:m['candidate_proofs'][0].update(reason='source_zero_not_really_proven'),
                     'employee_candidate_proof_SHA_or_declared_evidence_mismatch')

    def test_candidate_removed_from_approved_set_rejected(self):
        self.rejects(lambda m:m['candidate_proofs'].pop(),'employee_candidate_proof_SHA_or_declared_evidence_mismatch')

    def test_absolute_review_path_rejected(self):
        self.rejects(lambda m:m['independent_review'].update(path='/tmp/fake.json'),'nonportable_or_escaping_review_path')

    def test_path_escape_rejected(self):
        self.rejects(lambda m:m['producer'].update(path='../employee_header_grid_v19.py'),'nonportable_or_escaping_review_path')

    def test_raw_relative_path_must_match_explicit_raw_argument(self):
        self.rejects(lambda m:m.update(raw_relative_path='data/different'),'employee_manifest_raw_path_mismatch')

    def test_manifest_scope_cannot_be_CFS_or_2025(self):
        self.rejects(lambda m:m['scope'].update(fs_div='CFS'),'employee_admission_manifest_scope_mismatch')
        self.rejects(lambda m:m['scope'].update(fiscal_year=2025),'employee_admission_manifest_scope_mismatch')

    def test_company_deletion_cannot_remove_missingness(self):
        result=admission.apply(RAW,self.records[:-1],MANIFEST)
        self.assertEqual('BLOCK',result['report']['admission_gate'])
        self.assertEqual('employee_review_manifest_panel_not_authorized',result['report']['integrity_issues'][0]['code'])
        self.assertEqual(self.records[:-1],result['records'])

    def test_same_count_different_company_is_not_fixed_universe(self):
        records=copy.deepcopy(self.records); records[0]['corp_code']='99999999'
        result=admission.apply(RAW,records,MANIFEST)
        self.assertEqual('employee_review_manifest_panel_not_authorized',result['report']['integrity_issues'][0]['code'])

    def test_2025_separate_panel_skips_2024_approval(self):
        records=[copy.deepcopy(self.before[co]) for co in ['00128032','00152686']]
        for r in records:r['fiscal_year']=2025
        result=admission.apply(RAW,records,MANIFEST)
        self.assertEqual('SKIP_HOLD_NOT_AUTHORIZED',result['report']['panel_effect'])
        self.assertEqual(records,result['records']);self.assertEqual([],result['report']['promotions'])

    def test_forged_numeric_ready_over_direct_positive_is_quarantined(self):
        records=copy.deepcopy(self.records);record=next(r for r in records if r['corp_code']=='00139083')
        record['employee']['emp_contract'].update(value=0,status='ready')
        result=self.rejects(lambda m:None,'employee_baseline_semantic_SHA_mismatch',records)
        r=next(r for r in result['records'] if r['corp_code']=='00139083')
        self.assertIsNone(r['employee']['emp_contract']['value'])
        self.assertEqual('conflict',r['employee']['emp_contract']['status'])
        self.assertIn('ready_count_conflicts_with_direct_source_observation',r['employee']['emp_contract']['reason'])

    def test_forged_zero_over_all_blank_contract_cannot_remain_ready(self):
        records=copy.deepcopy(self.records);record=next(r for r in records if r['corp_code']=='00125725')
        record['employee']['emp_contract'].update(value=0,status='ready')
        result=self.rejects(lambda m:None,'employee_baseline_semantic_SHA_mismatch',records)
        r=next(r for r in result['records'] if r['corp_code']=='00125725')
        self.assertIsNone(r['employee']['emp_contract']['value'])
        self.assertIn('ready_count_has_no_direct_or_complete_detail_support',r['employee']['emp_contract']['reason'])

    def test_missing_review_file_never_admits(self):
        result=admission.apply(RAW,self.records,BUNDLE/'no_such_manifest.json')
        self.assertEqual(0,result['report']['promotion_count'])
        self.assertIn('employee_review_manifest_read_or_schema_error',{e['code'] for e in result['report']['integrity_issues']})

    def modified_note_context(self, block):
        record=self.before['00407285']; receipt=record['employee_source_record']['api_rcept_no_v15']; text=(RAW/'document'/receipt/(receipt+'.xml')).read_bytes().decode('utf-8-sig')
        group=producer.employee_group(text); updated=text[:group['end']]+block+text[group['end']:]
        return updated,producer.employee_group(updated)

    def test_adjacent_one_cell_note_table_is_read(self):
        text,group=self.modified_note_context('<TABLE><TBODY><TR><TD>주) 상기 내용은 중도 입ㆍ퇴사자를 포함하고 있습니다.</TD></TR></TBODY></TABLE>')
        values,evidence=admission.quality_notes(text,group)
        self.assertTrue(admission.count_scope_ambiguity(values))
        self.assertEqual('TABLE',evidence[0]['block_kind'])

    def test_mixed_P_preserves_note_before_next_subsection(self):
        text,group=self.modified_note_context('<P>주) 상기 내용은 중도 입ㆍ퇴사자를 포함하고 있습니다. (2) 미등기임원 보수 현황</P>')
        values,evidence=admission.quality_notes(text,group)
        self.assertTrue(admission.count_scope_ambiguity(values))
        self.assertNotIn('미등기임원',values[0]); self.assertEqual(1,len(values))
        self.assertIn('미등기임원',evidence[0]['physical_block_text'])

    def test_next_multi_column_data_table_stops_note_attribution(self):
        text,group=self.modified_note_context('<TABLE><TBODY><TR><TD>구분</TD><TD>인원</TD></TR></TBODY></TABLE><P>주) 상기 내용은 중도 입ㆍ퇴사자를 포함하고 있습니다.</P>')
        values,evidence=admission.quality_notes(text,group)
        self.assertFalse(admission.count_scope_ambiguity(values)); self.assertEqual([],evidence)

    def test_next_welfare_title_blocks_count_note_pollution(self):
        text,group=self.modified_note_context('<P>(2) 육아지원제도 사용 현황</P><P>주) 상기 내용은 중도 입ㆍ퇴사자를 포함하고 있습니다.</P>')
        values,evidence=admission.quality_notes(text,group)
        self.assertEqual([],values); self.assertEqual([],evidence)

    def test_separate_process_uses_only_portable_package_and_explicit_inputs(self):
        output=BUNDLE/('portable_'+uuid.uuid4().hex+'.json');self.addCleanup(lambda:output.unlink(missing_ok=True))
        result=subprocess.run([sys.executable,str(BUNDLE/'filter/employee_admission_v19.py'),'apply','--raw',str(RAW),'--baseline',str(BUNDLE/'baseline49.json'),'--manifest',str(MANIFEST),'--output',str(output)],cwd='/private/tmp',text=True,capture_output=True)
        self.assertEqual(0,result.returncode,result.stderr)
        proof=producer.read_json(output)['report'];self.assertEqual(13,proof['promotion_count']);self.assertEqual('BLOCK',proof['database_gate'])

    def test_actual_source_bytes_change_is_specific_block(self):
        import tempfile,shutil
        with tempfile.TemporaryDirectory(prefix='employee-raw-mutation-v19-') as temp:
            package=Path(temp)/'package';shadow=package/'data/sample49_raw'
            shutil.copytree(RAW,shadow)
            manifest=producer.read_json(MANIFEST)
            relatives=[manifest[k]['path'] for k in ('producer','independent_review','independent_source_inventory','expected_universe')]
            for relative in relatives:
                target=package/relative;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(BUNDLE/relative,target)
            shadow_manifest=package/'employee_review_manifest_v19.json'
            shutil.copy2(MANIFEST,shadow_manifest)
            path=shadow/'emp/00139083_2024.json';path.write_bytes(path.read_bytes()+b' ')
            result=admission.apply(shadow,self.records,shadow_manifest)
            self.assertEqual(0,result['report']['promotion_count'])
            self.assertIn('employee_source_manifest_SHA_mismatch',{i['code'] for i in result['report']['integrity_issues']})
        self.assertEqual(self.manifest['source_manifest'],admission.source_manifest(RAW))

    def test_rehashed_review_artifact_is_not_self_approving(self):
        review=BUNDLE/'verification'/('forged_'+uuid.uuid4().hex+'.json')
        review.write_bytes((BUNDLE/self.manifest['independent_review']['path']).read_bytes()+b' ')
        self.addCleanup(review.unlink)
        self.rejects(lambda m:m['independent_review'].update(path=review.relative_to(BUNDLE).as_posix(),sha256=admission.file_sha(review)),
                     'independent_review_artifact_SHA_mismatch')

    def test_CLI_cannot_write_output_into_raw(self):
        output=RAW/'MUST_NOT_CREATE.json'
        result=subprocess.run([sys.executable,str(BUNDLE/'filter/employee_admission_v19.py'),'apply','--raw',str(RAW),'--baseline',str(BUNDLE/'baseline49.json'),'--manifest',str(MANIFEST),'--output',str(output)],cwd='/private/tmp',text=True,capture_output=True)
        self.assertNotEqual(0,result.returncode);self.assertIn('admission_output_must_not_overlap_raw',result.stderr)
        self.assertFalse(output.exists())

    def test_manifest_CLI_cannot_write_approval_into_raw(self):
        result=subprocess.run([sys.executable,str(BUNDLE/'filter/employee_admission_v19.py'),'create-manifest','--package-root',str(BUNDLE),'--baseline',str(BUNDLE/'baseline49.json'),'--raw-relative','data/sample49_raw','--producer-relative','filter/employee_header_grid_v19.py','--review-relative','verification/independent_reviews/v19/employee_independent_review_final.json','--inventory-relative','verification/independent_reviews/v19/employee_source_inventory_49.json','--universe-relative','expected_universe_v18.json','--output-relative','data/sample49_raw/MUST_NOT_CREATE.json'],cwd='/private/tmp',text=True,capture_output=True)
        self.assertNotEqual(0,result.returncode);self.assertIn('manifest_output_must_not_overlap_raw',result.stderr)
        self.assertFalse((RAW/'MUST_NOT_CREATE.json').exists())

    def test_salary_subject_cannot_suppress_later_count_subject(self):
        self.assertTrue(admission.count_scope_ambiguity(['연간급여총액은 사업연도 지급액의 합계이며 직원수는 중도 퇴사자를 포함합니다.']))

    def test_negative_inclusion_before_and_after_predicate_not_scope_ambiguity(self):
        for note in ['직원수는 퇴사자를 미포함한 기준일 현재 재직 인원입니다.','직원수는 퇴사자를 포함하지 않습니다.']:
            with self.subTest(note=note):self.assertFalse(admission.count_scope_ambiguity([note]))

    def test_joiner_only_with_explicit_current_service_basis_accepted(self):
        self.assertFalse(admission.count_scope_ambiguity(['직원수는 기준일 현재 재직 인원으로서 중도 입사자를 포함합니다.']))

    def test_invalid_manifest_top_level_is_specific_BLOCK_not_crash(self):
        for payload in [[],None]:
            with self.subTest(payload=payload):
                path=BUNDLE/('invalid_'+uuid.uuid4().hex+'.json');path.write_text(json.dumps(payload));self.addCleanup(path.unlink)
                result=admission.apply(RAW,self.records,path)
                self.assertEqual(0,result['report']['promotion_count'])
                self.assertIn('employee_review_manifest_invalid_structure',{i['code'] for i in result['report']['integrity_issues']})

    def test_invalid_record_structure_is_BLOCK_not_crash(self):
        for payload in [None,{},[None]]:
            with self.subTest(payload=payload):
                result=admission.apply(RAW,payload,MANIFEST)
                self.assertEqual(0,result['report']['promotion_count'])
                self.assertIn('employee_review_records_invalid_structure',{i['code'] for i in result['report']['integrity_issues']})

    def test_ambiguous_note_is_not_restricted_to_payroll_without_source(self):
        self.assertTrue(admission.count_scope_ambiguity(['주) 상기 내용은 중도 입ㆍ퇴사자를 포함하고 있습니다.']))
        self.assertFalse(admission.count_scope_ambiguity(['직원수는 연말 기준이며 상기 연간급여총액에는 퇴사자 급여가 포함되어 있습니다.']))
        self.assertFalse(admission.count_scope_ambiguity(['연간급여총액은 중도 입ㆍ퇴사자를 포함하고 있습니다.']))
        self.assertFalse(admission.count_scope_ambiguity(['직원 수는 퇴사자를 제외하고 미등기임원을 포함한 기준일 인원입니다.']))


if __name__=='__main__':unittest.main(verbosity=2)
