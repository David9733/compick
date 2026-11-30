"""Employee headcount from the DART public HTML company total row (규진 v2.7.1, 승연 approved 2026-10-29).

The DART API gives regular / contract counts that leave part-time workers out for some companies, so
regular + contract does not reach the disclosed total. The 직원 등의 현황 table in the annual report shows, on its
합계 row: regular total, (regular part-time), contract total, (contract part-time), total. One rule per row:

  contract total is '-'          regular = regular total, contract = total - regular (derived, kept NULL in DB)
  regular + contract == total    part-time is a subset of the totals; not added again
  else, adding both part-time cells reaches the total
                                 regular += regular part-time, contract += contract part-time
                                 (team rule 2026-10-29 for the 5 companies this applies to)
Any other row is refused. Dashes stay NULL in the source columns.

The JSON copy of the tables is checked against a fresh extraction from each saved HTML file, and each file
against its recorded SHA-256, before anything is used.
"""
import hashlib
import json
import re
from html.parser import HTMLParser
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / 'employee_headcount_v1'  # evidence/ (34 HTML + staff_tables.json), manifest.json
EVIDENCE = DATA / 'evidence'
MANIFEST = DATA / 'manifest.json'
SOURCE_KIND = 'DART public HTML company total row; mapped API field names'

DERIVED = 'contract_derived_from_disclosed_total'
INCLUDED = 'part_time_included_in_totals'
ADDED = 'part_time_added_to_reconcile_disclosed_total'
REASONS = {
    DERIVED: '기간제 전체 공란. 공시 전체=기간의 정함 없는 근로자이며 단시간 숫자 없음. 전체−정규직으로 기간제 계산; 원문 대시는 원시열에 NULL 보존.',
    INCLUDED: '정규직 전체+기간제 전체=합계. 단시간은 전체의 부분집합으로 보존하며 중복 가산하지 않음.',
    ADDED: '원문 전체 두 칸만으로 합계 불일치. 두 단시간 칸을 포함하면 공시 합계와 일치. 회사별 원문 조정값이며 API 전체 필드 정의를 일괄 변경하지 않음.',
}


class HeadcountError(ValueError):
    pass


class _Tables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self._row, self._cell = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == 'table':
            self.tables.append([])
        elif tag == 'tr' and self.tables:
            self._row = []
        elif tag in ('td', 'th') and self._row is not None:
            self._cell = []
        elif tag == 'br' and self._cell is not None:
            self._cell.append('\n')

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self._cell is not None:
            self._row.append(''.join(self._cell).strip())
            self._cell = None
        elif tag == 'tr' and self._row is not None:
            self.tables[-1].append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def html_tables(raw: bytes) -> list:
    p = _Tables()
    p.feed(raw.decode('utf-8'))
    return p.tables


def _norm(rows: list) -> list:
    return [[re.sub(r'\s+', ' ', c).strip() for c in r] for r in rows]


def _num(x: str):
    x = re.sub(r'\s|,', '', x)
    return int(x) if x.isdigit() else None


def total_row(rows: list) -> list:
    hits = [r for r in rows if r and re.sub(r'\s', '', r[0]) == '합계']
    if len(hits) != 1:
        raise HeadcountError(f'expected one 합계 row, found {len(hits)}')
    return hits[0]


def reconcile(row: list) -> dict:
    """합계 row -> regular, contract (None when derived), contract_derived, method, reason, raw cells."""
    r, rp, t, tp, s = map(_num, row[1:6])
    if r is None or s is None:
        raise HeadcountError(f'regular or total missing: {row}')
    if t is None:
        if rp not in (None, 0) or tp not in (None, 0) or r != s:
            raise HeadcountError(f'contract blank but row does not close: {row}')
        regular, contract, method = r, None, DERIVED
    elif r + t == s:
        regular, contract, method = r, t, INCLUDED
    elif r + t + (rp or 0) + (tp or 0) == s:
        regular, contract, method = r + (rp or 0), t + (tp or 0), ADDED
    else:
        raise HeadcountError(f'row does not reach the disclosed total: {row}')
    return {'regular': regular, 'contract': contract, 'contract_derived': int(contract is None), 'staff_total': s,
            'method': method, 'reason': REASONS[method],
            'raw': {'rgllbr_co': r, 'rgllbr_abacpt_labrr_co': rp, 'cnttk_co': t, 'cnttk_abacpt_labrr_co': tp, 'sm': s},
            'raw_total_row': json.dumps(row, ensure_ascii=False)}


def load(evidence_dir: Path = EVIDENCE, manifest: Path = MANIFEST) -> dict:
    """{'fiscal_year': int, 'rows': {corp_code: row}} after hash and re-extraction checks."""
    meta = json.loads(Path(manifest).read_text())
    items = json.loads((Path(evidence_dir) / 'staff_tables.json').read_text())
    if len(items) != meta['companies'] or len({x['corp_code'] for x in items}) != len(items):
        raise HeadcountError('evidence count differs from manifest or repeats a company')
    rows = {}
    for x in items:
        raw = (Path(evidence_dir) / f"{x['corp_code']}.html").read_bytes()
        if hashlib.sha256(raw).hexdigest() != x['sha256']:
            raise HeadcountError(f"{x['corp_code']}: HTML hash differs from recorded sha256")
        tables = html_tables(raw)
        if _norm(tables[x['table']['index']]) != _norm(x['table']['rows']):
            raise HeadcountError(f"{x['corp_code']}: JSON table differs from the HTML")
        rec = reconcile(total_row(_norm(tables[x['table']['index']])))
        rows[x['corp_code']] = {**rec, 'name': x['name'], 'url': x['url'], 'sha256': x['sha256']}
    return {'fiscal_year': meta['fiscal_year'], 'rows': rows}


def apply(companies: list, evidence: dict, year: int) -> tuple:
    """New company list with emp_regular / emp_contract from the HTML total row, plus source-table rows.

    Only for evidence of the same fiscal year. Every general-model company must be covered and its disclosed
    total must equal the API total; otherwise the load is refused."""
    if evidence['fiscal_year'] != year:
        return companies, []
    rows = evidence['rows']
    gen = {c['corp_code'] for c in companies if c['model'] == 'general'}
    if gen != set(rows):
        raise HeadcountError(f'evidence companies differ from the general cohort: missing {sorted(gen - set(rows))}, extra {sorted(set(rows) - gen)}')
    out, sources = [], []
    for c in companies:
        h = rows.get(c['corp_code'])
        if h is None:
            out.append(c)
            continue
        e = c['employee']
        if (e.get('emp_total') or {}).get('value') != h['staff_total']:
            raise HeadcountError(f"{c['corp_code']}: HTML total {h['staff_total']} differs from API total {(e.get('emp_total') or {}).get('value')}")
        cell = lambda k, v: {**(e.get(k) or {}), 'value': v, 'status': 'observed' if v is not None else 'not_confirmed', 'headcount_method': h['method']}
        out.append({**c, 'employee': {**e, 'emp_regular': cell('emp_regular', h['regular']), 'emp_contract': cell('emp_contract', h['contract'])}})
        sources.append({'corp_code': c['corp_code'], 'fiscal_year': year, **h['raw'], 'raw_total_row': h['raw_total_row'],
                        'aggregation_method': h['method'], 'status_reason': h['reason'], 'source_url': h['url'],
                        'source_sha256': h['sha256']})
    return out, sources
