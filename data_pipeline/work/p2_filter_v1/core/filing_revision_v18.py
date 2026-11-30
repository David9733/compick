"""Read-only, latest-snapshot filing revision audit; never reconstructs past API data.

Official semantics: https://opendart.fss.or.kr/guide/detail.do?apiGrpCd=DS001&apiId=2019001
N includes correction events; title modifiers distinguish body and attachments;
rm '정' indicates a subsequent correction and '철' withdrawal. A receipt denotes
the retrieved current full annual snapshot, not proof its body equals an earlier
receipt. Original-body lineage and current-snapshot eligibility are separate.
This validates filing selection and provenance; field-level financial/employee
value reconciliation remains mandatory in the separate source-proof gates.
"""
import argparse
import hashlib
import html
import json
import re
import unicodedata
import zipfile
from pathlib import Path

GUIDE = 'https://opendart.fss.or.kr/guide/detail.do?apiGrpCd=DS001&apiId=2019001'
KINDS = {'기재정정': 'body_correction', '첨부정정': 'attachment_correction',
         '첨부추가': 'attachment_addition', '철회': 'withdrawal',
         '정정명령부과': 'correction_order', '정정제출요구': 'resubmission_request'}
FOOTPRINT_REGISTRY = {
    'version': 'current-filter-v20-1',
    'cross_filing_dependencies_v20': {
        'prior_debt': 'full prior annual OFS BS, all three raw period columns, OFS capital-risk note, current finance restatement claim, both body-family selections',
        'later_cash': 'selected original OFS CF all observed target-period rows plus later annual OFS CF/BS/notes, ordered period headers, literal interest observation and body-family selection',
        'separate_source_guard': 'source_recovery_manifest_v20.json with independent review and exact supplemental hashes',
        'historical_body_reconstruction_claimed': False},
    'employee_dependencies_v19': {'typed_company_totals': ['EMP_REOT', 'EMP_COCT', 'EMP_CNT'],
        'semantic_headers_and_spans': True,
        'scope_prose': 'complete employee chapter, including adjacent mixed note/heading paragraphs',
        'source_grid_parser_sha256': '8c421111fd43f577c40db33857d074a7fba5bd68f27455ab13f07601f0b1c0c9',
        'population_ambiguity': 'count snapshot must not silently include joiners or leavers'},
    'financial_group_pattern': r'(?:\{XBRL\})?(?:BS|IS|CIS|CF|EF)_S[0-9]*',
    'present_debt_stock_groups': ['SUB_BLC', 'SUB_ELPN', 'SUB_CNC', 'SUB_NEF', 'SUB_CEF', 'CB', 'BW'],
    'notes_title': 'D-0-3-5-0', 'notes_section_level': 2,
    'employees_title': 'D-0-8-1-0', 'employees_section_level': 1,
    'change_contract': 'Any added metric or changed source dependency requires registry scope review, version/hash change, and complete revision replay before this waiver may cover it.'}


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def clean(value):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]*>', ' ', value))).strip()


def classify_title(title, year):
    title = re.sub(r'\s+', '', unicodedata.normalize('NFKC', title))
    match = re.fullmatch(r'((?:\[[^\[\]]+\])*)사업보고서\(' + str(year) + r'\.12\)', title)
    if not match:
        return None
    modifiers = re.findall(r'\[([^\[\]]+)\]', match[1])
    if not modifiers:
        return 'original'
    return KINDS.get(modifiers[0], 'unknown_modifier') if len(modifiers) == 1 else 'ambiguous_modifiers'


def checked_json(path, endpoint, required):
    path = Path(path)
    blob = path.read_bytes()
    manifest_path = path.with_suffix('.request.json')
    manifest = json.loads(manifest_path.read_text())
    req = manifest.get('request', {})
    params = req.get('params', {})
    if req.get('endpoint') != endpoint or manifest.get('sha256') != sha(blob):
        raise ValueError('request_endpoint_or_payload_hash_mismatch:' + path.name)
    if any(str(params.get(k)) != str(v) for k, v in required.items()):
        raise ValueError('request_scope_mismatch:' + path.name)
    return json.loads(blob), params, {'path': str(path), 'sha256': sha(blob),
                                    'request_manifest_sha256': sha(manifest_path.read_bytes()),
                                    'collected_utc': manifest.get('collected_utc')}


def load_events(raw_dir, corp_code, year=2024, asof='20261025'):
    folder = Path(raw_dir) / 'list'
    # Only HTTP pages. Never read derived compatibility views or sidecars as pages.
    paths = sorted(p for p in folder.glob(f'{corp_code}_{year}_page*.json')
                   if re.fullmatch(fr'{corp_code}_{year}_page[1-9][0-9]*\.json', p.name))
    if not paths:
        raise ValueError('missing_full_listing_pages')
    all_rows, evidence, pages = [], [], {}
    expected_total = expected_pages = expected_page_count = None
    request_signature = None
    for path in paths:
        obj, params, ev = checked_json(path, 'list.json', {'corp_code': corp_code, 'end_de': asof})
        # Default N is documented, but this audit requires an explicit N manifest.
        if params.get('last_reprt_at') != 'N':
            raise ValueError('listing_not_explicit_all_revisions_N')
        if params.get('pblntf_detail_ty') != 'A001':
            raise ValueError('listing_not_annual_detail_A001')
        if not re.fullmatch(r'\d{8}', str(params.get('bgn_de', ''))) or params['bgn_de'] > f'{year+1}0101':
            raise ValueError('listing_search_start_too_late')
        pn, pc = int(params.get('page_no', 0)), int(params.get('page_count', 0))
        if not 1 <= pc <= 100 or pn < 1 or path.stem != f'{corp_code}_{year}_page{pn}':
            raise ValueError('listing_page_request_invalid')
        if obj.get('status') != '000' or int(obj.get('page_no', 0)) != pn or int(obj.get('page_count', 0)) != pc:
            raise ValueError('listing_response_page_scope')
        total, npages = int(obj['total_count']), int(obj['total_page'])
        sig = {k: v for k, v in params.items() if k != 'page_no'}
        if expected_total is None:
            expected_total, expected_pages, expected_page_count = total, npages, pc
            request_signature = sig
        if (total, npages, pc) != (expected_total, expected_pages, expected_page_count) or sig != request_signature:
            raise ValueError('listing_pagination_metadata_conflict')
        if npages != (total + pc - 1) // pc or pn in pages:
            raise ValueError('listing_pagination_invalid')
        rows = obj.get('list', [])
        if len(rows) != (pc if pn < npages else total - pc * (npages-1)):
            raise ValueError('listing_page_rows_incomplete')
        for row in rows:
            rc, dt = row.get('rcept_no', ''), row.get('rcept_dt', '')
            if row.get('corp_code') != corp_code or not re.fullmatch(r'\d{14}', rc) or not re.fullmatch(r'\d{8}', dt):
                raise ValueError('listing_row_company_or_receipt_invalid')
            # Receipt-number prefix is not specified as the publication date.
            # Real late-night filings can be listed on the following date.
            if not params['bgn_de'] <= dt <= asof:
                raise ValueError('listing_row_outside_requested_dates')
        pages[pn] = True
        all_rows.extend(rows)
        evidence.append(ev)
    if set(pages) != set(range(1, expected_pages + 1)) or len(all_rows) != expected_total:
        raise ValueError('listing_missing_pages')
    if len({r['rcept_no'] for r in all_rows}) != len(all_rows):
        raise ValueError('listing_duplicate_receipts')
    events = []
    for row in all_rows:
        kind = classify_title(row.get('report_nm', ''), year)
        if kind is not None:
            events.append({**row, 'kind': kind, 'rm_corrected': '정' in row.get('rm', ''),
                           'rm_withdrawn': '철' in row.get('rm', '')})
    events.sort(key=lambda r: (r['rcept_dt'], r['rcept_no']))
    return events, evidence, len(all_rows)


def api_source(raw_dir, corp_code, year, role):
    fs = role == 'FS'
    path = Path(raw_dir) / ('fs' if fs else 'emp') / (f'{corp_code}_{year}_OFS.json' if fs else f'{corp_code}_{year}.json')
    required = {'corp_code': corp_code, 'bsns_year': str(year), 'reprt_code': '11011'}
    if fs:
        required['fs_div'] = 'OFS'
    obj, params, evidence = checked_json(path, 'fnlttSinglAcntAll.json' if fs else 'empSttus.json', required)
    rows = obj.get('list', [])
    if obj.get('status') != '000' or not rows:
        raise ValueError(role + '_empty_or_failed_response')
    if {r.get('corp_code') for r in rows} != {corp_code}:
        raise ValueError(role + '_response_company_mismatch')
    if fs:
        for key, want in [('bsns_year', str(year)), ('reprt_code', '11011'), ('currency', 'KRW')]:
            if {r.get(key) for r in rows} != {want}:
                raise ValueError(role + '_response_scope_' + key)
    elif {r.get('stlm_dt') for r in rows} != {f'{year}-12-31'}:
        raise ValueError('EMP_settlement_period_mismatch')
    receipts = {r.get('rcept_no') for r in rows}
    if len(receipts) != 1 or not re.fullmatch(r'\d{14}', str(next(iter(receipts)))):
        raise ValueError(role + '_mixed_or_invalid_receipts')
    return {'role': role, 'receipt': next(iter(receipts)), **evidence}


def enclosing_section(body, position, level):
    """Exact complete enclosing section, including all footnotes and nested nodes."""
    pattern = r'</?SECTION-' + str(level) + r'\b[^>]*>'
    stack = []
    for tag in re.finditer(pattern, body[:position]):
        if tag[0].startswith('</'):
            if not stack:
                return None
            stack.pop()
        else:
            stack.append(tag.start())
    if not stack:
        return None
    start, depth = stack[-1], 0
    for tag in re.finditer(pattern, body[start:]):
        depth += -1 if tag[0].startswith('</') else 1
        if depth == 0:
            return start, start + tag.end()
    return None


def metric_footprint(body, body_offset):
    """Exact metric source groups, full notes and complete employee chapter."""
    sections = {}
    duplicate = False
    for m in re.finditer(r'<TABLE-GROUP\b[^>]*ACLASS="([^"]+)"[^>]*>[\s\S]*?</TABLE-GROUP>', body):
        name = m[1]
        if not (re.fullmatch(FOOTPRINT_REGISTRY['financial_group_pattern'], name)
                or name in FOOTPRINT_REGISTRY['present_debt_stock_groups']):
            continue
        if name in sections:
            duplicate = True
        sections[name] = {'source_offset': body_offset + m.start(),
                          'length': len(m[0]), 'sha256': sha(m[0].encode())}
    for key, assoc, level in [('complete_OFS_notes', 'D-0-3-5-0', 2),
                              ('complete_executives_and_employees_chapter', 'D-0-8-1-0', 1)]:
        titles = list(re.finditer(r'<TITLE\b[^>]*AASSOCNOTE="' + assoc + r'"[^>]*>', body))
        bound = enclosing_section(body, titles[0].start(), level) if len(titles) == 1 else None
        if bound:
            start, end = bound
            sections[key] = {'source_offset': body_offset + start,
                             'length': end-start, 'sha256': sha(body[start:end].encode())}
    names = {re.sub(r'^\{XBRL\}', '', n) for n in sections}
    complete = (not duplicate and 'BS_S' in names and 'CF_S' in names and 'EF_S' in names
                and any(re.fullmatch(r'(IS|CIS)_S[0-9]*', n) for n in names)
                and 'complete_OFS_notes' in names
                and 'complete_executives_and_employees_chapter' in names)
    return {'complete': complete, 'sections': sections,
            'registry_sha256': sha(json.dumps(FOOTPRINT_REGISTRY, sort_keys=True).encode()),
            'scope': 'all complete OFS BS/IS/CIS/CF/EF and present typed debt-security stock TABLE-GROUPs + full OFS notes SECTION-2 + full executives/employees SECTION-1',
            'comparison': 'exact raw UTF-8 section SHA256; no value/whitespace/sign normalization'}


def annual_document(raw_dir, corp_code, year, receipt):
    base = Path(raw_dir) / 'document'
    archive = base / (receipt + '.zip')
    manifest_path = base / (receipt + '.request.json')
    manifest = json.loads(manifest_path.read_text())
    payload = archive.read_bytes()
    req = manifest.get('request', {})
    if req.get('endpoint') != 'document.xml' or req.get('params', {}).get('rcept_no') != receipt or manifest.get('sha256') != sha(payload):
        raise ValueError('document_archive_request_binding_mismatch')
    path = base / receipt / (receipt + '.xml')
    blob = path.read_bytes()
    with zipfile.ZipFile(archive) as z:
        matches = [n for n in z.namelist() if Path(n).name == receipt + '.xml']
        if len(matches) != 1 or z.read(matches[0]) != blob:
            raise ValueError('document_XML_archive_binding_mismatch')
    s = __import__('textdec').dec(blob)
    if re.findall(r'<COMPANY-NAME\b[^>]*AREGCIK="([^"]+)"', s) != [corp_code]:
        raise ValueError('document_company_mismatch')
    if re.findall(r'<DOCUMENT-NAME\b[^>]*ACODE="([^"]+)"', s) != ['11011']:
        raise ValueError('document_not_annual_report')
    cover = re.findall(r'<COVER\b[^>]*>[\s\S]*?</COVER>', s)
    if len(cover) != 1:
        raise ValueError('document_unique_cover_missing')
    for unit, suffix in [('PERIODFROM', '0101'), ('PERIODTO', '1231')]:
        if re.findall(r'AUNIT="' + unit + r'"[^>]*AUNITVALUE="(\d{8})"', cover[0]) != [str(year) + suffix]:
            raise ValueError('document_annual_period_mismatch')
    bodies = list(re.finditer(r'<BODY\b[^>]*>([\s\S]*?)</BODY>', s))
    if len(bodies) != 1 or not re.search(r'<SECTION-1\b', bodies[0][1]):
        raise ValueError('document_full_annual_body_missing')
    body = bodies[0][1]
    # Both financial statements and employee disclosures must exist in the body.
    titles = [clean(x) for x in re.findall(r'<TITLE\b[^>]*>([\s\S]*?)</TITLE>', body)]
    if not any('재무제표' in t for t in titles) or not any('임원' in t and '직원' in t for t in titles):
        raise ValueError('document_required_body_sections_missing')
    corrections = []
    for m in re.finditer(r'<CORRECTION\b[^>]*>([\s\S]*?)</CORRECTION>', s):
        t = clean(m[1])
        date_pattern = r'(20\d{2})\s*(?:년|\.)\s*(\d{1,2})\s*(?:월|\.)\s*(\d{1,2})\s*일?'
        target = re.search(r'최초제출일\s*[:：]\s*' + date_pattern, t)
        dated = re.search(date_pattern, t.split('1.')[0])
        report = re.search(r'1\.\s*정정대상\s*공시서류\s*[:：]\s*(.*?)\s*2\.', t)
        report_text = report[1] if report else None
        report_ok = bool(report_text and re.fullmatch(
            r'(?:제\s*\d+\s*기\s*)?사업보고서(?:\s*\(' + str(year) + r'\.12\))?', report_text))
        corrections.append({'source_offset': m.start(), 'source_sha256': sha(m[0].encode()),
                            'target_report': report_text, 'target_annual_report_verified': report_ok,
                            'original_submission_date': ''.join((target[1], target[2].zfill(2), target[3].zfill(2))) if target else None,
                            'correction_cover_date': ''.join((dated[1], dated[2].zfill(2), dated[3].zfill(2))) if dated else None,
                            'header_excerpt': t[:max(0, t.find('3.'))] if '3.' in t else t[:400]})
    return {'receipt': receipt, 'path': str(path), 'archive_sha256': sha(payload),
            'request_manifest_sha256': sha(manifest_path.read_bytes()), 'xml_sha256': sha(blob),
            'body_sha256': sha(body.encode()), 'corp_code': corp_code, 'fiscal_year': year,
            'archive_verified': True, 'annual_kind_verified': True, 'annual_period_verified': True,
            'full_annual_snapshot_verified': True, 'correction_headers': corrections,
            'metric_footprint': metric_footprint(body, bodies[0].start(1))}


def evaluate(events, fs, emp, documents, year=2024):
    reasons, limitations, diagnostics, warnings = [], [], [], []
    if not events:
        return {'eligible': False, 'gate': 'BLOCK', 'eligible_current_snapshot': False,
                'eligible_historical_lineage': False, 'current_snapshot_binding_gate': 'BLOCK',
                'historical_lineage_gate': 'BLOCK', 'reasons': ['no_matching_FY12_annual_event']}
    ids = {e['rcept_no'] for e in events}
    originals = [e for e in events if e['kind'] == 'original']
    bodies = [e for e in events if e['kind'] in ('original', 'body_correction')]
    latest = events[-1]
    if len(originals) > 1:
        reasons.append('multiple_original_bodies_ambiguous_chain')
    if not originals:
        limitations.append('original_body_lineage_unverified_not_historical_reconstruction')
    for i, event in enumerate(events):
        if event['kind'] in ('unknown_modifier', 'ambiguous_modifiers', 'withdrawal', 'correction_order', 'resubmission_request'):
            reasons.append('unsupported_or_administrative_revision_event:' + event['rcept_no'])
        if event.get('rm_withdrawn'):
            reasons.append('withdrawn_event_in_chain:' + event['rcept_no'])
        if event.get('rm_corrected') and not events[i+1:]:
            reasons.append('unresolved_subsequent_correction_marker:' + event['rcept_no'])
    if fs['receipt'] != emp['receipt']:
        reasons.append('FS_EMP_receipt_mismatch_do_not_join')
    for api in (fs, emp):
        if api['receipt'] not in ids:
            reasons.append(api['role'] + '_receipt_not_in_annual_chain')
        elif api['receipt'] != latest['rcept_no']:
            reasons.append(api['role'] + '_receipt_not_latest_event_snapshot')
    source = documents.get(latest['rcept_no'])
    if not source or not source.get('full_annual_snapshot_verified'):
        reasons.append('latest_event_full_annual_source_not_verified')
    for event in events:
        doc = documents.get(event['rcept_no'])
        # Current source is mandatory; older sources support lineage only.
        if doc is None:
            limitations.append('older_document_not_retrieved:' + event['rcept_no'])
            continue
        if (doc.get('receipt') != event['rcept_no'] or doc.get('corp_code') != event['corp_code']
                or doc.get('fiscal_year') != year or not doc.get('archive_verified')
                or not doc.get('annual_kind_verified') or not doc.get('annual_period_verified')):
            reasons.append('document_cache_metadata_binding_conflict:' + event['rcept_no'])
        if event['kind'] == 'body_correction':
            headers = doc.get('correction_headers', [])
            if not headers:
                reasons.append('body_correction_without_correction_header:' + event['rcept_no'])
            for header in headers:
                if not header.get('target_annual_report_verified', True):
                    reasons.append('correction_target_report_ambiguous:' + event['rcept_no'])
                origin = header['original_submission_date']
                earliest = originals[0]['rcept_dt'] if originals else events[0]['rcept_dt']
                if origin is None or origin != earliest:
                    reasons.append('correction_original_date_chain_conflict:' + event['rcept_no'])
                if header['correction_cover_date'] != event['rcept_dt']:
                    diagnostics.append({'issue': 'correction_cover_date_differs_from_event_date',
                                        'receipt': event['rcept_no'], **header})
                    # Header may be retained from a previous amendment: no silent fix.
                    reasons.append('correction_header_event_date_conflict:' + event['rcept_no'])
        elif event['kind'] == 'original' and doc.get('correction_headers'):
            reasons.append('original_event_contains_correction_header:' + event['rcept_no'])
    # Header-only history discrepancies may be separated from current metrics
    # only when every original/revision has independently authenticated, complete
    # and byte-identical metric sections. No company/date exceptions are used.
    historical = [r for r in reasons if r.startswith(('correction_original_date_chain_conflict:',
                                                       'correction_header_event_date_conflict:'))]
    equivalence = {'eligible': False, 'receipts': [e['rcept_no'] for e in events]}
    if historical and len(historical) == len(reasons) and len(originals) == 1 and len(events) > 1:
        ordered_docs = [documents.get(e['rcept_no'], {}) for e in events]
        footprints = [d.get('metric_footprint', {}) for d in ordered_docs]
        signatures = [{k: v['sha256'] for k, v in f.get('sections', {}).items()} for f in footprints]
        parsed_headers = all(h.get('original_submission_date') and h.get('correction_cover_date')
                             and h.get('target_annual_report_verified')
                             for d in ordered_docs for h in d.get('correction_headers', []))
        if (all(f.get('complete') for f in footprints) and all(s == signatures[0] for s in signatures)
                and parsed_headers):
            equivalence.update(eligible=True, section_sha256=signatures[0],
                               reason='all_revision_complete_metric_sections_exactly_identical')
            warnings.extend({'issue': r, 'treatment': 'historical_lineage_unresolved_current_metric_sections_identical'} for r in historical)
            reasons = [r for r in reasons if r not in historical]
            limitations.append('historical_header_conflict_not_corrected_or_resolved')
            limitations.append('equivalence_covers_registered_current_metric_sources_only_other_tables_may_differ_expand_footprint_before_adding_metrics')
    snapshot_kind = ('attachment_event_current_full_annual_snapshot'
                     if latest['kind'].startswith('attachment_') else 'current_full_annual_body_snapshot')
    if latest['kind'].startswith('attachment_'):
        limitations.append('attachment_event_does_not_prove_body_revision_or_equality_to_original')
    lineage_verified = (bool(originals) and not historical and not reasons
                        and all(e['rcept_no'] in documents for e in events))
    return {'eligible': not reasons, 'gate': 'PASS' if not reasons else 'BLOCK',
            'eligible_current_snapshot': not reasons,
            'eligible_historical_lineage': lineage_verified,
            'current_snapshot_binding_gate': 'PASS' if not reasons else 'BLOCK',
            'reasons': sorted(set(reasons)), 'limitations': sorted(set(limitations)),
            'diagnostics': diagnostics, 'warnings': warnings, 'snapshot_kind': snapshot_kind,
            'historical_lineage_gate': 'PASS' if lineage_verified else 'BLOCK',
            'current_metric_section_equivalence': equivalence,
            'latest_event_receipt': latest['rcept_no'], 'latest_event_kind': latest['kind'],
            'latest_body_event_receipt': bodies[-1]['rcept_no'] if bodies else None,
            'latest_attachment_event_receipt': next((e['rcept_no'] for e in reversed(events) if e['kind'].startswith('attachment_')), None),
            'original_event_in_listing': bool(originals),
            'original_body_lineage_verified': lineage_verified,
            'historical_asof_reconstruction': False}


def audit_company(raw_dir, corp_code, year=2024, asof='20261025'):
    out = {'corp_code': corp_code, 'fiscal_year': year, 'asof_listing_end': asof,
           'official_rule_source': GUIDE, 'audit_purpose': 'current_snapshot_coherence_only',
           'footprint_registry': FOOTPRINT_REGISTRY,
           'footprint_registry_sha256': sha(json.dumps(FOOTPRINT_REGISTRY, sort_keys=True).encode()),
           'raw_values_modified': False}
    try:
        events, listing, count = load_events(raw_dir, corp_code, year, asof)
        out.update(events=events, listing_evidence=listing, all_listing_row_count=count)
        fs = api_source(raw_dir, corp_code, year, 'FS')
        emp = api_source(raw_dir, corp_code, year, 'EMP')
        out.update(FS=fs, EMP=emp)
        documents, failures = {}, {}
        for event in events:
            try:
                documents[event['rcept_no']] = annual_document(raw_dir, corp_code, year, event['rcept_no'])
            except (ValueError, OSError, KeyError, zipfile.BadZipFile) as exc:
                failures[event['rcept_no']] = str(exc)
        out.update(documents=documents, document_failures=failures)
        out.update(evaluate(events, fs, emp, documents, year))
    except (ValueError, OSError, KeyError, TypeError) as exc:
        out.update(eligible=False, gate='BLOCK', eligible_current_snapshot=False,
                   eligible_historical_lineage=False, current_snapshot_binding_gate='BLOCK',
                   historical_lineage_gate='BLOCK', reasons=['source_audit_error:' + str(exc)])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('raw_dir', type=Path)
    ap.add_argument('output', type=Path)
    args = ap.parse_args()
    companies = sorted(p.name.split('_')[0] for p in (args.raw_dir / 'fs').glob('*_2024_OFS.json'))
    results = [audit_company(args.raw_dir, c) for c in companies]
    report = {'raw_dir': str(args.raw_dir), 'company_count': len(results),
              'pass_count': sum(r['eligible'] for r in results),
              'block_count': sum(not r['eligible'] for r in results),
              'historical_lineage_block_count': sum(not r['eligible_historical_lineage'] for r in results),
              'historical_header_warning_company_count': sum(bool(r.get('warnings')) for r in results),
              'unique_annual_event_count': sum(len(r.get('events', [])) for r in results),
              'module_sha256': sha(Path(__file__).read_bytes()), 'results': results}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps({k: v for k, v in report.items() if k != 'results'}, ensure_ascii=False))


if __name__ == '__main__':
    main()
