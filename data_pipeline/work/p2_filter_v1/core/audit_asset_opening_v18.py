"""Bind original asset observations; never invent a cross-restatement opening.

This auditor can establish that values were disclosed in specified original
reports. It deliberately cannot turn unchanged opening equity or one matching
closing asset balance into proof of an unchanged earlier asset measurement.
No company overrides, copied amounts, database writes or averaging for admission.
"""
import hashlib
import json
from pathlib import Path
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile


class SourceError(ValueError):
    pass


def norm(value):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', str(value)))


def clean(value):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', value)).strip()


def integer(value):
    value = norm(value).replace(',', '').replace('−', '-')
    if not re.fullmatch(r'-?\d+', value):
        raise SourceError('unparsed_or_missing_asset_value')
    return int(value)


def sha(value):
    return hashlib.sha256(value).hexdigest()


def extract_asset_group(source, reporting_year, scope):
    suffix = 'S' if scope == 'OFS' else 'C'
    matches = re.findall(r'<TABLE-GROUP\b[^>]*ACLASS="\{XBRL\}BS_' + suffix
                         + r'"[^>]*>[\s\S]*?</TABLE-GROUP>', source)
    if len(matches) != 1:
        raise SourceError('unique_primary_BS_scope_required')
    group = matches[0]
    units = re.findall(r'단위\s*[:：]\s*([^()（）]+)', clean(group))
    if not units or {norm(x) for x in units} != {'원'}:
        raise SourceError('exact_KRW_primary_unit_required')
    try:
        tree = ET.fromstring(group)
    except ET.ParseError as error:
        raise SourceError('invalid_primary_BS_XML') from error
    candidates = []
    date_headers = []
    for row in tree.iter('TR'):
        cells = list(row)
        texts = [''.join(c.itertext()).strip() for c in cells]
        if len(cells) == 1:
            date = re.search(r'(20\d\d)[./년]\s*12[./월]\s*31', texts[0])
            if date:
                date_headers.append(int(date[1]))
        if texts and norm(texts[0]) == '자산총계':
            candidates.append((cells, texts))
    if len(candidates) != 1:
        raise SourceError('unique_primary_asset_total_required')
    cells, texts = candidates[0]
    if len(cells) != 4:
        raise SourceError('exact_three_asset_periods_required')
    years = [reporting_year - i for i in range(3)]
    member = 'SeparateMember' if scope == 'OFS' else 'ConsolidatedMember'
    tagged = any(c.get('ACONTEXT') or c.get('ACODE') for c in cells[1:])
    if tagged:
        for i, c in enumerate(cells[1:]):
            prefix = ['CFY', 'PFY', 'BPFY'][i]
            context = prefix + str(years[i]) + 'eFY_ifrs-full_ConsolidatedAndSeparateFinancialStatementsAxis_ifrs-full_' + member
            if c.get('ACONTEXT') != context or c.get('ACODE') != 'ifrs-full_Assets':
                raise SourceError('primary_asset_concept_period_scope_mismatch')
            if c.get('ADECIMAL') != '0' or c.get('ANEGATED', 'N') != 'N':
                raise SourceError('primary_asset_scale_or_sign_unverified')
    elif date_headers != years:
        raise SourceError('legacy_primary_three_period_header_mismatch')
    amounts = [integer(x) for x in texts[1:]]
    if any(x < 0 for x in amounts):
        raise SourceError('negative_asset_balance')
    return {'scope': scope, 'unit': 'KRW', 'precision_KRW': 1,
            'assets': dict(zip(years, amounts)), 'original_row': texts,
            'period_binding': 'exact_XBRL_context' if tagged else 'exact_BS_scope_and_three_year_end_headers',
            'group_sha256': sha(group.encode())}


def load_assets(raw, corp_code, year, scope='OFS'):
    raw = Path(raw)
    if not re.fullmatch(r'\d{8}', corp_code) or type(year) is not int or scope not in ('OFS', 'CFS'):
        raise SourceError('invalid_requested_identity_year_or_scope')
    path = raw / 'fs' / f'{corp_code}_{year}_{scope}.json'
    blob = path.read_bytes()
    api = json.loads(blob)
    rows = api.get('list') or []
    if api.get('status') != '000' or not rows:
        raise SourceError('financial_API_unavailable')
    for key, expected in [('corp_code', corp_code), ('bsns_year', str(year)),
                          ('reprt_code', '11011'), ('currency', 'KRW')]:
        if {r.get(key) for r in rows} != {expected}:
            raise SourceError('financial_API_metadata_mismatch_' + key)
    if any(r.get('fs_div') and r['fs_div'] != scope for r in rows):
        raise SourceError('financial_API_explicit_scope_mismatch')
    receipts = {r.get('rcept_no') for r in rows}
    if len(receipts) != 1 or not re.fullmatch(r'\d{14}', next(iter(receipts)) or ''):
        raise SourceError('financial_API_receipt_ambiguous')
    receipt = next(iter(receipts))
    request = json.loads(path.with_suffix('.request.json').read_text())
    params = {'corp_code': corp_code, 'bsns_year': str(year), 'reprt_code': '11011', 'fs_div': scope}
    if (request.get('sha256') != sha(blob)
            or request.get('request', {}).get('endpoint') != 'fnlttSinglAcntAll.json'
            or request['request'].get('params') != params):
        raise SourceError('HTTP_scope_request_or_payload_hash_mismatch')
    doc = raw / 'document' / receipt / f'{receipt}.xml'
    doc_bytes = doc.read_bytes()
    doc_request = json.loads((raw / 'document' / (receipt + '.request.json')).read_text())
    archive_path = raw / 'document' / (receipt + '.zip')
    archive = archive_path.read_bytes()
    if (doc_request.get('sha256') != sha(archive)
            or doc_request.get('request', {}).get('endpoint') != 'document.xml'
            or doc_request['request'].get('params') != {'rcept_no': receipt}):
        raise SourceError('original_document_request_or_archive_hash_mismatch')
    with zipfile.ZipFile(archive_path) as z:
        names = [n for n in z.namelist() if Path(n).name == doc.name]
        if len(names) != 1 or z.read(names[0]) != doc_bytes:
            raise SourceError('original_archive_XML_bytes_mismatch')
    source = __import__('textdec').dec(doc_bytes)
    if not re.search(r'<COMPANY-NAME\b[^>]*AREGCIK="' + corp_code + '"', source):
        raise SourceError('primary_company_mismatch')
    if not re.search(r'<DOCUMENT-NAME\b[^>]*ACODE="11011"', source):
        raise SourceError('primary_annual_report_kind_required')
    for unit, suffix in [('PERIODFROM', '0101'), ('PERIODTO', '1231')]:
        if re.findall(r'AUNIT="' + unit + r'"[^>]*AUNITVALUE="(\d{8})"', source) != [str(year) + suffix]:
            raise SourceError('primary_annual_cover_period_mismatch')
    facts = extract_asset_group(source, year, scope)
    api_assets = [r for r in rows if r.get('sj_div') == 'BS' and r.get('account_id') == 'ifrs-full_Assets']
    if len(api_assets) != 1:
        raise SourceError('unique_API_asset_total_required')
    values = [integer(api_assets[0].get(k, '')) for k in ['thstrm_amount', 'frmtrm_amount', 'bfefrmtrm_amount']]
    if values != list(facts['assets'].values()):
        raise SourceError('primary_API_asset_values_conflict')
    facts.update(corp_code=corp_code, reporting_year=year, source_receipt=receipt,
                 source_sha256=sha(doc_bytes), API_sha256=sha(blob), archive_sha256=sha(archive),
                 HTTP_scope_request_verified=True, original_archive_verified=True)
    return facts, source


def decide_continuity(latest, older, latest_source='', older_source=''):
    """Only an audit of unresolved cross-restatement basis, not a recovery rule."""
    year = latest['reporting_year']
    target = year - 2
    opening = target - 1
    conflicts = [y for y in sorted(set(latest['assets']) & set(older['assets']))
                 if latest['assets'][y] != older['assets'][y]]
    closing = latest['assets'][target]
    old_opening = older['assets'][opening]
    numerator = closing + old_opening
    result = {'target_fiscal_year': target, 'conflicting_overlap_years': conflicts,
              'latest_closing_asset_KRW': closing, 'older_report_opening_asset_KRW': old_opening,
              'arithmetic_candidate_only_KRW': numerator // 2 if numerator % 2 == 0 else str(numerator // 2) + '.5',
              'average_assets_for_admission_KRW': None, 'eligible_for_promotion': False,
              'opening_equity_adjustment_is_not_asset_basis_proof': True,
              'unobserved_earlier_restatement_or_compatibility_not_inferred': True}
    if (latest.get('corp_code') != older.get('corp_code')
            or older['reporting_year'] != year - 1):
        result.update(status='hold_company_or_report_year_mismatch', reason='Source company or reporting-year continuity does not match.')
    elif latest['scope'] != older['scope']:
        result.update(status='hold_scope_mismatch', reason='Do not combine OFS and CFS balances.')
    elif closing != older['assets'].get(target):
        result.update(status='hold_restatement_reaches_target_closing',
                      reason='The target closing balance changed; an opening measured on that same restated basis is unobserved.')
    elif conflicts:
        result.update(status='hold_matching_closing_is_not_earlier_opening_basis_proof',
                      reason='A later overlap changed. Matching target closing assets and unchanged opening equity do not prove the earlier opening assets were unaffected.')
    else:
        result.update(status='no_new_conflict_recovery_rule_required',
                      reason='This auditor adds no new admission proof; existing nonconflict alignment must be reviewed under its own contract.')
    # A matched opposite-scope history is evidence of a scope discontinuity,
    # never permission to borrow its older opening balance.
    if latest['scope'] == 'OFS' and conflicts and older_source:
        try:
            alternative = extract_asset_group(older_source, older['reporting_year'], 'CFS')
            overlaps = set(latest['assets']) & set(alternative['assets'])
            if len(overlaps) >= 2 and all(latest['assets'][y] == alternative['assets'][y] for y in overlaps):
                result.update(status='hold_opposite_scope_history_matches_latest_comparatives',
                              reason='Latest OFS history matches older CFS rather than older OFS; do not mix a CFS opening into an OFS time series.',
                              opposite_scope_observations=alternative)
        except SourceError:
            pass
    return result


def audit(raw, corp_code, latest_year=2024, scope='OFS'):
    try:
        latest, latest_source = load_assets(raw, corp_code, latest_year, scope)
        older, older_source = load_assets(raw, corp_code, latest_year - 1, scope)
        result = decide_continuity(latest, older, latest_source, older_source)
        return {'corp_code': corp_code, 'status': result['status'], 'latest_observations': latest,
                'older_observations': older, 'continuity_review': result,
                'eligible_for_promotion': False, 'database_created': False}
    except (SourceError, OSError, ValueError, KeyError, UnicodeError, zipfile.BadZipFile) as error:
        return {'corp_code': corp_code, 'status': 'hold_source_binding_unverified',
                'reason': str(error), 'eligible_for_promotion': False, 'database_created': False}
