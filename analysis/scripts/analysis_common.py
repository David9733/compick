"""여러 질문이 함께 쓰는 경로·군집·검정 함수. 질문 6, 7, 8 스크립트가 이 파일을 불러 쓴다."""
import sys
from pathlib import Path

import numpy as np

ANALYSIS_DIR = Path(__file__).resolve().parents[1]
YEARS = [2023, 2024, 2025]
SEED = 20261102
SEEDS = [20261102, 20261103, 20261104]
K_RANGE = range(2, 8)
RULE = {'min_cluster': 5, 'null_quantile': 0.95, 'min_jaccard': 0.60, 'clip': 3.0,
        'starts': 50, 'null_runs': 200, 'null_starts': 10, 'boot_runs': 200, 'boot_starts': 10}

# 질문 11 사업 유형 군집 결과(analysis.md 4.5). 결과 파일이 저장소에 없어 문서에서 옮겨 적었다.
Q11 = {'결제·송금': ['KG이니시스', 'KG파이낸셜', '갤럭시아머니트리', '다날', '카카오페이', '코나아이', '한패스'],
       '신용정보·평가': ['NICE평가정보', '고려신용정보', '나이스디앤비', '서울평가정보', '이크레더블', '한국기업평가', '머니무브'],
       '보안·인증': ['아이티센피엔에스', '아톤', '이니텍', '인지소프트', '인포바인', '한국정보인증'],
       'VAN·결제 인프라': ['NHN KCP', 'NICE인프라', '나이스정보통신', '로지시스', '한국정보통신'],
       '금융 솔루션·정보': ['라피치', '뱅크웨어글로벌', '아이티아이즈', '에프앤가이드', '핑거'],
       '금융 데이터 중계·B2B': ['더즌', '웹케시', '쿠콘', '헥토파이낸셜']}
Q11_BY_NAME = {n: t for t, names in Q11.items() for n in names}


def default_root():
    """분석에 쓰는 앱 폴더. 저장소 최상위의 최신 패키지를 가리킨다."""
    return ANALYSIS_DIR.parent / 'COMPICK_run_package_20261102' / 'COMPICK'


def parse_root():
    """명령줄의 --root 값. 없으면 default_root()."""
    args = sys.argv[1:]
    if '--root' in args:
        return Path(args[args.index('--root') + 1])
    return default_root()


def robust(frame, med=None, iqr=None, clip=RULE['clip']):
    med = frame.median() if med is None else med
    iqr = (frame.quantile(.75) - frame.quantile(.25)) if iqr is None else iqr
    z = (frame - med) / iqr
    return (z.clip(-clip, clip) if clip else z), med, iqr


def kmeans(X, k, rng, starts):
    best = (np.inf, None, None)
    for _ in range(starts):
        centers = [X[rng.integers(len(X))]]
        for _ in range(k - 1):  # k-means++
            d = np.min(((X[:, None] - np.array(centers)[None]) ** 2).sum(2), 1)
            centers.append(X[rng.choice(len(X), p=d / d.sum())] if d.sum() > 0 else X[rng.integers(len(X))])
        C = np.array(centers)
        for _ in range(100):
            lab = ((X[:, None] - C[None]) ** 2).sum(2).argmin(1)
            new = np.array([X[lab == j].mean(0) if (lab == j).any() else C[j] for j in range(k)])
            if np.allclose(new, C):
                break
            C = new
        lab = ((X[:, None] - C[None]) ** 2).sum(2).argmin(1)
        sse = ((X - C[lab]) ** 2).sum()
        if sse < best[0]:
            best = (sse, lab, C)
    return best[1], best[2]


def silhouette(X, lab):
    D = np.sqrt(((X[:, None] - X[None]) ** 2).sum(2))
    out = np.zeros(len(X))
    for i in range(len(X)):
        same = lab == lab[i]
        if same.sum() <= 1:
            continue
        a = D[i, same].sum() / (same.sum() - 1)
        b = min(D[i, lab == j].mean() for j in set(lab) if j != lab[i])
        out[i] = (b - a) / max(a, b)
    return out.mean(), out


def null_silhouette(X, k, rng):
    vals = []
    for _ in range(RULE['null_runs']):
        Y = np.column_stack([rng.permutation(X[:, j]) for j in range(X.shape[1])])
        lab, _ = kmeans(Y, k, rng, RULE['null_starts'])
        vals.append(silhouette(Y, lab)[0])
    return float(np.quantile(vals, RULE['null_quantile']))


def bootstrap_jaccard(X, lab, k, rng):
    scores = np.zeros((RULE['boot_runs'], k))
    for r in range(RULE['boot_runs']):
        idx = rng.integers(len(X), size=len(X))
        _, C = kmeans(X[idx], k, rng, RULE['boot_starts'])
        new = ((X[:, None] - C[None]) ** 2).sum(2).argmin(1)
        for j in range(k):
            a = lab == j
            scores[r, j] = max((a & (new == m)).sum() / max((a | (new == m)).sum(), 1) for m in range(k))
    return scores.mean(0)


def ari(a, b):
    a, b = np.asarray(a), np.asarray(b)
    comb = lambda x: x * (x - 1) / 2
    table = np.array([[((a == i) & (b == j)).sum() for j in set(b)] for i in set(a)])
    s = comb(table).sum()
    x, y, n = comb(table.sum(1)).sum(), comb(table.sum(0)).sum(), comb(len(a))
    e = x * y / n
    return float((s - e) / (((x + y) / 2) - e)) if ((x + y) / 2) != e else 1.0


def spearman(x, y):
    m = x.notna() & y.notna()
    return float(np.corrcoef(x[m].rank(), y[m].rank())[0, 1]), int(m.sum())


def perm_kw(values, lab, rng, runs=10000):
    m = values.notna().to_numpy()
    r = values[m].rank().to_numpy()
    g = np.asarray(lab)[m]
    n = len(r)
    stat = lambda gg: 12 / (n * (n + 1)) * sum((gg == j).sum() * (r[gg == j].mean() - (n + 1) / 2) ** 2 for j in set(gg))
    h = stat(g)
    p = (1 + sum(stat(rng.permutation(g)) >= h for _ in range(runs))) / (runs + 1)
    return {'n': int(n), 'h': float(h), 'p': float(p), 'epsilon2': float(h / (n - 1))}


def components(frame, drop_first):
    """PCA 성분 점수. drop_first면 규모 축(PC1)을 뺀다."""
    Z, med, iqr = robust(frame)
    X = Z.to_numpy()
    mean = X.mean(0)
    U, S, Vt = np.linalg.svd(X - mean, full_matrices=False)
    var = S ** 2 / (S ** 2).sum()
    n = int(np.searchsorted(np.cumsum(var), .8) + 1)
    first = 1 if drop_first else 0
    if drop_first:
        # 수정(실행 후 발견): 성분이 1개면 값을 섞어도 분포가 같아 무작위 비교가 무의미하다. 나머지 분산의 80%까지 쓴다.
        rest = var[1:] / var[1:].sum()
        n = int(np.searchsorted(np.cumsum(rest), .8) + 2)
    scores = (U * S)[:, first:n]
    return scores, {'var': var.round(3).tolist(), 'used': list(range(first + 1, n + 1)), 'Vt': Vt, 'med': med, 'iqr': iqr, 'mean': mean, 'first': first, 'n': n}


def evaluate(P):
    """k별 통과 기준 판정. 시드 3개 모두 통과해야 인정한다."""
    rows, fits = [], {}
    for k in K_RANGE:
        per_seed = []
        for s in SEEDS:
            rng = np.random.default_rng(s + k)
            lab, C = kmeans(P, k, rng, 100)
            sil = silhouette(P, lab)[0]
            nul = null_silhouette(P, k, rng)
            jac = bootstrap_jaccard(P, lab, k, rng)
            sz = np.bincount(lab, minlength=k)
            passed = bool(sz.min() >= RULE['min_cluster'] and sil > nul and jac.min() >= RULE['min_jaccard'])
            per_seed.append({'silhouette': round(float(sil), 3), 'null95': round(nul, 3), 'sizes': sorted(sz.tolist()), 'jaccard': jac.round(3).tolist(), 'jaccard_min': round(float(jac.min()), 3), 'passed': passed})
            if s == SEEDS[0]:
                fits[k] = (lab, C, jac)
            if not passed:
                break  # 시드 하나라도 실패하면 인정하지 않으므로 더 돌리지 않는다
        rows.append({'k': k, 'passes_all_seeds': all(x['passed'] for x in per_seed) and len(per_seed) == len(SEEDS), 'seeds': per_seed})
        print('  k', k, per_seed[-1], 'ok' if rows[-1]['passes_all_seeds'] else 'x', flush=True)
    return rows, fits
