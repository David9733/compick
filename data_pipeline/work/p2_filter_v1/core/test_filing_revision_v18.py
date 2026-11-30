import copy
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from filing_revision_v18 import (annual_document, api_source, audit_company,
                                classify_title, evaluate, load_events, sha, FOOTPRINT_REGISTRY)

CO = '00123456'
ORIGINAL = '20250318000001'
LATEST = '20250418000002'


def event(rc=ORIGINAL, title='사업보고서 (2024.12)', rm=''):
    return {'corp_code': CO, 'rcept_no': rc, 'rcept_dt': rc[:8], 'report_nm': title,
            'rm': rm, 'kind': classify_title(title, 2024), 'rm_corrected': '정' in rm,
            'rm_withdrawn': '철' in rm}


def role(name='FS', receipt=ORIGINAL):
    return {'role': name, 'receipt': receipt}


def doc(receipt=ORIGINAL, header=None):
    return {'receipt': receipt, 'full_annual_snapshot_verified': True,
            'corp_code': CO, 'fiscal_year': 2024, 'archive_verified': True,
            'annual_kind_verified': True, 'annual_period_verified': True,
            'correction_headers': [header] if header else []}


def save_json(path, obj, endpoint, params):
    path.parent.mkdir(parents=True, exist_ok=True)
    blob = json.dumps(obj, ensure_ascii=False).encode()
    path.write_bytes(blob)
    path.with_suffix('.request.json').write_text(json.dumps({
        'request': {'endpoint': endpoint, 'params': params}, 'sha256': sha(blob)}))


def save_listing(folder, rows, page=1, total=None, pc=100):
    total = len(rows) if total is None else total
    path = folder/'list'/f'{CO}_2024_page{page}.json'
    save_json(path, {'status': '000', 'page_no': page, 'page_count': pc,
                    'total_count': total, 'total_page': (total+pc-1)//pc, 'list': rows},
              'list.json', {'corp_code': CO, 'bgn_de': '20250101', 'end_de': '20261025',
                            'last_reprt_at': 'N', 'pblntf_detail_ty': 'A001',
                            'page_no': page, 'page_count': pc})
    return path


def change_manifest(path, **params):
    mp = path.with_suffix('.request.json')
    obj = json.loads(mp.read_text())
    obj['request']['params'].update(params)
    mp.write_text(json.dumps(obj))


def save_document(folder, text=None, receipt=ORIGINAL):
    text = text or f'''<DOCUMENT><DOCUMENT-NAME ACODE="11011">사업보고서</DOCUMENT-NAME>
    <COMPANY-NAME AREGCIK="{CO}">회사</COMPANY-NAME><BODY><COVER>
    <TU AUNIT="PERIODFROM" AUNITVALUE="20240101">2024</TU>
    <TU AUNIT="PERIODTO" AUNITVALUE="20241231">2024</TU></COVER>
    <SECTION-1><TITLE>재무제표</TITLE><TITLE>임원 및 직원등의 현황</TITLE></SECTION-1></BODY></DOCUMENT>'''
    folder = folder/'document'
    (folder/receipt).mkdir(parents=True, exist_ok=True)
    blob = text.encode()
    (folder/receipt/(receipt+'.xml')).write_bytes(blob)
    with zipfile.ZipFile(folder/(receipt+'.zip'), 'w') as z:
        z.writestr(receipt+'.xml', blob)
    payload = (folder/(receipt+'.zip')).read_bytes()
    (folder/(receipt+'.request.json')).write_text(json.dumps({
        'request': {'endpoint': 'document.xml', 'params': {'rcept_no': receipt}},
        'sha256': sha(payload)}))
    return text


def waiver_sources(folder):
    template=save_document(folder)
    body='''<BODY><COVER><TU AUNIT="PERIODFROM" AUNITVALUE="20240101">2024</TU><TU AUNIT="PERIODTO" AUNITVALUE="20241231">2024</TU></COVER>
    <SECTION-1><TITLE>재무제표</TITLE><SECTION-2>
    <TABLE-GROUP ACLASS="{XBRL}BS_S"><TABLE><TR><TD>assets 10</TD></TR></TABLE></TABLE-GROUP>
    <TABLE-GROUP ACLASS="{XBRL}IS_S1"><TABLE><TR><TD>income 20</TD></TR></TABLE></TABLE-GROUP>
    <TABLE-GROUP ACLASS="{XBRL}IS_S2"><TABLE><TR><TD>other income 21</TD></TR></TABLE></TABLE-GROUP>
    <TABLE-GROUP ACLASS="{XBRL}CF_S"><TABLE><TR><TD>cash 30</TD></TR></TABLE></TABLE-GROUP>
    <TABLE-GROUP ACLASS="{XBRL}EF_S"><TABLE><TR><TD>dividend 40</TD></TR></TABLE></TABLE-GROUP>
    <TABLE-GROUP ACLASS="CB"><TABLE><TR><TD>stock 0</TD></TR></TABLE></TABLE-GROUP></SECTION-2>
    <SECTION-2><TITLE AASSOCNOTE="D-0-3-5-0">5. 재무제표 주석</TITLE><P>OFS policy: interest financing</P></SECTION-2></SECTION-1>
    <SECTION-1><TITLE>임원 및 직원</TITLE><SECTION-2><TITLE AASSOCNOTE="D-0-8-1-0">직원현황</TITLE>
    <TABLE-GROUP ACLASS="EMPLOYEE"><TABLE><TR><TD>salary 50</TD></TR></TABLE></TABLE-GROUP>
    <P>salary footnote 50</P></SECTION-2><SECTION-2><TITLE>임원의 보수</TITLE><P>director 60</P></SECTION-2></SECTION-1></BODY>'''
    import re
    text=re.sub(r'<BODY>[\s\S]*?</BODY>',lambda _:body,template)
    correction='<CORRECTION><P>2025년 04월 18일</P><P>1. 정정대상 공시서류 : 사업보고서</P><P>2. 정정대상 공시서류의 최초제출일 : 2024.03.18</P><P>3. 정정사항</P></CORRECTION>'
    save_document(folder,text,ORIGINAL)
    amended=text.replace('<BODY>',correction+'<BODY>')
    save_document(folder,amended,LATEST)
    documents={rc:annual_document(folder,CO,2024,rc) for rc in [ORIGINAL,LATEST]}
    events=[event(rm='정'),event(LATEST,'[기재정정]사업보고서 (2024.12)')]
    return events,documents,amended


class RevisionTests(unittest.TestCase):
    def test_title_exact_annual_and_normalization(self):
        self.assertEqual(classify_title('[기재정정] 사 업 보 고 서 (２０２４．１２)', 2024), 'body_correction')
        for s in ['사업보고서제출기한연장신고서 (2024.12)', '반기보고서 (2024.12)', '사업보고서 (2023.12)', '사업보고서 (2024.06)', '사업보고서 (2024.12) 기타']:
            self.assertIsNone(classify_title(s, 2024))

    def test_all_modifiers_distinguished(self):
        for modifier, kind in [('기재정정','body_correction'), ('첨부정정','attachment_correction'), ('첨부추가','attachment_addition'), ('철회','withdrawal'), ('정정명령부과','correction_order'), ('정정제출요구','resubmission_request'), ('미상','unknown_modifier')]:
            self.assertEqual(classify_title(f'[{modifier}]사업보고서 (2024.12)',2024),kind)
        self.assertEqual(classify_title('[기재정정][첨부추가]사업보고서 (2024.12)',2024),'ambiguous_modifiers')

    def test_original_current_snapshot(self):
        self.assertTrue(evaluate([event()],role(),role('EMP'),{ORIGINAL:doc()})['eligible'])

    def test_latest_attachment_full_snapshot_allowed_without_claiming_body_lineage(self):
        e=event(title='[첨부추가]사업보고서 (2024.12)')
        out=evaluate([e],role(),role('EMP'),{ORIGINAL:doc()})
        self.assertTrue(out['eligible'])
        self.assertIsNone(out['latest_body_event_receipt'])
        self.assertFalse(out['original_body_lineage_verified'])
        self.assertEqual(out['snapshot_kind'],'attachment_event_current_full_annual_snapshot')

    def test_new_attachment_blocks_old_API_even_if_latest_body_matches(self):
        es=[event(),event(LATEST,'[첨부정정]사업보고서 (2024.12)')]
        out=evaluate(es,role(),role('EMP'),{ORIGINAL:doc(),LATEST:doc(LATEST)})
        self.assertFalse(out['eligible'])
        self.assertEqual(out['latest_body_event_receipt'],ORIGINAL)

    def test_latest_body_correction(self):
        es=[event(rm='정연'),event(LATEST,'[기재정정]사업보고서 (2024.12)')]
        header={'original_submission_date':ORIGINAL[:8],'correction_cover_date':LATEST[:8]}
        self.assertTrue(evaluate(es,role(receipt=LATEST),role('EMP',LATEST),{LATEST:doc(LATEST,header)})['eligible'])

    def test_no_mixing_FS_EMP_receipts(self):
        out=evaluate([event()],role(),role('EMP',LATEST),{ORIGINAL:doc()})
        self.assertIn('FS_EMP_receipt_mismatch_do_not_join',out['reasons'])
        self.assertIn('EMP_receipt_not_in_annual_chain',out['reasons'])

    def test_each_API_all_rows_same_receipt(self):
        with tempfile.TemporaryDirectory() as td:
            b=Path(td); path=b/'emp'/f'{CO}_2024.json'
            save_json(path,{'status':'000','list':[{'corp_code':CO,'rcept_no':ORIGINAL,'stlm_dt':'2024-12-31'},{'corp_code':CO,'rcept_no':LATEST,'stlm_dt':'2024-12-31'}]},'empSttus.json',{'corp_code':CO,'bsns_year':'2024','reprt_code':'11011'})
            with self.assertRaisesRegex(ValueError,'mixed_or_invalid'):api_source(b,CO,2024,'EMP')

    def test_unknown_admin_and_withdrawal_block(self):
        for title in ['[미상]사업보고서 (2024.12)','[철회]사업보고서 (2024.12)','[정정명령부과]사업보고서 (2024.12)','[정정제출요구]사업보고서 (2024.12)']:
            self.assertFalse(evaluate([event(title=title)],role(),role('EMP'),{ORIGINAL:doc()})['eligible'])
        self.assertFalse(evaluate([event(rm='철')],role(),role('EMP'),{ORIGINAL:doc()})['eligible'])

    def test_unresolved_rm_corrected(self):
        self.assertFalse(evaluate([event(rm='정연')],role(),role('EMP'),{ORIGINAL:doc()})['eligible'])

    def test_corrected_source_header_cannot_be_silently_ignored(self):
        e=event(title='[기재정정]사업보고서 (2024.12)')
        for h in [None, {'original_submission_date':'20240318','correction_cover_date':ORIGINAL[:8]}, {'original_submission_date':ORIGINAL[:8],'correction_cover_date':'20250317'}]:
            self.assertFalse(evaluate([e],role(),role('EMP'),{ORIGINAL:doc(header=h)})['eligible'])

    def test_full_listing_ignores_derived_compatibility_views(self):
        with tempfile.TemporaryDirectory() as td:
            b=Path(td);save_listing(b,[event()]);(b/'list'/f'{CO}_2024.json').write_text('invalid derived view')
            es,proofs,count=load_events(b,CO)
            self.assertEqual((len(es),len(proofs),count),(1,1,1))

    def test_multipage_complete_and_sort(self):
        with tempfile.TemporaryDirectory() as td:
            b=Path(td);save_listing(b,[event(LATEST)],1,2,1);save_listing(b,[event()],2,2,1)
            self.assertEqual([e['rcept_no'] for e in load_events(b,CO)[0]],[ORIGINAL,LATEST])

    def test_missing_page_block(self):
        with tempfile.TemporaryDirectory() as td:
            b=Path(td);save_listing(b,[event()],1,2,1)
            with self.assertRaisesRegex(ValueError,'missing_pages'):load_events(b,CO)

    def test_duplicate_page_receipt_block(self):
        with tempfile.TemporaryDirectory() as td:
            b=Path(td);save_listing(b,[event()],1,2,1);save_listing(b,[event()],2,2,1)
            with self.assertRaisesRegex(ValueError,'duplicate_receipts'):load_events(b,CO)

    def test_latest_only_listing_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            b=Path(td);p=save_listing(b,[event()]);change_manifest(p,last_reprt_at='Y')
            with self.assertRaisesRegex(ValueError,'all_revisions'):load_events(b,CO)

    def test_missing_default_N_rejected_to_require_explicit_manifest(self):
        with tempfile.TemporaryDirectory() as td:
            b=Path(td);p=save_listing(b,[event()]);change_manifest(p,last_reprt_at=None)
            with self.assertRaisesRegex(ValueError,'all_revisions'):load_events(b,CO)

    def test_same_title_wrong_company_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            b=Path(td);save_listing(b,[{**event(),'corp_code':'99999999'}])
            with self.assertRaisesRegex(ValueError,'company'):load_events(b,CO)

    def test_publication_next_day_receipt_prefix_not_invented_constraint(self):
        with tempfile.TemporaryDirectory() as td:
            b=Path(td);save_listing(b,[{**event(),'rcept_dt':'20250319'}])
            self.assertEqual(len(load_events(b,CO)[0]),1)

    def test_listing_payload_tamper(self):
        with tempfile.TemporaryDirectory() as td:
            b=Path(td);p=save_listing(b,[event()]);p.write_text(p.read_text()+' ')
            with self.assertRaisesRegex(ValueError,'hash_mismatch'):load_events(b,CO)

    def test_API_wrong_scope_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            b=Path(td);p=b/'emp'/f'{CO}_2024.json'
            save_json(p,{'status':'000','list':[{'corp_code':CO,'rcept_no':ORIGINAL,'stlm_dt':'2024-12-31'}]},'empSttus.json',{'corp_code':CO,'bsns_year':'2024','reprt_code':'11012'})
            with self.assertRaisesRegex(ValueError,'scope_mismatch'):api_source(b,CO,2024,'EMP')

    def test_document_archive_and_cover_binding(self):
        with tempfile.TemporaryDirectory() as td:
            b=Path(td);save_document(b)
            self.assertTrue(annual_document(b,CO,2024,ORIGINAL)['full_annual_snapshot_verified'])
            p=b/'document'/ORIGINAL/(ORIGINAL+'.xml');p.write_text(p.read_text()+' ')
            with self.assertRaisesRegex(ValueError,'archive_binding'):annual_document(b,CO,2024,ORIGINAL)

    def test_wrong_company_year_and_body_never_promoted(self):
        with tempfile.TemporaryDirectory() as td:
            b=Path(td);s=save_document(b)
            for bad in [s.replace(CO,'99999999'),s.replace('20241231','20231231'),s.replace('11011','11012'),s.replace('재무제표','다른표'),s.replace('<SECTION-1>','<SECTION-2>').replace('</SECTION-1>','</SECTION-2>')]:
                save_document(b,bad)
                with self.assertRaises(ValueError):annual_document(b,CO,2024,ORIGINAL)

    def test_manifest_receipt_not_filename_provenance(self):
        with tempfile.TemporaryDirectory() as td:
            b=Path(td);save_document(b);mp=b/'document'/(ORIGINAL+'.request.json')
            m=json.loads(mp.read_text());m['request']['params']['rcept_no']=LATEST;mp.write_text(json.dumps(m))
            with self.assertRaisesRegex(ValueError,'request_binding'):annual_document(b,CO,2024,ORIGINAL)

    def test_missing_source_is_BLOCK_not_implicit_PASS(self):
        self.assertFalse(evaluate([event()],role(),role('EMP'),{})['eligible'])

    def test_attachment_latest_without_full_body_BLOCK(self):
        es=[event(),event(LATEST,'[첨부추가]사업보고서 (2024.12)')]
        out=evaluate(es,role(receipt=LATEST),role('EMP',LATEST),{ORIGINAL:doc()})
        self.assertIn('latest_event_full_annual_source_not_verified',out['reasons'])

    def test_first_submission_date_cannot_be_any_later_correction_date(self):
        intermediate='20250328000002'
        es=[event(rm='정'),event(intermediate,'[기재정정]사업보고서 (2024.12)',rm='정'),event(LATEST,'[기재정정]사업보고서 (2024.12)')]
        docs={ORIGINAL:doc(),intermediate:doc(intermediate,{'original_submission_date':ORIGINAL[:8],'correction_cover_date':intermediate[:8]}),LATEST:doc(LATEST,{'original_submission_date':intermediate[:8],'correction_cover_date':LATEST[:8]})}
        self.assertFalse(evaluate(es,role(receipt=LATEST),role('EMP',LATEST),docs)['eligible'])

    def test_correction_target_report_ambiguous_BLOCK(self):
        es=[event(),event(LATEST,'[기재정정]사업보고서 (2024.12)')]
        h={'target_annual_report_verified':False,'original_submission_date':ORIGINAL[:8],'correction_cover_date':LATEST[:8]}
        out=evaluate(es,role(receipt=LATEST),role('EMP',LATEST),{ORIGINAL:doc(),LATEST:doc(LATEST,h)})
        self.assertIn('correction_target_report_ambiguous:'+LATEST,out['reasons'])

    def test_correction_header_extraction_uses_CORRECTION_not_body_dates(self):
        with tempfile.TemporaryDirectory() as td:
            b=Path(td);s=save_document(b)
            header='<CORRECTION><P>2025년 03월 18일</P><P>1. 정정대상 공시서류 : 사업보고서</P><P>2. 정정대상 공시서류의 최초제출일 : 2025.03.17</P><P>3. 정정사항</P></CORRECTION>'
            save_document(b,s.replace('<BODY>',header+'<BODY><P>1999년 01월 01일</P>'))
            h=annual_document(b,CO,2024,ORIGINAL)['correction_headers'][0]
            self.assertEqual(h['original_submission_date'],'20250317')
            self.assertEqual(h['correction_cover_date'],'20250318')
            self.assertTrue(h['target_annual_report_verified'])

    def test_generic_equivalence_keeps_history_BLOCK_current_PASS(self):
        with tempfile.TemporaryDirectory() as td:
            events,docs,_=waiver_sources(Path(td))
            out=evaluate(events,role(receipt=LATEST),role('EMP',LATEST),docs)
            self.assertTrue(out['eligible_current_snapshot'])
            self.assertFalse(out['eligible_historical_lineage'])
            self.assertEqual(out['historical_lineage_gate'],'BLOCK')
            self.assertTrue(out['warnings'])
            self.assertFalse(out['original_body_lineage_verified'])

    def test_any_current_metric_source_change_cancels_history_waiver(self):
        with tempfile.TemporaryDirectory() as td:
            b=Path(td);events,docs,amended=waiver_sources(b)
            # Includes whole employee footnote, full OFS policy, every IS variant,
            # equity changes, and typed security balances, rather than tables only.
            for before,after in [('assets 10','assets 11'),('income 20','income 21'),('other income 21','other income 22'),('cash 30','cash 31'),('dividend 40','dividend 41'),('stock 0','stock 1'),('salary footnote 50','salary footnote 51'),('director 60','director 61'),('interest financing','interest operating')]:
                save_document(b,amended.replace(before,after),LATEST)
                changed={**docs,LATEST:annual_document(b,CO,2024,LATEST)}
                out=evaluate(events,role(receipt=LATEST),role('EMP',LATEST),changed)
                self.assertFalse(out['eligible_current_snapshot'],before)

    def test_added_or_missing_registered_source_group_cancels_waiver(self):
        with tempfile.TemporaryDirectory() as td:
            b=Path(td);events,docs,amended=waiver_sources(b)
            for changed in [amended.replace('ACLASS="CB"','ACLASS="unknown"'),amended.replace('</BODY>','<TABLE-GROUP ACLASS="BW"><P>balance 1</P></TABLE-GROUP></BODY>')]:
                save_document(b,changed,LATEST)
                out=evaluate(events,role(receipt=LATEST),role('EMP',LATEST),{**docs,LATEST:annual_document(b,CO,2024,LATEST)})
                self.assertFalse(out['eligible_current_snapshot'])

    def test_original_or_intermediate_source_missing_cancels_waiver(self):
        with tempfile.TemporaryDirectory() as td:
            events,docs,_=waiver_sources(Path(td))
            del docs[ORIGINAL]
            self.assertFalse(evaluate(events,role(receipt=LATEST),role('EMP',LATEST),docs)['eligible_current_snapshot'])
            events,docs,_=waiver_sources(Path(td))
            events.insert(1,event('20250328000002','[기재정정]사업보고서 (2024.12)',rm='정'))
            self.assertFalse(evaluate(events,role(receipt=LATEST),role('EMP',LATEST),docs)['eligible_current_snapshot'])

    def test_unsafe_events_never_receive_history_waiver(self):
        with tempfile.TemporaryDirectory() as td:
            events,docs,_=waiver_sources(Path(td))
            for key,value in [('kind','unknown_modifier'),('rm_withdrawn',True),('rm_corrected',True)]:
                changed=copy.deepcopy(events);changed[-1][key]=value
                self.assertFalse(evaluate(changed,role(receipt=LATEST),role('EMP',LATEST),docs)['eligible_current_snapshot'])

    def test_cached_document_metadata_is_not_trusted_by_dictionary_key(self):
        with tempfile.TemporaryDirectory() as td:
            events,docs,_=waiver_sources(Path(td))
            for key,value in [('receipt',ORIGINAL),('corp_code','99999999'),('fiscal_year',2023),('archive_verified',False),('annual_period_verified',False)]:
                changed=copy.deepcopy(docs);changed[LATEST][key]=value
                out=evaluate(events,role(receipt=LATEST),role('EMP',LATEST),changed)
                self.assertFalse(out['eligible_current_snapshot'])

    def test_registry_change_contract_and_fingerprint(self):
        with tempfile.TemporaryDirectory() as td:
            _,docs,_=waiver_sources(Path(td))
            self.assertEqual(docs[LATEST]['metric_footprint']['registry_sha256'],sha(json.dumps(FOOTPRINT_REGISTRY,sort_keys=True).encode()))
            self.assertIn('Any added metric',FOOTPRINT_REGISTRY['change_contract'])
            names=docs[LATEST]['metric_footprint']['sections']
            self.assertIn('{XBRL}EF_S',names)
            self.assertIn('{XBRL}IS_S2',names)
            self.assertIn('complete_executives_and_employees_chapter',names)


if __name__=='__main__':
    unittest.main()
