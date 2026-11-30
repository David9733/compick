"""Actual-source controls and adversarial mutations; no original source is edited."""
import copy
import json
from pathlib import Path
import re
import shutil
import tempfile
import unittest
import zipfile

import employee_header_grid_v19 as m

HERE = Path(__file__).resolve().parent
RAW = HERE/'data/sample49_raw'
BASELINE = HERE/'baseline49.json'
EXPECTED = {
    ('00139083', 'emp_contract'): 10, ('00144252', 'emp_contract'): 2,
    ('00153861', 'emp_regular'): 900, ('00153861', 'emp_contract'): 409,
    ('00155212', 'emp_contract'): 195, ('00300405', 'emp_contract'): 7,
    ('00359580', 'emp_regular'): 14, ('00359580', 'emp_contract'): 0,
    ('00432102', 'emp_contract'): 10, ('00573579', 'emp_contract'): 48,
    ('00642897', 'emp_contract'): 1, ('00765569', 'emp_contract'): 1,
    ('01207901', 'emp_contract'): 1,
}


class Shadow:
    """Test-only transport fixture; it makes test edits hash-consistent.

    This is not a real collection or a production guardian approval. We rebind
    the fixture's audit file hashes only to isolate semantic checks after the
    transport checks. Independent reviewer also reruns the genuine guardian.
    """
    def __init__(self, record):
        self.temp = tempfile.TemporaryDirectory(prefix='employee_v19_')
        self.raw = Path(self.temp.name)
        self.record = copy.deepcopy(record)
        self.co = record['corp_code']; self.receipt = record['employee_source_record']['api_rcept_no_v15']
        paths = [Path('company')/(self.co+'.json'), Path('emp')/(self.co+'_2024.json'),
                 Path('emp')/(self.co+'_2024.request.json'), Path('document')/(self.receipt+'.zip'),
                 Path('document')/(self.receipt+'.request.json'),
                 Path('document')/self.receipt/(self.receipt+'.xml')]
        for e in self.record['filing_revision_audit']['listing_evidence']:
            p = Path('list')/Path(e['path']).name
            paths += [p, p.with_suffix('.request.json')]
        for relative in paths:
            dst = self.raw/relative; dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(RAW/relative, dst)
        self.xml_path = self.raw/'document'/self.receipt/(self.receipt+'.xml')
        self.api_path = self.raw/'emp'/(self.co+'_2024.json')

    def close(self):
        self.temp.cleanup()

    def xml(self, transform):
        text = transform(self.xml_path.read_text())
        self.xml_path.write_text(text)
        blob = self.xml_path.read_bytes()
        archive = self.raw/'document'/(self.receipt+'.zip')
        with zipfile.ZipFile(archive, 'w') as z:
            z.writestr(self.receipt+'.xml', blob)
        request = self.raw/'document'/(self.receipt+'.request.json')
        payload = m.read_json(request); payload['sha256'] = m.sha(archive.read_bytes())
        request.write_text(json.dumps(payload, ensure_ascii=False))
        source = self.record['employee_source_record']
        source['원문_sha256_v15'] = source['salary_doc_sha256_v17'] = m.sha(blob)
        doc = self.record['filing_revision_audit']['documents'][self.receipt]
        doc.update(xml_sha256=m.sha(blob), archive_sha256=m.sha(archive.read_bytes()),
                   request_manifest_sha256=m.sha(request.read_bytes()))

    def api(self, transform):
        payload = transform(m.read_json(self.api_path)); self.api_path.write_text(json.dumps(payload, ensure_ascii=False))
        digest = m.sha(self.api_path.read_bytes())
        request = self.api_path.with_suffix('.request.json'); proof = m.read_json(request)
        proof['sha256'] = digest; request.write_text(json.dumps(proof, ensure_ascii=False))
        self.record['employee_source_record']['employee_raw_sha256_v15'] = digest
        self.record['filing_revision_audit']['EMP'].update(sha256=digest, request_manifest_sha256=m.sha(request.read_bytes()))

    def prove(self):
        return m.prove(self.raw, self.record)


def replace_coded_value(xml, code, value):
    pattern = r'(<TE\b[^>]*ACODE="'+code+r'"[^>]*>).*?(</TE>)'
    result, count = re.subn(pattern, lambda match: match[1]+value+match[2], xml, count=1, flags=re.S)
    assert count == 1, code
    return result


class ActualAndAdversarialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = m.read_json(BASELINE)
        cls.by = {r['corp_code']: r for r in cls.records}
        cls.results = m.scan(RAW, cls.records)
        cls.proofs = {p['corp_code']: p for p in cls.results['proofs']}

    def fixture(self, code='00139083'):
        f = Shadow(self.by[code]); self.addCleanup(f.close); return f

    def blocked(self, fixture, expected):
        p = fixture.prove()
        self.assertFalse(p['source_conditions_passed'], p)
        self.assertEqual([], p['candidates'])
        self.assertEqual(expected, p['reason'], p['holds'])
        return p

    def test_actual49_thirteen_direct_candidates_exact_values(self):
        got = {(x['corp_code'], x['field']): x['candidate_value'] for x in self.results['candidate_changes']}
        self.assertEqual(EXPECTED, got)
        self.assertEqual(49, len(self.results['proofs']))
        self.assertEqual(0, self.results['ready_promotions'])
        self.assertEqual('BLOCK', self.results['database_gate'])

    def test_all_existing_ready_conflict_and_nonemployee_values_preserved(self):
        for original, preview in zip(self.records, self.results['preview_records']):
            self.assertEqual(original['corp_code'], preview['corp_code'])
            self.assertEqual({k: v for k, v in original.items() if k != 'employee'},
                             {k: v for k, v in preview.items() if k != 'employee'})
            for field, old in original['employee'].items():
                if old['status'] in {'ready', 'conflict', 'quarantined'} or field not in {'emp_regular', 'emp_contract'}:
                    self.assertEqual(old, preview['employee'][field])

    def test_explicit_source_zero_is_not_blank_zero(self):
        p = self.proofs['00359580']; c = next(c for c in p['candidates'] if c['field'] == 'emp_contract')
        self.assertEqual(0, c['value']); self.assertEqual('explicit_numeric_zero', c['observation']['kind'])
        self.assertEqual('0', c['observation']['raw'])
        self.assertEqual('EMP_COCT', c['observation']['source_cell']['ACODE'])

    def test_ten_blank_contract_totals_remain_unknown_no_subtraction(self):
        codes = ['00125725','00158963','00264671','00365758','00407285','00447487','00492894','00540571','00543107','01505186']
        for code in codes:
            p = self.proofs[code]
            self.assertTrue(p['source_conditions_passed'])
            self.assertEqual(None, p['observations']['emp_contract']['value'])
            self.assertFalse(any(c['field'] == 'emp_contract' for c in p['candidates']))
            self.assertFalse(p['partition_subtraction_performed'])

    def test_actual_union_short_time_subset_not_added(self):
        p = self.proofs['00144252']
        self.assertEqual(2, p['observations']['emp_contract']['value'])
        self.assertEqual(2, p['observations']['contract_short']['value'])
        self.assertEqual(m.COUNT_PATHS['emp_contract'], p['observations']['emp_contract']['header_ancestry'])
        self.assertEqual(2, p['candidates'][0]['value'])

    def test_actual_three_source_conflicts_held(self):
        for co, reason in {'00763701':'detail_partial_exceeds_company_total',
                           '01275665':'detail_partial_exceeds_company_total',
                           '01494118':'employee_detail_classification_identity_conflict'}.items():
            self.assertFalse(self.proofs[co]['source_conditions_passed'])
            self.assertEqual(reason, self.proofs[co]['reason'])
            self.assertEqual([], self.proofs[co]['candidates'])

    def test_source_conflicts_related_to_existing_ready_not_hidden_by_continuity(self):
        conflicts = self.results['root_blocking_ready_conflicts']
        self.assertEqual({'01275665','01494118'}, {p['corp_code'] for p in conflicts})
        self.assertTrue(all(p['existing_ready_count_cells_requiring_review'] for p in conflicts))
        self.assertTrue(self.results['preservation_means_numerical_continuity_only'])

    def test_proofs_and_preview_json_roundtrip(self):
        self.assertEqual(self.results, json.loads(json.dumps(self.results, ensure_ascii=False)))

    def test_independent_numeric_fragment_coordinates(self):
        for p in self.results['proofs']:
            if not p['candidates']: continue
            path = RAW/p['source_binding']['xml_path']; text = path.read_bytes().decode('utf-8-sig')
            for c in p['candidates']:
                cell = c['observation']['source_cell']
                fragment = text[cell['source_char_start']:cell['source_char_end']]
                self.assertEqual(cell['source_fragment_sha256'], m.sha(fragment.encode()))
                self.assertIn('ACODE="'+cell['ACODE']+'"', fragment)
                self.assertEqual(c['value'], m.count_cell(m.clean(fragment))['value'])

    def test_scope_fixed49_no_company_deletion(self):
        with self.assertRaisesRegex(m.SourceHold, 'fixed49'):
            m.scan(RAW, self.records[:-1])

    def test_fixed49_replacement_with_another_company_is_rejected(self):
        records=copy.deepcopy(self.records); records[0]['corp_code']='99999999'
        with self.assertRaisesRegex(m.SourceHold,'fixed49'):
            m.scan(RAW,records)

    def test_duplicate_typed_company_total_cell_rejected(self):
        f=self.fixture(); f.xml(lambda s:s.replace('ACODE="EMP_REOST"','ACODE="EMP_REOT"',1))
        self.blocked(f,'company_total_typed_cells_incomplete_or_duplicate')

    def test_positive_shadow_control(self):
        p = self.fixture().prove()
        self.assertTrue(p['source_conditions_passed'])
        self.assertEqual(10, p['candidates'][0]['value'])

    def test_original_xml_not_equal_to_archive_blocks(self):
        f = self.fixture(); f.xml_path.write_bytes(f.xml_path.read_bytes()+b' ')
        self.blocked(f, 'document_XML_archive_bytes_mismatch')

    def test_archive_transport_hash_changed_blocks(self):
        f=self.fixture(); p=f.raw/'document'/(f.receipt+'.request.json'); x=m.read_json(p); x['sha256']='0'*64; p.write_text(json.dumps(x))
        self.blocked(f, 'document_archive_hash_mismatch')

    def test_wrong_document_request_endpoint_blocks(self):
        f=self.fixture(); p=f.raw/'document'/(f.receipt+'.request.json'); x=m.read_json(p); x['request']['endpoint']='company.json'; p.write_text(json.dumps(x))
        self.blocked(f, 'document_HTTP_request_metadata_mismatch')

    def test_wrong_employee_request_period_blocks(self):
        f=self.fixture(); p=f.api_path.with_suffix('.request.json'); x=m.read_json(p); x['request']['params']['reprt_code']='11014'; p.write_text(json.dumps(x))
        self.blocked(f, 'employee_HTTP_request_metadata_mismatch')

    def test_wrong_company_primary_document_blocks(self):
        f=self.fixture(); f.xml(lambda s:s.replace('AREGCIK="'+f.co+'"','AREGCIK="99999999"',1))
        self.blocked(f, 'document_company_mismatch')

    def test_wrong_annual_cover_period_blocks(self):
        f=self.fixture(); f.xml(lambda s:s.replace('AUNIT="PERIODTO" AUNITVALUE="20241231"','AUNIT="PERIODTO" AUNITVALUE="20240930"'))
        self.blocked(f, 'document_annual_period_mismatch')

    def test_quarterly_document_not_annual_blocks(self):
        f=self.fixture(); f.xml(lambda s:s.replace('<DOCUMENT-NAME ACODE="11011">사업보고서</DOCUMENT-NAME>','<DOCUMENT-NAME ACODE="11014">분기보고서</DOCUMENT-NAME>',1))
        self.blocked(f, 'document_not_annual_business_report')

    def test_baseline_doc_date_unbound_blocks(self):
        f=self.fixture(); f.record['employee_source_record']['salary_doc_base_date_v17']='2024-09-30'
        self.blocked(f, 'baseline_employee_source_binding_mismatch')

    def test_CFS_financial_review_scope_rejected(self):
        f=self.fixture(); f.record['fs_div']='CFS'; self.blocked(f, 'candidate_financial_scope_mismatch')

    def test_API_employee_quarterly_date_rejected(self):
        f=self.fixture(); f.api(lambda p:dict(p,list=[dict(r,stlm_dt='2024-09-30') for r in p['list']]))
        self.blocked(f, 'employee_API_company_period_mismatch')

    def test_API_employee_duplicate_population_rejected(self):
        f=self.fixture(); f.api(lambda p:dict(p,list=p['list']+[p['list'][0]]))
        self.blocked(f, 'duplicate_API_employee_detail_identity')

    def test_guardian_CURRENT_BLOCK_rejected(self):
        f=self.fixture(); f.record['filing_revision_audit']['current_snapshot_binding_gate']='BLOCK'
        self.blocked(f, 'current_revision_guardian_not_passed')

    def test_guardian_listing_hash_changed_rejected(self):
        f=self.fixture(); f.record['filing_revision_audit']['listing_evidence'][0]['sha256']='0'*64
        self.blocked(f, 'revision_listing_hash_mismatch')

    def test_wrong_table_base_date_rejected(self):
        f=self.fixture()
        def change(s):
            g=m.employee_group(s); t=g['text'].replace('AUNITVALUE="20241231"','AUNITVALUE="20240930"',1)
            return s[:g['start']]+t+s[g['end']:]
        f.xml(change); self.blocked(f, 'employee_group_date_mismatch')

    def test_table_date_text_conflicts_with_typed_date_rejected(self):
        f=self.fixture()
        def change(s):
            g=m.employee_group(s); t=re.sub(r'(<TU\b[^>]*AUNIT="BASE_DT"[^>]*>).*?(</TU>)',r'\g<1>2024년 9월 30일\g<2>',g['text'],count=1,flags=re.S)
            return s[:g['start']]+t+s[g['end']:]
        f.xml(change); self.blocked(f, 'employee_group_date_text_typed_mismatch')

    def test_unit_text_and_code_mismatch_rejected(self):
        f=self.fixture()
        def change(s):
            g=m.employee_group(s); t=g['text'].replace('(단위 : 천원)','(단위 : 백만원)')
            return s[:g['start']]+t+s[g['end']:]
        f.xml(change); self.blocked(f, 'employee_group_unit_text_code_mismatch')

    def test_money_unit_change_does_not_scale_count(self):
        f=self.fixture()
        def change(s):
            g=m.employee_group(s); t=g['text'].replace('AUNIT="WON" AUNITVALUE="2"','AUNIT="WON" AUNITVALUE="3"').replace('(단위 : 천원)','(단위 : 백만원)')
            return s[:g['start']]+t+s[g['end']:]
        f.xml(change); p=f.prove(); self.assertTrue(p['source_conditions_passed']); self.assertEqual(10,p['candidates'][0]['value'])

    def test_swap_total_contract_and_short_time_codes_rejected(self):
        f=self.fixture()
        f.xml(lambda s:s.replace('ACODE="EMP_COCT"','ACODE="SWAP_TEMP"',1).replace('ACODE="EMP_COCST"','ACODE="EMP_COCT"',1).replace('ACODE="SWAP_TEMP"','ACODE="EMP_COCST"',1))
        self.blocked(f,'employee_typed_code_header_mismatch')

    def test_direct_total_not_department_subtotal(self):
        f=self.fixture()
        def change(s):
            g=m.employee_group(s); t=re.sub(r'(<TD\b[^>]*>)[\s]*합[\s]*계[\s]*(</TD>)',r'\g<1>소계\g<2>',g['text'],count=1,flags=re.S)
            return s[:g['start']]+t+s[g['end']:]
        f.xml(change); self.blocked(f,'typed_total_not_company_wide')

    def test_duplicate_employee_groups_rejected(self):
        f=self.fixture()
        def change(s):
            g=m.employee_group(s); return s[:g['end']]+g['text']+s[g['end']:]
        f.xml(change); self.blocked(f,'employee_typed_group_not_unique')

    def test_contract_numeric_changed_to_dash_is_not_subtraction_zero(self):
        f=self.fixture('00359580'); f.xml(lambda s:replace_coded_value(s,'EMP_COCT','-'))
        p=f.prove(); self.assertTrue(p['source_conditions_passed']); self.assertFalse(any(c['field']=='emp_contract' for c in p['candidates']))
        self.assertEqual(None,p['observations']['emp_contract']['value']); self.assertFalse(p['partition_subtraction_performed'])

    def test_new_contradiction_to_ready_value_is_root_blocking(self):
        f=self.fixture('00144252'); f.record['employee']['emp_contract']={'value':3,'status':'ready','reason':'fake_bad_ready'}
        p=self.blocked(f,'ready_subtype_direct_total_conflict'); self.assertTrue(p['root_blocking_ready_conflicts'])

    def test_primary_detail_vs_API_value_conflict_rejected(self):
        f=self.fixture(); f.xml(lambda s:replace_coded_value(s,'EMP_COC','8'))
        self.blocked(f,'employee_detail_classification_identity_conflict')

    def test_headcount_total_not_same_baseline_rejected(self):
        f=self.fixture(); f.record['employee']['emp_total']['value']+=1
        p=self.blocked(f,'baseline_company_headcount_not_same_verified_total'); self.assertTrue(p['root_blocking_ready_conflicts'])

    def test_source_group_subsidiary_only_note_rejected(self):
        f=self.fixture(); f.xml(lambda s:self.add_note(s,'위 직원현황은 당사의 종속회사 가상기업의 인원만 표시하였습니다.'))
        self.blocked(f,'employee_count_entity_period_population_exception_note')

    def test_source_average_count_note_rejected(self):
        f=self.fixture(); f.xml(lambda s:self.add_note(s,'직원 수는 사업연도의 연평균 인원 기준으로 작성하였습니다.'))
        self.blocked(f,'employee_count_entity_period_population_exception_note')

    def test_source_mixed_entity_note_rejected(self):
        f=self.fixture(); f.xml(lambda s:self.add_note(s,'합계는 본사 정규직과 해외법인 기간제 인원을 합친 숫자입니다.'))
        self.blocked(f,'employee_count_entity_period_population_exception_note')

    def test_leading_employee_scope_exception_note_rejected(self):
        f=self.fixture()
        def change(s):
            g=m.employee_group(s); return s[:g['start']]+'<P>직원 수는 FTE 기준으로 작성하였습니다.</P>'+s[g['start']:]
        f.xml(change); self.blocked(f,'employee_count_entity_period_population_exception_note')

    def test_source_dispatch_count_scope_rejected(self):
        f=self.fixture(); f.xml(lambda s:self.add_note(s,'기간제근로자에는 소속 외근로자와 파견 인력을 추가로 합산했습니다.'))
        self.blocked(f,'employee_count_entity_period_population_exception_note')

    def test_scope_qualifier_precedes_employee_subject_rejected(self):
        f=self.fixture(); f.xml(lambda s:self.add_note(s,'연결기준으로 작성한 직원 현황입니다.'))
        self.blocked(f,'employee_count_entity_period_population_exception_note')

    def test_same_issuer_year_end_scope_control_accepted(self):
        f=self.fixture(); f.xml(lambda s:self.add_note(s,'위 직원현황은 2024년말 현재 당사의 인원입니다.'))
        p=f.prove(); self.assertTrue(p['source_conditions_passed']); self.assertEqual(10,p['candidates'][0]['value'])

    def test_unknown_leading_heading_is_hold_not_scope_prose_ignored(self):
        f=self.fixture()
        def change(s):
            g=m.employee_group(s)
            prefix=s[:g['start']]
            prefix=prefix.replace('나. 직원 등 현황','나. 직원현황(당기)')
            return prefix+'<P>직원 수는 종속회사 인원만 표시하였습니다.</P>'+s[g['start']:]
        f.xml(change); self.blocked(f,'employee_leading_scope_anchor_unsupported')

    def test_salary_average_denominator_note_not_employee_count_scope(self):
        f=self.fixture(); f.xml(lambda s:self.add_note(s,'1인 평균급여액은 연간급여총액을 월평균 재직인원으로 나눈 값입니다.'))
        p=f.prove(); self.assertTrue(p['source_conditions_passed']); self.assertEqual(10,p['candidates'][0]['value'])

    def test_later_welfare_average_population_does_not_pollute_count(self):
        f=self.fixture(); f.xml(lambda s:self.add_note(s,'육아지원제도 사용 현황 직원 수는 월평균 FTE 인원입니다.'))
        p=f.prove(); self.assertTrue(p['source_conditions_passed']); self.assertEqual(10,p['candidates'][0]['value'])

    def test_count_parser_does_not_accept_float_negative_or_nil_as_zero(self):
        for value in ['-1','1.0','NaN','없음','nil']:
            with self.subTest(value=value), self.assertRaises(m.SourceHold):m.count_cell(value)
        for value in ['-','—','', '－']:
            self.assertEqual(None,m.count_cell(value)['value'])
        self.assertEqual(0,m.count_cell('０')['value'])

    def test_span_invalid_and_geometry_hole_rejected(self):
        for source,reason in [('<TABLE><THEAD><TR><TH COLSPAN="0">x</TH></TR></THEAD><TBODY><TR><TD>y</TD></TR></TBODY></TABLE>','invalid_employee_span'),
                              ('<TABLE><THEAD><TR><TH>x</TH><TH>y</TH></TR></THEAD><TBODY><TR><TD>y</TD></TR></TBODY></TABLE>','employee_table_grid_hole')]:
            with self.subTest(reason=reason),self.assertRaisesRegex(m.SourceHold,reason):m.TableGrid(source)

    @staticmethod
    def add_note(s,note):
        g=m.employee_group(s); return s[:g['end']]+'<P>'+note+'</P>'+s[g['end']:]


if __name__=='__main__':
    unittest.main(verbosity=2)
