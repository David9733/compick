"""화면과 같은 v2 문서 -> 5K-B 렌더러 -> PDF."""
from build_company_reports import report_document
from company_report import html_to_pdf
from company_report.v2_html import build_v2_html


def build_company_pdf(report):
    data = report_document(report)
    html, _ = build_v2_html(data)
    return html_to_pdf(html, data['meta']['company'])
