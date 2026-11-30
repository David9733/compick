"""Apply individually checked DART workforce evidence to screen and PDF inputs."""
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[1]  # 앱 루트 (backend/ 한 단계 위)

def reviews():
    result={}
    for path in (ROOT/'report_inputs/workforce').glob('*.json'):
        result.update(json.loads(path.read_text(encoding='utf-8')))
    return result

def enrich_report(d,r):
    review=reviews().get(r['card'].get('corp_code'))
    if not review:return d
    sid='DART_WORKFORCE_REVIEW'
    source={'id':sid,'label':f"DART {review['fiscal_year']}년 사업보고서, 임원 및 직원 등의 현황 원문",'url':review['source_url']}
    d['sources']=[s for s in d['sources'] if s['id']!=sid]+[source]
    hi=d.setdefault('hiring',{})
    hi['note']=' '.join(review['staff_basis'])+(' 채용 공고 및 전형 관련 원문은 수집하지 않았습니다.' if not hi.get('years') else '')
    if hi.get('years'):hi['note']+=' 이번 집계 주석 검증은 2025년 기준이며, 과거 연도 집계 기준은 각 연도 원문 확인이 필요합니다.'
    hi['s']=list(dict.fromkeys(hi.get('s',[])+[sid])) if hi.get('years') else [sid]
    for bullet in hi.get('bullets',[]):
        if any(word in bullet['t'] for word in ('직원 수','평균급여','평균 급여')):bullet['s']=[sid]
    old=(d.get('culture') or {}).get('bullets',[])
    retained=[b for b in old if not any(w in b['t'] for w in ('육아휴직','유연근무','시차출퇴근','선택근무','원격근무','재택'))]
    additions=[{'t':f"{review['fiscal_year']}년 공시의 {m['label']}는 {m['value']:,}{m['unit']}입니다.",'s':[sid]} for m in review['culture_metrics']]
    if not additions:additions=[{'t':'열람한 2025년 직원 현황 본문에는 육아지원 및 유연근무 사용 현황표가 확인되지 않았습니다.','s':[sid]}]
    note='사업보고서에 기재된 제도 사용 현황이며 실제 조직 분위기를 판단하는 자료는 아닙니다. 원문의 대시는 0명으로 환산하지 않습니다.'
    if review.get('caution'):note+=' '+review['caution']
    d['culture']={'bullets':retained+additions,'note':note}
    d['workforce_review']={'status':review['status'],'checked_at':review['reviewed_at'],'receipt':review['receipt'],'source_sha256':review['source_sha256']}
    return d
