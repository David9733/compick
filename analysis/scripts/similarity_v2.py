"""질문 11 개선판: 군집 쏠림과 계열사 과대 유사도를 줄인다.

1차(similarity_all.py) 문제
  - 핀테크 공통 어휘 때문에 모든 문서가 비슷해져 한 묶음에 18곳이 몰림
  - 같은 그룹 계열사가 사업보고서 문장을 공유해 유사도가 과대(0.58, 0.78)

개선
  1. 문장 중복 제거: 두 개 이상 문서에 똑같이 나오는 문장(정규화 후)은 서식·복사 문장으로 보고 뺀다.
  2. 특징 거르기: 2곳 미만 또는 절반 넘는 곳에 나오는 특징은 뺀다(공통 어휘 제거).
  3. 평균 벡터 빼기 + LSA(SVD)로 공통 성분과 잡음 제거.
  4. 군집: k-means(코사인, 여러 번 시작해 가장 나은 것) + 실루엣 점수.

평가 기준(시작 전에 정함)
  - 가장 큰 묶음 ≤ 13곳(34곳의 40%)
  - 기준 묶음 유지: 같은 기준 묶음끼리 같은 군집(재현율), 다른 기준 묶음끼리 다른 군집(정밀도)
  - 계열사 쌍 유사도가 다른 쌍 분포에서 튀지 않음
"""
import json
import re
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

import numpy as np

from analysis_common import ANALYSIS_DIR

TEXT = ANALYSIS_DIR / 'outputs' / 'business_text'
OUT = ANALYSIS_DIR / 'outputs' / 'similarity_v2.json'

# 평가용 기준 묶음: 제품 설명으로 성격이 확실한 회사만
ANCHORS = {
    'PG': ['KG이니시스', 'NHN KCP', '갤럭시아머니트리', '다날'],
    'VAN': ['나이스정보통신', '한국정보통신'],
    '신용정보': ['NICE평가정보', '나이스디앤비', '고려신용정보', '서울평가정보', '한국기업평가', '이크레더블'],
    '보안인증': ['이니텍', '한국정보인증', '아톤'],
}
# 같은 기업집단(계열사) 쌍: 회사명·공시로 알려진 관계. 평가에만 쓰고 계산에는 쓰지 않는다.
AFFILIATES = [('KG이니시스', 'KG파이낸셜'), ('이크레더블', '한국기업평가'), ('웹케시', '쿠콘'),
              ('NICE평가정보', '나이스디앤비'), ('NICE평가정보', 'NICE인프라'), ('NICE평가정보', '나이스정보통신'),
              ('나이스디앤비', 'NICE인프라'), ('나이스디앤비', '나이스정보통신'), ('NICE인프라', '나이스정보통신')]


def sentences(text):
    return [s.strip() for s in re.split(r'(?<=[다요음함됨])\.\s+|\n+', text) if len(s.strip()) >= 15]


def norm(s):
    return re.sub(r'[^가-힣A-Za-z]', '', s)


def load():
    summary = [s for s in json.loads((TEXT / '_summary.json').read_text(encoding='utf-8')) if 'chars' in s]
    return {s['name']: (TEXT / f"{s['corp_code']}.txt").read_text(encoding='utf-8') for s in summary}


SHARED_MIN = 0.05   # 계열사 아닌 쌍의 공유 문장 비율은 최대 3%. 5% 이상이면 한 문서가 다른 문서를 담고 있다고 본다.


def dedup(texts):
    """모회사 사업보고서가 자회사 사업 설명을 통째로 담는 경우(이크레더블 99%가 한국기업평가 문서 안에 있음)를 푼다.

    공유 문장 비율이 SHARED_MIN 이상인 쌍에서, 겹치는 문장을 **긴 문서에서만** 지운다.
    양쪽에서 다 지우면 자회사 문서가 비어 버리기 때문이다(1차 시도에서 이크레더블 98% 삭제됨).
    """
    sents = {n: sentences(t) for n, t in texts.items()}
    keys = {n: {norm(s) for s in ss if norm(s)} for n, ss in sents.items()}
    shared, drop = {}, {n: set() for n in texts}
    for a, b in combinations(texts, 2):
        common = keys[a] & keys[b]
        shared[(a, b)] = len(common) / max(1, min(len(keys[a]), len(keys[b])))
        if shared[(a, b)] >= SHARED_MIN:
            longer = a if len(texts[a]) >= len(texts[b]) else b
            drop[longer] |= common
    cleaned = {n: ' '.join(s for s in ss if norm(s) not in drop[n]) for n, ss in sents.items()}
    removed = {n: 1 - len(cleaned[n]) / max(1, len(' '.join(ss))) for n, ss in sents.items()}
    return cleaned, shared, removed


def features(text, names, mode):
    for n in names:
        text = text.replace(n, ' ')
    words = re.sub(r'[^가-힣A-Za-z]+', ' ', text).split()
    if mode == 'char':
        return Counter(w[i:i + n] for w in words for n in (2, 3) for i in range(len(w) - n + 1))
    # 낱말: 끝의 흔한 조사를 떼고 2글자 이상만
    words = [re.sub(r'(은|는|이|가|을|를|의|에|와|과|로|으로|에서|에게|도|만)$', '', w) for w in words]
    return Counter(w for w in words if len(w) >= 2)


def matrix(docs, max_df=0.5):
    names = list(docs)
    df = Counter(f for d in docs.values() for f in d)
    n = len(names)
    vocab = [f for f, c in df.items() if 2 <= c <= max_df * n]
    index = {f: i for i, f in enumerate(vocab)}
    X = np.zeros((n, len(vocab)))
    for r, name in enumerate(names):
        for f, c in docs[name].items():
            if f in index:
                X[r, index[f]] = (1 + np.log(c)) * np.log((1 + n) / (1 + df[f]))
    X /= np.linalg.norm(X, axis=1, keepdims=True) + 1e-12
    return names, X


def lsa(X, dims, center=True):
    if center:
        X = X - X.mean(axis=0)
    U, S, _ = np.linalg.svd(X, full_matrices=False)
    Z = U[:, :dims] * S[:dims]
    return Z / (np.linalg.norm(Z, axis=1, keepdims=True) + 1e-12)


def kmeans(Z, k, starts=200, seed=0):
    rng = np.random.default_rng(seed)
    best = None
    for _ in range(starts):
        C = Z[rng.choice(len(Z), k, replace=False)]
        for _ in range(100):
            labels = np.argmax(Z @ C.T, axis=1)
            newC = np.array([Z[labels == j].mean(axis=0) if np.any(labels == j) else C[j] for j in range(k)])
            newC /= np.linalg.norm(newC, axis=1, keepdims=True) + 1e-12
            if np.allclose(newC, C):
                break
            C = newC
        score = sum(Z[i] @ C[labels[i]] for i in range(len(Z)))
        if best is None or score > best[0]:
            best = (score, labels)
    return best[1]


def silhouette(Z, labels):
    D = 1 - Z @ Z.T
    out = []
    for i in range(len(Z)):
        same = labels == labels[i]
        if same.sum() <= 1:
            out.append(0.0)
            continue
        a = D[i, same & (np.arange(len(Z)) != i)].mean()
        b = min(D[i, labels == c].mean() for c in set(labels) if c != labels[i])
        out.append((b - a) / max(a, b))
    return float(np.mean(out))


def evaluate(names, labels, S):
    pos = {n: i for i, n in enumerate(names)}
    anchor_of = {n: g for g, ms in ANCHORS.items() for n in ms}
    same_ok = same_all = diff_ok = diff_all = 0
    for a, b in combinations(anchor_of, 2):
        together = labels[pos[a]] == labels[pos[b]]
        if anchor_of[a] == anchor_of[b]:
            same_all += 1; same_ok += together
        else:
            diff_all += 1; diff_ok += not together
    nn_ok = sum(anchor_of.get(names[int(np.argmax(np.where(np.arange(len(names)) == pos[a], -9, S[pos[a]])))]) == anchor_of[a]
                for a in anchor_of)
    aff = {f'{a}-{b}': float(S[pos[a], pos[b]]) for a, b in AFFILIATES}
    others = [S[i, j] for i, j in combinations(range(len(names)), 2)
              if (names[i], names[j]) not in AFFILIATES and (names[j], names[i]) not in AFFILIATES]
    return {'max_cluster': int(Counter(labels).most_common(1)[0][1]),
            'anchor_recall': f'{same_ok}/{same_all}', 'anchor_precision': f'{diff_ok}/{diff_all}',
            'anchor_nearest': f'{nn_ok}/{len(anchor_of)}',
            'affiliate_sim': aff, 'other_pair_p95': float(np.percentile(others, 95)), 'other_pair_max': float(np.max(others))}


def run(texts, mode, dims, k, center=True):
    names_all = list(texts)
    docs = {n: features(t, names_all, mode) for n, t in texts.items()}
    names, X = matrix(docs)
    Z = lsa(X, dims, center)
    S = Z @ Z.T
    labels = kmeans(Z, k)
    return names, labels, S, silhouette(Z, labels), evaluate(names, labels, S)


def main():
    raw = load()
    cleaned, shared, removed = dedup(raw)
    print('## 계열사 쌍의 공유 문장 비율 (작은 문서 기준)')
    for a, b in AFFILIATES:
        key = (a, b) if (a, b) in shared else (b, a)
        print(f'  {a}-{b}: {shared[key]:.0%}')
    non_aff = [v for (a, b), v in shared.items() if (a, b) not in AFFILIATES and (b, a) not in AFFILIATES]
    print(f'  계열사 아닌 쌍: 중앙값 {np.median(non_aff):.0%}, 최대 {max(non_aff):.0%}')
    print('## 중복 문장 제거로 빠진 분량(0%가 아닌 회사): ' + ', '.join(f'{n} {v:.0%}' for n, v in removed.items() if v > 0.005))

    print('\n## 설정별 결과 (k-means)')
    print('텍스트 | 특징 | LSA차원 | k | 최대묶음 | 실루엣 | 기준재현 | 기준정밀 | 기준최근접 | 계열사최대 | 다른쌍95%')
    trials = []
    for label, texts in (('원문', raw), ('중복제거', cleaned)):
        for mode in ('char', 'word'):
            for dims in (8, 12):
                for k in (6, 7, 8):
                    names, labels, S, sil, ev = run(texts, mode, dims, k)
                    trials.append((label, mode, dims, k, names, labels, S, sil, ev))
                    print(f"{label} | {mode} | {dims} | {k} | {ev['max_cluster']} | {sil:.2f} | {ev['anchor_recall']} | "
                          f"{ev['anchor_precision']} | {ev['anchor_nearest']} | {max(ev['affiliate_sim'].values()):.2f} | {ev['other_pair_p95']:.2f}")

    def rank(t):
        ev = t[8]
        recall = eval(ev['anchor_recall']); precision = eval(ev['anchor_precision'])
        return (ev['max_cluster'] <= 13, recall + precision, t[7])
    best = max(trials, key=rank)
    label, mode, dims, k, names, labels, S, sil, ev = best
    print(f'\n## 가장 나은 설정: {label} / {mode} / LSA {dims} / k={k}  (실루엣 {sil:.2f})')
    groups = {}
    for n, l in zip(names, labels):
        groups.setdefault(int(l), []).append(n)
    for g in sorted(groups.values(), key=len, reverse=True):
        print(f'  ({len(g)}곳) ' + ', '.join(g))
    print('  계열사 쌍 유사도: ' + ', '.join(f'{p} {v:.2f}' for p, v in ev['affiliate_sim'].items()))
    print(f"  다른 쌍 유사도 95% 지점 {ev['other_pair_p95']:.2f}, 최대 {ev['other_pair_max']:.2f}")
    OUT.write_text(json.dumps({'setting': {'text': label, 'features': mode, 'lsa_dims': dims, 'k': k},
                               'silhouette': sil, 'evaluation': ev, 'groups': list(groups.values())},
                              ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    sys.exit(main())
