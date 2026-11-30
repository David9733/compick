"""2026-11-02 콕이 의미 검사: ① 방향 말 규칙 ② LLM 판정으로 근거와 뜻이 다른 문장 빼기."""
from types import SimpleNamespace

import rag_service as rs
from rag_service import MeaningItem, MeaningVerdicts

CH = [{'id': 'a', 'kind': 'general', 'code': 'X', 'source': 'dart', 'year': 2024,
       'text': '2024년 매출액은 전년 대비 감소했으며 주력 제품은 CMS 서비스이다.'},
      {'id': 'b', 'kind': 'general', 'code': 'X', 'source': 'dart', 'year': 2024,
       'text': '회사는 펌뱅킹과 CMS로 수수료 수익을 얻는다.'}]


def _verdicts(*v):
    return lambda client, text: MeaningVerdicts(items=[MeaningItem(i=i, verdict=x, reason='') for i, x in enumerate(v, 1)])


def test_direction_rule_catches_flipped_increase():
    assert rs.direction_problems('매출이 늘었어요[1].', CH)
    assert rs.direction_problems('매출이 감소했어요[1].', CH) == []
    assert rs.direction_problems('수수료로 돈을 벌어요[2].', CH) == []


def test_verify_rejects_flipped_direction():
    res, problems = rs.verify(SimpleNamespace(answer='2024년 매출이 증가했어요[1].', status='answered'), CH, '')
    assert res is None and any('방향' in p for p in problems)


def test_meaning_filter_drops_unsupported_sentence_only():
    text, dropped, checked = rs.meaning_filter(None, 'CMS 서비스를 팔아요[1]. 해외 매출이 커요[2].', CH, judge=_verdicts('지지', '근거부족'))
    assert checked and text == 'CMS 서비스를 팔아요[1].' and dropped[0][1] == '근거부족'


def test_meaning_filter_keeps_answer_when_judge_unavailable():
    boom = lambda client, text: (_ for _ in ()).throw(RuntimeError('quota'))
    text, dropped, checked = rs.meaning_filter(None, 'CMS 서비스를 팔아요[1].', CH, judge=boom)
    assert text == 'CMS 서비스를 팔아요[1].' and dropped == [] and checked is False
    text, _, checked = rs.meaning_filter(None, 'CMS 서비스를 팔아요[1].', CH, judge=lambda c, t: None)
    assert checked is False


def test_missing_verdict_counts_as_unsupported():
    text, dropped, _ = rs.meaning_filter(None, 'CMS 서비스를 팔아요[1]. 수수료를 받아요[2].', CH, judge=_verdicts('지지'))
    assert text == 'CMS 서비스를 팔아요[1].' and len(dropped) == 1


def test_apply_renumbers_citations_after_drop():
    result, _ = rs.verify(SimpleNamespace(answer='해외 매출이 커요[1]. 수수료 수익을 얻어요[2].', status='answered'), CH, '')
    assert result
    out = rs.apply_meaning_check(None, result, '', '', [], judge=_verdicts('다름', '지지'))
    assert out['answer'] == '수수료 수익을 얻어요[1].' and [c['id'] for c in out['citations']] == ['b']
    assert out['meaning_checked'] and out['meaning_dropped'] == 1 and '_chunks' not in out


def test_apply_returns_none_when_every_fact_sentence_dropped():
    result, _ = rs.verify(SimpleNamespace(answer='해외 매출이 커요[1].', status='answered'), CH, '')
    assert rs.apply_meaning_check(None, result, '', '', [], judge=_verdicts('다름')) is None


def test_switch_off_and_non_answered_skip_judge(monkeypatch):
    calls = []
    j = lambda c, t: calls.append(t)
    result, _ = rs.verify(SimpleNamespace(answer='CMS 서비스를 팔아요[1].', status='answered'), CH, '')
    monkeypatch.setattr(rs, 'MEANING_CHECK', False)
    assert rs.apply_meaning_check(None, dict(result), '', '', [], judge=j)['meaning_checked'] is False and not calls
    monkeypatch.setattr(rs, 'MEANING_CHECK', True)
    nf = {**result, 'status': 'not_found'}
    assert rs.apply_meaning_check(None, nf, '', '', [], judge=j)['meaning_checked'] is False and not calls


def test_judge_prompt_lists_each_cited_sentence_with_its_paragraph():
    _, items = rs._cited_sentences('CMS 서비스를 팔아요[1]. 안내 문장이에요. 수수료를 받아요[2].', 2)
    txt = rs.judge_prompt(items, CH)
    assert '(1) [문장] CMS 서비스를 팔아요.' in txt and '(2) [문장] 수수료를 받아요.' in txt and '안내 문장' not in txt
    assert '펌뱅킹' in txt
