"""챗봇 추천 질문 (2026-11-03): 엉뚱한 질문·못 찾은 답을 알맞은 질문으로 이끈다."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import rag_suggest as sg  # noqa: E402

SNAP = {'general': {'1': {'card': {'name': '카카오페이'}}, '2': {'card': {'name': 'KG이니시스'}}},
        'finance': {'f': {'card': {'name': '페퍼'}}}}


def test_company_suggestions_skip_topic_just_asked_and_use_name():
    out = sg.for_company('general', '카카오페이', '카카오페이 부채비율 어때?')
    assert len(out) == 3 and all('카카오페이' in q for q in out)
    assert not any('부채' in q for q in out)
    assert out[0] == '카카오페이는 무슨 사업으로 돈을 벌어요?'


def test_josa_follows_last_syllable():
    assert sg._topic_label('한국기업평가') == '한국기업평가는'
    assert sg._topic_label('신한은행') == '신한은행은'


def test_finance_and_learn_suggestions():
    fin = sg.for_company('finance', '페퍼저축은행', '페퍼저축은행 BIS 비율은?')
    assert fin and not any('BIS' in q for q in fin)
    learn = sg.for_company('learn', '', '부채비율이 뭐야?')
    assert learn and not any('부채비율' in q for q in learn)


def test_unknown_question_guesses_partial_or_typo_company_names():
    names, qs = sg.for_unknown('페퍼 연봉 알려줘', SNAP)
    assert names == ['페퍼저축은행'] and qs == ['페퍼저축은행은 어떤 대출을 주로 해요?', '페퍼저축은행 BIS 비율은 어때요?']
    assert sg.guess_text(names).startswith('혹시 「페퍼저축은행」을 말한 건가요?')
    names, _ = sg.for_unknown('카카오페이먼트 어때', SNAP)
    assert '카카오페이' in names


def test_unknown_question_without_any_hint_gets_starter_questions():
    assert sg.for_unknown('오늘 날씨 어때?', SNAP) == ([], list(sg.STARTER))
