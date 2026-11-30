"""콕이 재무 교실 문제 은행 만들기 (2026-10-31).

정답·오답 보기·숫자는 이 코드가 DB 값으로 정한다. Claude는 문제 문장과 콕이 해설만 쓴다.
Claude가 쓴 문장은 검사(원래 숫자만 사용, 금지어 없음, 필수 문구 포함)를 통과해야 쓰고,
통과하지 못하면 코드가 만든 기본 문장을 쓴다. 결과는 frontend/quiz-bank.json 한 파일.

실행:
  .venv/bin/python tools/build_quiz_bank.py            # Claude 문장 사용 (키 필요)
  .venv/bin/python tools/build_quiz_bank.py --no-llm   # 기본 문장만 (키 없이)

키: 환경변수 ANTHROPIC_API_KEY, 없으면 macOS 키체인 항목 ANTHROPIC_API_KEY.
키는 화면·파일·로그에 쓰지 않는다. 앱은 결과 JSON만 읽으므로 실행 중에는 API를 부르지 않는다.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from data_reports import load_catalog, load_report  # noqa: E402

OUT = ROOT / 'frontend' / 'quiz-bank.json'
MODEL = 'claude-opus-5-5'
BANK_VERSION = 2
SEED = 20261031
BATCH = 12
FORBIDDEN = re.compile(r'좋은|나쁜|안전|위험|추천|유리|퇴사율')
NUMBER = re.compile(r'\d[\d,]*(?:\.\d+)?')
EXCLUDED_STATUS = {'not_confirmed', 'exempt', 'presumed_exempt', 'capital_impaired'}
# 문제 유형별 최대 개수. 한 회사가 몰리지 않도록 회사당 유형별 1문제만 쓴다.
LIMITS = {'calc': 70, 'trap': 30, 'trend': 30, 'cash': 25, 'meaning': 90}
TYPE_LABEL = {'calc': '직접 계산', 'trap': '함정 비교', 'trend': '흐름 읽기', 'cash': '이익과 현금', 'meaning': '뜻 읽기'}


# ---------- 값 읽기 (frontend/kokki-quiz.js read()와 같은 규칙) ----------

def finite(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def row_of(r, key, year):
    return next((x for x in [*(r.get('metrics') or []), *(r.get('trend') or [])]
                 if x.get('metric_key') == key and x.get('fiscal_year') == year), None)


def value(r, key, year=None):
    """확인된 공시값만 돌려준다. 빈 값·면제·확인 안 됨은 None (0으로 바꾸지 않는다)."""
    card = r['card']
    year = card['fiscal_year'] if year is None else year
    if year == card['fiscal_year'] and key in card:
        return card[key] if finite(card[key]) else None
    row = row_of(r, key, year)
    if row and finite(row.get('value')) and row.get('status') not in EXCLUDED_STATUS:
        return row['value']
    return None


def source_url(r, key, year):
    row = row_of(r, key, year)
    return (row or {}).get('source_url') or r['card'].get('source_url') or ''


def name_of(r):
    n = r['card']['name']
    return n if r['kind'] != 'finance' or n.endswith('저축은행') else n + '저축은행'


def eok(won: float) -> float:
    return round(won / 1e8, 1)


def eok_text(x: float) -> str:
    return f'{x:,.1f}억원'


def pct_text(x: float) -> str:
    return f'{x:,.1f}%'


DIGIT_BATCHIM = set('013678')   # 영·일·삼·육·칠·팔
LATIN_BATCHIM = set('LMNRlmnr')
RIEUL = {'1', '7', '8', 'L', 'l'}


def josa(word: str, pair: tuple[str, str]) -> str:
    """받침이 있으면 pair[0], 없으면 pair[1]을 붙인다. '%'는 '퍼센트'로 읽는다. ('으로','로')는 ㄹ받침이면 '로'."""
    last = word.rstrip()[-1]
    if '가' <= last <= '힣':
        code = (ord(last) - 0xAC00) % 28
        has, rieul = code != 0, code == 8
    else:
        has, rieul = last in DIGIT_BATCHIM | LATIN_BATCHIM, last in RIEUL
    if pair == ('으로', '로') and rieul:
        return word + '로'
    return word + (pair[0] if has else pair[1])


def evidence(r, key, year, label, display):
    return {'company': name_of(r), 'year': year, 'label': label, 'display': display, 'url': source_url(r, key, year)}


def fact(kind, key, lesson, stem, options, answer, explanation, evidence_rows, required, extra_numbers=()):
    """한 문제의 확정된 사실. 보기·정답은 여기서 끝나고 Claude는 stem/explanation만 바꿀 수 있다."""
    allowed = set()
    for text in [stem, *options, explanation, *required, *extra_numbers]:
        allowed.update(t.replace(',', '') for t in NUMBER.findall(str(text)))
    for e in evidence_rows:
        allowed.add(str(e['year']))
    return {'key': key, 'type': kind, 'lesson_key': lesson, 'stem': stem, 'options': options, 'answer': answer,
            'explanation': explanation, 'evidence': evidence_rows, 'required': list(required),
            'allowed_numbers': sorted(allowed), 'text_source': 'template'}


def pick_options(answer: str, wrong: list[str], rng) -> list[str] | None:
    opts = []
    for w in wrong:
        if w != answer and w not in opts:
            opts.append(w)
    if len(opts) < 3:
        return None
    out = [answer, *opts[:3]]
    rng.shuffle(out)
    return out


# ---------- 문제 유형 ----------

CALCS = [
    # key, 분자, 분모, 이전 연도 분모?, 식, 라벨, 개념 카드
    ('op_margin', 'op_income', 'revenue', False, '영업이익 ÷ 매출액 × 100', ('영업이익', '매출액'), 'op_margin'),
    ('debt_ratio', 'total_liabilities', 'total_equity', False, '부채총계 ÷ 자본총계 × 100', ('부채총계', '자본총계'), 'debt_ratio'),
    ('equity_ratio', 'total_equity', 'total_assets', False, '자본총계 ÷ 자산총계 × 100', ('자본총계', '자산총계'), 'equity_ratio'),
    ('revenue_growth', 'revenue', 'revenue', True, '(올해 매출 ÷ 작년 매출 − 1) × 100', ('올해 매출', '작년 매출'), 'revenue_growth'),
]
MISTAKE = {
    'op_margin': '매출을 영업이익으로 나누거나(거꾸로), 자산으로 나누면 다른 숫자가 나와요.',
    'debt_ratio': '부채비율은 자산이 아니라 자본으로 나눠요. 자산으로 나누면 전혀 다른 비율이 돼요.',
    'equity_ratio': '자본을 부채로 나누거나 부채를 자산으로 나누는 실수가 흔해요.',
    'revenue_growth': '올해 ÷ 작년만 하고 1을 빼지 않으면 100%가 넘는 숫자가 나와요.',
}


def calc_facts(r, rng):
    out = []
    year = r['card']['fiscal_year']
    for key, num_key, den_key, prev, formula, labels, lesson in CALCS:
        a_raw, b_raw = value(r, num_key, year), value(r, den_key, year - 1 if prev else year)
        if not (finite(a_raw) and finite(b_raw)):
            continue
        a, b = eok(a_raw), eok(b_raw)
        if b < 1 or abs(a) < 0.5:
            continue
        # 화면에 보여 준 억원 값으로 계산해야 사용자가 직접 풀 수 있다
        ans = (a / b - (1 if prev else 0)) * 100
        if not finite(ans) or abs(ans) > 2000:
            continue
        wrong = []
        if key == 'op_margin':
            assets = value(r, 'total_assets', year)
            net = value(r, 'net_income', year)
            if a > 0:
                wrong.append(b / a * 100)
            if finite(assets) and eok(assets) >= 1:
                wrong.append(a / eok(assets) * 100)
            if finite(net):
                wrong.append(eok(net) / b * 100)
            wrong += [ans * 10, ans / 10]
        elif key == 'debt_ratio':
            assets = value(r, 'total_assets', year)
            if a > 0:
                wrong.append(b / a * 100)
            if finite(assets) and eok(assets) >= 1:
                wrong += [a / eok(assets) * 100, b / eok(assets) * 100]
        elif key == 'equity_ratio':
            liab = value(r, 'total_liabilities', year)
            if finite(liab) and eok(liab) >= 1:
                wrong += [eok(liab) / b * 100, a / eok(liab) * 100]
            if a > 0:
                wrong.append(b / a * 100)
        else:
            wrong += [a / b * 100, (b / a - 1) * 100 if a > 0 else None, (a - b) / a * 100 if a > 0 else None]
        answer = pct_text(ans)
        # 정답과 0.5%p 이상 떨어진 실수 값만 보기로 쓴다
        wrong_text = [pct_text(w) for w in wrong if finite(w) and abs(w - ans) >= 0.5 and abs(w) < 100000]
        options = pick_options(answer, wrong_text, rng)
        if not options:
            continue
        name = name_of(r)
        ylab = (f'{year}년', f'{year - 1}년') if prev else (f'{year}년', f'{year}년')
        av, bv = eok_text(a), eok_text(b)
        metric = '매출액증가율' if prev else {'op_margin': '영업이익률', 'debt_ratio': '부채비율', 'equity_ratio': '자기자본비율'}[key]
        stem = (f'{name}의 {ylab[0]} {josa(labels[0], ("은", "는"))} {av}, {ylab[1]} {josa(labels[1], ("은", "는"))} '
                f'{josa(bv, ("이에요", "예요"))}. {josa(metric, ("은", "는"))} 얼마일까요? (소수 첫째 자리)')
        expl = f'{formula} = {josa(answer, ("이에요", "예요"))}. {MISTAKE[key]}'
        ev = [evidence(r, num_key, year, labels[0], av), evidence(r, den_key, year - 1 if prev else year, labels[1], bv)]
        out.append(fact('calc', f'kq2:calc:{key}:{r["card"]["corp_code"]}:{year}', lesson, stem, options, answer, expl, ev,
                        required=[name, av, bv]))
    return out


def trap_facts(general, rng):
    """영업이익 금액이 큰 회사가 영업이익률은 더 낮은 짝을 찾는다."""
    rows = []
    for r in general:
        y = r['card']['fiscal_year']
        op, rev = value(r, 'op_income', y), value(r, 'revenue', y)
        if finite(op) and finite(rev) and eok(op) >= 1 and eok(rev) >= 1:
            rows.append((r, y, eok(op), eok(rev)))
    pairs = []
    for i, (ra, ya, oa, va) in enumerate(rows):
        for rb, yb, ob, vb in rows[i + 1:]:
            if ya != yb:
                continue
            ma, mb = oa / va * 100, ob / vb * 100
            if oa > ob * 1.2 and mb - ma >= 2:
                pairs.append((ra, rb, ya, oa, va, ob, vb, ma, mb))
            elif ob > oa * 1.2 and ma - mb >= 2:
                pairs.append((rb, ra, ya, ob, vb, oa, va, mb, ma))
    rng.shuffle(pairs)
    out, used = [], set()
    for big, small, y, ob_, vb_, os_, vs_, mbig, msmall in pairs:
        if big['card']['corp_code'] in used or small['card']['corp_code'] in used:
            continue
        used.update([big['card']['corp_code'], small['card']['corp_code']])
        A, B = name_of(big), name_of(small)
        texts = [eok_text(ob_), eok_text(vb_), eok_text(os_), eok_text(vs_)]
        options = [A, B, '두 회사가 같아요', '이 숫자들로는 알 수 없어요']
        rng.shuffle(options)
        stem = (f'{y}년 {josa(A, ("은", "는"))} 매출 {texts[1]}에 영업이익 {texts[0]}, {josa(B, ("은", "는"))} 매출 {texts[3]}에 '
                f'영업이익 {josa(texts[2], ("이에요", "예요"))}. '
                f'영업이익률이 더 높은 회사는 어디일까요?')
        expl = (f'영업이익률은 {A} {pct_text(mbig)}, {B} {josa(pct_text(msmall), ("이에요", "예요"))}. 영업이익 금액이 커도 매출이 훨씬 크면 '
                f'100원어치 팔아 남기는 몫(영업이익률)은 작을 수 있어요.')
        ev = [evidence(big, 'op_income', y, '영업이익', texts[0]), evidence(big, 'revenue', y, '매출액', texts[1]),
              evidence(small, 'op_income', y, '영업이익', texts[2]), evidence(small, 'revenue', y, '매출액', texts[3])]
        out.append(fact('trap', f'kq2:trap:{big["card"]["corp_code"]}:{small["card"]["corp_code"]}:{y}', 'op_margin',
                        stem, options, B, expl, ev, required=[A, B, *texts],
                        extra_numbers=[pct_text(mbig), pct_text(msmall)]))
    return out


def trend_facts(r, rng):
    """매출은 늘었는데 영업이익률이 떨어져 영업이익이 줄어든(또는 반대) 해.
    문제에 매출과 영업이익률을 모두 주므로 매출 × 영업이익률로 직접 풀 수 있다."""
    y = r['card']['fiscal_year']
    for year in (y, y - 1):
        rv, rp = value(r, 'revenue', year), value(r, 'revenue', year - 1)
        ov, op = value(r, 'op_income', year), value(r, 'op_income', year - 1)
        if not all(finite(x) for x in (rv, rp, ov, op)):
            continue
        rv, rp, ov, op = eok(rv), eok(rp), eok(ov), eok(op)
        if min(rv, rp) < 1 or min(ov, op) <= 0.5:
            continue
        mv, mp = round(ov / rv * 100, 1), round(op / rp * 100, 1)
        # 문제에 보여 준 숫자(매출, 이익률)로 계산한 영업이익 방향이 실제 방향과 같아야 한다
        ev_, ep_ = rv * mv / 100, rp * mp / 100
        if rv > rp * 1.03 and ov < op * 0.9 and ev_ < ep_ * 0.95:
            answer, q_dir = '영업이익은 줄었어요', '늘었어요'
        elif rv < rp * 0.97 and ov > op * 1.1 and ev_ > ep_ * 1.05:
            answer, q_dir = '영업이익은 늘었어요', '줄었어요'
        else:
            continue
        name = name_of(r)
        texts = [eok_text(rp), eok_text(rv), pct_text(mp), pct_text(mv)]
        options = ['영업이익은 늘었어요', '영업이익은 줄었어요', '영업이익은 그대로예요', '영업이익이 적자로 바뀌었어요']
        rng.shuffle(options)
        stem = (f'{name}의 매출은 {year - 1}년 {texts[0]}에서 {year}년 {josa(texts[1], ("으로", "로"))} {q_dir}. '
                f'영업이익률은 같은 기간 {texts[2]}에서 {josa(texts[3], ("으로", "로"))} 바뀌었어요. '
                f'영업이익(매출 × 영업이익률)은 어떻게 됐을까요?')
        ot, nt = eok_text(op), eok_text(ov)
        expl = (f'매출 × 영업이익률로 계산하면 영업이익은 약 {ot}에서 {josa(nt, ("으로", "로"))} 바뀌었어요. '
                f'매출이 {q_dir[:-2]}어도 이익률이 더 크게 움직이면 영업이익은 반대로 갈 수 있어요.')
        ev = [evidence(r, 'revenue', year - 1, '매출액', texts[0]), evidence(r, 'revenue', year, '매출액', texts[1]),
              evidence(r, 'op_income', year - 1, '영업이익', ot), evidence(r, 'op_income', year, '영업이익', nt)]
        return [fact('trend', f'kq3:trend:{r["card"]["corp_code"]}:{year}', 'op_margin', stem, options, answer, expl, ev,
                     required=[name, *texts], extra_numbers=[ot, nt])]
    return []


def cash_facts(r, rng):
    """순이익과 영업활동현금흐름의 부호가 다른 해. 두 값을 모두 주고 맞는 설명을 고르게 한다."""
    y = r['card']['fiscal_year']
    for year in (y, y - 1, y - 2):
        ni, cf = value(r, 'net_income', year), value(r, 'operating_cf', year)
        if not (finite(ni) and finite(cf)):
            continue
        ni, cf = eok(ni), eok(cf)
        if ni >= 0.5 and cf <= -0.5:
            answer = '장부상 흑자였지만 본업에서 현금은 빠져나갔어요'
            wrong = ['적자였고 본업에서 현금도 빠져나갔어요', '흑자였고 본업에서 현금도 그만큼 들어왔어요',
                     '현금흐름이 마이너스이니 순이익 숫자가 잘못된 거예요']
        elif ni <= -0.5 and cf >= 0.5:
            answer = '장부상 적자였지만 본업에서 현금은 들어왔어요'
            wrong = ['흑자였고 본업에서 현금도 들어왔어요', '적자였고 본업에서 현금도 빠져나갔어요',
                     '순이익이 마이너스이니 현금흐름 숫자가 잘못된 거예요']
        else:
            continue
        name = name_of(r)
        nt, ct = eok_text(ni), eok_text(cf)
        options = [answer, *wrong]
        rng.shuffle(options)
        stem = (f'{name}의 {year}년 당기순이익은 {nt}, 영업활동현금흐름은 {josa(ct, ("이에요", "예요"))}. '
                f'이 두 숫자를 바르게 읽은 설명은 무엇일까요?')
        expl = ('순이익은 장부에 기록한 이익이고, 영업활동현금흐름은 본업에서 실제로 오간 현금이에요. '
                '외상 매출, 재고, 정산 시점 때문에 둘의 부호가 다를 수 있어서 숫자가 틀린 게 아니에요.')
        ev = [evidence(r, 'net_income', year, '당기순이익', nt), evidence(r, 'operating_cf', year, '영업활동현금흐름', ct)]
        return [fact('cash', f'kq3:cash:{r["card"]["corp_code"]}:{year}', 'operating_cf', stem, options, answer, expl, ev,
                     required=[name, nt, ct])]
    return []


# 뜻 읽기: (정답 문장, 오답 문장 3개). {v}는 실제 값(%). 오답은 흔히 헷갈리는 분모·분자.
MEANINGS = {
    'debt_ratio': ('부채비율', 'general', ('자본 100원당 부채가 {v}원이에요', ['자산 100원당 부채가 {v}원이에요', '부채 100원당 자본이 {v}원이에요', '매출 100원당 부채가 {v}원이에요'])),
    'equity_ratio': ('자기자본비율', 'general', ('자산 100원 중 {v}원이 자본(자기 돈)이에요', ['자산 100원 중 {v}원이 부채(빌린 돈)예요', '부채 100원당 자본이 {v}원이에요', '매출 100원 중 {v}원이 이익이에요'])),
    'op_margin': ('영업이익률', 'general', ('매출 100원당 영업이익이 {v}원이에요', ['자산 100원당 영업이익이 {v}원이에요', '영업이익이 작년보다 {v}% 늘었어요', '매출 100원당 현금이 {v}원 들어왔어요'])),
    'current_ratio': ('유동비율', 'general', ('1년 안에 갚을 빚 100원당 1년 안에 현금화할 수 있는 자산이 {v}원이에요', ['전체 부채 100원당 전체 자산이 {v}원이에요', '자본 100원당 부채가 {v}원이에요', '3개월 안에 갚을 빚 100원당 현금이 {v}원이에요'])),
    'sb_loan_deposit_ratio': ('예대율', 'finance', ('받은 예금 100원당 내준 대출이 {v}원이에요', ['내준 대출 100원당 받은 예금이 {v}원이에요', '자산 100원 중 {v}원이 대출이에요', '대출 100원 중 {v}원이 연체됐어요'])),
    'sb_substandard_ratio': ('고정이하여신비율', 'finance', ('전체 대출 100원 중 {v}원이 고정이하(부실 우려)로 분류됐어요', ['전체 예금 100원 중 {v}원이 인출됐어요', '전체 대출 100원 중 {v}원이 소액신용대출이에요', '자본 100원당 대출이 {v}원이에요'])),
    'sb_small_loan_delinquency': ('소액신용대출 연체비율', 'finance', ('소액신용대출 100원 중 {v}원이 제때 갚아지지 않았어요', ['전체 대출 100원 중 {v}원이 소액신용대출이에요', '전체 대출 100원 중 {v}원이 연체됐어요', '예금 100원 중 {v}원이 소액 예금이에요'])),
    'sb_liquidity_ratio': ('유동성비율', 'finance', ('3개월 안에 내줘야 할 부채 100원당 3개월 안에 쓸 수 있는 자산이 {v}원이에요', ['1년 안에 갚을 빚 100원당 자산이 {v}원이에요', '받은 예금 100원당 대출이 {v}원이에요', '자본 100원당 부채가 {v}원이에요'])),
}


def meaning_facts(r, rng):
    out = []
    for key, (label, kind, (right, wrong)) in MEANINGS.items():
        if r['kind'] != kind:
            continue
        raw = value(r, key)
        if not finite(raw):
            continue
        v = raw * 100 if kind == 'general' else raw
        if v <= 0 or v > 2000:
            continue
        vt = f'{v:,.1f}'
        answer = right.format(v=vt)
        options = pick_options(answer, [w.format(v=vt) for w in wrong], rng)
        if not options:
            continue
        name, year = name_of(r), r['card']['fiscal_year']
        disp = pct_text(v)
        stem = f'{name}의 {year}년 {josa(label, ("은", "는"))} {josa(disp, ("이에요", "예요"))}. 이 숫자는 무슨 뜻일까요?'
        expl = f'{label} {josa(disp, ("은", "는"))} “{answer}”라는 뜻이에요. 무엇을 무엇으로 나눴는지(분모)를 먼저 확인하면 헷갈리지 않아요.'
        ev = [evidence(r, key, year, label, disp)]
        out.append(fact('meaning', f'kq2:meaning:{key}:{r["kind"]}:{r["card"]["corp_code"]}:{year}', key, stem, options,
                        answer, expl, ev, required=[name, disp]))
    return out


def build_facts(reports):
    rng = random.Random(SEED)
    general = [r for r in reports if r['kind'] == 'general']
    buckets = {k: [] for k in LIMITS}
    for r in reports:
        if r['kind'] == 'general':
            buckets['calc'] += calc_facts(r, rng)
            buckets['trend'] += trend_facts(r, rng)
            buckets['cash'] += cash_facts(r, rng)
        buckets['meaning'] += meaning_facts(r, rng)
    buckets['trap'] = trap_facts(general, rng)
    out = []
    for kind, limit in LIMITS.items():
        items = buckets[kind]
        rng.shuffle(items)
        out += items[:limit]
    return out


# ---------- 검사 ----------

def check_text(f, stem, explanation) -> list[str]:
    """Claude 문장이든 기본 문장이든 같은 기준으로 검사한다."""
    problems = []
    for label, text, limit in (('문제', stem, 220), ('해설', explanation, 320)):
        if not isinstance(text, str) or not text.strip():
            problems.append(f'{label} 비어 있음')
            continue
        if len(text) > limit:
            problems.append(f'{label} 길이 {len(text)}>{limit}')
        if FORBIDDEN.search(text):
            problems.append(f'{label} 금지어')
        if re.search(r'null|undefined|NaN|Infinity', text):
            problems.append(f'{label} 빈 값 표기')
        extra = {t.replace(',', '') for t in NUMBER.findall(text)} - set(f['allowed_numbers']) - {'0', '1', '2', '3', '10', '100'}
        if extra:
            problems.append(f'{label}에 원본에 없는 숫자 {sorted(extra)}')
    for need in f['required']:
        if need not in (stem or ''):
            problems.append(f'문제에 필수 문구 없음: {need}')
    # 보기 문장을 문제에서 그대로 알려 주면 안 된다 (회사 이름 보기는 문제에 꼭 나와야 하므로 제외)
    if f['type'] not in ('trap',) and f['answer'] in (stem or ''):
        problems.append('문제에 정답이 그대로 있음')
    return problems


def check_fact(f) -> list[str]:
    problems = check_text(f, f['stem'], f['explanation'])
    if len(f['options']) != 4 or len(set(f['options'])) != 4:
        problems.append('보기 4개가 아님')
    if f['answer'] not in f['options']:
        problems.append('정답이 보기에 없음')
    for o in f['options']:
        if FORBIDDEN.search(o):
            problems.append('보기 금지어')
    if not f['evidence']:
        problems.append('근거 없음')
    return problems


# ---------- Claude 문장 ----------

SYSTEM = """너는 COMPICK의 '콕이 재무 교실' 문제 작가야. 사용자는 회계 지식이 없는 금융권 취업 준비생이야.
각 문제에 대해 이미 정해진 사실(숫자, 정답, 보기)을 받는다. 너는 문제 문장(stem)과 콕이 해설(explanation)만 다시 쓴다.

규칙:
- 해요체, 쉬운 말. 문제 문장은 면접을 준비하며 회사를 살펴보는 상황처럼 자연스럽게, 200자 이내.
- 숫자는 받은 표기를 글자 그대로 옮겨 써라(예: "1,234.5억원", "12.3%"). 새 숫자를 계산하거나 반올림하거나 지어내지 마라.
- required 목록의 문구는 문제 문장에 글자 그대로 모두 넣어라.
- 문제 문장에 정답을 드러내지 마라. 보기는 바꾸지 않는다.
- 문제는 문장에 나온 정보만으로 풀 수 있어야 한다. 초안에 있는 숫자·조건을 빼지 마라. 사용자가 회사 실적을 외우고 있다고 가정하지 마라.
- 해설은 2~3문장, 300자 이내. 왜 정답인지, 헷갈리기 쉬운 오답이 왜 틀렸는지 짚어라. 콕이가 친구에게 말하듯 다정하게.
- 회사를 평가하거나 판단하는 말을 쓰지 마라. 다음 단어는 절대 쓰지 마라: 좋은, 나쁜, 안전, 위험, 추천, 유리, 퇴사율.
- 투자 조언이나 합격 가능성 이야기는 하지 마라."""


def llm_rewrite(facts, log):
    try:
        import anthropic
        from pydantic import BaseModel
    except ImportError:
        log('anthropic 패키지가 없어 기본 문장만 씁니다 (.venv/bin/pip install anthropic)')
        return
    key = os.environ.get('ANTHROPIC_API_KEY')
    if not key:
        try:
            key = subprocess.run(['security', 'find-generic-password', '-s', 'ANTHROPIC_API_KEY', '-w'],
                                 capture_output=True, text=True, timeout=10).stdout.strip() or None
        except (OSError, subprocess.SubprocessError):
            key = None
    client = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()

    class Item(BaseModel):
        id: str
        stem: str
        explanation: str

    class Batch(BaseModel):
        items: list[Item]

    usage = [0, 0]
    for start in range(0, len(facts), BATCH):
        chunk = facts[start:start + BATCH]
        payload = [{'id': f['key'], 'type': TYPE_LABEL[f['type']], 'stem_draft': f['stem'], 'options': f['options'],
                    'answer': f['answer'], 'explanation_draft': f['explanation'], 'required': f['required'],
                    'numbers_you_may_use': [e['display'] for e in f['evidence']]} for f in chunk]
        try:
            resp = client.messages.parse(
                model=MODEL, max_tokens=16000, system=SYSTEM,
                messages=[{'role': 'user', 'content': '다음 문제들의 stem과 explanation을 다시 써 줘. id는 그대로.\n'
                           + json.dumps(payload, ensure_ascii=False)}],
                output_format=Batch,
            )
        except anthropic.AuthenticationError:
            log('API 키를 찾지 못했거나 잘못됐어요. 기본 문장만 씁니다.')
            return
        except anthropic.RateLimitError:
            log(f'{start}번째 묶음: 사용량 제한. 이 묶음은 기본 문장을 씁니다.')
            continue
        except anthropic.APIStatusError as e:
            log(f'{start}번째 묶음: API 오류 {e.status_code}. 이 묶음은 기본 문장을 씁니다.')
            continue
        except anthropic.APIConnectionError:
            log(f'{start}번째 묶음: 연결 실패. 이 묶음은 기본 문장을 씁니다.')
            continue
        usage[0] += resp.usage.input_tokens
        usage[1] += resp.usage.output_tokens
        if resp.stop_reason == 'refusal' or resp.parsed_output is None:
            log(f'{start}번째 묶음: 응답 없음({resp.stop_reason}). 기본 문장을 씁니다.')
            continue
        by_id = {i.id: i for i in resp.parsed_output.items}
        for f in chunk:
            item = by_id.get(f['key'])
            if not item:
                continue
            problems = check_text(f, item.stem, item.explanation)
            if problems:
                log(f'  기본 문장 유지 {f["key"]}: {"; ".join(problems)}')
                continue
            f['stem'], f['explanation'], f['text_source'] = item.stem, item.explanation, 'llm'
        log(f'{min(start + BATCH, len(facts))}/{len(facts)} 처리')
    cost = usage[0] / 1e6 * 4 + usage[1] / 1e6 * 20
    log(f'토큰 입력 {usage[0]:,} · 출력 {usage[1]:,} · 예상 비용 약 ${cost:.2f} ({MODEL})')


def reuse_text(facts, path) -> int:
    """정답·보기가 그대로인 문제는 예전에 받은 Claude 문장을 다시 쓴다(다시 돈 들이지 않게). 검사는 새로 한다."""
    try:
        old = {q['key']: q for q in json.loads(path.read_text(encoding='utf-8'))['questions']}
    except (OSError, ValueError, KeyError):
        return 0
    n = 0
    for f in facts:
        q = old.get(f['key'])
        if (q and q.get('text_source') == 'llm' and q['answer'] == f['answer'] and sorted(q['options']) == sorted(f['options'])
                and not check_text(f, q['stem'], q['explanation'])):
            f['stem'], f['explanation'], f['text_source'] = q['stem'], q['explanation'], 'llm'
            n += 1
    return n


def load_reports():
    return [load_report(k, c['corp_code']) for k in ('general', 'finance') for c in load_catalog(k)]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--no-llm', action='store_true', help='Claude 없이 기본 문장만 쓴다')
    ap.add_argument('--out', type=Path, default=OUT)
    args = ap.parse_args(argv)
    log = lambda m: print(m, file=sys.stderr)  # noqa: E731
    facts = build_facts(load_reports())
    log('유형별 문제 수: ' + ', '.join(f'{TYPE_LABEL[k]} {sum(f["type"] == k for f in facts)}' for k in LIMITS))
    bad = [(f['key'], p) for f in facts for p in check_fact(f)]
    if bad:
        for k, p in bad[:20]:
            log(f'기본 문장 검사 실패 {k}: {p}')
        raise SystemExit('기본 문장이 검사를 통과하지 못했어요. 코드를 고쳐야 해요.')
    reused = reuse_text(facts, args.out)
    log(f'예전 Claude 문장 재사용 {reused}문제')
    if not args.no_llm:
        llm_rewrite([f for f in facts if f['text_source'] != 'llm'], log)
    questions = [{k: f[k] for k in ('key', 'type', 'lesson_key', 'stem', 'options', 'answer', 'explanation', 'evidence', 'text_source')}
                 for f in facts if not check_fact(f)]
    bank = {'version': BANK_VERSION, 'generated_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'model': None if args.no_llm else MODEL, 'count': len(questions), 'questions': questions}
    args.out.write_text(json.dumps(bank, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    log(f'{args.out}: {len(questions)}문제 (Claude 문장 {sum(q["text_source"] == "llm" for q in questions)})')


if __name__ == '__main__':
    main()
