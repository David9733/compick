"""외부 검토 F1: 명시 제외·명시 0 오탐만 복구하고 불명확한 포함관계는 보류."""
import unittest

from account_filter import _debt_parts, filter_statement, norm_name


def row(name, amount, order, account_id="-표준계정코드 미사용-"):
    return dict(sj_div="BS", account_nm=name, thstrm_amount=amount,
                ord=str(order), account_id=account_id)


def current(rows):
    values, _ = filter_statement({"status": "000", "list": rows})
    return {r["key"]: r for r in values if r["기간차"] == 0}


class DebtExternalReview(unittest.TestCase):
    def test_explicit_bond_exclusion_is_not_a_bond_component(self):
        r = {"_n": norm_name("유동 금융기관 차입금 및 비유동 금융기관 차입금(사채 제외)의 유동성 대체 부분")}
        self.assertEqual(_debt_parts(r, {id(r): "유동"}), {("loan", "current")})

    def test_real_00108612_separate_loan_and_bond_rows_are_recovered(self):
        # 원문 00108612_2025_OFS의 BS 36·38·39·41·48·52·53행.
        data = current([
            row("유동부채", 316885179216, 36),
            row("단기차입금", 191942391668, 38),
            row("유동 사채 및 비유동 사채의 유동성 대체 부분", 25000000000, 39,
                "ifrs-full_CurrentBondsIssuedAndCurrentPortionOfNoncurrentBondsIssued"),
            row("유동 금융기관 차입금 및 비유동 금융기관 차입금(사채 제외)의 유동성 대체 부분", 43923040000, 41,
                "ifrs-full_CurrentLoansReceivedAndCurrentPortionOfNoncurrentLoansReceived"),
            row("비유동부채", 121831636620, 48),
            row("장기사채", 20000000000, 52, "ifrs-full_NoncurrentPortionOfNoncurrentBondsIssued"),
            row("장기차입금", 79709910000, 53, "ifrs-full_NoncurrentPortionOfNoncurrentLoansReceived"),
        ])
        self.assertEqual(data["current_ltd"]["값"], 68923040000)
        self.assertEqual(data["total_borrowings"]["값"], 360575341668)

    def test_real_00114765_plain_and_convertible_bond_remain_uncertain(self):
        # 두 표준 ID가 다르다는 사실만으로 별개 잔액임을 확정하지 않는다.
        data = current([
            row("유동부채", 249279832777, 34),
            row("사채", 10000000000, 35, "dart_CurrentPortionOfBonds"),
            row("전환사채", 1960000000, 36, "dart_CurrentPortionOfConvertibleBonds"),
            row("유동성장기차입금", 5349990656, 38, "ifrs-full_CurrentPortionOfLongtermBorrowings"),
        ])
        self.assertIsNone(data["current_ltd"]["값"])
        self.assertEqual(data["current_ltd"]["추출부분합"], 17309990656)
        self.assertIsNone(data["total_borrowings"]["값"])

    def test_real_00543107_explicit_zero_child_does_not_block_total(self):
        data = current([
            row("유동부채", 45653045708, 35),
            row("유동성신주인수권부사채", 0, 37),
            row("유동성전환사채", 16448213077, 38),
            row("유동 차입금(사채 포함)", 20862620010, 44),
            row("비유동부채", 13039797074, 47),
            row("전환사채, 총액", "0", 48, "dart_ConvertibleBonds"),
            row("장기차입금(사채 포함), 총액", 7699200000, 49, "dart_LongTermBorrowingsGross"),
        ])
        self.assertEqual(data["bonds"]["값"], 0)
        self.assertEqual(data["lt_borrowings"]["값"], 7699200000)
        self.assertEqual(data["total_borrowings"]["값"], 45010033087)

    def test_real_01357765_explicit_zero_child_does_not_block_total(self):
        data = current([
            row("유동부채", 13819427976, 31),
            row("유동성전환사채", 6516543388, 33),
            row("비유동차입금(사채 포함)의 유동성 대체 부분", 158430000, 38),
            row("비유동부채", 12349919205, 42),
            row("전환사채, 총액", "0", 43, "dart_ConvertibleBonds"),
            row("장기차입금(사채 포함), 총액", 10666350000, 44, "dart_LongTermBorrowingsGross"),
        ])
        self.assertEqual(data["total_borrowings"]["값"], 17341323388)

    def test_dash_child_remains_unknown(self):
        data = current([
            row("비유동부채", 1000, 1),
            row("장기차입금(사채 포함), 총액", 100, 2),
            row("전환사채, 총액", "-", 3),
        ])
        self.assertIsNone(data["bonds"]["값"])
        self.assertIsNone(data["total_borrowings"]["값"])
        self.assertEqual(data["total_borrowings"]["추출부분합"], 100)

    def test_nonzero_conflicting_component_remains_quarantined(self):
        data = current([
            row("비유동부채", 1000, 1),
            row("장기차입금(사채 포함), 총액", 100, 2),
            row("전환사채, 총액", 20, 3),
        ])
        self.assertIsNone(data["total_borrowings"]["값"])
        self.assertEqual(data["total_borrowings"]["추출부분합"], 120)


if __name__ == "__main__":
    unittest.main()
