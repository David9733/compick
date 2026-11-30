"""Source-bound employee subtype totals. Produces review candidates, never ready cells.

Only direct numeric cells are exposed. This module neither interprets source dashes
as zero nor derives a subtype by subtraction. Counts are issuer employees, not a
claim that indefinite-term employees are the same as all definitions of regular staff.
The caller must rerun its revision guardian after adopting a new source dependency.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import unicodedata
import zipfile

VERSION = 'employee-direct-total-header-grid-v19-1'
# Approved precollection universe, copied from the pinned v18 panel, not raw/results.
EXPECTED_COMPANY_CODES = frozenset(['00114765', '00125725', '00127200', '00128032', '00139083', '00144252', '00152686', '00152729', '00153861', '00155212', '00158963', '00162911', '00253985', '00264671', '00300405', '00359580', '00364467', '00364847', '00365758', '00398808', '00407285', '00410915', '00432102', '00447487', '00456218', '00486370', '00492894', '00540571', '00543107', '00573579', '00642897', '00763701', '00765569', '00803425', '00982023', '01090471', '01168383', '01203312', '01207901', '01217829', '01234507', '01251577', '01275665', '01326792', '01344336', '01357765', '01414422', '01494118', '01505186'])
EXPECTED_UNIVERSE_SHA256 = 'f3ba7127f716ff679cf2559bb436691ed13fabc44c305a2d86543f9c43ddbbab'
FIELD_CODES = {'emp_regular': ('EMP_REO', 'EMP_REOT'),
               'emp_contract': ('EMP_COC', 'EMP_COCT'),
               'emp_total': ('EMP_CN', 'EMP_CNT')}
SHORT_CODES = {'emp_regular': ('EMP_REOS', 'EMP_REOST'),
               'emp_contract': ('EMP_COCS', 'EMP_COCST')}
COUNT_PATHS = {
    'emp_regular': ['직원', '직원수', '기간의정함이없는근로자', '전체'],
    'emp_contract': ['직원', '직원수', '기간제근로자', '전체'],
    'emp_total': ['직원', '직원수', '합계'],
    'regular_short': ['직원', '직원수', '기간의정함이없는근로자', '(단시간근로자)'],
    'contract_short': ['직원', '직원수', '기간제근로자', '(단시간근로자)'],
}
BLANKS = {'', '-', '−', '—', '―', '－'}


class SourceHold(ValueError):
    def __init__(self, code, detail=''):
        super().__init__(code + (': ' + detail if detail else ''))
        self.code, self.detail = code, detail


def require(condition, code, detail=''):
    if not condition:
        raise SourceHold(code, str(detail))


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def norm(text):
    return re.sub(r'[\s\u200b\ufeff]+', '', unicodedata.normalize('NFKC', str(text)))


def clean(text):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]*>', ' ', text))).strip()


def attrs(text):
    pairs = re.findall(r'([A-Za-z_][\w:.-]*)\s*=\s*([\'"])(.*?)\2', text, re.S)
    names = [k.upper() for k, _, _ in pairs]
    require(len(names) == len(set(names)), 'duplicate_source_attribute')
    return {k.upper(): html.unescape(v) for k, _, v in pairs}


def count_cell(text):
    """Exact integer count or literal blank. No monetary multiplier, float or imputation."""
    token = norm(text)
    if token in BLANKS:
        return {'raw': text, 'kind': 'literal_blank', 'value': None}
    require(bool(re.fullmatch(r'(?:[0-9]+|[1-9][0-9]{0,2}(?:,[0-9]{3})+)', token)),
            'invalid_employee_count', text)
    return {'raw': text, 'kind': 'explicit_numeric_zero' if int(token.replace(',', '')) == 0
            else 'explicit_numeric_positive', 'value': int(token.replace(',', ''))}


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


class TableGrid(HTMLParser):
    """Tolerant of DART's non-XML text, strict about table and span geometry."""
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.source = source
        self.line_offsets = [0]
        for m in re.finditer('\n', source):
            self.line_offsets.append(m.end())
        self.rows, self.cells = [], []
        self.current_row, self.current_cell, self.phase = None, None, None
        self.table_depth = 0
        self.feed(source)
        self.close()
        require(self.current_cell is None and self.current_row is None and self.table_depth == 0,
                'unclosed_employee_table')
        require(self.rows and self.cells, 'empty_employee_table')
        self.grid = {}
        width = 0
        for r, row in enumerate(self.rows):
            col = 0
            for cell in row['cells']:
                while (r, col) in self.grid:
                    col += 1
                cell['row'], cell['column'] = r, col
                for rr in range(r, r + cell['rowspan']):
                    require(rr < len(self.rows), 'rowspan_beyond_table')
                    require(self.rows[rr]['phase'] == row['phase'], 'rowspan_crosses_header_body')
                    for cc in range(col, col + cell['colspan']):
                        require((rr, cc) not in self.grid, 'overlapping_table_span')
                        self.grid[rr, cc] = cell
                col += cell['colspan']
                width = max(width, col)
        require(width <= 100 and len(self.rows) <= 2000, 'employee_table_size_unsupported')
        self.width = width
        require(all((r, c) in self.grid for r in range(len(self.rows)) for c in range(width)),
                'employee_table_grid_hole')
        headers = [i for i, row in enumerate(self.rows) if row['phase'] == 'thead']
        require(headers and headers == list(range(len(headers))), 'employee_header_rows_not_contiguous')
        self.header_rows = len(headers)

    def source_offset(self):
        line, col = self.getpos()
        return self.line_offsets[line-1] + col

    def handle_starttag(self, tag, attribute_pairs):
        tag = tag.lower()
        ad = {k.upper(): v for k, v in attribute_pairs}
        require(len(ad) == len(attribute_pairs), 'duplicate_source_attribute')
        if tag == 'table':
            self.table_depth += 1
            require(self.table_depth == 1, 'nested_employee_table')
        elif tag in ('thead', 'tbody'):
            require(self.phase is None, 'nested_employee_row_group')
            self.phase = tag
        elif tag == 'tr':
            require(self.current_row is None and self.phase in ('thead', 'tbody'),
                    'employee_row_outside_group')
            self.current_row = {'phase': self.phase, 'cells': []}
            self.rows.append(self.current_row)
        elif tag in ('td', 'th', 'tu', 'te'):
            require(self.current_row is not None and self.current_cell is None, 'nested_or_unbound_employee_cell')
            spans = {}
            for name in ('ROWSPAN', 'COLSPAN'):
                value = ad.get(name, '1')
                require(bool(re.fullmatch(r'[1-9][0-9]{0,2}', value or '')), 'invalid_employee_span')
                spans[name.lower()] = int(value)
            self.current_cell = {'tag': tag.upper(), 'attributes': ad, 'parts': [],
                                 'source_char_start': self.source_offset(), **spans}
        elif tag == 'br' and self.current_cell is not None:
            self.current_cell['parts'].append(' ')

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in ('td', 'th', 'tu', 'te'):
            require(self.current_cell is not None and self.current_cell['tag'] == tag.upper(),
                    'mismatched_employee_cell_tag')
            cell = self.current_cell
            cell['raw_text'] = re.sub(r'\s+', ' ', ''.join(cell.pop('parts'))).strip()
            closing = re.match(r'</\s*'+tag+r'\s*>', self.source[self.source_offset():], re.I)
            require(closing is not None, 'malformed_employee_cell_closing_tag')
            cell['source_char_end'] = self.source_offset() + closing.end()
            self.current_row['cells'].append(cell)
            self.cells.append(cell)
            self.current_cell = None
        elif tag == 'tr':
            require(self.current_row is not None and self.current_cell is None, 'mismatched_employee_row')
            self.current_row = None
        elif tag in ('thead', 'tbody'):
            require(self.phase == tag and self.current_row is None, 'mismatched_employee_row_group')
            self.phase = None
        elif tag == 'table':
            require(self.table_depth == 1 and self.current_cell is None, 'mismatched_employee_table')
            self.table_depth -= 1

    def handle_data(self, data):
        if self.current_cell is not None:
            self.current_cell['parts'].append(data)

    def header_path(self, column):
        path, seen = [], set()
        for row in range(self.header_rows):
            cell = self.grid[row, column]
            token = (cell['row'], cell['column'])
            if token not in seen:
                path.append(norm(cell['raw_text']))
                seen.add(token)
        return path

    def unique_column(self, path):
        matches = [c for c in range(self.width) if self.header_path(c) == path]
        require(len(matches) == 1, 'ambiguous_or_missing_employee_semantic_header', path)
        return matches[0]


def section_nodes(text):
    nodes, stack = [], []
    for m in re.finditer(r'<(/?)(SECTION-[12]|CORRECTION)\b[^>]*>', text, re.I):
        closing, tag = m[1], m[2].upper()
        if not closing:
            node = {'tag': tag, 'start': m.start(), 'open_end': m.end(), 'parents': list(stack)}
            stack.append(node)
        else:
            require(bool(stack) and stack[-1]['tag'] == tag, 'unbalanced_document_section')
            node = stack.pop(); node['end'] = m.end(); nodes.append(node)
    require(not stack, 'unclosed_document_section')
    return nodes


def first_title(text, node):
    match = re.search(r'<TITLE\b([^>]*)>(.*?)</TITLE>', text[node['open_end']:node['end']], re.S | re.I)
    require(match is not None, 'employee_section_title_missing')
    return attrs(match[1]), clean(match[2])


def employee_group(text):
    found = []
    for node in section_nodes(text):
        if node['tag'] != 'SECTION-2' or any(p['tag'] == 'CORRECTION' for p in node['parents']):
            continue
        ta, title = first_title(text, node)
        if ta.get('AASSOCNOTE') != 'D-0-8-1-0':
            continue
        parents = [p for p in node['parents'] if p['tag'] == 'SECTION-1']
        require(len(parents) == 1, 'employee_chapter_scope_ambiguous')
        _, chapter_title = first_title(text, parents[0])
        require('임원및직원' in norm(chapter_title) and '현황' in norm(title), 'wrong_employee_section_scope')
        found.append((node, title, chapter_title))
    require(len(found) == 1, 'employee_current_section_not_unique')
    node, title, chapter_title = found[0]
    fragment = text[node['open_end']:node['end']]
    groups, stack = [], []
    for m in re.finditer(r'<(/?)TABLE-GROUP\b([^>]*)>', fragment, re.I):
        if not m[1]:
            stack.append((m, attrs(m[2])))
        else:
            require(stack, 'unbalanced_table_group')
            opening, ad = stack.pop()
            if ad.get('ACLASS') == 'EMPLOYEE':
                require(not stack, 'nested_employee_table_group')
                groups.append((node['open_end'] + opening.start(), node['open_end'] + m.end()))
    require(not stack and len(groups) == 1, 'employee_typed_group_not_unique')
    start, end = groups[0]
    trailing = text[end:node['end']]
    # Notes belong to this group only until another table/title or subsection.
    stop = re.search(r'<(?:TABLE\b|TABLE-GROUP\b|TITLE\b|SECTION-[12]\b)', trailing, re.I)
    tail = trailing[:stop.start()] if stop else trailing
    notes = []
    for p in re.finditer(r'<P\b[^>]*>(.*?)</P>', tail, re.S | re.I):
        value = clean(p[1])
        if re.search(r'육아|유연근무|미등기임원보수|임원의보수', norm(value)):
            break
        if value:
            notes.append(value)
    # Bind leading count-scope prose after the employee subsection heading.
    # Previous executive-table notes are not employee-count evidence.
    preceding = text[node['open_end']:start]
    paragraphs = list(re.finditer(r'<P\b[^>]*>(.*?)</P>', preceding, re.S | re.I))
    employee_heading = (r'(?:[가-하][.．]|[0-9]+-[0-9]+[.]?|\(?[0-9]+[.)])?'
                        r'직원(?:등)?(?:의)?현황'
                        r'(?:\(?[0-9]+[.)]직원(?:등)?(?:의)?현황(?:및급여)?(?:\(미등기임원포함\))?)?')
    headings = [m for m in paragraphs if len(clean(m[1])) <= 100 and
                re.fullmatch(employee_heading, norm(clean(m[1])))]
    require(headings, 'employee_leading_scope_anchor_unsupported')
    tail = preceding[headings[-1].end():]
    require(not re.search(r'<TABLE\b|<TITLE\b', tail, re.I), 'employee_leading_scope_not_adjacent')
    prefix_notes = [clean(m[1]) for m in re.finditer(r'<P\b[^>]*>(.*?)</P>', tail, re.S | re.I) if clean(m[1])]
    return {'start': start, 'end': end, 'text': text[start:end],
            'title': title, 'chapter_title': chapter_title, 'notes': notes, 'prefix_notes': prefix_notes}


def source_binding(raw, record):
    """Rebind original bytes and the caller's current revision-guardian audit.

    Listing equivalence is delegated to the already required revision guardian;
    its exact file hashes are rebound here. This does not reconstruct history.
    """
    raw = Path(raw)
    co, year = record.get('corp_code'), record.get('fiscal_year')
    require(isinstance(year, int) and not isinstance(year, bool), 'invalid_fiscal_year')
    require(isinstance(co, str) and re.fullmatch(r'[0-9]{8}', co), 'invalid_company_identifier')
    require(record.get('fs_div') == 'OFS', 'candidate_financial_scope_mismatch')
    payload_path = raw/'emp'/f'{co}_{year}.json'
    payload_bytes = payload_path.read_bytes(); payload = json.loads(payload_bytes)
    transport_path = payload_path.with_suffix('.request.json'); transport = read_json(transport_path)
    require(transport.get('request', {}).get('endpoint') == 'empSttus.json' and
            transport['request'].get('params') == {'corp_code': co, 'bsns_year': str(year), 'reprt_code': '11011'},
            'employee_HTTP_request_metadata_mismatch')
    require(transport.get('sha256') == sha(payload_bytes), 'employee_HTTP_response_hash_mismatch')
    rows = payload.get('list')
    require(payload.get('status') == '000' and isinstance(rows, list) and rows and all(isinstance(r, dict) for r in rows),
            'employee_API_payload_unavailable')
    require({r.get('corp_code') for r in rows} == {co} and
            {r.get('stlm_dt') for r in rows} == {f'{year}-12-31'}, 'employee_API_company_period_mismatch')
    receipts = {r.get('rcept_no') for r in rows}
    require(len(receipts) == 1, 'employee_API_receipt_not_unique')
    receipt = next(iter(receipts)); require(isinstance(receipt, str) and re.fullmatch(r'[0-9]{14}', receipt), 'invalid_receipt')
    company = read_json(raw/'company'/f'{co}.json')
    require(company.get('status') == '000' and company.get('corp_code') == co, 'company_metadata_mismatch')
    path = raw/'document'/receipt/(receipt+'.xml'); blob = path.read_bytes()
    archive_path = raw/'document'/(receipt+'.zip'); archive = archive_path.read_bytes()
    request_path = raw/'document'/(receipt+'.request.json'); request_bytes = request_path.read_bytes(); request = json.loads(request_bytes)
    require(request.get('request', {}).get('endpoint') == 'document.xml' and
            request['request'].get('params') == {'rcept_no': receipt}, 'document_HTTP_request_metadata_mismatch')
    require(request.get('sha256') == sha(archive), 'document_archive_hash_mismatch')
    with zipfile.ZipFile(archive_path) as z:
        names = [n for n in z.namelist() if Path(n).name == path.name]
        require(len(names) == 1 and z.read(names[0]) == blob, 'document_XML_archive_bytes_mismatch')
    declaration = re.match(br'\s*<\?xml[^?]*\?>', blob.removeprefix(b'\xef\xbb\xbf'))
    require(declaration is not None and re.search(br'encoding\s*=\s*[\'"]utf-8[\'"]', declaration[0], re.I),
            'unsupported_document_encoding')
    text = blob.decode('utf-8-sig', errors='strict')
    names = re.findall(r'<COMPANY-NAME\b([^>]*)>', text, re.I)
    require(names and {attrs(v).get('AREGCIK') for v in names} == {co}, 'document_company_mismatch')
    docnames = re.findall(r'<DOCUMENT-NAME\b([^>]*)>(.*?)</DOCUMENT-NAME>', text, re.S | re.I)
    require(len(docnames) == 1 and attrs(docnames[0][0]).get('ACODE') == '11011' and norm(clean(docnames[0][1])) == '사업보고서',
            'document_not_annual_business_report')
    for name, suffix in [('PERIODFROM', '0101'), ('PERIODTO', '1231')]:
        values = {attrs(m[1]).get('AUNITVALUE') for m in re.finditer(r'<TU\b([^>]*)>', text, re.I)
                  if attrs(m[1]).get('AUNIT') == name}
        require(values == {str(year)+suffix}, 'document_annual_period_mismatch', name)
    source = record.get('employee_source_record', {})
    require(source.get('corp_code') == co and source.get('사업연도') == year and
            source.get('api_rcept_no_v15') == receipt and source.get('원문_rcept_no_v15') == receipt and
            source.get('employee_raw_sha256_v15') == sha(payload_bytes) and
            source.get('원문_sha256_v15') == sha(blob) and
            source.get('salary_doc_sha256_v17') == sha(blob) and source.get('salary_doc_receipt_v17') == receipt and
            source.get('salary_doc_corp_code_v17') == co and source.get('salary_doc_base_date_v17') == f'{year}-12-31' and
            source.get('employee_provenance_validation_v15') == 'metadata_checked' and not source.get('employee_provenance_issues_v15'),
            'baseline_employee_source_binding_mismatch')
    audit = record.get('filing_revision_audit', {})
    require(audit.get('corp_code') == co and audit.get('fiscal_year') == year and
            audit.get('current_snapshot_binding_gate') == 'PASS' and audit.get('eligible_current_snapshot') is True,
            'current_revision_guardian_not_passed')
    ae = audit.get('EMP', {}); ad = audit.get('documents', {}).get(receipt, {})
    require(ae.get('receipt') == receipt and ae.get('sha256') == sha(payload_bytes) and
            ae.get('request_manifest_sha256') == sha(transport_path.read_bytes()) and
            ad.get('archive_verified') is True and ad.get('full_annual_snapshot_verified') is True and
            ad.get('corp_code') == co and ad.get('fiscal_year') == year and
            ad.get('xml_sha256') == sha(blob) and ad.get('archive_sha256') == sha(archive) and
            ad.get('request_manifest_sha256') == sha(request_bytes), 'revision_guardian_source_hash_mismatch')
    listings = audit.get('listing_evidence', [])
    require(listings, 'revision_guardian_listing_evidence_missing')
    for evidence in listings:
        listing = raw/'list'/Path(evidence.get('path', '')).name
        require(listing.name.startswith(co+'_'+str(year)+'_page') and listing.suffix == '.json', 'revision_listing_path_mismatch')
        request = listing.with_suffix('.request.json')
        require(sha(listing.read_bytes()) == evidence.get('sha256') and
                sha(request.read_bytes()) == evidence.get('request_manifest_sha256'), 'revision_listing_hash_mismatch')
    return text, rows, {'corp_code': co, 'fiscal_year': year, 'employee_base_date': f'{year}-12-31', 'receipt': receipt,
                        'xml_path': str(path.relative_to(raw)), 'xml_sha256': sha(blob),
                        'coordinate_basis': 'zero_based_character_offsets_in_raw_bytes_decoded_utf8_sig_with_original_newlines',
                        'archive_path': str(archive_path.relative_to(raw)), 'archive_sha256': sha(archive),
                        'document_request_sha256': sha(request_bytes), 'employee_API_path': str(payload_path.relative_to(raw)),
                        'employee_API_sha256': sha(payload_bytes), 'employee_API_request_sha256': sha(transport_path.read_bytes()),
                        'current_revision_guardian': 'PASS_rebound_to_exact_source_bytes',
                        'historical_reconstruction_claimed': False}


def cell_proof(cell, table_start, text):
    start, end = table_start+cell['source_char_start'], table_start+cell['source_char_end']
    return {'row_zero_based': cell['row'], 'column_zero_based': cell['column'],
            'rowspan': cell['rowspan'], 'colspan': cell['colspan'], 'raw_text': cell['raw_text'],
            'ACODE': cell['attributes'].get('ACODE'), 'AUNIT': cell['attributes'].get('AUNIT'),
            'source_char_start': start, 'source_char_end': end, 'source_fragment_sha256': sha(text[start:end].encode('utf-8'))}



def verify_count_scope_notes(notes):
    compact = norm(notes)
    subjects = r'(?:직원(?:등)?(?:의)?현황|직원(?:의)?수|직원인원|직원합계|총원|합계|기간제(?:근로자)?|기간의정함이없는근로자|정규직|정규근로자|(?:위|상기|본)(?:표|현황))'
    risk = r'연결|종속회사|관계회사|계열사|해외법인|소속외근로자|파견|도급|FTE|상근환산|시간제환산|연평균|월평균|기중평균|기간평균|월별평균|평균인원|일부사업|일부부문|특정부문|부문만|사업부만|본부만|인원만표시'
    # Korean permits the qualifier before its subject: e.g. '연결기준으로
    # 작성한 직원 현황입니다.' Only count-specific clauses qualify; salary
    # denominators remain a separate subject even when they mention 직원수.
    for statement in re.split(r'주[0-9]+[)）]|※|(?<=다)[.。]|\n', notes):
        statement = norm(statement)
        subject = re.search(r'직원(?:등)?(?:의)?현황|직원(?:의)?수', statement)
        salary = re.search(r'1인(?:당)?평균급여|연간급여총액', statement)
        if subject and (not salary or subject.start() < salary.start()):
            prefix = statement[:subject.start()]
            require(not re.search(risk, prefix, re.I), 'employee_count_entity_period_population_exception_note', statement)
    for match in re.finditer(subjects + r'(?:는|은|에는|의기준은|의산정기준은|[:：])', compact):
        clause = compact[match.end():match.end()+240]
        # Stop at a next footnote/subsection or another metric's own subject.
        clause = re.split(r'주[0-9]+[)）]|※|(?<=다)[.。]|1인(?:당)?평균급여(?:액)?(?:은|는)|연간급여총액(?:은|는)', clause, maxsplit=1)[0]
        require(not re.search(risk, clause, re.I),
                'employee_count_entity_period_population_exception_note', match[0]+clause)
        subject = match[0]
        if re.match(r'합계|총원|기간제|기간의정함|정규', subject):
            require(not re.search(r'에만|에서만|에한하여|만포함|만제외|추가.*포함|별도.*포함', subject+clause),
                    'employee_subtype_population_exception_note', subject+clause)


def inspect_table(text, group, api_rows):
    group_text = group['text']
    dates = [(attrs(m[1]), clean(m[2])) for m in re.finditer(r'<TU\b([^>]*)>(.*?)</TU>', group_text, re.S | re.I)
             if attrs(m[1]).get('AUNIT') == 'BASE_DT']
    require(len(dates) == 1, 'employee_group_date_not_unique')
    units = [(attrs(m[1]), clean(m[2])) for m in re.finditer(r'<TU\b([^>]*)>(.*?)</TU>', group_text, re.S | re.I)
             if attrs(m[1]).get('AUNIT') == 'WON']
    require(len(units) == 1, 'employee_group_unit_not_unique')
    monetary_units = {'1': ('원', 1), '2': ('천원', 1000), '3': ('백만원', 1000000)}
    unit_code = units[0][0].get('AUNITVALUE')
    require(unit_code in monetary_units and re.search(r'단위[:：]'+monetary_units[unit_code][0]+r'\)', norm(units[0][1])),
            'employee_group_unit_text_code_mismatch')
    tables = []
    for m in re.finditer(r'<TABLE\b[^>]*>.*?</TABLE>', group_text, re.S | re.I):
        if re.search(r'ACODE=[\'"]EMP_(?:REOT|COCT|CNT)[\'"]', m[0], re.I):
            tables.append(m)
    require(len(tables) == 1, 'employee_subtype_table_not_unique')
    tm = tables[0]; start = group['start'] + tm.start(); grid = TableGrid(tm[0])
    columns = {key: grid.unique_column(path) for key, path in COUNT_PATHS.items()}
    dept = grid.unique_column(['직원', '사업부문']); sex = grid.unique_column(['직원', '성별'])
    require(len(set(columns.values())) == len(columns), 'employee_columns_not_disjoint')
    totals, details = [], []
    for r in range(grid.header_rows, len(grid.rows)):
        lab, gender = grid.grid[r, dept], grid.grid[r, sex]
        physical = grid.rows[r]['cells']
        codes = [c['attributes'].get('ACODE') for c in physical]
        is_total = any(code in codes for _, code in FIELD_CODES.values())
        if is_total:
            require(all(codes.count(code) == 1 for _, code in FIELD_CODES.values()), 'company_total_typed_cells_incomplete_or_duplicate')
            require(norm(lab['raw_text']) in {'합계', '총계', '전체', '총합계'} and norm(gender['raw_text']) in {'합계', '총계', '전체', '총합계', '', '-'},
                    'typed_total_not_company_wide')
            expected = {key: code[1] for key, code in FIELD_CODES.items()}
            expected.update(regular_short='EMP_REOST', contract_short='EMP_COCST')
            totals.append(r)
        else:
            require(norm(gender['raw_text']) in {'남', '여'}, 'employee_detail_gender_or_scope_unknown')
            require(gender['attributes'].get('AUNIT') == 'EMP_SEX' and gender['attributes'].get('AUNITVALUE') == ('1' if norm(gender['raw_text']) == '남' else '2'),
                    'employee_detail_gender_typed_mismatch')
            expected = {key: code[0] for key, code in FIELD_CODES.items()}
            expected.update(regular_short='EMP_REOS', contract_short='EMP_COCS')
            details.append(r)
        for key, c in columns.items():
            cell = grid.grid[r, c]
            require(cell['attributes'].get('ACODE') == expected[key] and cell['row'] == r and cell['colspan'] == 1 and cell['rowspan'] == 1,
                    'employee_typed_code_header_mismatch', key)
    require(len(totals) == 1, 'company_total_row_not_unique')
    total_row = totals[0]
    require(total_row == len(grid.rows)-1 and details and set(details) == set(range(grid.header_rows, total_row)),
            'company_total_not_final_exhaustive_table_row')
    total = {k: count_cell(grid.grid[total_row, c]['raw_text']) for k, c in columns.items()}
    require(total['emp_total']['value'] is not None, 'direct_company_total_missing')
    source_rows = {}
    parsed_details = []
    for r in details:
        key = (norm(grid.grid[r, dept]['raw_text']), norm(grid.grid[r, sex]['raw_text']))
        require(key not in source_rows, 'duplicate_employee_detail_identity')
        parsed = {k: count_cell(grid.grid[r, c]['raw_text']) for k, c in columns.items()}
        source_rows[key] = parsed; parsed_details.append(parsed)
        for parent, child in [('emp_regular', 'regular_short'), ('emp_contract', 'contract_short')]:
            a, b = parsed[parent]['value'], parsed[child]['value']
            require(a is None or b is None or b <= a, 'short_time_exceeds_entire_count')
        rvalue, cvalue, tvalue = [parsed[k]['value'] for k in ('emp_regular', 'emp_contract', 'emp_total')]
        require(any(v is None for v in (rvalue, cvalue, tvalue)) or rvalue+cvalue == tvalue,
                'employee_detail_classification_identity_conflict', key)
    api_map = {}
    for row in api_rows:
        key = (norm(row.get('fo_bbm', '')), norm(row.get('sexdstn', '')))
        require(key not in api_map, 'duplicate_API_employee_detail_identity')
        # This producer supports detailed API rows only. Separate reported API
        # total layouts are held, never guessed into the department population.
        require(key[1] in {'남', '여'}, 'API_total_or_unknown_detail_layout_unsupported')
        api_map[key] = row
    require(set(api_map) == set(source_rows), 'API_document_employee_population_mismatch')
    api_fields = {'emp_regular': 'rgllbr_co', 'emp_contract': 'cnttk_co', 'emp_total': 'sm',
                  'regular_short': 'rgllbr_abacpt_labrr_co', 'contract_short': 'cnttk_abacpt_labrr_co'}
    for key, row in api_map.items():
        for target, source_key in api_fields.items():
            avalue = count_cell(row.get(source_key, ''))['value']; xvalue = source_rows[key][target]['value']
            require(avalue == xvalue, 'API_document_employee_cell_conflict', str((key, target, avalue, xvalue)))
    for field, summary in total.items():
        observed = [r[field]['value'] for r in parsed_details if r[field]['value'] is not None]
        if summary['value'] is not None:
            require(sum(observed) <= summary['value'], 'detail_partial_exceeds_company_total', field)
            require(len(observed) != len(parsed_details) or sum(observed) == summary['value'],
                    'complete_detail_company_total_conflict', field)
    rv, cv, tv = [total[k]['value'] for k in ('emp_regular', 'emp_contract', 'emp_total')]
    require(rv is None or cv is None or rv+cv == tv, 'company_classification_total_conflict')
    for parent, child in [('emp_regular', 'regular_short'), ('emp_contract', 'contract_short')]:
        a, b = total[parent]['value'], total[child]['value']
        require(a is None or b is None or b <= a, 'company_short_time_exceeds_entire_count')
    # Only source-bound employee-count clauses are inspected. A subsequent
    # welfare table's average user count and a salary denominator are different
    # populations and must not contaminate employee-count semantics.
    notes = '\n'.join(group.get('prefix_notes', []) + group['notes'])
    verify_count_scope_notes(notes)
    return {'grid': grid, 'columns': columns, 'total': total, 'total_row': total_row,
            'table_start': start, 'table_end': group['start']+tm.end(),
            'table_sha256': sha(tm[0].encode('utf-8')), 'base_date_raw': dates[0][1],
            'base_date_typed': dates[0][0].get('AUNITVALUE'), 'monetary_unit_raw': units[0][1],
            'monetary_multiplier': monetary_units[unit_code][1], 'notes': notes,
            'row_count': len(grid.rows), 'detail_row_count': len(details)}


def prove(raw, record):
    """Return candidate proofs; no caller value, status or source file is mutated."""
    result = {'version': VERSION, 'corp_code': record.get('corp_code'), 'fiscal_year': record.get('fiscal_year'),
              'source_conditions_passed': False, 'eligible_for_promotion': False,
              'review_state': 'independent_review_pending', 'candidates': [], 'holds': [], 'observations': {},
              'root_blocking_ready_conflicts': [],
              'partition_subtraction_performed': False, 'raw_values_modified': False}
    try:
        text, api_rows, binding = source_binding(raw, record)
        result['source_binding'] = binding
        group = employee_group(text)
        table = inspect_table(text, group, api_rows)
        require(table['base_date_typed'] == f"{record['fiscal_year']}1231", 'employee_group_date_mismatch')
        date_numbers = re.findall(r'[0-9]+', unicodedata.normalize('NFKC', table['base_date_raw']))
        require(date_numbers == [str(record['fiscal_year']), '12', '31'], 'employee_group_date_text_typed_mismatch')
        result['source_table'] = {'section_title': group['title'], 'chapter_title': group['chapter_title'],
            'group_start': group['start'], 'group_end': group['end'], 'group_sha256': sha(group['text'].encode('utf-8')),
            'table_start': table['table_start'], 'table_end': table['table_end'], 'table_sha256': table['table_sha256'],
            'grid_width': table['grid'].width, 'row_count': table['row_count'], 'detail_row_count': table['detail_row_count'],
            'headcount_unit': 'persons_from_typed_employee_count_columns', 'money_unit_raw': table['monetary_unit_raw'],
            'money_multiplier_not_applied_to_counts': True, 'base_date_raw': table['base_date_raw'],
            'base_date_typed': table['base_date_typed'], 'adjacent_employee_notes': table['notes'], 'leading_employee_scope_notes': group.get('prefix_notes', [])}
        for field, column in table['columns'].items():
            result['observations'][field] = {**table['total'][field],
                'header_ancestry': table['grid'].header_path(column),
                'source_cell': cell_proof(table['grid'].grid[table['total_row'], column], table['table_start'], text)}
        total_cell = record.get('employee', {}).get('emp_total', {})
        require(total_cell.get('status') == 'ready' and isinstance(total_cell.get('value'), (int, float)) and
                not isinstance(total_cell.get('value'), bool) and total_cell['value'] == table['total']['emp_total']['value'],
                'baseline_company_headcount_not_same_verified_total')
        for field in ('emp_regular', 'emp_contract'):
            old = record.get('employee', {}).get(field, {})
            observed = table['total'][field]
            if old.get('status') == 'ready' and old.get('value') is not None and observed['value'] is not None:
                require(old['value'] == observed['value'], 'ready_subtype_direct_total_conflict', field)
            if old.get('value') is not None or old.get('status') in {'conflict', 'quarantined'}:
                continue
            if observed['value'] is None:
                result['holds'].append({'code': 'literal_source_blank_not_numeric', 'field': field})
                continue
            result['candidates'].append({'field': field, 'value': observed['value'],
                'value_kind': 'direct_primary_company_subtype_total',
                'semantic_metric': 'indefinite_term_employee_count' if field == 'emp_regular' else 'fixed_term_employee_count',
                'status': 'candidate_independent_review_pending', 'eligible_for_promotion': False,
                'original_cell': copy.deepcopy(old), 'observation': copy.deepcopy(result['observations'][field])})
        result['source_conditions_passed'] = True
        result['reason'] = 'verified_direct_numeric_candidates_only' if result['candidates'] else 'source_verified_no_new_direct_numeric_candidate'
    except (SourceHold, OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as exc:
        result['candidates'] = []
        code = exc.code if isinstance(exc, SourceHold) else 'source_read_or_schema_error'
        result['holds'].append({'code': code, 'detail': exc.detail if isinstance(exc, SourceHold) else type(exc).__name__})
        result['reason'] = code
        structural_conflicts = {'detail_partial_exceeds_company_total', 'complete_detail_company_total_conflict',
            'employee_detail_classification_identity_conflict', 'company_classification_total_conflict',
            'API_document_employee_cell_conflict', 'ready_subtype_direct_total_conflict',
            'baseline_company_headcount_not_same_verified_total'}
        if code in structural_conflicts:
            ready = {k: copy.deepcopy(v) for k, v in record.get('employee', {}).items()
                     if k in FIELD_CODES and v.get('status') == 'ready'}
            if ready:
                result['root_blocking_ready_conflicts'].append({'code': code, 'detail': str(exc),
                    'existing_ready_count_cells_requiring_review': ready,
                    'interpretation': 'A source contradiction affects this count population. This does not prove each listed value is wrong. Parent must decide quarantine scope; numerical continuity is not correctness approval.'})
    return result


def candidate_preview(records, proofs):
    """Review-only candidate cells; caller originals, ready and conflict cells stay intact."""
    result = copy.deepcopy(records)
    by_company = {p['corp_code']: p for p in proofs}
    require(len(by_company) == len(proofs), 'duplicate_company_proof')
    for record in result:
        proof = by_company.get(record['corp_code'], {})
        if not proof.get('source_conditions_passed'):
            continue
        for candidate in proof.get('candidates', []):
            key = candidate['field']; previous = record['employee'][key]
            require(previous == candidate['original_cell'], 'candidate_preview_original_cell_changed')
            require(previous.get('value') is None and previous.get('status') not in {'ready', 'conflict', 'quarantined'},
                    'candidate_cannot_replace_ready_or_conflict')
            record['employee'][key] = {'value': candidate['value'], 'status': candidate['status'],
                'reason': 'source_numeric_total_verified_but_independent_review_pending',
                'value_kind': candidate['value_kind'], 'provenance': {'original_cell': previous,
                    'source_binding': copy.deepcopy(proof['source_binding']), 'observation': copy.deepcopy(candidate['observation'])}}
    return result


def scan(raw, records):
    require(len(records) == 49 and {r.get('corp_code') for r in records} == EXPECTED_COMPANY_CODES and
            {r.get('fiscal_year') for r in records} == {2024} and {r.get('fs_div') for r in records} == {'OFS'},
            'fixed49_FY2024_OFS_review_scope_required')
    proofs = [prove(raw, record) for record in records]
    preview = candidate_preview(records, proofs)
    changes = []
    for before, after in zip(records, preview):
        for key, original in before['employee'].items():
            value = after['employee'][key]
            if value != original:
                require(original.get('value') is None and original.get('status') not in {'ready', 'conflict', 'quarantined'},
                        'existing_ready_or_conflict_was_modified')
                require(value['status'] == 'candidate_independent_review_pending', 'candidate_misclassified_as_ready')
                changes.append({'corp_code': before['corp_code'], 'field': key, 'original_status': original['status'],
                                'candidate_value': value['value'], 'candidate_status': value['status']})
        require({k: v for k, v in before.items() if k != 'employee'} == {k: v for k, v in after.items() if k != 'employee'},
                'non_employee_record_changed')
    return {'version': VERSION, 'scope': {'year': 2024, 'fs_div': 'OFS', 'companies': 49},
            'proofs': proofs, 'candidate_changes': changes, 'candidate_count': len(changes),
            'approved_precollection_universe_sha256': EXPECTED_UNIVERSE_SHA256,
            'all_original_ready_and_conflict_cells_unchanged': True, 'preservation_means_numerical_continuity_only': True,
            'root_blocking_ready_conflicts': [{'corp_code': p['corp_code'], **item} for p in proofs for item in p['root_blocking_ready_conflicts']],
            'non_employee_data_unchanged': True,
            'independent_review_completed': False, 'ready_promotions': 0, 'database_gate': 'BLOCK',
            'database_created': False, 'preview_records': preview}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw', required=True, type=Path)
    parser.add_argument('--baseline', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    require(not args.out.exists(), 'output_directory_must_be_new')
    raw, out = args.raw.resolve(), args.out.resolve()
    require(raw != out and raw not in out.parents and out not in raw.parents, 'output_must_not_overlap_raw')
    before = {str(p.relative_to(raw)): sha(p.read_bytes()) for p in raw.rglob('*') if p.is_file()}
    result = scan(raw, read_json(args.baseline)); preview = result.pop('preview_records')
    require(before == {str(p.relative_to(raw)): sha(p.read_bytes()) for p in raw.rglob('*') if p.is_file()}, 'raw_source_changed')
    result['raw_source_unchanged'] = True
    result['producer_sha256'] = sha(Path(__file__).read_bytes())
    result['baseline_sha256'] = sha(args.baseline.read_bytes())
    args.out.mkdir(parents=True)
    (args.out/'employee_direct_total_review_v19.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    (args.out/'employee_candidates_preview_v19.json').write_text(json.dumps(preview, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in result.items() if k not in {'proofs'}}, ensure_ascii=False))


if __name__ == '__main__':
    main()
