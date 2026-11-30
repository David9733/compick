"""질문 11: 34곳 사업보고서 '사업의 내용' 텍스트 유사도로 비슷한 회사 찾기와 묶음 만들기.

- 입력: fetch_business_text.py --all 결과 (outputs/business_text/)
- 유사도: similarity_check.py와 같은 글자 2~3-gram TF-IDF 코사인 (샘플 검증에서 장 전체가 구분이 더 뚜렷했음)
- 묶음: 평균 연결(average linkage) 계층 군집. 묶음 수 K를 바꿔 가며 비교.
- 비교 기준: DB의 표준산업분류(industry_name)
- 결과: outputs/similarity_all.json
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analysis_common import parse_root  # noqa: E402
from similarity_check import TEXT, core, cosine, grams, tfidf  # noqa: E402

import duckdb  # noqa: E402

DB = parse_root() / 'db' / 'compick_general_p2_fy2025.duckdb'


def load(use_core=False):
    summary = [s for s in json.loads((TEXT / '_summary.json').read_text(encoding='utf-8')) if 'chars' in s]
    with duckdb.connect(str(DB), read_only=True) as con:
        products = dict(con.execute('SELECT name, products FROM companies').fetchall())
    names = [s['name'] for s in summary]
    read = lambda s: (TEXT / f"{s['corp_code']}.txt").read_text(encoding='utf-8')
    docs = {s['name']: grams(core(read(s)) if use_core else read(s), names) for s in summary}
    meta = {s['name']: {'industry': s['industry'], 'products': products.get(s['name'])} for s in summary}
    return names, tfidf(docs), meta


def average_linkage(names, sim, k):
    clusters = [[n] for n in names]
    while len(clusters) > k:
        best = None
        for i in range(len(clusters)):
            for j in range(i + 1, len(clusters)):
                s = sum(sim[a][b] for a in clusters[i] for b in clusters[j]) / (len(clusters[i]) * len(clusters[j]))
                if best is None or s > best[0]:
                    best = (s, i, j)
        _, i, j = best
        clusters[i] += clusters.pop(j)
    return sorted(clusters, key=len, reverse=True)


def main():
    use_core = '--core' in sys.argv
    names, vecs, meta = load(use_core)
    sim = {a: {b: cosine(vecs[a], vecs[b]) for b in names} for a in names}
    result = {'neighbors': {}, 'clusters': {}}
    print('## 회사별 가장 비슷한 3곳 (괄호: 표준산업분류)')
    for a in names:
        top = sorted((b for b in names if b != a), key=lambda b: -sim[a][b])[:3]
        result['neighbors'][a] = [{'name': b, 'sim': round(sim[a][b], 3)} for b in top]
        print(f"{a} [{meta[a]['industry']}] → " + ', '.join(f'{b}({sim[a][b]:.2f})' for b in top))
    for k in (6, 8, 10):
        groups = average_linkage(names, sim, k)
        result['clusters'][k] = groups
        print(f'\n## 묶음 {k}개')
        for g in groups:
            industries = sorted({meta[n]['industry'] for n in g})
            print(f'- ({len(g)}곳, 표준산업분류 {len(industries)}종) ' + ', '.join(f"{n}[{meta[n]['products']}]" for n in g))
    (TEXT.parent / ('similarity_core.json' if use_core else 'similarity_all.json')).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
