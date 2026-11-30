"""quiz-bank.json 검사: 정답이 DB에서 다시 계산한 값과 같고, 보기·문장 규칙을 지키는지 본다."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import build_quiz_bank as qb  # noqa: E402

BANK = json.loads((ROOT / 'frontend' / 'quiz-bank.json').read_text(encoding='utf-8'))
FACTS = {f['key']: f for f in qb.build_facts(qb.load_reports())}


def test_bank_has_enough_questions_of_every_type():
    types = {q['type'] for q in BANK['questions']}
    assert BANK['count'] == len(BANK['questions']) >= 100
    assert {'calc', 'trap', 'trend', 'cash', 'meaning'} <= types


def test_answers_and_options_match_database_recomputation():
    for q in BANK['questions']:
        f = FACTS[q['key']]
        assert q['answer'] == f['answer'], q['key']
        assert sorted(q['options']) == sorted(f['options']), q['key']
        assert q['evidence'] == f['evidence'], q['key']


def test_every_question_passes_text_rules():
    for q in BANK['questions']:
        f = {**FACTS[q['key']], 'stem': q['stem'], 'explanation': q['explanation']}
        assert qb.check_fact(f) == [], (q['key'], qb.check_fact(f))


def test_llm_text_with_invented_number_is_rejected():
    f = next(iter(FACTS.values()))
    assert any('원본에 없는 숫자' in p for p in qb.check_text(f, f['stem'], f['explanation'] + ' 약 98765.4억원이에요.'))
    assert any('금지어' in p for p in qb.check_text(f, f['stem'] + ' 추천해요', f['explanation']))


def test_josa_follows_final_consonant():
    assert qb.josa('다날', ('은', '는')) == '다날은'
    assert qb.josa('코나아이', ('은', '는')) == '코나아이는'
    assert qb.josa('122.0억원', ('으로', '로')) == '122.0억원으로'
    assert qb.josa('12.3%', ('이에요', '예요')) == '12.3%예요'
    assert qb.josa('NHN KCP', ('은', '는')) == 'NHN KCP는'
