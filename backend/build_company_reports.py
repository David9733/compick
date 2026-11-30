"""회사별 기업분석 보고서(v2) HTML을 DB 스냅숏과 뉴스 캐시로 다시 만든다.
LLM 호출, 수집, 원본 DB 쓰기는 하지 않는다. 113개 보고서 모두 같은 구조(쿠콘·핑거 포함).
"""
from pathlib import Path
import json

from company_report.v2_context import load_group, load_news
from company_report.v2_doc import build_document
from company_report.v2_html import build_v2_html
from data_reports import load_catalog, load_report
from workforce_enrichment import reviews

ROOT = Path(__file__).resolve().parents[1]  # 앱 루트 (backend/ 한 단계 위)
OUT = ROOT / 'frontend/company-report'
LOGO = 'logo_5kb.png'


def report_document(report, group=None, review_map=None):
    """앱의 PDF와 화면이 같은 문서를 쓰도록 한 곳에서 만든다."""
    kind, code = report['kind'], report['card']['corp_code']
    group = group or load_group(kind)
    review = None if kind == 'finance' else (review_map if review_map is not None else reviews()).get(code)
    return build_document(report, group, load_news(kind, code), review)


def main():
    OUT.mkdir(exist_ok=True)
    manifest, checks = {}, []
    review_map = reviews()
    for kind in ('general', 'finance'):
        group = load_group(kind)
        for c in load_catalog(kind):
            r = load_report(kind, c['corp_code'])
            d = report_document(r, group, review_map)
            h, warnings = build_v2_html(d, logo_uri=LOGO)
            filename = f"{kind}-{c['corp_code']}.html"
            (OUT / filename).write_text(h, encoding='utf-8')
            manifest[f"{kind}:{c['corp_code']}"] = {'html': filename, 'sample': False, 'pdf': None,
                                                     'company': d['meta']['company'], 'warnings': warnings}
            checks.append({'company': c['name'], 'warnings': warnings})
    (OUT / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    (ROOT / 'reference/company-report-build.json').write_text(json.dumps(checks, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'{len(checks)} reports built; with warnings: {sum(bool(x["warnings"]) for x in checks)}')


if __name__ == '__main__':
    main()
