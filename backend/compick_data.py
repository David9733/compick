"""COMPICK screen data access (Streamlit용). DuckDB 두 개를 읽기 전용으로 열고 화면 단위 함수만 제공한다.

    import compick_data as cd
    db = cd.CompickDB("compick_general_p2_fy2025.duckdb", "compick_finance_fsb_3y.duckdb")
    db.companies()                      # 핀테크 34사 목록 (회사 카드 한 줄씩)
    db.card("00156956")                 # 회사 한 곳 카드 (dict)
    db.compare("00156956", "01244601")  # 두 회사 카드 + 지표 나란히
    db.metrics("00156956")              # 지표 표 (표시 문구 포함)
    db.trend("00156956")                # 3개년 그래프용
    db.personal_score(card, {"company": 5, "employment": 3, "pay": 4, "commute": 2}, commute_score=70)
    db.banks(); db.bank("fb027"); db.bank_trend("fb027")   # 저축은행 (점수 없음)
    db.bank_texts("fb027")             # 저축은행 카드 표시 문구 {metric_key: '31,301억원' / '공시 면제' …}

규칙: 값이 없으면 None이고 display_text가 "확인 안 됨" 등으로 채워져 있다. 화면에서 0이나 평균으로 바꾸지 않는다.
일반(핀테크)과 금융(저축은행) 회사는 한 비교에 넣지 않는다(compare가 막는다).
"""
import math

import analytics_db

QUANT = ('company', 'employment', 'pay', 'commute')
# 저축은행 단위별 표시 형식 (app_bank_card는 값만 둔다. 2026-10-28 규진 요청)
BANK_FORMATS = {'억원': '{:,.0f}억원', '%': '{:.2f}%', '명': '{:,.0f}명', '개': '{:,.0f}개', '좌': '{:,.0f}좌'}


def bank_value_text(value, unit, status_text=None):
    """저축은행 값 하나의 화면 문구. 값이 없으면 단위를 붙이지 않고 상태 문구(공시 면제, 확인 안 됨(면제 가능) 등)를 쓴다."""
    if value is None:
        return status_text or '확인 안 됨'
    fmt = BANK_FORMATS.get(unit)
    return fmt.format(value) if fmt else str(value)
MAX_IMPORTANCE = 5


class CompareError(ValueError):
    pass


def _clean(v):
    return None if isinstance(v, float) and math.isnan(v) else v


def _rows(cur):
    cols = [d[0] for d in cur.description]
    return [{c: _clean(v) for c, v in zip(cols, r)} for r in cur.fetchall()]


class CompickDB:
    def __init__(self, general_path, finance_path=None):
        self.g = analytics_db.connect(general_path)
        self.f = analytics_db.connect(finance_path) if finance_path else None

    # ---- 핀테크 (일반 모델, 점수 있음)
    def companies(self, order_by='company_score'):
        allowed = {'company_score', 'employment_score', 'pay_score', 'name'}
        if order_by not in allowed:
            raise ValueError(f'order_by must be one of {sorted(allowed)}')
        desc = '' if order_by == 'name' else ' DESC NULLS LAST'
        return _rows(self.g.execute(f'SELECT * FROM app_company_card ORDER BY {order_by}{desc}, name'))

    def card(self, corp_code):
        rows = _rows(self.g.execute('SELECT * FROM app_company_card WHERE corp_code=?', [corp_code]))
        if not rows:
            raise KeyError(f'unknown corp_code {corp_code}')
        return rows[0]

    def metrics(self, corp_code, scored_only=False):
        where = " AND points IS NOT NULL" if scored_only else ''
        return _rows(self.g.execute(f'SELECT * FROM app_metrics WHERE corp_code=? AND fiscal_year=base_year{where} ORDER BY axis, points DESC NULLS LAST, label', [corp_code]))

    def trend(self, corp_code):
        return _rows(self.g.execute('SELECT * FROM app_trend WHERE corp_code=? ORDER BY metric_key, fiscal_year', [corp_code]))

    def criteria(self):
        return _rows(self.g.execute('SELECT * FROM criteria ORDER BY sort_order'))

    def compare(self, a, b):
        ca, cb = self.card(a), self.card(b)
        if ca['model'] != cb['model']:
            raise CompareError('금융업 회사라 일반 회사와 같은 점수로 비교하지 않아요')
        ma = {(m['metric_key'], m['axis']): m for m in self.metrics(a)}
        mb = {(m['metric_key'], m['axis']): m for m in self.metrics(b)}
        rows = [{'metric_key': k[0], 'axis': k[1], 'label': ma[k]['label'], 'points': ma[k]['points'], 'higher_is_better': ma[k]['higher_is_better'],
                 'a_value': ma[k]['value'], 'a_text': ma[k]['display_text'], 'a_status': ma[k]['status'], 'a_reason': ma[k]['status_reason'],
                 'b_value': mb[k]['value'], 'b_text': mb[k]['display_text'], 'b_status': mb[k]['status'], 'b_reason': mb[k]['status_reason']}
                for k in ma if k in mb]
        note = None if ca['fiscal_year'] == cb['fiscal_year'] else f"기준 연도가 달라요({ca['fiscal_year']} vs {cb['fiscal_year']})"
        return {'a': ca, 'b': cb, 'metrics': rows, 'note': note}

    @staticmethod
    def personal_score(card, importance, commute_score=None):
        """PRD 규칙: 정량 4개 배점 = 중요도 ÷ 중요도 합, 개인 점수 = Σ 배점 × 기준점수.
        중요도가 1 이상인 기준에 점수가 없으면 개인 점수는 None(보류)이고 missing에 그 기준을 담는다.
        빈칸을 0점으로 치거나 빼고 다시 나누지 않는다(회사 점수의 축 보류 규칙과 같음).
        반환: score(0~100 또는 None), weights(기준별 배점), missing."""
        bad = {k: v for k, v in importance.items() if k not in QUANT or not isinstance(v, int) or not 0 <= v <= MAX_IMPORTANCE}
        if bad:
            raise ValueError(f'importance must be integers 0..5 for {QUANT}: {bad}')
        scores = {'company': card.get('company_score'), 'employment': card.get('employment_score'), 'pay': card.get('pay_score'), 'commute': commute_score}
        active = {k: w for k, w in importance.items() if w > 0}
        total = sum(active.values())
        weights = {k: w / total for k, w in active.items()} if total else {}
        missing = [k for k in active if scores.get(k) is None]
        if not total or missing:
            return {'score': None, 'weights': weights, 'missing': missing}
        return {'score': sum(scores[k] * w for k, w in weights.items()), 'weights': weights, 'missing': []}

    # ---- 저축은행 (금융 모델, 점수 없음)
    def _need_finance(self):
        if self.f is None:
            raise RuntimeError('finance DB not opened')

    def banks(self):
        self._need_finance()
        return _rows(self.f.execute('SELECT * FROM app_bank_card ORDER BY sb_total_assets DESC NULLS LAST'))

    def bank(self, corp_code):
        self._need_finance()
        rows = _rows(self.f.execute('SELECT * FROM app_bank_card WHERE corp_code=?', [corp_code]))
        if not rows:
            raise KeyError(f'unknown bank {corp_code}')
        return rows[0]

    def bank_texts(self, corp_code, fiscal_year=None):
        """카드용 {metric_key: 표시 문구}. 기본은 카드와 같은 최신 연도. 빈 값의 이유는 app_bank_metrics.status_text에서 온다."""
        self._need_finance()
        y = fiscal_year or self.f.execute('SELECT max(fiscal_year) FROM app_bank_card').fetchone()[0]
        rows = _rows(self.f.execute('SELECT metric_key, value, unit, status_text FROM app_bank_metrics WHERE corp_code=? AND fiscal_year=?',
                                    [corp_code, y]))
        if not rows:
            raise KeyError(f'unknown bank {corp_code} or year {y}')
        return {r['metric_key']: bank_value_text(r['value'], r['unit'], r['status_text']) for r in rows}

    def bank_trend(self, corp_code):
        self._need_finance()
        return _rows(self.f.execute('SELECT * FROM app_bank_metrics WHERE corp_code=? ORDER BY metric_key, fiscal_year', [corp_code]))

    def close(self):
        self.g.close()
        if self.f:
            self.f.close()
