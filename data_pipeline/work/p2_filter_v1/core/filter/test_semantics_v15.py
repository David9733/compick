"""v15 adversarial semantic tests. All amounts/identities below are synthetic."""
import copy
import pytest
from account_filter import norm_name, to_num, parse_num, filter_statement, check_and_fix


def row(name, value, code='-표준계정코드 미사용-', sj='IS', **extra):
    return dict(account_nm=name, thstrm_amount=value, account_id=code, sj_div=sj, ord='1', **extra)


def run(rows):
    values, checks = filter_statement({'list': rows})
    return {r['key']: r for r in values if r['기간차'] == 0}, checks


@pytest.mark.parametrize('raw, expected', [
    ('Ｉ．　매 출 액', '매출액'), ('Ⅰ.\u200b매\ufeff출 액', '매출액'),
    ('매출액（주석 ５，６）', '매출액'), ('매출액', '매출액'),
])
def test_unicode_names(raw, expected):
    assert norm_name(raw) == expected


@pytest.mark.parametrize('raw, expected', [
    ('−５００', -500), ('（５００）', -500), ('△−500', -500),
    ('(−500)', -500), ('\u200b1\u00a0234\u202f567', 1234567),
    ('9,007,199,254,740,993', 9007199254740993), ('+500', 500),
    ('(+500)', None), ('△+500', None), ('--500', None),
    ('500원', None), ('nan', None), ('∞', None), ('−', None), ('1,2', None),
])
def test_unicode_numbers(raw, expected):
    assert to_num(raw) == expected


def test_wrapper_negative_is_not_multiplied_twice():
    value, trace = parse_num('(−500)')
    assert value == -500 and trace['negative_markers'] == 2
    assert parse_num('△+500')[1]['status'] == 'ambiguous_sign'


@pytest.mark.parametrize('raw, expected', [('500', -500), ('-500', 500)])
def test_verified_loss_label_basis(raw, expected):
    cur, _ = run([row('영업손실', raw, sign_basis='label', sign_basis_source='synthetic source note')])
    assert cur['op_income']['값'] == expected
    assert cur['op_income']['부호기준출처'] == 'synthetic source note'
    assert cur['op_income']['원값'] == raw


def test_positive_loss_equivalent_negative_profit_when_identity_supports():
    context = [row('매출액', '100'), row('매출원가', '0'), row('매출총이익', '100'), row('판매비및관리비', '600')]
    a, _ = run(context + [row('영업손실', '500')])
    b, _ = run(context + [row('영업이익', '-500')])
    assert a['op_income']['값'] == b['op_income']['값'] == -500
    assert a['op_income']['부호검증근거'] == '영업이익'


def test_unverified_loss_without_equation_quarantined():
    cur, _ = run([row('영업손실', '500')])
    assert cur['op_income']['값'] is None
    assert cur['op_income']['추출부분합'] == 500
    assert cur['op_income']['상태'] == '검토필요(부호기준 미확인)'


def test_basis_without_verification_source_is_not_trusted():
    cur, _ = run([row('영업손실', '500', sign_basis='label')])
    assert cur['op_income']['값'] is None


def test_profitloss_code_can_have_positive_loss_label():
    cur, _ = run([row('매출총이익', '700'), row('판매비및관리비', '200'),
                  row('영업손실', '500', 'dart_OperatingIncomeLoss')])
    assert cur['op_income']['값'] == 500


@pytest.mark.parametrize('label', ['영업이익(손실)', '영업손실(이익)', '영업손익'])
def test_combined_profit_loss_labels_keep_numeric_sign(label):
    cur, _ = run([row(label, '-500')])
    assert cur['op_income']['값'] == -500


def test_unrelated_oci_does_not_fill_net_income():
    cur, _ = run([row('기타포괄손실', '500'), row('총포괄손실', '999', 'ifrs-full_ProfitLoss'), row('당기순이익 중 비지배지분', '500', 'ifrs-full_ProfitLoss')])
    assert cur['net_income']['값'] is None


def test_duplicate_first_conflicts_quarantined():
    cur, _ = run([row('매출액', '100', 'ifrs-full_Revenue'), row('매출 액', '120', 'ifrs-full_Revenue')])
    assert cur['revenue']['값'] is None
    assert cur['revenue']['상태'] == '검토필요(동순위 후보 충돌)'
    assert cur['revenue']['원값'] == '100 / 120'


def test_duplicate_equal_first_is_single_value():
    cur, _ = run([row('매출액', '100'), row('매출 액', '100')])
    assert cur['revenue']['값'] == 100


def test_multiple_identity_flip_solutions_are_not_first_wins():
    def info(): return {'부호처리': '', '상태': '확보'}
    vals = {'net_income': (-500, info()), 'pretax_income': (500, info()), 'income_tax': (0, info())}
    checks = check_and_fix(vals)
    assert vals['net_income'][0] is None and vals['pretax_income'][0] is None
    assert any(result == '부호모호(격리)' for _, result, _ in checks)


def test_filter_does_not_modify_raw_response():
    original = {'list': [row(' 매 출 액 ', '１００')]}
    expected = copy.deepcopy(original)
    filter_statement(original)
    assert original == expected


def test_cash_disposal_loss_never_becomes_cash_proceeds():
    cur, _ = run([row('단기금융상품의 처분', '1000', sj='CF'),
                  row('단기금융상품처분손실', '50', sj='CF'),
                  row('단기금융상품처분이익', '70', sj='CF')])
    assert cur['st_fin_disp']['값'] == 1000
    assert '손실' not in cur['st_fin_disp']['원계정명']


def test_flip_preserves_other_valid_identity():
    cur, checks = run([row('매출액', '1000'), row('매출원가', '500'),
        row('매출총이익', '500'), row('판매비및관리비', '0'), row('영업이익', '-500')])
    assert cur['gross_profit']['값'] == 500
    assert cur['op_income']['값'] == 500
    assert any(c['결과'] == '부호보정' and c['부호를뒤집은항목'] == 'op_income' for c in checks)
