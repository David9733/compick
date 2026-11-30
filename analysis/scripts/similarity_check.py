"""질문 11 검증: 사업 설명 텍스트 유사도가 이미 아는 묶음(PG·VAN·신용정보)을 다시 찾아내는지 본다.

- 입력: fetch_business_text.py가 만든 outputs/business_text/*.txt
- 범위: '사업의 개요' ~ '원재료 및 생산설비' 앞까지(= 1. 사업의 개요 + 2. 주요 제품 및 서비스).
  원재료·위험관리·파생거래 같은 공통 서식 부분은 빼서 회사 성격이 드러나는 부분만 비교한다.
- 방법: 글자 2~3-gram TF-IDF + 코사인 유사도 (형태소 분석기 없이, 표준 라이브러리만).
"""
import json
import math
import re
from collections import Counter

from analysis_common import ANALYSIS_DIR

TEXT = ANALYSIS_DIR / 'outputs' / 'business_text'
KNOWN = {'KG이니시스': 'PG', 'NHN KCP': 'PG', '나이스정보통신': 'VAN', '한국정보통신': 'VAN',
         '고려신용정보': '신용정보', '서울평가정보': '신용정보'}


def core(text):
    start = text.find('사업의 개요')
    end = text.find('원재료 및 생산설비', start)
    return text[start:end] if start >= 0 and end > start else text


def grams(text, names):
    for n in names:  # 자기 회사 이름이 유사도를 끌어올리지 않게 회사명은 지운다
        text = text.replace(n, ' ')
    text = re.sub(r'[^가-힣A-Za-z]+', ' ', text)
    out = Counter()
    for word in text.split():
        for n in (2, 3):
            out.update(word[i:i + n] for i in range(len(word) - n + 1))
    return out


def tfidf(docs):
    df = Counter(g for d in docs.values() for g in d)
    n = len(docs)
    vecs = {}
    for k, d in docs.items():
        v = {g: (1 + math.log(c)) * math.log((1 + n) / (1 + df[g])) for g, c in d.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1
        vecs[k] = {g: x / norm for g, x in v.items() if x}
    return vecs


def cosine(a, b):
    if len(a) > len(b):
        a, b = b, a
    return sum(x * b.get(g, 0) for g, x in a.items())


def run(label, cut):
    summary = json.loads((TEXT / '_summary.json').read_text(encoding='utf-8'))
    rows = [s for s in summary if 'chars' in s]
    names = [s['name'] for s in rows]
    docs = {}
    for s in rows:
        raw = (TEXT / f"{s['corp_code']}.txt").read_text(encoding='utf-8')
        docs[s['name']] = grams(core(raw) if cut else raw, names)
    vecs = tfidf(docs)
    print(f'\n=== {label} ===')
    width = max(len(n) for n in names)
    print(' ' * (width + 2) + '  '.join(f'{n[:4]:>5}' for n in names))
    hits = 0
    for a in names:
        sims = {b: cosine(vecs[a], vecs[b]) for b in names if b != a}
        print(f'{a:<{width}}  ' + '  '.join('  -  ' if a == b else f'{sims[b]:5.2f}' for b in names))
        nearest = max(sims, key=sims.get)
        hits += KNOWN.get(nearest) == KNOWN.get(a)
    for a in names:
        sims = {b: cosine(vecs[a], vecs[b]) for b in names if b != a}
        nearest = max(sims, key=sims.get)
        mark = 'O' if KNOWN.get(nearest) == KNOWN.get(a) else 'X'
        print(f'  {mark} {a}({KNOWN.get(a)}) → 가장 가까운 회사: {nearest}({KNOWN.get(nearest)}) {sims[nearest]:.2f}')
    print(f'  같은 묶음을 가장 가깝게 찾은 비율: {hits}/{len(names)}')


if __name__ == '__main__':
    run('사업의 개요 + 주요 제품 및 서비스만', cut=True)
    run('사업의 내용 장 전체', cut=False)
