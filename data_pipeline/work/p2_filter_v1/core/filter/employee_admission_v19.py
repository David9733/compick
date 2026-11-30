"""Review-bound employee admission and source-quality classification; never creates DB.

Runtime inputs are explicit raw/records/manifest. All manifest file references are
relative to the directory containing the manifest (the portable package root).
Frozen review approval covers the direct-cell parser only. This new admission
module still requires independent code review and parent whole-pipeline replay.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
import re

import employee_header_grid_v19 as producer

VERSION = 'employee-review-bound-admission-v19-1'
PINNED_PRODUCER_SHA256 = '8c421111fd43f577c40db33857d074a7fba5bd68f27455ab13f07601f0b1c0c9'
PINNED_INDEPENDENT_REVIEW_SHA256 = '1cb6879837d6f16122ce18dff046773ebff79fcef450a1065f016f0c0232871c'
PINNED_SOURCE_INVENTORY_SHA256 = '8a0c3c6f3dd78573117a7b7b7a751f2bd92b0829bdc2f8ef850c9d76b44067ca'
COUNT_FIELDS = ('emp_total', 'emp_regular', 'emp_contract')


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode('utf-8')).hexdigest()


def file_sha(path):
    return producer.sha(Path(path).read_bytes())


def relative_file(base, relative):
    producer.require(isinstance(relative, str) and relative and not Path(relative).is_absolute() and
                     '..' not in Path(relative).parts, 'nonportable_or_escaping_review_path', relative)
    path = Path(base)/relative
    producer.require(path.resolve().is_relative_to(Path(base).resolve()), 'review_path_escapes_package', relative)
    return path


def source_manifest(raw):
    raw = Path(raw)
    entries = {p.relative_to(raw).as_posix(): file_sha(p) for p in sorted(raw.rglob('*')) if p.is_file()}
    return {'file_count': len(entries), 'sha256': digest(entries)}


def baseline_semantic_digest(records):
    # Exclude absolute archival paths in the revision audit and unrelated finance
    # fields, but bind every employee value/status/reason/provenance and raw record.
    return digest(sorted([{'corp_code': r.get('corp_code'), 'fiscal_year': r.get('fiscal_year'),
                           'fs_div': r.get('fs_div'), 'employee': r.get('employee'),
                           'employee_source_record': r.get('employee_source_record')}
                          for r in records], key=lambda r: r['corp_code']))


def candidate_entries(scan):
    entries = []
    for proof in scan['proofs']:
        for candidate in proof['candidates']:
            entries.append({'corp_code': proof['corp_code'], 'field': candidate['field'],
                            'value': candidate['value'], 'company_proof_sha256': digest(proof),
                            'candidate_sha256': digest(candidate),
                            'source_cell_sha256': candidate['observation']['source_cell']['source_fragment_sha256'],
                            'source_offsets': [candidate['observation']['source_cell']['source_char_start'],
                                               candidate['observation']['source_cell']['source_char_end']]})
    return sorted(entries, key=lambda r: (r['corp_code'], r['field']))


def check_panel(records):
    producer.require(isinstance(records, list) and all(isinstance(r, dict) and isinstance(r.get('employee'), dict) and
                     all(isinstance(c, dict) for c in r['employee'].values()) and
                     set(COUNT_FIELDS+('salary_disclosed','tenure_disclosed')).issubset(r['employee']) and
                     isinstance(r.get('employee_source_record'), dict) and isinstance(r.get('filing_revision_audit'), dict) for r in records),
                     'employee_review_records_invalid_structure')
    producer.require(len(records) == 49 and {r.get('corp_code') for r in records} == producer.EXPECTED_COMPANY_CODES and
                     {r.get('fiscal_year') for r in records} == {2024} and {r.get('fs_div') for r in records} == {'OFS'},
                     'employee_review_manifest_panel_not_authorized')


def count_scope_ambiguity(notes):
    """Bind people-inclusion clauses to their nearest explicit metric subject.

    General table notes remain ambiguous for snapshot headcount. Explicit payroll
    clauses, negative inclusion and current-in-service joiner-only notes differ.
    """
    hits = []
    topic_ending = r'(?:에는|은|는|[:：])'
    topics = re.compile(
        r'(?P<salary>(?:상기)?(?:(?:연간)?급여총액|1인(?:당)?평균급여(?:액)?|평균급여액|급여액|보수총액)'+topic_ending+r')'
        r'|(?P<count>(?:직원(?:등)?(?:의)?현황|직원(?:의)?수|직원인원|총원|직원합계|기간제근로자|정규근로자)'+topic_ending+r')'
        r'|(?P<general>(?:상기(?:내용|표|현황)|(?:위|본)(?:표|현황))'+topic_ending+r'?)')
    people = re.compile(r'(?P<departed>퇴사자|퇴직자|퇴사한직원|퇴직한직원)|(?P<joined>입사자|입사한직원)')
    predicates = re.compile(r'제외하지않|(?:미|불|비)포함|포함(?:하|되)지(?:않|아니)|포함안|제외|포함|합산|대상')
    snapshot_basis = re.compile(r'(?:기준일|연말|기말|말일)현재(?:의)?(?:재직|근무|인원)|현재재직(?:중)?|연말기준재직')
    for paragraph in notes:
        for sentence in re.split(r'주[0-9]+[)）]|※|(?<=다)[.。]', paragraph):
            compact = producer.norm(sentence)
            matches = list(topics.finditer(compact))
            segments = []
            if not matches:
                segments.append(('general', compact))
            else:
                if matches[0].start():
                    segments.append(('general', compact[:matches[0].start()]))
                for index, topic in enumerate(matches):
                    end = matches[index+1].start() if index+1 < len(matches) else len(compact)
                    segments.append((topic.lastgroup, compact[topic.start():end]))
            ambiguous = False
            for topic, segment in segments:
                if topic == 'salary':
                    continue
                for person in people.finditer(segment):
                    following = segment[person.end():]
                    predicate = predicates.search(following)
                    if predicate is None:
                        continue
                    word = predicate[0]
                    if word != '제외하지않' and (word.startswith(('미', '불', '비')) or word == '제외' or re.search(r'하지않|되지않|하지아니|되지아니|포함안', word)):
                        continue
                    object_text = following[:predicate.start()]
                    if topic == 'general' and re.search(r'(?:의)?(?:급여|보수|상여|퇴직금)(?:만|를|을|가|도)?', object_text) and not re.search(r'인원|직원수|숫자', object_text):
                        continue
                    if person.lastgroup == 'joined' and snapshot_basis.search(segment):
                        continue
                    ambiguous = True
                    break
                if ambiguous:
                    break
            if ambiguous:
                hits.append(sentence.strip())
    return hits


def quality_notes(text, group):
    """Read adjacent prose P and small one-cell narrative note tables.

    A note is sometimes a NORMAL table immediately after EMPLOYEE, rather than a
    P. New data tables/subsections still terminate the employee-note boundary.
    A subsection title at the end of a mixed P does not erase its preceding note.
    """
    containing = [n for n in producer.section_nodes(text) if n['tag'] == 'SECTION-2' and
                  n['start'] <= group['start'] < group['end'] <= n['end']]
    producer.require(len(containing) == 1, 'employee_quality_section_not_unique')
    trailing = text[group['end']:containing[0]['end']]
    stop = re.search(r'<(?:TABLE-GROUP\b|TITLE\b|SECTION-[12]\b)', trailing, re.I)
    if stop:
        trailing = trailing[:stop.start()]
    values = list(group.get('prefix_notes', [])); evidence = []
    next_section = re.compile(r'(?:\(?[0-9]+[.)]\s*)?(?:육아\s*지원\s*제도\s*사용\s*현황|유연\s*근무\s*제도\s*사용\s*현황|미등기\s*임원\s*보수\s*현황)')
    for match in re.finditer(r'<(P|TABLE)\b[^>]*>(.*?)</\1>', trailing, re.S | re.I):
        kind = match[1].upper()
        if kind == 'TABLE':
            rows = re.findall(r'<TR\b[^>]*>(.*?)</TR>', match[2], re.S | re.I)
            cells = [re.findall(r'<(?:TD|TE|TU|TH)\b[^>]*>(.*?)</(?:TD|TE|TU|TH)>', row, re.S | re.I) for row in rows]
            if not rows or len(rows) > 3 or any(len(row) != 1 for row in cells) or re.search(r'<TH\b|\b(?:ACODE|AUNIT)\s*=', match[2], re.I):
                break
            value = ' '.join(producer.clean(row[0]) for row in cells)
            if not re.search(r'주\s*[0-9]*\s*[)）:]|※|상기|직원|급여|근속|육아|유연|미등기', value):
                break
        else:
            value = producer.clean(match[2])
        boundary = next_section.search(value)
        retained = value[:boundary.start()].strip() if boundary else value
        if retained:
            values.append(retained)
            start, end = group['end']+match.start(), group['end']+match.end()
            evidence.append({'retained_employee_note': retained, 'physical_block_text': value, 'block_kind': kind,
                             'source_char_start': start, 'source_char_end': end,
                             'source_fragment_sha256': producer.sha(text[start:end].encode('utf-8'))})
        if boundary:
            break
    return values, evidence


def source_count_observations(text, group):
    """For provenance only, including held facts. This is not an admission parser."""
    result = {}
    for field, (_, code) in producer.FIELD_CODES.items():
        values = []
        pattern = r'<TE\b([^>]*)>(.*?)</TE>'
        for match in re.finditer(pattern, group['text'], re.S | re.I):
            if producer.attrs(match[1]).get('ACODE') != code:
                continue
            raw = producer.clean(match[2]); start = group['start']+match.start(); end = group['start']+match.end()
            value = producer.count_cell(raw)
            values.append({**value, 'ACODE': code, 'source_char_start': start, 'source_char_end': end,
                           'source_fragment_sha256': producer.sha(text[start:end].encode('utf-8'))})
        result[field] = values
    return result


def classify_quality(raw, record, proof):
    """Return field-local holds and raw evidence. No company-code exceptions."""
    co = record['corp_code']
    result = {'corp_code': co, 'holds': [], 'observations': {}, 'notes': [], 'unsupported': [],
              'classification_derivatives_allowed': True, 'direct_salary_tenure_not_modified': True}
    try:
        text, api_rows, binding = producer.source_binding(raw, record)
        result['source_binding'] = binding
        group = producer.employee_group(text)
        result['notes'], result['note_source_evidence'] = quality_notes(text, group)
        result['observations'] = source_count_observations(text, group)
        # A ready string is not source evidence. Existing counts still need a
        # matching direct total or a complete direct detail column. In
        # particular, all blank API/details cannot support a ready numeric0.
        api_fields = {'emp_regular': 'rgllbr_co', 'emp_contract': 'cnttk_co', 'emp_total': 'sm'}
        for field in COUNT_FIELDS:
            old = record.get('employee', {}).get(field, {})
            if old.get('status') != 'ready':
                continue
            observations = result['observations'].get(field, [])
            numeric = [o['value'] for o in observations if o['value'] is not None]
            if len(numeric) == 1:
                if old.get('value') != numeric[0]:
                    result['holds'].append({'fields': [field], 'code': 'ready_count_conflicts_with_direct_source_observation',
                                           'detail': field})
            else:
                detail_values = [producer.count_cell(row.get(api_fields[field], ''))['value'] for row in api_rows]
                if not detail_values or any(v is None for v in detail_values) or sum(detail_values) != old.get('value'):
                    result['holds'].append({'fields': [field], 'code': 'ready_count_has_no_direct_or_complete_detail_support',
                        'detail': 'A literal source blank and incomplete API column cannot support this ready number; no partition imputation is permitted.'})
        ambiguity = count_scope_ambiguity(result['notes'])
        if ambiguity:
            result['holds'].append({'fields': list(COUNT_FIELDS),
                'code': 'point_in_time_population_scope_unresolved',
                'detail': 'A general employee-table note includes joiners/leavers without limiting the claim to payroll. A year-end caption does not resolve the conflicting population scope.',
                'source_notes': ambiguity})
    except producer.SourceHold as exc:
        if exc.code == 'employee_leading_scope_anchor_unsupported':
            # A new parser's unsupported prose boundary is not affirmative proof
            # that an already disclosed API number is false. No new candidate is
            # admitted, and parent receives the unresolved validation boundary.
            result['unsupported'].append({'code': exc.code, 'detail': exc.detail})
        else:
            result['holds'].append({'fields': list(COUNT_FIELDS), 'code': exc.code, 'detail': exc.detail})
    except (OSError, ValueError, KeyError, TypeError) as exc:
        result['holds'].append({'fields': list(COUNT_FIELDS), 'code': 'employee_quality_source_read_error',
                                'detail': type(exc).__name__})
    reason = proof['reason']
    detail = proof.get('holds', [{}])[-1].get('detail', '') if proof.get('holds') else ''
    if reason in {'detail_partial_exceeds_company_total', 'complete_detail_company_total_conflict'}:
        field = detail if detail in COUNT_FIELDS else None
        if field:
            result['holds'].append({'fields': [field], 'code': reason, 'detail': detail})
            result['classification_derivatives_allowed'] = False
    elif reason in {'employee_detail_classification_identity_conflict', 'company_classification_total_conflict'}:
        result['holds'].append({'fields': list(COUNT_FIELDS), 'code': reason,
                                'detail': 'No field-local contradiction identifies which term in R+C=T is wrong. '+detail})
        result['classification_derivatives_allowed'] = False
    elif reason in {'ready_subtype_direct_total_conflict', 'baseline_company_headcount_not_same_verified_total',
                    'API_document_employee_cell_conflict'}:
        fields = [detail] if detail in COUNT_FIELDS else (['emp_total'] if reason.startswith('baseline_company') else list(COUNT_FIELDS))
        result['holds'].append({'fields': fields, 'code': reason, 'detail': detail})
        result['classification_derivatives_allowed'] = False
    elif not proof.get('source_conditions_passed') and reason != 'employee_leading_scope_anchor_unsupported':
        # Geometry/source/period failures cannot be ignored merely because the
        # input cell happened to have a ready string.
        result['holds'].append({'fields': list(COUNT_FIELDS), 'code': reason, 'detail': detail})
    if result['holds'] or result['unsupported']:
        result['classification_derivatives_allowed'] = False
    result['held_fields'] = sorted({field for issue in result['holds'] for field in issue['fields']})
    return result


def independent_refs(base, manifest):
    code = relative_file(base, manifest['producer']['path'])
    producer.require(file_sha(code) == manifest['producer']['sha256'] == PINNED_PRODUCER_SHA256 and
                     file_sha(producer.__file__) == PINNED_PRODUCER_SHA256, 'employee_producer_code_SHA_mismatch')
    universe = relative_file(base, manifest['expected_universe']['path'])
    producer.require(file_sha(universe) == manifest['expected_universe']['sha256'] == producer.EXPECTED_UNIVERSE_SHA256,
                     'expected_universe_SHA_mismatch')
    approved = producer.read_json(universe)
    panels = [p for p in approved['panels'] if p.get('fiscal_year') == 2024 and p.get('scope') == 'OFS']
    producer.require(len(panels) == 1 and set(panels[0]['company_codes']) == producer.EXPECTED_COMPANY_CODES,
                     'expected_universe_panel_mismatch')
    review_path = relative_file(base, manifest['independent_review']['path'])
    producer.require(file_sha(review_path) == manifest['independent_review']['sha256'] == PINNED_INDEPENDENT_REVIEW_SHA256,
                     'independent_review_artifact_SHA_mismatch')
    review = producer.read_json(review_path)
    producer.require(review.get('status') == 'PASS_DIRECT_NUMERIC_CANDIDATE_PARSER_ONLY' and
                     review.get('code_sha256') == PINNED_PRODUCER_SHA256 and
                     review.get('input_scope', {}).get('FY') == 2024 and review['input_scope'].get('companies') == 49 and
                     review['input_scope'].get('fs_div') == 'OFS', 'independent_review_scope_or_result_not_approved')
    inventory_path = relative_file(base, manifest['independent_source_inventory']['path'])
    producer.require(file_sha(inventory_path) == manifest['independent_source_inventory']['sha256'] == PINNED_SOURCE_INVENTORY_SHA256 ==
                     review.get('independent_source_inventory', {}).get('inventory_sha256'), 'independent_source_inventory_SHA_mismatch')
    return review, producer.read_json(inventory_path)


def verify_inventory(raw, records, inventory):
    producer.require(len(inventory) == 49 and {i['corp_code'] for i in inventory} == producer.EXPECTED_COMPANY_CODES,
                     'reviewed_source_inventory_population_changed')
    for item in inventory:
        co, receipt = item['corp_code'], item['receipt']
        producer.require(item['fiscal_year'] == 2024 and
                         file_sha(Path(raw)/'emp'/f'{co}_2024.json') == item['api_sha256'] and
                         file_sha(Path(raw)/'document'/receipt/(receipt+'.xml')) == item['source_xml_sha256'] and
                         file_sha(Path(raw)/'document'/(receipt+'.zip')) == item['archive_sha256'],
                         'source_differs_from_independent_review_inventory', co)


def verify_candidates_against_review(scan, review):
    observed = {(e['corp_code'], e['field']): e for e in candidate_entries(scan)}
    source_checks = review['independent_source_inventory']['exact_raw_source_fragment_checks']
    approved = {(e['corp_code'], e['field']): e for e in source_checks}
    producer.require(len(approved) == len(source_checks) and set(observed) == set(approved),
                     'review_candidate_population_changed')
    for key, current in observed.items():
        expected = approved[key]
        producer.require(current['value'] == expected['value'] and
                         current['source_cell_sha256'] == expected['source_cell_sha256'] and
                         current['source_offsets'] == expected['offsets'], 'review_candidate_direct_source_changed', key)


def verify_manifest(raw, records, manifest_path, fresh_scan, raw_manifest):
    manifest_path = Path(manifest_path); base = manifest_path.parent
    manifest = producer.read_json(manifest_path)
    producer.require(isinstance(manifest, dict), 'employee_review_manifest_invalid_structure')
    producer.require(manifest.get('version') == VERSION, 'employee_admission_manifest_version_mismatch')
    producer.require(manifest.get('scope') == {'fiscal_year': 2024, 'fs_div': 'OFS',
                     'company_codes': sorted(producer.EXPECTED_COMPANY_CODES)}, 'employee_admission_manifest_scope_mismatch')
    producer.require(relative_file(base, manifest['raw_relative_path']).resolve() == Path(raw).resolve(),
                     'employee_manifest_raw_path_mismatch')
    producer.require(manifest.get('source_manifest') == raw_manifest, 'employee_source_manifest_SHA_mismatch')
    producer.require(manifest.get('employee_baseline_semantic_sha256') == baseline_semantic_digest(records),
                     'employee_baseline_semantic_SHA_mismatch')
    producer.require(manifest.get('admission_code_sha256') == file_sha(__file__), 'employee_admission_code_SHA_mismatch')
    review, inventory = independent_refs(base, manifest)
    verify_inventory(raw, records, inventory)
    verify_candidates_against_review(fresh_scan, review)
    producer.require(manifest.get('candidate_proofs') == candidate_entries(fresh_scan),
                     'employee_candidate_proof_SHA_or_declared_evidence_mismatch')
    producer.require(manifest.get('all_company_quality_proofs_sha256') == digest(fresh_scan['proofs']),
                     'employee_quality_proof_SHA_or_errorreason_mismatch')
    return manifest


def apply(raw, records, reviewmanifest):
    """Return {'records': copied_data, 'report': quality/admission_report}.

    FY2025 or other panels cannot reuse the FY2024 approval. On an invalid approval
    no new value is admitted. Source-based quality holds still take precedence.
    Original conflict cells and all non-employee data are preserved byte-for-byte
    at the JSON-value level; new holds retain previous and source observations.
    """
    result = copy.deepcopy(records)
    report = {'version': VERSION, 'admission_gate': 'BLOCK', 'scope': {'fiscal_year': 2024, 'fs_div': 'OFS', 'companies': 49},
              'promotions': [], 'promotion_count': 0, 'quality': [], 'new_quality_holds': [], 'integrity_issues': [],
              'database_gate': 'BLOCK', 'database_created': False, 'whole_pipeline_completeness_claimed': False,
              'admission_code_independent_review_required_separately': True}
    try:
        check_panel(records)
    except producer.SourceHold as exc:
        report['integrity_issues'].append({'code': exc.code, 'detail': 'Approval covers FY2024 OFS fixed49 only; other panels are skipped without modifying values.'})
        report['panel_effect'] = 'SKIP_HOLD_NOT_AUTHORIZED'
        return {'records': result, 'report': report}
    try:
        before_raw = source_manifest(raw)
        fresh = producer.scan(raw, records)
    except (producer.SourceHold, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        report['integrity_issues'].append({'code': 'employee_source_snapshot_or_replay_failed',
            'detail': exc.code if isinstance(exc, producer.SourceHold) else type(exc).__name__})
        return {'records': result, 'report': report}
    proof_by = {p['corp_code']: p for p in fresh['proofs']}
    quality_by = {}
    for record in records:
        quality = classify_quality(raw, record, proof_by[record['corp_code']])
        quality_by[record['corp_code']] = quality; report['quality'].append(quality)
    by = {r['corp_code']: r for r in result}
    for record in records:
        quality = quality_by[record['corp_code']]
        for field in quality['held_fields']:
            old = record['employee'][field]
            if old.get('status') in {'conflict', 'quarantined'}:
                continue
            issues = [i for i in quality['holds'] if field in i['fields']]
            by[record['corp_code']]['employee'][field] = {
                'value': None, 'status': 'conflict', 'reason': 'employee_source_quality_hold:'+issues[0]['code'],
                'value_kind': 'source_observation_preserved_but_requested_scope_or_consistency_unresolved',
                'provenance': {'original_cell': copy.deepcopy(old), 'source_quality_issues': copy.deepcopy(issues),
                    'direct_raw_observations': copy.deepcopy(quality['observations'].get(field, [])),
                    'source_binding': copy.deepcopy(quality.get('source_binding', {})),
                    'employee_scope_notes': copy.deepcopy(quality['notes'])}}
            report['new_quality_holds'].append({'corp_code': record['corp_code'], 'field': field,
                'original_value': old.get('value'), 'original_status': old.get('status'), 'reason_codes': [i['code'] for i in issues]})
    try:
        manifest = verify_manifest(raw, records, reviewmanifest, fresh, before_raw)
        for proof in fresh['proofs']:
            quality = quality_by[proof['corp_code']]
            for candidate in proof['candidates']:
                field = candidate['field']
                if field in quality['held_fields']:
                    continue
                old = by[proof['corp_code']]['employee'][field]
                producer.require(old == candidate['original_cell'], 'employee_candidate_original_cell_changed')
                producer.require(old.get('value') is None and old.get('status') not in {'ready', 'conflict', 'quarantined'},
                                 'employee_candidate_target_not_unresolved')
                observation = candidate['observation']
                producer.require(observation['kind'] in {'explicit_numeric_zero', 'explicit_numeric_positive'} and
                                 producer.count_cell(observation['raw'])['value'] == candidate['value'],
                                 'employee_candidate_is_not_literal_source_numeric')
                by[proof['corp_code']]['employee'][field] = {
                    'value': candidate['value'], 'status': 'ready', 'reason': 'independently_reviewed_direct_primary_employee_subtype_total',
                    'value_kind': 'direct_primary_company_subtype_total',
                    'provenance': {'original_cell': copy.deepcopy(old), 'source_binding': copy.deepcopy(proof['source_binding']),
                        'source_table': copy.deepcopy(proof['source_table']), 'observation': copy.deepcopy(observation),
                        'producer_sha256': PINNED_PRODUCER_SHA256, 'independent_review_sha256': PINNED_INDEPENDENT_REVIEW_SHA256,
                        'candidate_proof_sha256': digest(proof), 'admission_manifest_sha256': file_sha(reviewmanifest)}}
                report['promotions'].append({'corp_code': proof['corp_code'], 'field': field, 'value': candidate['value'],
                                              'source_kind': observation['kind']})
        report['admission_gate'] = 'PASS_REVIEW_BOUND_DIRECT_COUNTS_ONLY'
    except (producer.SourceHold, OSError, ValueError, KeyError, TypeError) as exc:
        code = exc.code if isinstance(exc, producer.SourceHold) else 'employee_review_manifest_read_or_schema_error'
        report['integrity_issues'].append({'code': code, 'detail': exc.detail if isinstance(exc, producer.SourceHold) else type(exc).__name__})
        # No partially applied admissions survive a later validation failure.
        for item in report['promotions']:
            co, field = item['corp_code'], item['field']; before = next(r for r in records if r['corp_code'] == co)
            by[co]['employee'][field] = copy.deepcopy(before['employee'][field])
        report['promotions'] = []
    after_raw = source_manifest(raw)
    if before_raw != after_raw:
        # Fail closed for concurrent source changes, including source-quality
        # output based on a now-inconsistent snapshot.
        result = copy.deepcopy(records); report['promotions'] = []; report['new_quality_holds'] = []
        report['admission_gate'] = 'BLOCK'
        report['integrity_issues'].append({'code': 'employee_raw_changed_during_admission'})
    report['source_manifest'] = before_raw
    report['promotion_count'] = len(report['promotions'])
    report['raw_source_unchanged'] = before_raw == after_raw
    report['quality_unsupported'] = [{'corp_code': q['corp_code'], **u} for q in report['quality'] for u in q['unsupported']]
    for old, new in zip(records, result):
        producer.require({k: v for k, v in old.items() if k != 'employee'} == {k: v for k, v in new.items() if k != 'employee'},
                         'nonemployee_data_changed_during_admission')
        for field in ('salary_disclosed', 'tenure_disclosed'):
            producer.require(old['employee'][field] == new['employee'][field], 'direct_salary_tenure_changed_during_count_admission')
        for field, cell in old['employee'].items():
            if cell.get('status') in {'conflict', 'quarantined'}:
                producer.require(cell == new['employee'][field], 'existing_employee_conflict_changed')
    return {'records': result, 'report': report}


def create_review_manifest(package_root, records, raw_relative_path, producer_relative_path,
                           review_relative_path, inventory_relative_path, universe_relative_path):
    """Build a reproducible manifest from an already pinned independent review.

    Cannot approve a new parser, source inventory, company or candidate merely by
    changing a PASS flag: their independent artifact/code SHA pins are frozen.
    """
    base = Path(package_root)
    raw = relative_file(base, raw_relative_path)
    check_panel(records)
    scan = producer.scan(raw, records)
    manifest = {'version': VERSION, 'scope': {'fiscal_year': 2024, 'fs_div': 'OFS',
                'company_codes': sorted(producer.EXPECTED_COMPANY_CODES)},
                'raw_relative_path': raw_relative_path,
                'producer': {'path': producer_relative_path, 'sha256': PINNED_PRODUCER_SHA256},
                'independent_review': {'path': review_relative_path, 'sha256': PINNED_INDEPENDENT_REVIEW_SHA256},
                'independent_source_inventory': {'path': inventory_relative_path, 'sha256': PINNED_SOURCE_INVENTORY_SHA256},
                'expected_universe': {'path': universe_relative_path, 'sha256': producer.EXPECTED_UNIVERSE_SHA256},
                'admission_code_sha256': file_sha(__file__), 'source_manifest': source_manifest(raw),
                'employee_baseline_semantic_sha256': baseline_semantic_digest(records),
                'candidate_proofs': candidate_entries(scan), 'all_company_quality_proofs_sha256': digest(scan['proofs']),
                'authority_scope': 'direct employee counts only; no DB or completeness approval'}
    review, inventory = independent_refs(base, manifest)
    verify_inventory(raw, records, inventory)
    verify_candidates_against_review(scan, review)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    create = sub.add_parser('create-manifest')
    create.add_argument('--package-root', type=Path, required=True)
    create.add_argument('--baseline', type=Path, required=True)
    for name in ['raw', 'producer', 'review', 'inventory', 'universe']:
        create.add_argument('--'+name+'-relative', required=True)
    create.add_argument('--output-relative', required=True)
    run = sub.add_parser('apply')
    run.add_argument('--raw', type=Path, required=True); run.add_argument('--baseline', type=Path, required=True)
    run.add_argument('--manifest', type=Path, required=True); run.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.command == 'create-manifest':
        output = relative_file(args.package_root, args.output_relative)
        producer.require(not output.exists(), 'manifest_output_must_be_new')
        raw = relative_file(args.package_root, args.raw_relative)
        producer.require(not output.resolve().is_relative_to(raw.resolve()), 'manifest_output_must_not_overlap_raw')
        manifest = create_review_manifest(args.package_root, producer.read_json(args.baseline), args.raw_relative,
                   args.producer_relative, args.review_relative, args.inventory_relative, args.universe_relative)
        output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({'manifest': str(output), 'approved_direct_candidate_count': len(manifest['candidate_proofs']), 'database_gate': 'BLOCK'}))
    else:
        producer.require(not args.output.exists(), 'admission_output_must_be_new')
        producer.require(not args.output.resolve().is_relative_to(args.raw.resolve()), 'admission_output_must_not_overlap_raw')
        result = apply(args.raw, producer.read_json(args.baseline), args.manifest)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({k: v for k, v in result['report'].items() if k not in {'quality'}}, ensure_ascii=False))


if __name__ == '__main__':
    main()
