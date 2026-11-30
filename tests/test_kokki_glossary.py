"""카드 정의의 기존 문장·식 재사용을 검증한다."""
import json
from pathlib import Path
import re

from company_report.v2 import GLOSSARY

ROOT = Path(__file__).resolve().parents[1]


def test_kokki_definitions_reuse_declared_sources():
    js = (ROOT / 'frontend/kokki-quiz.js').read_text()
    terms = json.loads(re.search(r'const TERMS = (\[.*?\]);\s*/\*KQ-TERMS-END', js, re.S)[1])
    assert len(terms) == 18
    definitions = {x['term']: x['definition'] for x in GLOSSARY}
    # 배포 zip에는 work/db 문서가 없다. 문서가 있는 개발 폴더에서만 DB 문서 출처를 대조한다
    doc_path = ROOT.parent / 'work/db/DB_컬럼설명_20261027.md'
    docs = doc_path.read_text() if doc_path.exists() else None
    for term in terms:
        if term['source'].startswith('company_report/'):
            assert term['text'] in definitions[term['name']]
        elif docs is not None:
            assert term['text'] in docs
        for word in ('좋은', '나쁜', '안전', '위험', '추천', '유리', '퇴사율'):
            assert word not in term['text']
