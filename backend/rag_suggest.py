"""챗봇 추천 질문 (2026-11-03). 답을 못 찾았거나 엉뚱한 질문일 때 콕이가 '이렇게 물어보세요'를 눌러 바로 묻게 한다.

- 회사가 정해지면 그 회사 이름을 넣은 질문, 재무 교실이면 다른 용어 질문, 회사 이름이 없으면 비슷한 이름 후보를 낸다.
- 방금 한 질문과 같은 주제(같은 핵심어)는 빼고 최대 3개를 돌려준다. 모델을 부르지 않는다(비용·지연 없음).
"""
from __future__ import annotations

import difflib
import re

MAX_SUGGESTIONS = 3

# (핵심어, 질문 틀). 핵심어가 방금 질문에 있으면 같은 주제라 뺀다. {n}은 회사 이름에 조사를 붙인 것
GENERAL_TOPICS = (
    ('사업', '{n} 무슨 사업으로 돈을 벌어요?'),
    ('부채', '{name} 부채비율은 어때요?'),
    ('인재상', '{name} 인재상 알려줘'),
    ('근속', '{name} 직원 평균 근속연수는?'),
    ('영업이익', '{name} 영업이익률은 어때요?'),
    ('리스크', '{name} 면접에서 물어볼 만한 리스크는?'),
)
FINANCE_TOPICS = (
    ('대출', '{n} 어떤 대출을 주로 해요?'),
    ('BIS', '{name} BIS 비율은 어때요?'),
    ('연체', '{name} 연체율은 어때요?'),
    ('인재상', '{name} 인재상 알려줘'),
    ('공시', '{name} 면접 전에 확인할 공시값은?'),
)
LEARN_TOPICS = (
    ('부채비율', '부채비율이 뭐예요?'),
    ('유동비율', '유동비율은 어떻게 봐요?'),
    ('영업이익률', '영업이익률이 뭐예요?'),
    ('BIS', 'BIS 비율이 뭐예요?'),
    ('연체율', '연체율이 높으면 왜 위험해요?'),
    ('현금흐름', '영업활동 현금흐름은 뭘 보여 줘요?'),
)
STARTER = ('부채비율이 뭐예요?', '카카오페이는 무슨 사업으로 돈을 벌어요?', '페퍼저축은행 인재상 알려줘')


def _topic_label(name: str) -> str:
    """'카카오페이' → '카카오페이는', '토스뱅크' → '토스뱅크는', '한빛소재' → '한빛소재는'(받침 따라 은/는)."""
    last = name[-1:] if name else ''
    batchim = '가' <= last <= '힣' and (ord(last) - 0xAC00) % 28 != 0
    return name + ('은' if batchim else '는')


def _pick(topics, question: str, fill) -> list[str]:
    asked = (question or '').upper()
    out = [fill(t) for key, t in topics if key.upper() not in asked]
    return out[:MAX_SUGGESTIONS]


def for_company(kind: str, name: str, question: str) -> list[str]:
    """회사가 정해졌을 때. kind는 general/finance/learn."""
    if kind == 'learn':
        return _pick(LEARN_TOPICS, question, lambda t: t)
    if not name:
        return list(STARTER)
    topics = FINANCE_TOPICS if kind == 'finance' else GENERAL_TOPICS
    return _pick(topics, question, lambda t: t.format(name=name, n=_topic_label(name)))


def _names(snapshot) -> dict[str, str]:
    """화면에 보이는 회사 이름 → kind. 저축은행 카드 이름은 '페퍼'처럼 짧아 '저축은행'을 붙인다."""
    out = {}
    for kind in ('general', 'finance'):
        for report in ((snapshot or {}).get(kind) or {}).values():
            name = ((report or {}).get('card') or {}).get('name')
            if not name:
                continue
            if kind == 'finance' and not name.endswith('저축은행'):
                name += '저축은행'
            out.setdefault(name, kind)
    return out


def guess_companies(question: str, snapshot, limit: int = MAX_SUGGESTIONS) -> list[str]:
    """회사 이름을 못 찾은 질문에서 비슷한 회사 이름 후보(오타·일부만 쓴 이름). 없으면 빈 목록."""
    words = [w for w in re.findall(r'[가-힣A-Za-z0-9]{2,}', question or '')]
    names = list(_names(snapshot))
    found = []
    for w in words:
        stem = re.sub(r'(은|는|이|가|을|를|의|에서|에|도|랑|하고)$', '', w)
        if len(stem) < 2:
            continue
        found += [n for n in names if stem in n]                       # 일부만 쓴 이름 ('페퍼' → 페퍼저축은행)
        found += difflib.get_close_matches(stem, names, n=2, cutoff=0.6)  # 오타 ('카카오페이먼트' → 카카오페이)
    seen, out = set(), []
    for n in found:
        if n not in seen:
            seen.add(n)
            out.append(n)
    return out[:limit]


def for_unknown(question: str, snapshot) -> tuple[list[str], list[str]]:
    """회사도 용어도 못 찾았을 때 (후보 회사 이름들, 추천 질문들)."""
    guesses = guess_companies(question, snapshot)
    if guesses:
        kinds = _names(snapshot)
        per = 2 if len(guesses) == 1 else 1   # 후보가 하나면 그 회사 질문을 두 개
        return guesses, [q for n in guesses for q in for_company(kinds[n], n, question)[:per]]
    return [], list(STARTER)


def guess_text(names: list[str]) -> str:
    """후보가 하나면 「페퍼저축은행」을, 여럿이면 「A」, 「B」 중 하나를."""
    if len(names) == 1:
        last = names[0][-1:]
        obj = '을' if '가' <= last <= '힣' and (ord(last) - 0xAC00) % 28 != 0 else '를'
        head = f'혹시 「{names[0]}」{obj} 말한 건가요?'
    else:
        head = f"혹시 {', '.join(f'「{n}」' for n in names)} 중 하나를 말한 건가요?"
    return head + ' 아래 질문을 누르거나 회사 이름을 정확히 넣어 다시 물어봐 주세요.'
