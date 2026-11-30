"""저축은행 점수 v0.2 (savings-yunho-v0.2, 점수산식 통합 최종본 PART 3, 승연 최종안 2026-10-29)를 중앙회 DB에 적재한다.

계산은 work/fsb_score_v0_2/bank_score_v0_2.py (FISIS 79개사, 설계서 2025 검산 79개사 재현). 여기서는 FISIS 은행 코드를
중앙회 corp_code로 바꿔(bank_mapping_v1, 79↔79 총자산 대조) 3NF 테이블로 넣는다. 계산으로 나오는 값(순위, 적자 여부,
대출금÷총자산, BIS 최저기준, 화면 문구)은 저장하지 않고 app_views_v1의 뷰가 만든다.

  bank_score_versions  rule_version -> note
  bank_score_items     component -> kind(scored|display_only|reg_margin), label, unit, higher_is_better, formula
  bank_score_areas     (rule_version, area) -> area_label, area_weight
  bank_score_weights   (rule_version, component) -> area                    점수 지표 9개. 배점 = 영역 비중 ÷ 영역 안 지표 수(뷰)
  bank_fisis_map       corp_code -> finance_cd (FISIS), match_method
  bank_scores          (corp_code, fiscal_year) -> rule_version, status, status_reason, score, 영역 점수 4개, total_assets_won, loan_won
  bank_score_components (corp_code, fiscal_year, component) -> value, percentile, missing_reason
결측은 NULL과 이유로 둔다(0이나 평균으로 채우지 않음).
"""
import sys
from pathlib import Path

WORK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORK / 'fsb_score_v0_2'))
import bank_score_v0_2 as bs  # noqa: E402
import bank_mapping_v1  # noqa: E402

DDL = [
    "CREATE TABLE bank_score_versions(rule_version VARCHAR PRIMARY KEY, note VARCHAR)",
    "CREATE TABLE bank_score_items(component VARCHAR PRIMARY KEY, kind VARCHAR NOT NULL CHECK (kind IN ('scored','display_only','reg_margin')), "
    "label VARCHAR NOT NULL, unit VARCHAR, higher_is_better BOOLEAN, formula VARCHAR)",
    "CREATE TABLE bank_score_areas(rule_version VARCHAR, area VARCHAR, area_label VARCHAR NOT NULL, area_weight DOUBLE NOT NULL, "
    "PRIMARY KEY(rule_version, area), FOREIGN KEY(rule_version) REFERENCES bank_score_versions(rule_version))",
    "CREATE TABLE bank_score_weights(rule_version VARCHAR, component VARCHAR, area VARCHAR NOT NULL, "
    "PRIMARY KEY(rule_version, component), FOREIGN KEY(component) REFERENCES bank_score_items(component), "
    "FOREIGN KEY(rule_version, area) REFERENCES bank_score_areas(rule_version, area))",
    "CREATE TABLE bank_fisis_map(corp_code VARCHAR PRIMARY KEY, finance_cd VARCHAR NOT NULL UNIQUE, match_method VARCHAR NOT NULL, "
    "FOREIGN KEY(corp_code) REFERENCES companies(corp_code))",
    "CREATE TABLE bank_scores(corp_code VARCHAR, fiscal_year INTEGER, rule_version VARCHAR NOT NULL, "
    "status VARCHAR NOT NULL CHECK (status IN ('scored','withheld','held')), status_reason VARCHAR, score DOUBLE, "
    "area_profitability DOUBLE, area_asset_quality DOUBLE, area_capital DOUBLE, area_liquidity DOUBLE, total_assets_won DOUBLE, loan_won DOUBLE, "
    "PRIMARY KEY(corp_code, fiscal_year), FOREIGN KEY(corp_code) REFERENCES companies(corp_code), "
    "FOREIGN KEY(rule_version) REFERENCES bank_score_versions(rule_version))",
    "CREATE TABLE bank_score_components(corp_code VARCHAR, fiscal_year INTEGER, component VARCHAR, value DOUBLE, percentile DOUBLE, "
    "missing_reason VARCHAR, PRIMARY KEY(corp_code, fiscal_year, component), "
    "FOREIGN KEY(corp_code, fiscal_year) REFERENCES bank_scores(corp_code, fiscal_year), "
    "FOREIGN KEY(component) REFERENCES bank_score_items(component))",
]
VERSION_NOTE = ('수익성15(ROA, 총자산경비율) 자산건전성40(순고정이하여신비율, 연체율, 대손비용률) 자본적정성30(BIS 여유폭, 단순자기자본비율) '
                '유동성15(유동성비율 4분기 평균, 자율 현금성). 같은 해 점수 대상 안 중간순위 백분위 × 배점. 대출금÷총자산 30% 미만은 비교 보류. '
                '1조원 집단 분리 안 함(팀 기본값).')


class BankScoreError(ValueError):
    pass


def rows(fisis_db, fsb3y_db, companies):
    """계산 결과 -> 테이블별 행 목록. companies: 중앙회 corp_code 집합. 매핑이 1:1이 아니면 거부한다."""
    mapping = bank_mapping_v1.build_mapping(str(fisis_db), str(fsb3y_db))
    to_fsb = bank_mapping_v1.verified_fisis_to_fsb(mapping)
    if len(to_fsb) != len(set(to_fsb.values())) or set(to_fsb.values()) != set(companies):
        raise BankScoreError(f'FISIS↔중앙회 매핑이 1:1이 아님: {len(to_fsb)}건, 빠진 중앙회 코드 {sorted(set(companies) - set(to_fsb.values()))[:5]}')
    method = {p['fisis_code']: p['match_method'] for p in mapping['pairs']}
    result = bs.compute_all(str(fisis_db), str(fsb3y_db))
    v = bs.RULE_VERSION
    items = ([(k, 'scored', lab, unit, hi, f) for k, (lab, hi, unit, f) in bs.INDICATORS.items()]
             + [(k, 'display_only', lab, unit, None, f) for k, (lab, unit, f) in bs.DISPLAY_ONLY.items()]
             + [(k, 'reg_margin', lab, unit, None, f) for k, (lab, unit, f) in bs.REG_MARGIN.items()])
    areas = [(v, a, lab, w) for a, (lab, w, _ks) in bs.AREAS.items()]
    wrows = [(v, k, a) for a, (_l, _w, ks) in bs.AREAS.items() for k in ks]
    scores, comps = [], []
    for r in result:
        cc = to_fsb[r['bank_code']]
        a = r['areas']
        scores.append((cc, r['fiscal_year'], v, r['status'], r['status_reason'] or None, r['score'], a['profitability'], a['asset_quality'],
                       a['capital'], a['liquidity'], r['total_assets'], r['loan']))
        for k in bs.INDICATORS:
            comps.append((cc, r['fiscal_year'], k, r['indicators'][k], r['percentiles'][k], r['indicator_reasons'][k]))
        for k in bs.DISPLAY_ONLY:
            val = r['display'][k]
            comps.append((cc, r['fiscal_year'], k, val, None, None if val is not None else '원자료 없음'))
        m = r['reg_margin']
        for k in bs.REG_MARGIN:
            val = m[k]
            why = m['ldr_reason'] if k == 'ldr_margin' else None
            comps.append((cc, r['fiscal_year'], k, val, None, None if val is not None else (why or '원자료 없음')))
    return {'bank_score_versions': [(v, VERSION_NOTE)], 'bank_score_items': items, 'bank_score_areas': areas,
            'bank_score_weights': wrows, 'bank_fisis_map': [(to_fsb[f], f, method.get(f, 'verified')) for f in sorted(to_fsb)],
            'bank_scores': scores, 'bank_score_components': comps}


ORDER = ('bank_score_versions', 'bank_score_items', 'bank_score_areas', 'bank_score_weights', 'bank_fisis_map', 'bank_scores', 'bank_score_components')


def load(con, data):
    for ddl in DDL:
        con.execute(ddl)
    for t in ORDER:
        if data[t]:
            con.executemany(f"INSERT INTO {t} VALUES ({','.join('?' * len(data[t][0]))})", data[t])
    # R6: 값 NULL ⇔ 이유가 있어야 한다(점수 지표·표시 지표·패널 모두)
    bad = con.execute('SELECT count(*) FROM bank_score_components WHERE (value IS NULL) <> (missing_reason IS NOT NULL)').fetchone()[0]
    if bad:
        raise BankScoreError(f'{bad} components break value/reason rule')
    bad = con.execute("SELECT count(*) FROM bank_scores WHERE (score IS NULL) <> (status <> 'scored') OR (status <> 'scored' AND status_reason IS NULL)").fetchone()[0]
    if bad:
        raise BankScoreError(f'{bad} scores break score/status rule')
