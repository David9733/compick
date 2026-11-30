"""2026-11-03 속도 개선: load_all_reports(DB 한 번 열기)가 회사마다 load_report를 부르던 결과와 순서·내용이 같은지."""
import json

import data_reports as d


def _dump(x):
    return json.dumps(x, ensure_ascii=False, default=str, sort_keys=True)


def test_load_all_reports_matches_per_company_loading():
    for kind in ('general', 'finance'):
        codes = [c['corp_code'] for c in d.load_catalog(kind)]
        bulk = d.load_all_reports(kind)
        assert list(bulk) == codes
        assert all(_dump(bulk[c]) == _dump(d.load_report(kind, c)) for c in codes)
