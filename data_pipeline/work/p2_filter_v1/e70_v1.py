"""회사·사업 점수 E70 (COMPICK 점수산식 통합 최종본 PART 4, 승연 최종안 승인 2026-10-29).

S = 0.09E_g + 0.06E_a + 0.15E_p + 0.16E_r + 0.19E_e + 0.12E_q + 0.23E_c  (배점 9·6·15·16·19·12·23, 10/27 설계 그대로)
E = 50 + 50 t (0.70 + 0.20 V_G + 0.10 V_R)      t ≥ 0이면 V = 위치/100, t < 0이면 V = 1 − 위치/100 (부호 보존: t < 0 → E < 50)
t: g·a·p·r·c = x ÷ (|x| + s), e = 2e − 1, q = (q − 1) ÷ (q + 1)          50점 기준점 0 / 50% / 100%
G = 100 × 평균 σ((x − 참조 값) ÷ h)                                  참조집단 안 평활 위치(자기 자신 포함)
R = λL + (1 − λ)G, λ = n ÷ (n + 15)                                  L: KSIC 중분류 → 대분류 참조기업(2곳 이상) 위치, 없으면 R = G
s = IQR ÷ 1.349 (IQR 0이면 2×MAD, 그다음 |x| 중앙값), h = s × N^(−1/5)   연도별 고정값으로 DB에 저장
보류: 7개 중 하나라도 없음·무한대, e ≤ 0, e > 1, q < 0, g < −1, a ≤ −1, 업종코드 없음 → 점수 비움, 재가중 안 함.

이 앱에서 정한 적용 범위 (승연 2026-10-29):
- 참조집단은 같은 해 핀테크·금융IT 34곳 중 보류되지 않은 회사다. 문서의 2024년 39개사 보정값은 원자료가 없어 쓰지 않는다.
- 문서 규칙의 '금융업(KSIC K) 대상 제외'는 이 앱에서 적용하지 않는다. 34곳은 모두 핀테크·금융IT 회사로 본다(KSIC K 5곳 포함).
- 분위수는 numpy 기본(선형 보간)이다. 원본 core.py와 대조하지 않았다(문서의 [core.py 확인 필요]).
"""
import math

METRICS = ('g', 'a', 'p', 'r', 'e', 'q', 'c')
WEIGHTS = {'g': .09, 'a': .06, 'p': .15, 'r': .16, 'e': .19, 'q': .12, 'c': .23}
AREAS = {'growth': ('g', 'a'), 'profit': ('p', 'r'), 'balance': ('e', 'q'), 'cash': ('c',)}
ALPHA, BETA, GAMMA = 0.70, 0.20, 0.10
SHRINK_K = 15
MIN_INDUSTRY_N = 2
IQR_CONST = 1.349
BANDWIDTH_POWER = -0.2
RULE_VERSION = 'company-e70-v1'

# KSIC 10차 중분류(2자리) → 대분류
_SECTIONS = [('A', 1, 3), ('B', 5, 8), ('C', 10, 34), ('D', 35, 35), ('E', 36, 39), ('F', 41, 42), ('G', 45, 47), ('H', 49, 52),
             ('I', 55, 56), ('J', 58, 63), ('K', 64, 66), ('L', 68, 68), ('M', 70, 73), ('N', 74, 76), ('O', 84, 84), ('P', 85, 85),
             ('Q', 86, 87), ('R', 90, 91), ('S', 94, 96), ('T', 97, 98), ('U', 99, 99)]


def ksic_section(code):
    s = str(code or '').strip()
    if len(s) < 2 or not s[:2].isdigit():
        return None
    d = int(s[:2])
    return next((sec for sec, lo, hi in _SECTIONS if lo <= d <= hi), None)


def _quantile(xs, q):
    xs = sorted(xs)
    pos = (len(xs) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def _median(xs):
    return _quantile(xs, 0.5)


def robust_scale(xs):
    xs = [x for x in xs if x is not None and math.isfinite(x)]
    if not xs:
        return None
    iqr = _quantile(xs, .75) - _quantile(xs, .25)
    if iqr <= 0:
        m = _median(xs)
        iqr = 2 * _median([abs(x - m) for x in xs])
    if iqr <= 0:
        iqr = _median([abs(x) for x in xs])
    return iqr / IQR_CONST if iqr > 0 else None


def calibrate(reference):
    """reference: {id: {metric: value}} (보류 안 된 회사만) -> {n, median, s, h}."""
    n = len(reference)
    cols = {m: [r[m] for r in reference.values()] for m in METRICS}
    s = {m: robust_scale(cols[m]) for m in METRICS}
    return {'n': n, 'median': {m: _median(cols[m]) for m in METRICS}, 's': s,
            'h': {m: (s[m] * n ** BANDWIDTH_POWER if s[m] else None) for m in METRICS}}


def anchor_t(m, x, s):
    if m == 'e':
        return 2 * x - 1
    if m == 'q':
        return (x - 1) / (x + 1)
    return x / (abs(x) + s)


def _sigmoid(z):
    if z >= 0:
        return 1 / (1 + math.exp(-z))
    ez = math.exp(z)
    return ez / (1 + ez)


def position(x, ref_values, h):
    return 100 * sum(_sigmoid((x - v) / h) for v in ref_values) / len(ref_values)


def combine(t, G, R):
    vg = G / 100 if t >= 0 else 1 - G / 100
    vr = R / 100 if t >= 0 else 1 - R / 100
    return 50 + 50 * t * (ALPHA + BETA * vg + GAMMA * vr)


def hold_reason(ratios, industry_code):
    bad = [m for m in METRICS if ratios.get(m) is None or not math.isfinite(ratios[m])]
    if bad:
        return '지표 없음: ' + ','.join(bad)
    if ratios['e'] <= 0:
        return '자기자본비율 0 이하'
    if ratios['e'] > 1 or ratios['q'] < 0 or ratios['g'] < -1 or ratios['a'] <= -1:
        return '회계·분모 검수 보류(e>1, q<0, g<-1, a<=-1)'
    if not str(industry_code or '').strip():
        return '업종코드 없음'
    return None


def _industry(cc, industry, reference):
    mid = str(industry[cc])[:2]
    grp = [k for k in reference if str(industry.get(k) or '')[:2] == mid]
    if len(grp) >= MIN_INDUSTRY_N:
        return grp, 'ksic2:' + mid
    sec = ksic_section(industry[cc])
    grp = [k for k in reference if sec and ksic_section(industry.get(k)) == sec]
    if len(grp) >= MIN_INDUSTRY_N:
        return grp, 'ksic1:' + sec
    return [], 'none'


def score_all(ratios, industry, calibration=None):
    """ratios: {id: {g,a,p,r,e,q,c}}, industry: {id: KSIC code} -> Scored {id: result} (보정값은 .calibration).

    결과: {'score','status','reason','metric':{m:{x,t,G,L,R,E}},'axis':{area: 0~100},'industry_group','industry_n','lam'}"""
    reasons = {k: hold_reason(v, industry.get(k)) for k, v in ratios.items()}
    reference = {k: ratios[k] for k, r in reasons.items() if r is None}
    cal = calibration or calibrate(reference)
    out = {}
    for k, v in ratios.items():
        if reasons[k]:
            out[k] = {'score': None, 'status': 'withheld', 'reason': reasons[k], 'metric': {}, 'axis': {a: None for a in AREAS},
                      'industry_group': None, 'industry_n': 0, 'lam': None}
            continue
        grp, label = _industry(k, industry, reference)
        lam = len(grp) / (len(grp) + SHRINK_K) if grp else 0.0
        metric = {}
        for m in METRICS:
            x, s, h = v[m], cal['s'][m], cal['h'][m]
            t = anchor_t(m, x, s)
            G = position(x, [r[m] for r in reference.values()], h)
            L = position(x, [reference[g][m] for g in grp], h) if grp else None
            R = lam * L + (1 - lam) * G if grp else G
            metric[m] = {'x': x, 't': t, 'G': G, 'L': L, 'R': R, 'E': combine(t, G, R)}
        axis = {a: sum(WEIGHTS[m] * metric[m]['E'] for m in ms) / sum(WEIGHTS[m] for m in ms) for a, ms in AREAS.items()}
        out[k] = {'score': sum(WEIGHTS[m] * metric[m]['E'] for m in METRICS), 'status': 'scored', 'reason': '', 'metric': metric,
                  'axis': axis, 'industry_group': label, 'industry_n': len(grp), 'lam': lam}
    res = Scored(out)
    res.calibration = cal
    return res


class Scored(dict):
    """score_all 결과 {id: result}. .calibration에 이번 계산에 쓴 고정 보정값 {n, median, s, h}을 담는다."""
    calibration = None
