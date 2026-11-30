"""Pure employee-source validation. No company-specific overrides or DB writes.

Recover only directly disclosed totals. Formula results are validation evidence,
never replacement salary observations.
"""
import math
import re


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def primary_binding_ok(record):
    receipt = record.get("api_rcept_no_v15")
    year = record.get("사업연도")
    return bool(record.get("employee_provenance_validation_v15") == "metadata_checked"
        and not record.get("employee_provenance_issues_v15")
        and receipt and receipt == record.get("salary_doc_receipt_v17")
        and receipt == record.get("원문_rcept_no_v15")
        and record.get("corp_code") == record.get("salary_doc_corp_code_v17")
        and str(record.get("salary_doc_base_date_v17")) == f"{year}-12-31"
        and record.get("salary_doc_sha256_v17") == record.get("원문_sha256_v15")
        and re.fullmatch(r"[0-9a-f]{64}", record.get("salary_doc_sha256_v17") or "")
        and record.get("employee_doc_company_total_validation_v17") in ("unique_total", "identical_multiple_totals"))


def recover_document_headcount(record):
    """Use a verified same-receipt company total when API detail is incomplete."""
    result = dict(record)
    total = record.get("원문_직원수")
    partial = record.get("emp_total_부분합")
    receipt = record.get("api_rcept_no_v15")
    if not primary_binding_ok(record):
        return result
    if (record.get("원문_집계대조_v17") == "complete_API_document_total_conflict"
            and finite(record.get("emp_total")) and finite(total)
            and abs(record["emp_total"] - total) >= 0.5):
        result["emp_total_original_v18"] = record["emp_total"]
        result["emp_total"] = None
        result["emp_total_상태"] = "격리(동일공시 API 세부합과 원문 회사합계 충돌)"
        result["emp_total_근거"] = "직원수 공시 내부충돌: 원값 별도 보존, 대체 없음"
        result["emp_total_recovery_v18"] = "quarantined_complete_API_document_total_conflict"
        return result
    accepted = (
        record.get("emp_total") is None
        and record.get("원문_집계대조_v17") == "direct_document_total_API_detail_incomplete"
        and record.get("employee_provenance_validation_v15") == "metadata_checked"
        and not record.get("employee_provenance_issues_v15")
        and record.get("employee_doc_company_total_validation_v17")
        in ("unique_total", "identical_multiple_totals")
        and receipt and receipt == record.get("원문_rcept_no_v15")
        and record.get("원문_sha256_v15")
        and finite(total) and total >= 0 and float(total).is_integer()
        and finite(partial) and 0 <= partial <= total
    )
    if accepted:
        result["emp_total_original_v18"] = None
        result["emp_total"] = int(total)
        result["emp_total_상태"] = "확보"
        result["emp_total_근거"] = "동일접수 원문 회사합계 직접공시(API 내역 공란 유지)"
        result["emp_total_recovery_v18"] = "direct_primary_company_total_not_imputed"
    return result


def explicit_salary_formula(record):
    """Recognize synonymous salary notes with explicit current headcount.

    Mean monthly/annual headcount and annual sums of monthly averages must not be
    compared with year-end headcount. Unknown denominators remain unverified.
    """
    note = re.sub(r"\s+", "", record.get("salary_doc_footnotes_v17") or "")
    result = {"salary_formula_validation_v18": "no_explicit_current_headcount_formula"}
    receipt = record.get("api_rcept_no_v15")
    year = record.get("사업연도")
    if not primary_binding_ok(record):
        result["salary_formula_validation_v18"] = "source_identity_or_yearend_period_unverified"
        return result
    average = r"1인(?:당)?평균(?:급여|지급|보수)(?:액)?"
    payroll = r"(?:(?:연간|당기|누적|연간보수)(?:급여|보수)?총액|보수총액|급여총액)"
    headcount = r"(?:직원수|인원수|재직인원|근무인원|인원)"
    divide = r"(?:나눈|나누|나눠|제한)"
    match = re.search(average + r".{0,60}?" + payroll + r".{0,160}?" + headcount + r".{0,35}?" + divide, note)
    if not match:
        return result
    formula = match.group(0)
    if re.search(r"(?:월별|매월)평균급여액.{0,160}(?:의합|합으로|합계|합산)", note):
        result["salary_formula_validation_v18"] = "annual_sum_of_monthly_means_not_yearend_quotient"
        return result
    denominator = re.split(payroll, formula, maxsplit=1)[-1]
    if re.search(r"(?:월평균|연평균|평균(?:직원|인원|재직|근무)|기간가중|매월급여지급인원의평균)", denominator):
        result["salary_formula_validation_v18"] = "average_headcount_not_yearend_quotient"
        return result
    if re.search(r"(?:분기|반기|[369]월말)", denominator):
        result["salary_formula_validation_v18"] = "nonannual_headcount_period_not_yearend_quotient"
        return result
    current = re.search(r"(?:기준일|기말|연말|현재|작성기준일)", formula)
    current_declaration = re.search(r"(?:총)?직원수.{0,45}(?:기준현재재직자|기준일현재|현재재직)", note)
    if not (current or current_declaration):
        return result
    result["salary_formula_note_v18"] = match.group(0)
    count, payroll_total, average_value, unit = (
        record.get(k) for k in ("salary_doc_headcount_v17", "salary_doc_annual_payroll_krw_v17",
                               "salary_doc_average_krw_v17", "salary_doc_unit_multiplier_v17")
    )
    # Typed JSON still represents the unit multiplier as an identifier string.
    try:
        unit = float(unit)
    except (TypeError, ValueError):
        unit = None
    if not all(finite(x) for x in (count, payroll_total, average_value, unit)) or count <= 0 or unit <= 0:
        result["salary_formula_validation_v18"] = "explicit_formula_inputs_unavailable"
        return result
    quotient = payroll_total / count
    tolerance = unit * (1 + 1 / count)
    result.update(salary_formula_expected_v18=quotient, salary_formula_tolerance_v18=tolerance,
                  salary_formula_validation_v18="conflict" if abs(quotient-average_value) > tolerance
                  else "within_display_unit_rounding")
    return result


def apply_recovery(record):
    result = recover_document_headcount(record)
    check = explicit_salary_formula(record)
    result.update(check)
    if check["salary_formula_validation_v18"] == "conflict":
        result["salary_disclosed_original_formula_v18"] = record.get("salary_disclosed")
        result["salary_disclosed"] = None
        result["salary_상태"] = "격리(명시된 당기급여/현재재직인원 계산식과 공시평균 충돌)"
        result["salary_annual_admissible_v17"] = False
        result["salary_replacement_performed_v18"] = False
    return result
