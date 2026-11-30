"""필터 규칙 단위 테스트 — 아래 회사·금액은 모두 테스트용으로 지어낸 값(가상)"""
import pytest

from account_filter import filter_statement, norm_name, to_num


def row(sj, nm, amt, acc_id="-표준계정코드 미사용-", ord_=1, frm=None):
    return {"sj_div": sj, "account_nm": nm, "account_id": acc_id, "thstrm_amount": amt,
            "frmtrm_amount": frm, "bfefrmtrm_amount": None, "ord": str(ord_), "rcept_no": "TEST"}


def run(rows):
    vals, checks = filter_statement({"status": "000", "list": rows})
    cur = {v["key"]: v for v in vals if v["기간차"] == 0}
    return cur, [c for c in checks if c["기간차"] == 0]


# ---------- 이름 정리
@pytest.mark.parametrize("raw,clean", [
    ("Ⅰ. 매출액", "매출액"), ("1. 매출액", "매출액"), ("(1) 매출원가", "매출원가"),
    ("판매비와 관리비", "판매비와관리비"), ("장기차입금(사채 포함), 총액", "장기차입금(사채포함)총액"),
    ("매출채권（주석 5）", "매출채권"), ("Ⅱ. 1. 영업이익", "영업이익"),
])
def test_norm_name(raw, clean):
    assert norm_name(raw) == clean


@pytest.mark.parametrize("raw,num", [("1,234", 1234), ("-1,234", -1234), ("(1,234)", -1234),
                                     ("△1,234", -1234), ("", None), ("-", None), (None, None)])
def test_to_num(raw, num):
    assert to_num(raw) == num


# ---------- 같은 뜻 다른 이름
def test_synonyms_revenue_and_sga():
    cur, _ = run([row("IS", "영업수익", "1000"), row("IS", "판매비및관리비", "300")])
    assert cur["revenue"]["값"] == 1000 and cur["sga"]["값"] == 300


def test_sga_split_into_two_lines_is_summed():
    cur, _ = run([row("IS", "매출액", "1000"), row("IS", "판매비", "100"), row("IS", "관리비", "50")])
    assert cur["sga"]["값"] == 150 and cur["sga"]["상태"] == "확보(합산)"


# ---------- 위치로 유동/비유동 판단
def test_bare_borrowing_name_uses_position():
    cur, _ = run([
        row("BS", "유동부채", "500", "ifrs-full_CurrentLiabilities", 1),
        row("BS", "차입금", "200", ord_=2),
        row("BS", "비유동부채", "300", "ifrs-full_NoncurrentLiabilities", 3),
        row("BS", "차입금", "100", ord_=4),
    ])
    assert cur["st_borrowings"]["값"] == 200
    assert cur["lt_borrowings"]["값"] == 100
    assert cur["total_borrowings"]["값"] == 300


def test_combined_borrowing_line_counted_once():
    cur, _ = run([row("BS", "차입금및사채", "700"), row("BS", "리스부채", "50")])
    assert cur["total_borrowings"]["값"] == 700  # 리스 제외


# ---------- 소계 이중 계산 방지
def test_subtotal_not_double_counted():
    cur, _ = run([row("CF", "유형자산의 취득", "60"), row("CF", "기계장치의 취득", "40"),
                  row("CF", "건물의 취득", "20"), row("CF", "토지의 취득", "0")])
    assert cur["capex"]["값"] == 60  # 60 = 40+20 → 60은 소계로 보고 한 번만


# ---------- 부호
def test_cash_outflow_sign_unified():
    a, _ = run([row("CF", "배당금의 지급", "-500")])
    b, _ = run([row("CF", "배당금지급", "500")])
    assert a["dividends_paid"]["값"] == b["dividends_paid"]["값"] == 500


def test_net_decrease_is_not_counted_as_inflow():
    cur, _ = run([row("CF", "단기차입금의 증가", "-300"), row("CF", "사채의 발행", "100")])
    assert cur["borrow_in"]["값"] == 100 and "합산에서 제외" in cur["borrow_in"]["부호처리"]


def test_asset_increase_negative_is_outflow():
    cur, _ = run([row("CF", "단기금융상품의 증가", "-200")])
    assert cur["st_fin_acq"]["값"] == 200


# ---------- 독립 검수에서 나온 실제 누락 패턴 (금액은 가상)
def test_reviewer_borrowing_cases():
    cur, _ = run([
        row("BS", "유동부채", "0", "ifrs-full_CurrentLiabilities", 1),
        row("BS", "단기차입금 및 유동성장기차입금", "840",
            "ifrs-full_CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings", 2),
        row("BS", "단기차입금1", "5", ord_=3),
        row("BS", "유동성 회사채", "36", ord_=4),
        row("BS", "비유동부채", "0", "ifrs-full_NoncurrentLiabilities", 5),
        row("BS", "비유동차입금(사채 포함)의 비유동성 부분", "330", "ifrs-full_LongtermBorrowings", 6),
        row("BS", "전환사채.", "95", ord_=7),
        row("BS", "교환사채, 순액", "51", "dart_ExchangeableBondsNet", 8),
        row("BS", "비유동 리스부채", "9", ord_=9),
    ])
    # 840 통합차입금과 5 세부차입금, 사채포함330과 사채95/51은 포함관계가
    # 의심되지만 구성합이 일치하지 않아 독립계정인지 구분할 근거가 없다.
    # 이전처럼 전체를 더한1357을 확정하지 않고 추출부분합만 보존한다.
    assert cur["total_borrowings"]["값"] is None
    assert cur["total_borrowings"]["추출부분합"] == 840 + 5 + 36 + 330 + 95 + 51
    assert cur["total_borrowings"]["상태"] == "부분확보(차입금 미확인)"
    assert any("검토필요" in cur[k]["상태"] for k in ("lt_borrowings", "bonds", "combined_borrowings"))
    assert cur["lease_liab"]["값"] == 9  # 리스는 총차입금 원금에 섞지 않음


def test_code_mislabel_rejected_by_name():
    cur, _ = run([row("IS", "영업수익", "1000"), row("IS", "영업비용", "900", "ifrs-full_CostOfSales"),
                  row("BS", "기타수취채권", "50", "ifrs-full_TradeAndOtherCurrentReceivables")])
    assert cur["cogs"]["값"] is None and cur["receivables"]["값"] is None


def test_bond_issue_cost_not_inflow():
    cur, _ = run([row("CF", "사채의 발행", "1000"), row("CF", "사채발행비 지급", "-10")])
    assert cur["borrow_in"]["값"] == 1000


def test_defined_benefit_asset_is_negative_liability():
    cur, _ = run([row("BS", "순확정급여자산", "80"), row("BS", "순확정급여부채", "0")])
    assert cur["net_db_liab"]["값"] == -80


def test_label_alone_does_not_flip_sign():
    # '법인세수익(비용)'이라도 금액이 비용 기준이면 그대로 (실제 표본 3개사에서 확인한 패턴)
    cur, chk = run([row("IS", "법인세비용차감전순이익", "1000"), row("IS", "법인세수익(비용)", "200"),
                    row("IS", "당기순이익", "800")])
    assert cur["income_tax"]["값"] == 200
    assert ("순이익", "일치") in {(c["검산"], c["결과"]) for c in chk}


def test_arithmetic_fixes_inverted_tax_sign():
    # 이름은 '법인세비용'인데 금액 부호가 뒤집힌 경우 (실제 표본 5건에서 확인한 패턴)
    cur, chk = run([row("IS", "법인세비용차감전순이익", "100"), row("IS", "법인세비용", "200"),
                    row("IS", "당기순이익", "300")])
    assert cur["income_tax"]["값"] == -200
    assert any(c["결과"] == "부호보정" for c in chk)


# ---------- 결측은 비우고 이유를 남김
def test_missing_is_blank_with_reason():
    cur, _ = run([row("IS", "영업수익", "1000"), row("IS", "영업비용", "900")])
    assert cur["cogs"]["값"] is None and cur["cogs"]["상태"] == "해당없음(영업비용 방식)"
    assert cur["inventories"]["값"] is None and cur["inventories"]["상태"] == "계정없음"


# ---------- v3: 코덱스 노트북 방식 합침 + 남은 결측 정리 (금액은 가상)
def test_sce_uses_total_column_only():
    cur, _ = run([
        {**row("SCE", "배당금지급", "-80"), "account_detail": "별도재무제표 [member]"},
        {**row("SCE", "배당금지급", "-80"), "account_detail": "자본 [구성요소]|이익잉여금 [구성요소]"},
        {**row("SCE", "자기주식의 취득", "-30"), "account_detail": "별도재무제표 [member]"},
    ])
    assert cur["sce_dividends"]["값"] == -80      # 구성요소 열까지 더하면 -160
    assert cur["sce_treasury"]["값"] == -30


def test_sce_without_total_column_stays_blank():
    cur, _ = run([{**row("SCE", "배당금지급", "-80"), "account_detail": "자본 [구성요소]|이익잉여금 [구성요소]"}])
    assert cur["sce_dividends"]["값"] is None


def test_no_revenue_lines_is_not_applicable():
    cur, _ = run([row("IS", "영업비용", "40"), row("IS", "영업이익(손실)", "-38"), row("IS", "금융수익", "192")])
    assert cur["revenue"]["상태"] == "해당없음(매출 공시 없음)"


def test_blank_borrowing_amount_status():
    cur, _ = run([row("BS", "단기차입금", "", "ifrs-full_ShorttermBorrowings")])
    assert cur["total_borrowings"]["값"] is None
    assert cur["total_borrowings"]["상태"] == "금액 공란(0 가능성)"


def test_codex_payables_id():
    cur, _ = run([row("BS", "유동매입채무", "70", "ifrs-full_CurrentTradePayables")])
    assert cur["payables"]["값"] == 70


def test_sce_dividend_mixed_signs_unified():
    cur, _ = run([
        {**row("SCE", "중간배당", "50"), "account_detail": "별도재무제표 [member]"},
        {**row("SCE", "연차배당", "-80"), "account_detail": "별도재무제표 [member]"},
        {**row("SCE", "신종자본증권의 배당", "-10"), "account_detail": "별도재무제표 [member]"},
    ])
    assert cur["sce_dividends"]["값"] == -130
