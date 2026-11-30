"""기업 비교 표 용어 툴팁(frontend/compare-glossary.js) 문장 검사.

- report:<용어> 출처는 기업 보고서 부록 GLOSSARY 문장을 그대로(앞에서부터 문장 단위로) 써야 한다.
- 판단 단어와 '퇴사율'은 쓰지 않는다. '위험가중자산'은 BIS 공시 항목 이름이라 예외.
"""
import json
import re
from pathlib import Path

from company_report.v2 import GLOSSARY

ROOT = Path(__file__).resolve().parents[1]
JS = ROOT / 'frontend' / 'compare-glossary.js'
FORBIDDEN = ('좋은', '좋아', '좋다', '나쁜', '나빠', '안전', '위험', '추천', '퇴사율')


def entries():
    text = JS.read_text(encoding='utf-8')
    block = re.search(r'/\*GLOSSARY-START\*/\s*const GLOSSARY = (\[.*?\]);\s*/\*GLOSSARY-END\*/', text, re.S)
    assert block, 'GLOSSARY 블록을 찾지 못함'
    return json.loads(block.group(1))


def report_text(term):
    return next(g['definition'] for g in GLOSSARY if g['term'] == term)


def test_report_sourced_text_reuses_glossary_sentences():
    for e in entries():
        for part in e['source'].split(' + '):
            if part.startswith('report:'):
                definition = report_text(part[len('report:'):])
                first = e['text'] if ' + ' not in e['source'] else e['text'].split('. ')[0] + '.'
                assert definition.startswith(first), (e['labels'], first)


def test_no_judgement_words_or_resignation_rate():
    for e in entries():
        text = e['text'].replace('위험가중자산', '')
        for word in FORBIDDEN:
            assert word not in text, (e['labels'], word)


def test_labels_unique_and_sources_declared():
    labels = [label for e in entries() for label in e['labels']]
    assert len(labels) == len(set(labels))
    assert all(e['source'].startswith(('report:', 'db:')) for e in entries())
