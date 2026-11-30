"""
COMPICK 점수 계산 v6 — 점수 설계서 v3 (= 조윤호 v2.1 검토 반영) 구현 (v5 대체)

v6에서 바뀐 것 (조윤호 v2.1, 10/24 — 근거는 설계서 v3 3장)
  - 백분위: P = 100 × (r − 1) ÷ (n − 1). 업종 1등 100, 꼴찌 0. 낮을수록 좋은 지표는 값을 먼저 뒤집고 순위(P를 뒤집지 않음).
    값 있는 회사가 1곳이면 점수 없음. (v5: 100 × r ÷ n, 꼴찌가 100/n점이라 업종 크기마다 바닥이 달랐음)
  - 결측 0 규칙: 원문에 줄이 없음을 확인한 경우에만 0.
      · 총차입금 '차입금 줄 없음' = 필터가 재무상태표 전체 줄을 검사해 '차입'·'사채' 줄이 하나도 없음을 확인한 상태 → 0 (원문 확인, 자동)
      · 유형자산 처분·단기금융상품 '계정없음' = 동의어 매칭 실패일 뿐 → '확인 안 됨'(결측). 사람이 원문에서 줄 없음을 확인해
        원문확인_줄없음_v1.csv에 적은 회사만 0. (두 값은 표시용 자체 지표에만 쓰여 점수에는 영향 없음)
  - 축 보류: 보류된 축은 빼고 남은 축 평균. 세 축 중 2개 이상 보류면 회사·사업 미산출 (v5: 한 축만 보류돼도 미산출)
  - 완전자본잠식: 안정성·회사·사업·총점 미산출(재배분 안 함), 성장성·수익성은 '참고'. 두 회사 비교에서 한쪽이라도 해당하면
    총점 비교·뒤집히는 지점 계산 안 함. 부분잠식(0 < 자본총계 < 자본금)은 점수 산출 + '부분잠식' 라벨,
    자본금 값이 없으면 '부분잠식 확인 안 됨' (자본금은 DART 계정필터 v11부터 수집)
  - 화면 표기용 상위 x% = 이 회사보다 좋은 회사 수 ÷ n × 100, 1등(동점 포함)은 '업종 1위', 비교집단 안에서 → rank_labels(groups=...)
  - 독립 검토 반영: '차입금 줄 없음'이어도 현금흐름표에 차입·상환이 있으면 확인 안 됨, 점수 제외 회사는 출퇴근만으로 총점 없음,
    자본금 열 없으면 경고, 원문 확인 목록은 연도까지 맞춤

v5 이력

v5에서 바뀐 것 (점수설계 결정 v2 · 점수 설계서 v2)
  - 기본 축 안 비중을 'official'(한은 정의 지표 7개, 축 안 동일 비중)로 변경. 이전 기본 'team'(윤호 안)은 비교용 옵션
  - 기본 영역 비중을 2025 사회조사 20대 기반 급여 51 · 고용 30 · 회사·사업 8 · 출퇴근 11로 변경 (사용자가 바꿈)
  - 출퇴근: score(..., commute_min=...)로 회사별 편도 통근시간(분)을 넣으면 출퇴근 영역 점수를 계산
    (길찾기 API는 앱에서 호출. 실패·미입력이면 출퇴근은 판단 보류 → 남은 영역으로 비중 재배분)

v4 이력

v3에서 바뀐 것 (자세한 이유는 README_v4.md · 근거판정_v1.md)
  [코드 결함 수정 — GPT·키미 검증, 내가 코드로 재현 확인]
  - D1 flip_points: 공통 영역만 비교하던 것을, 회사마다 실제 총점 식(결측 영역 재배분 포함)으로 계산
  - D5 비중 입력 검사(음수·무한·모르는 키 거부), 비중 0인 축은 필수에서 뺌
  - D6 불가능한 값(정규직 > 전체 직원, 급여 < 0, 무한대 재무값)은 점수에서 빼고 경고
  - D7 유형자산 처분·단기금융상품: '계정없음'(줄 자체가 없음)만 0, '숫자없음'(줄은 있는데 숫자 공란)은 모름(결측)
       → 총차입금의 '차입금 줄 없음'=0 / '금액 공란'=결측 규칙과 같은 원칙으로 통일 (키미 지적)
  - D8 축 판단 보류·데이터 경고를 '보류·경고' 열에 표시
  - 키미: 자본잠식 회사가 상태는 '종합 미산출'인데 총점이 나오던 모순 → 기본은 총점도 미산출 (CAP_TOTAL, 팀 확인 필요)
  - 키미: '차입금 줄 없음'인데 금액이 있으면 금액을 쓰고 경고
  [근거 검증 반영 — 근거가 없는 것은 '팀 가정'으로 표시, 대안은 옵션으로만]
  - 자체 지표 2개(설비투자강도·현금보유비율)는 한은 정의가 아님을 출처표에 표시 (SOURCE)
  - 축 안 비중: 기본은 v3 그대로(윤호 안), --inner equal 로 '축 안 동일 비중' 비교 가능
  - 자본잠식은 '완전자본잠식(자본총계 ≤ 0)'만 판정 가능함을 명칭에 반영 (부분잠식은 자본금 열이 없어 판정 불가)
  - 이자보상 3년 신호는 현금 이자지급액 기준 '대리' 신호로 이름을 바꿈 (한은 정의는 이자비용)

사용
  python score_v6.py --db fs_filtered_v11.sqlite --year 2024 --out 점수_49개사_2024_v6.csv
  python score_v6.py --db ... --year 2024 --inner team --out 점수_윤호안비교.csv
  python score_v6.py --db ... --year 2024 --compare 01234507 01275665
"""
import argparse, sqlite3
from pathlib import Path
import numpy as np, pandas as pd

# ------------------------------------------------------------------ 팀 가정값 (외부 표준 아님 — 근거판정_v1.md 참고)
MIN_PEER_DIV = 10      # 가정: 중분류(KSIC 2자리)에 이 수 이상이면 중분류 안에서 비교
MIN_PEER_ANY = 5       # 가정: 대분류에서도 이 수 미만이면 점수 없음 — 조윤호 안
MIN_SHARE = 0.5        # 가정: 축 안 지표 비중의 절반 미만만 있으면 축 점수 판단 보류
CAP_TOTAL = False      # 확정(조윤호 10/24): 완전자본잠식이면 총점도 내지 않음(재배분 안 함)
MAX_HELD_AXES = 1      # 가정(조윤호 v2.1): 보류된 축이 이보다 많으면(2개 이상) 회사·사업 미산출
NO_LINE_CONFIRMED_PATH = Path(__file__).with_name('원문확인_줄없음_v1.csv')
BORROW_CF_CHECK = True # 검토 반영(10/24): '차입금 줄 없음'이어도 현금흐름표에 차입·상환이 있으면 0이 아니라 확인 안 됨   # 사람이 원문에서 '줄 없음'을 확인한 목록
DEFAULT_AREA_W = {'회사·사업': 8, '고용': 30, '급여': 51, '출퇴근': 11}   # 시작값: 2025 사회조사 20대 직업선택요인 → 4영역 (사용자가 바꿈)
DEFAULT_INNER = 'official'   # 확정(10/24 조윤호 합의): 한은 정의 지표 7개 · 축 안 동일 비중
DEFAULT_AXIS_W = {'성장성': 1, '수익성': 1, '안정성': 1}
SALES_JUMP = 0.30

# 축 안 지표와 비중. 'official' = 기본(확정). 'team' = 조윤호 10/23 안(10/24 본인 철회, 비교용으로만 남김)
INNER = {
    'team': {
        '성장성': {'매출액증가율': 0.4, '총자산증가율': 0.4, '설비투자강도': 0.2},
        '수익성': {'매출액영업이익률': 0.5, 'ROA': 0.5},
        '안정성': {'부채비율': 2 / 7, '차입금의존도': 2 / 7, '유동비율': 2 / 7, '현금보유비율': 1 / 7},
    },
    'equal': {   # 비교용: 축 안 동일 비중 (OECD/JRC 핸드북이 투명한 기준안으로 드는 방식. 이것도 '정답'은 아님)
        '성장성': {'매출액증가율': 1 / 3, '총자산증가율': 1 / 3, '설비투자강도': 1 / 3},
        '수익성': {'매출액영업이익률': 0.5, 'ROA': 0.5},
        '안정성': {'부채비율': 0.25, '차입금의존도': 0.25, '유동비율': 0.25, '현금보유비율': 0.25},
    },
    'official': {   # 기본(확정): 자체 지표 2개를 빼고 한은 정의 지표만 동일 비중
        '성장성': {'매출액증가율': 0.5, '총자산증가율': 0.5},
        '수익성': {'매출액영업이익률': 0.5, 'ROA': 0.5},
        '안정성': {'부채비율': 1 / 3, '차입금의존도': 1 / 3, '유동비율': 1 / 3},
    },
}
OTHER_AXES = {'고용': {'정규직비율': 1.0}, '급여': {'1인평균급여': 1.0}}


def axes(inner=DEFAULT_INNER):
    if inner not in INNER:
        raise ValueError(f'축 안 비중 이름은 {list(INNER)} 중 하나')
    return {**INNER[inner], **OTHER_AXES}


AXES = axes(DEFAULT_INNER)
LOWER = {'부채비율', '차입금의존도'}
METRICS = list(dict.fromkeys(k for name in INNER for ax in axes(name).values() for k in ax))   # 모든 안의 지표 (표시용 자체 지표 포함)

# 지표 정의 출처 (GPT가 한은 PDF에서 확인, 코드 번호는 「2024년 기업경영분석」 부록 지표 번호)
SOURCE = {
    '매출액증가율': '한은 506', '총자산증가율': '한은 501', '설비투자강도': '자체 (한은 지표 아님)',
    '매출액영업이익률': '한은 611', 'ROA': '한은 602 (평균 총자산)', '부채비율': '한은 707',
    '차입금의존도': '한은 710 (리스 제외)', '유동비율': '한은 702', '현금보유비율': '자체 (한은 704 현금비율과 다름)',
    '정규직비율': 'DART 직원현황으로 계산', '1인평균급여': 'DART 직원현황 공시값 그대로',
}

SECTION = [((1, 3), 'A'), ((5, 8), 'B'), ((10, 34), 'C'), ((35, 35), 'D'), ((36, 39), 'E'), ((41, 42), 'F'),
           ((45, 47), 'G'), ((49, 52), 'H'), ((55, 56), 'I'), ((58, 63), 'J'), ((64, 66), 'K'), ((68, 68), 'L'),
           ((70, 73), 'M'), ((74, 76), 'N'), ((84, 84), 'O'), ((85, 85), 'P'), ((86, 87), 'Q'), ((90, 91), 'R'),
           ((94, 96), 'S'), ((97, 98), 'T'), ((99, 99), 'U')]


def section(code2):
    try:
        v = int(code2)
    except (TypeError, ValueError):
        return None
    return next((s for (a, b), s in SECTION if a <= v <= b), None)


def read(db, sql):
    db = str(db)
    if db.endswith('.duckdb'):
        import duckdb
        con = duckdb.connect(db, read_only=True)
        try:
            return con.execute(sql).df()
        finally:
            con.close()
    con = sqlite3.connect(Path(db).resolve().as_uri() + '?mode=ro', uri=True)
    try:
        return pd.read_sql(sql, con)
    finally:
        con.close()


def num(s):
    """숫자로 바꾸고, 무한대는 결측으로 (D6: 오류 입력의 inf가 백분위 100점이 되던 문제)"""
    return pd.to_numeric(s, errors='coerce').replace([np.inf, -np.inf], np.nan)


def div(a, b):
    a, b = num(a), num(b)
    return (a / b.where(b > 0)).where(a.notna())


def growth(cur, prev):
    cur, prev = num(cur), num(prev)
    return (cur / prev.where(prev > 0) - 1).where(cur.notna())


def year_rows(df, year, col, table):
    d = df[num(df[col]) == year].copy()
    if d.corp_code.isna().any() or d.corp_code.duplicated().any():
        raise ValueError(f'{table}: {year}년 회사 키 누락 또는 중복')
    return d.set_index('corp_code')


def statuses(db, year, index):
    """fs_long의 항목별 추출 상태 (회사 × key). 같은 값연도는 가장 최근 보고서 기준."""
    st = read(db, "select corp_code, 보고서연도, key, 상태 from fs_long where fs_div = 'OFS' "
                  f"and 값연도 = {int(year)} and key in ('total_borrowings', 'ppe_disposal', 'st_fin_assets')")
    st = st.sort_values('보고서연도').drop_duplicates(['corp_code', 'key'], keep='last')
    return st.pivot(index='corp_code', columns='key', values='상태').reindex(index)


def zero_if_no_line(val, status, no_line, confirmed=None):
    """원문에 그 줄이 없음을 확인한 경우에만 0 (조윤호 v2.1). 나머지 빈 값은 '확인 안 됨'(결측).
    status == no_line 이면서 confirmed(회사코드 집합)가 None이면 상태 자체를 원문 확인으로 본다(총차입금: 전체 줄 자동 검사).
    confirmed가 주어지면 그 회사만 0."""
    val = num(val)
    ok = status.eq(no_line)
    if confirmed is not None:
        ok = ok & status.index.isin(list(confirmed))
    return val.where(val.notna() | ~ok, 0.0)


def load_confirmed(path=None, year=None):
    """원문확인_줄없음_v1.csv → {key: {corp_code,...}} (값연도 = year인 줄만). 열: corp_code,값연도,key,확인방법,확인자,확인일."""
    p = Path(path) if path else NO_LINE_CONFIRMED_PATH
    if not p.exists():
        return {}
    d = pd.read_csv(p, dtype={'corp_code': str})
    if d.empty:
        return {}
    d['corp_code'] = d.corp_code.str.zfill(8)
    if year is not None:
        d = d[pd.to_numeric(d['값연도'], errors='coerce') == year]     # 2024년 확인을 2025년에 쓰지 않음
    return {k: set(g.corp_code) for k, g in d.groupby('key')}


def indicators(db, year, confirmed_path=None):
    """별도(OFS) 기준, 직전 1년. 반환: I(점수 지표), S(보조 신호·표시값·경고), co(회사 정보)"""
    conf = load_confirmed(confirmed_path, year)
    fs = read(db, "select * from fs_wide where fs_div = 'OFS'")
    cur = year_rows(fs, year, '값연도', 'fs_wide')
    if cur.empty:
        raise ValueError(f'{year}년 별도 재무자료가 없습니다')
    prv = year_rows(fs, year - 1, '값연도', 'fs_wide').reindex(cur.index)
    pp = year_rows(fs, year - 2, '값연도', 'fs_wide').reindex(cur.index)
    emp = year_rows(read(db, 'select * from nf_employee'), year, '사업연도', 'nf_employee').reindex(cur.index)
    co = year_rows(read(db, 'select * from nf_company'), year, '사업연도', 'nf_company').reindex(cur.index)
    st = statuses(db, year, cur.index)
    stcol = lambda k: st[k] if k in st else pd.Series(np.nan, index=cur.index, dtype=object)
    warn = pd.Series('', index=cur.index, dtype=object)

    def add_warn(mask, text):
        warn[mask.fillna(False)] = (warn[mask.fillna(False)] + ' · ' + text).str.lstrip(' ·')

    I = pd.DataFrame(index=cur.index)
    rev, rev1 = num(cur.revenue), num(prv.revenue)
    assets, assets1 = num(cur.assets), num(prv.assets)
    I['매출액증가율'] = growth(rev, rev1)
    I['총자산증가율'] = growth(assets, assets1)
    capex = num(cur.capex)
    disp = zero_if_no_line(cur.ppe_disposal, stcol('ppe_disposal'), '계정없음', conf.get('ppe_disposal', set()))
    I['설비투자강도'] = div(capex - disp, rev)
    add_warn(capex.notna() & disp.isna(), '유형자산 처분 확인 안 됨 → 설비투자강도(표시용) 결측')
    I['매출액영업이익률'] = div(cur.op_income, rev)
    I['ROA'] = div(cur.net_income, (assets + assets1) / 2)
    eq, li = num(cur.equity), num(cur.liabilities)
    I['부채비율'] = div(li, eq)
    tb_raw, tb_st = num(cur.total_borrowings), stcol('total_borrowings')
    add_warn(tb_st.eq('차입금 줄 없음') & tb_raw.notna(), "총차입금 상태 '줄 없음'인데 금액 있음 → 금액 사용")
    tb = zero_if_no_line(tb_raw, tb_st, '차입금 줄 없음')
    # v6 검토 반영: '차입금 줄 없음'은 재무상태표 줄 이름만 본 결과라, 차입금이 '기타금융부채' 안에 묶이면 놓친다
    # (일동제약·리메드 2024). 그래서 현금흐름표에 그해·전년 차입·상환 흐름이 있으면 0으로 두지 않고 '확인 안 됨'.
    # 사람이 원문(주석)에서 차입금이 정말 없음을 확인해 목록에 적은 회사만 예외.
    if BORROW_CF_CHECK:
        parts = [num(d_[k]).abs() for d_ in (cur, prv) for k in ('borrow_in', 'borrow_out') if k in d_]
        has_flow = pd.concat(parts, axis=1).gt(0).any(axis=1) if parts else pd.Series(False, index=cur.index)
        if not parts:
            import warnings
            warnings.warn('DB에 현금흐름표 차입 흐름 열(borrow_in·borrow_out)이 없어 차입금 줄 없음을 재무상태표만으로 판정')
        doubt = tb_st.eq('차입금 줄 없음') & tb_raw.isna() & has_flow & ~cur.index.isin(list(conf.get('total_borrowings', set())))
        tb = tb.mask(doubt)
        add_warn(doubt, '재무상태표에 차입금 줄은 없지만 현금흐름표에 차입·상환이 있음 → 차입금의존도 확인 안 됨(기타금융부채에 들어 있을 수 있음)')
    I['차입금의존도'] = div(tb, assets)
    I['유동비율'] = div(cur.current_assets, cur.current_liab)
    cash = num(cur.cash)
    stf = zero_if_no_line(cur.st_fin_assets, stcol('st_fin_assets'), '계정없음', conf.get('st_fin_assets', set()))
    I['현금보유비율'] = div(cash + stf, assets)
    add_warn(cash.notna() & stf.isna(), '단기금융상품 확인 안 됨 → 현금보유비율(표시용) 결측')
    # 고용·급여: 불가능한 값은 점수에서 뺌 (D6)
    reg, tot, sal = num(emp.emp_regular), num(emp.emp_total), num(emp.salary_disclosed)
    bad_emp = (reg < 0) | (reg > tot)
    add_warn(bad_emp, '정규직 수가 전체 직원 수보다 많거나 음수 → 정규직비율 결측')
    I['정규직비율'] = div(reg, tot).where(~bad_emp.fillna(False))
    add_warn(sal < 0, '평균급여 음수 → 결측')
    I['1인평균급여'] = sal.where(~(sal < 0))

    S = pd.DataFrame(index=cur.index)
    op, ip = num(cur.op_income), num(cur.interest_paid)
    S['이자지급_대비_영업이익_배'] = interest_cover(op, ip)
    S['영업현금흐름'] = num(cur.ocf)
    S['영업이익'] = op
    S['신호_영업현금_영업이익_미달'] = ((num(cur.ocf) < op) & (op > 0)).where(num(cur.ocf).notna() & op.notna())
    S['신호_매출_큰변동'] = (I['매출액증가율'].abs() >= SALES_JUMP).where(I['매출액증가율'].notna())
    rcv_g = growth(cur.receivables, prv.receivables)
    S['신호_매출채권이_매출보다_빠름'] = ((rcv_g - I['매출액증가율']) >= 0.20).where(rcv_g.notna() & I['매출액증가율'].notna())
    S['상태_누적결손'] = (num(cur.retained_earnings) < 0).where(num(cur.retained_earnings).notna())
    S['상태_유동비율_100미만'] = (I['유동비율'] < 1).where(I['유동비율'].notna())
    S['상태_완전자본잠식'] = (eq <= 0).where(eq.notna())
    if 'capital_stock' in cur:
        capst, why = num(cur['capital_stock']), '부분잠식 확인 안 됨(자본금 값 없음)'
    else:
        capst, why = pd.Series(np.nan, index=cur.index), '부분잠식 확인 안 됨(DB에 자본금 열 없음 — 계정필터 v11 이상으로 만든 DB 필요)'
        import warnings
        warnings.warn('DB에 capital_stock(자본금) 열이 없어 부분잠식을 판정할 수 없음 — DART 계정필터 v11 이상으로 DB를 다시 만드세요')
    S['자본금'] = capst
    S['상태_부분자본잠식'] = np.where(eq.isna() | (eq <= 0), None,
                                np.where(capst.isna(), why, np.where(eq < capst, '부분잠식', '아님')))
    z = pd.concat([(interest_cover(d.op_income, d.interest_paid) < 1).astype(float)
                   .where(interest_cover(d.op_income, d.interest_paid).notna()) for d in (cur, prv, pp)], axis=1)
    # 한은 정의(이자비용)와 다른 현금 이자지급액 기준 → '대리' 신호, 팀 결정 보류 (D9)
    S['대리_현금이자지급기준_3년연속1미만'] = z.min(axis=1).where(z.notna().all(axis=1))
    S['평균근속'] = num(emp.tenure_disclosed)
    S['여성비율'] = div(emp.emp_female, emp.emp_total)
    S['직원수'] = tot
    S['매출액'] = rev
    S['자산총계'] = assets
    S['데이터경고'] = warn

    co = co.copy()
    co['induty_code'] = co.induty_code.astype('string').str.replace(r'\.0$', '', regex=True)
    co['ksic2'] = co.induty_code.str[:2]
    co['ksic_section'] = co.ksic2.map(section)
    return I, S, co


def interest_cover(op, paid):
    """보조 표시용 (의도된 ±inf는 여기서만 만듦). 이자지급 0: 흑자면 +inf, 적자면 -inf, 둘 다 0이면 판단 보류"""
    op, paid = num(op), num(paid)
    r = (op / paid.where(paid > 0)).where(op.notna())
    r[(paid == 0) & (op > 0)] = np.inf
    r[(paid == 0) & (op < 0)] = -np.inf
    return r


def percentile(s, lower=False):
    """업종 안 백분위 P = 100 × (r − 1) ÷ (n − 1) (조윤호 v2.1). r = 작은 값이 1인 순위(동점 평균), n = 값 있는 회사 수.
    낮을수록 좋은 지표는 값을 먼저 뒤집는다(x′ = −x). n ≤ 1이면 점수 없음."""
    s = num(s)
    x = -s if lower else s
    n = int(x.notna().sum())
    if n <= 1:
        return pd.Series(np.nan, index=s.index)
    return 100 * (x.rank(method='average') - 1) / (n - 1)


def rank_labels(s, lower=False, groups=None):
    """화면 표기 '상위 x%': x = (이 회사보다 좋은 회사 수) ÷ n × 100 (조윤호 v2.1의 (n − r) ÷ n과 같고, 동점은 같은 순위로).
    가장 좋은 값(동점 포함)은 '업종 1위', x가 1 미만이면 '상위 1% 미만', 값 있는 회사가 1곳 이하면 빈칸.
    groups: 회사별 비교집단(Series, 예: out['비교집단']). 주면 비교집단 안에서만 센다 — 화면에는 꼭 넣을 것."""
    s = num(s)
    if groups is not None:
        g = pd.Series(groups).reindex(s.index)
        ok = g.astype(str).str.startswith(('KSIC', '대분류'))
        parts = [rank_labels(s[g == k], lower) for k in g[ok].unique()]
        return pd.concat(parts).reindex(s.index).fillna('') if parts else pd.Series('', index=s.index)
    x = -s if lower else s
    n = int(x.notna().sum())
    if n <= 1:
        return pd.Series('', index=s.index)
    better = x.rank(method='min', ascending=False) - 1
    pct = better / n * 100

    def lab(v):
        if pd.isna(v):
            return ''
        if v == 0:
            return '업종 1위'
        return '상위 1% 미만' if v < 1 else f'상위 {v:.0f}%'
    return pct.map(lab).where(s.notna(), '')


def check_weights(w, allowed, name):
    """D5: 모르는 키·음수·무한·전부 0 거부"""
    w = pd.Series(w, dtype=float)
    if not set(w.index) <= set(allowed):
        raise ValueError(f'{name}: 모르는 항목 {sorted(set(w.index) - set(allowed))}')
    if not np.isfinite(w).all() or (w < 0).any() or w.sum() <= 0:
        raise ValueError(f'{name}: 비중은 0 이상 유한한 수, 합계는 0보다 커야 함 ({w.to_dict()})')
    return w


def peer_groups(co, eligible):
    n2 = co[eligible].ksic2.value_counts()
    ns = co[eligible].ksic_section.value_counts()
    label = pd.Series('비교회사부족', index=co.index, dtype=object)
    for cc in co.index[eligible]:
        k2, ks = co.at[cc, 'ksic2'], co.at[cc, 'ksic_section']
        if n2.get(k2, 0) >= MIN_PEER_DIV:
            label[cc] = f'KSIC{k2}'
        elif ns.get(ks, 0) >= MIN_PEER_ANY:
            label[cc] = f'대분류{ks}'
    return label


def total_score(A, W):
    """총점 = 점수가 있는 영역만으로 비중을 다시 나눈 가중평균 (본 계산과 flip_points가 같은 함수를 씀)"""
    W = pd.Series(W, dtype=float)
    A = A[list(W.index)]
    return (A * W).sum(axis=1, min_count=1) / A.notna().mul(W).sum(axis=1).replace(0, np.nan)


def score(I, S, co, area_w=DEFAULT_AREA_W, axis_w=DEFAULT_AXIS_W, inner=DEFAULT_INNER, commute_min=None):
    area_w = check_weights(area_w, DEFAULT_AREA_W, '영역 비중')
    axis_w = check_weights(axis_w, DEFAULT_AXIS_W, '재무 축 비중')
    AX = axes(inner)
    co = co.copy()
    fin = co.ksic_section.eq('K')
    eligible = co.ksic_section.notna() & ~fin
    co['비교집단'] = peer_groups(co, eligible)
    co.loc[fin, '비교집단'] = '금융업_제외'
    co.loc[co.ksic_section.isna(), '비교집단'] = '업종정보없음'
    co['비교집단_회사수'] = 0
    P = pd.DataFrame(np.nan, index=I.index, columns=METRICS)
    NV = pd.DataFrame(0, index=I.index, columns=METRICS)          # 지표별 실제 비교 회사 수 (GPT M1)
    for label in co.loc[eligible, '비교집단'].unique():
        if label == '비교회사부족':
            continue
        target = co.index[co['비교집단'] == label]
        pool = co.index[eligible & (co.ksic2 == label[4:] if label.startswith('KSIC') else co.ksic_section == label[3:])]
        co.loc[target, '비교집단_회사수'] = len(pool)
        for k in METRICS:
            P.loc[target, k] = percentile(I.loc[pool, k], k in LOWER).reindex(target)
            NV.loc[target, k] = int(I.loc[pool, k].notna().sum())

    out = pd.DataFrame(index=I.index)
    hold = pd.Series('', index=I.index, dtype=object)
    scored = co['비교집단'].str.startswith(('KSIC', '대분류'))
    for ax, ws in AX.items():
        w = pd.Series(ws)
        have = P[w.index].notna().mul(w).sum(axis=1)
        val = (P[w.index].mul(w)).sum(axis=1, min_count=1) / have.replace(0, np.nan)
        out[ax] = val.where(have >= MIN_SHARE * w.sum())
        out[f'{ax}_근거'] = P[w.index].notna().sum(axis=1).astype(str) + '/' + str(len(w))
        out[f'{ax}_유효비중'] = (have / w.sum()).round(2)
        h = scored & out[ax].isna()
        hold[h] = (hold[h] + ' · ' + f'{ax} 판단 보류(지표 비중 {MIN_SHARE:.0%} 미만)').str.lstrip(' ·')
    cap = S['상태_완전자본잠식'].eq(True)
    out.loc[cap, '안정성'] = np.nan
    act = axis_w[axis_w > 0]                       # 비중 0인 축은 필수가 아님 (D5)
    AXV = out[list(act.index)]
    held = AXV.isna().sum(axis=1)                  # 보류된 축 수 (조윤호 v2.1: 빼고 남은 축 평균, 2개 이상이면 미산출)
    biz = AXV.mul(act).sum(axis=1, min_count=1) / AXV.notna().mul(act).sum(axis=1).replace(0, np.nan)
    out['회사·사업'] = biz.where(held <= MAX_HELD_AXES)
    out['회사·사업_보류축수'] = held
    many = scored & (held > MAX_HELD_AXES)
    hold[many] = (hold[many] + ' · ' + f'축 {MAX_HELD_AXES + 1}개 이상 보류 → 회사·사업 미산출').str.lstrip(' ·')
    out.loc[cap, '회사·사업'] = np.nan
    out['성장성_수익성_참고'] = np.where(cap, '완전자본잠식: 성장성·수익성은 참고값', '')
    out['부분잠식'] = S['상태_부분자본잠식']
    out['출퇴근'] = np.nan if commute_min is None else commute_score(pd.Series(commute_min).reindex(out.index)).values
    out['총점'] = total_score(out, area_w)
    # 검토 반영: 비교회사부족·금융업·업종정보없음 회사는 출퇴근만으로 총점이 나오지 않게 (공시 영역이 하나도 없으면 총점 없음)
    out.loc[~scored | out[['회사·사업', '고용', '급여']].isna().all(axis=1), '총점'] = np.nan
    if not CAP_TOTAL:
        out.loc[cap, '총점'] = np.nan
    W = area_w[area_w > 0]
    A = out[list(W.index)]
    out['총점_반영영역'] = A.notna().apply(lambda r: '·'.join(r.index[r]), axis=1)
    out['총점_실제비중'] = A.notna().mul(W).apply(
        lambda r: ' '.join(f'{k}{100 * v / r.sum():.0f}%' for k, v in r.items() if v > 0) if r.sum() > 0 else '', axis=1)
    out['상태'] = np.select([fin, co.ksic_section.isna(), co['비교집단'].eq('비교회사부족'), cap],
                          ['금융업 제외', '업종 정보 없음', '같은 업종 비교 회사 부족',
                           '완전자본잠식(자본총계≤0) — 회사·사업' + ('' if CAP_TOTAL else '·총점') + ' 미산출'], '')
    out['보류·경고'] = (hold + ' · ' + S['데이터경고'].fillna('')).str.strip(' ·')
    out['재무지표_최소비교수'] = NV[[k for ax in INNER[inner].values() for k in ax]].replace(0, np.nan).min(axis=1)
    meta = co[['stock_name', 'induty_code', '비교집단', '비교집단_회사수']]
    return out.join(meta), P


def commute_score(minutes, t_max=90, t_ok=30):
    """Y4 통근: 편도 t분 → 0~100. 30/90분·선형은 팀 가정(근거판정_v1.md 9번). 사용자가 t_ok·t_max를 정하게 할 것"""
    m = num(pd.Series(minutes))
    return (100 * ((t_max - m) / (t_max - t_ok)).clip(0, 1)).where(m.notna())


def flip_points(out, a, b, area_w=DEFAULT_AREA_W, step=0.001):
    """두 회사 비교 (D1 수정): 한 영역의 명목 비중을 x로 바꾸고 나머지는 기존 비율 유지할 때
    두 회사의 '실제 총점'(각자 결측 영역 재배분 포함) 순서가 바뀌는 x를 찾는다."""
    W = check_weights(area_w, DEFAULT_AREA_W, '영역 비중')
    if '성장성_수익성_참고' in out and out.loc[[a, b], '성장성_수익성_참고'].astype(str).str.startswith('완전자본잠식').any():
        return [{'안내': '완전자본잠식 회사가 있어 총점 비교·뒤집히는 지점을 계산하지 않음 (영역별 값만 비교)'}]
    if '총점' in out and out.loc[[a, b], '총점'].isna().any():
        return [{'안내': '두 회사 중 총점이 없는 회사가 있어 비교할 수 없음 (비교 회사 부족·금융업 등 — 상태 열 확인)'}]
    two = out.loc[[a, b], list(W.index)]
    t = total_score(two, W)
    if t.isna().any():
        return [{'안내': '두 회사 중 총점이 없는 회사가 있어 비교할 수 없음'}]
    res = [{'지금_차이(앞−뒤)': round(float(t[a] - t[b]), 1)}]
    for d in W.index:
        others = W.drop(d)
        if others.sum() == 0 or two[d].isna().all():
            continue
        xs = np.arange(0, 1 + step / 2, step)
        diff = np.array([float(np.subtract(*total_score(two, pd.concat([others / others.sum() * (1 - x), pd.Series({d: x})])))
                         ) for x in xs])
        cur = W[d] / W.sum()
        def gap(x):
            return float(np.subtract(*total_score(two, pd.concat([others / others.sum() * (1 - x), pd.Series({d: x})]))))

        def bisect(lo, hi):              # v6: 격자 중간값(0.1%p 오차) 대신 이분법으로 정확히 (66.8 → 66.7)
            glo = gap(lo)
            for _ in range(50):
                mid = (lo + hi) / 2
                if np.sign(gap(mid)) == np.sign(glo):
                    lo, glo = mid, gap(mid)
                else:
                    hi = mid
            return (lo + hi) / 2
        flips = [bisect(float(xs[i]), float(xs[i + 1])) for i in range(len(xs) - 1)
                 if np.sign(diff[i]) != np.sign(diff[i + 1]) and diff[i] != 0]
        for x in flips:
            res.append({'영역': d, '지금_명목비중%': round(100 * float(cur), 1), '뒤집히는_명목비중%': round(100 * x, 1),
                        '방향': '올리면' if x > cur else '내리면'})
    return res


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', required=True)
    ap.add_argument('--year', type=int, default=2024)
    ap.add_argument('--out', default='점수_v6.csv')
    ap.add_argument('--inner', default=DEFAULT_INNER, choices=list(INNER), help='축 안 비중: official(기본·확정, 한은 지표 7개 동일 비중) / team(윤호 10/23 안, 철회·비교용) / equal(자체 지표 포함 동일 비중, 비교용)')
    ap.add_argument('--confirmed', default=None, help='원문에서 줄 없음을 확인한 목록 CSV (기본: 원문확인_줄없음_v1.csv)')
    ap.add_argument('--compare', nargs=2, metavar='CORP_CODE')
    a = ap.parse_args()
    I, S, co = indicators(a.db, a.year, a.confirmed)
    out, P = score(I, S, co, inner=a.inner)
    flips = flip_points(out, *a.compare) if a.compare else None     # v6: 반올림 전 점수로 (반올림하면 66.7 → 66.8)
    fcols = [c for c in out.columns if out[c].dtype.kind == 'f']
    out[fcols] = out[fcols].round(1)
    out.join(I.add_prefix('원값_')).join(S.add_prefix('보조_')).to_csv(a.out, encoding='utf-8-sig')
    print(f'{len(out)}곳 · 축 안 비중 {a.inner} · 상태 {out.상태.replace("", "점수 산출").value_counts().to_dict()}')
    print('보류·경고 있는 회사', int(out['보류·경고'].ne('').sum()))
    print('영역 점수 있는 회사', out[['성장성', '수익성', '안정성', '회사·사업', '고용', '급여', '총점']].notna().sum().to_dict())
    print('저장:', a.out)
    if a.compare:
        x, y = a.compare
        print(f'\n{out.at[x, "stock_name"]} vs {out.at[y, "stock_name"]}')
        for r in flips:
            print(' ', r)
