"""Read-only primary-CF proof. Does not fill a missing observed cash-payment fact.

A zero add-back requires an explicit all-interest financing-classification policy
bound to the same separate-financial-statement notes, plus a complete exact CF
identity. Arithmetic alone is only a candidate and NEVER verifies F4. The
unreported raw cash-interest field stays None.
"""
from pathlib import Path
import hashlib, html, json, re
from decimal import Decimal, InvalidOperation

TOTALS={f'ifrs-full_CashFlowsFromUsedIn{x}Activities':x.lower() for x in ['Operating','Investing','Financing']}
OP='ifrs-full_CashFlowsFromUsedInOperatingActivities'
PAID='ifrs-full_InterestPaidClassifiedAsOperatingActivities'
PERIODS=('thstrm_amount','frmtrm_amount','bfefrmtrm_amount')


def text(s):
    return html.unescape(re.sub('<[^>]+>','',s)).strip()


def number(s):
    s=s.replace(',','').replace('−','-').strip()
    if not s or s in ('-','—','–'):return None
    if s.startswith('(') and s.endswith(')'):s='-'+s[1:-1]
    try:v=Decimal(s)
    except InvalidOperation:return None
    return int(v) if v.is_finite() and v==v.to_integral_value() else None


def rows(table):
    result=[]
    for tr in re.findall(r'<TR\b[\s\S]*?</TR>',table):
        cells=[]
        for m in re.finditer(r'<(TD|TH|TE)\b([^>]*)>([\s\S]*?)</\1>',tr):
            cells.append({'text':text(m[3]),'attrs':dict(re.findall(r'(\w+)="([^"]*)"',m[2]))})
        if cells:result.append(cells)
    return result


def extract_OFS_interest_policy(source):
    titles=list(re.finditer(r'<TITLE\b[^>]*>[\s\S]*?</TITLE>',source))
    ofs_notes=[]
    for no,title in enumerate(titles):
        if 'AASSOCNOTE="D-0-3-5-0"' not in title[0]:continue
        boundary=next((t.start() for t in titles[no+1:] if re.search(r'AASSOCNOTE="D-0-3-[0-9]+-0"',t[0])),len(source))
        ofs_notes.append(source[title.end():boundary])
    policy_quotes=[];operating_policy=[]
    if len(ofs_notes)==1:
        for _,paragraph in re.findall(r'<(P|TD)\b[^>]*>([\s\S]*?)</\1>',ofs_notes[0]):
            plain=text(paragraph);normalized=re.sub(r'\s+','',plain)
            if re.search(r'(?<![가-힣A-Za-z0-9])(?:당사|회사)는이자의지급을재무활동현금흐름으로분류하고있습니다[.]?',normalized):
                if re.search(r'다만|예외|제외|일부|종전|전기까지|당기부터',normalized):operating_policy.append('Qualified or time-limited financing policy: '+plain)
                else:policy_quotes.append(plain)
            if re.search(r'(?:이자[^.]{0,20}지급|지급[^.]{0,10}이자)[^.]{0,40}영업활동[^.]{0,30}(?:분류|포함)',normalized):operating_policy.append(plain)
            # A separate paragraph may change the applicability of a policy
            # stated elsewhere. Read only this same-company annual OFS scope.
            paid_topic=bool(re.search(r'이자[^.]{0,20}지급|지급[^.]{0,10}이자',normalized))
            current_or_past=bool(re.search(r'당기부터|당기에는|당기에|올해부터|금년부터|보고기간부터|전기까지|종전에는|전기에는|이전에는',normalized))
            classification_change=('분류' in normalized and ('변경' in normalized or bool(re.search(r'(?:전기에는|종전에는|이전에는).{0,35}영업',normalized))))
            # Future unapplied standards are not evidence of a current change.
            future_only=bool(re.search(r'미적용|적용하지않|향후|예정|조기적용하지|2027년',normalized)) and not current_or_past
            if paid_topic and current_or_past and classification_change and not future_only:
                operating_policy.append('Current/prior classification applicability changed: '+plain)
    return {'explicit_OFS_financing_interest_policy':list(dict.fromkeys(policy_quotes)), 'conflicting_OFS_operating_interest_policy':list(dict.fromkeys(operating_policy)), 'OFS_note_scope_count':len(ofs_notes)}


def prove(path, fs, corp_code, fiscal_year):
    path=Path(path);raw=path.read_bytes();source=__import__('textdec').dec(raw)
    result={'corp_code':corp_code,'fiscal_year':fiscal_year,'primary_file':str(path),'primary_sha256':hashlib.sha256(raw).hexdigest(),'periods':{},'status':'unverified'}
    def fail(reason):result['reason']=reason;return result
    if not re.search(r'<COMPANY-NAME\b[^>]*AREGCIK="'+re.escape(corp_code)+'"',source):return fail('primary_company_mismatch')
    if '<DOCUMENT-NAME ACODE="11011">' not in source:return fail('not_annual_report')
    records=fs.get('list',[])
    if not records:return fail('financial_api_unavailable')
    receipts={r.get('rcept_no') for r in records}; years={r.get('bsns_year') for r in records};codes={r.get('corp_code') for r in records}
    if len(receipts)!=1 or path.parent.name not in receipts or years!={str(fiscal_year)} or codes!={corp_code} or {r.get('currency') for r in records}!={'KRW'} or {r.get('reprt_code') for r in records}!={'11011'}:return fail('primary_api_metadata_mismatch')
    result['receipt']=next(iter(receipts)); result['source_url']='https://dart.fss.or.kr/dsaf001/main.do?rcpNo='+result['receipt']
    candidates=[]
    for ti,m in enumerate(re.finditer(r'<TABLE\b[\s\S]*?</TABLE>',source)):
        table=m.group(); rr=rows(table)
        op=[r for r in rr if len(r)==4 and r[1]['attrs'].get('ACODE')==OP]
        if not op:continue
        if any('SeparateMember' not in c['attrs'].get('ACONTEXT','') for c in op[0][1:]):continue
        prev=source[max(0,m.start()-3000):m.start()]
        unit_matches=re.findall(r'\(단위\s*:\s*([^)]*)\)',text(prev))
        if not unit_matches or unit_matches[-1].strip()!='원':continue
        if not all(f'{y}.01.01' in text(prev) and f'{y}.12.31' in text(prev) for y in range(fiscal_year-2,fiscal_year+1)):continue
        if not all(any(len(r)==4 and r[1]['attrs'].get('ACODE')==aid for r in rr) for aid in TOTALS):continue
        candidates.append((ti,rr))
    if len(candidates)!=1:return fail('ambiguous_or_missing_exact_OFS_full_CF_table')
    ti,rr=candidates[0];result.update(table_index=ti,unit='KRW',fs_div='OFS')
    primary_totals=[r for r in rr if len(r)==4 and r[1]['attrs'].get('ACODE')==OP]
    if len(primary_totals)!=1:return fail('duplicate_operating_totals')
    total_row=primary_totals[0]
    if {c['attrs'].get('ACODE') for c in total_row[1:]}!={OP}:return fail('operating_total_period_concept_mismatch')
    for j,primary_cell in enumerate(total_row[1:]):
        expected=['C','P','BP'][j]+'FY'+str(fiscal_year-j)+'dFY_ifrs-full_ConsolidatedAndSeparateFinancialStatementsAxis_ifrs-full_SeparateMember'
        if primary_cell['attrs'].get('ADECIMAL')!='0' or 'ANEGATED' in primary_cell['attrs']:return fail('unsupported_numeric_sign_or_scale_attributes')
        if primary_cell['attrs'].get('ACONTEXT')!=expected or number(primary_cell['text']) is None:return fail('operating_total_cell_metadata_mismatch')
    apiop=[r for r in records if r.get('sj_div')=='CF' and r.get('account_id')==OP]
    if len(apiop)!=1:return fail('primary_operating_total_API_unavailable_or_ambiguous')
    total_differences=[]
    for j,period in enumerate(PERIODS):
        actual=number(total_row[j+1]['text']);api_value=number(apiop[0].get(period,''))
        if api_value is not None and actual!=api_value:total_differences.append({'fiscal_year':fiscal_year-j,'period_column':period,'primary_amount_KRW':actual,'api_amount_KRW':api_value,'source_context':total_row[j+1]['attrs'].get('ACONTEXT')})
    if total_differences:
        result['conflicting_periods']=[str(x['fiscal_year']) for x in total_differences]
        result['operating_total_conflicts']=total_differences
        return fail('primary_api_operating_total_conflict')

    # A CF identity alone cannot prove an aggregate excludes cash interest.
    # Bind an affirmative all-interest classification policy to OFS notes only.
    policy=extract_OFS_interest_policy(source)
    result.update(policy)
    policy_quotes=policy['explicit_OFS_financing_interest_policy']
    operating_policy=policy['conflicting_OFS_operating_interest_policy']
    starts=[i for i,r in enumerate(rr) if len(r)==4 and r[1]['attrs'].get('ACODE')==OP]
    if len(starts)!=1:return fail('duplicate_operating_totals')
    start=starts[0];end=next((i for i in range(start+1,len(rr)) if len(rr[i])==4 and rr[i][1]['attrs'].get('ACODE') in TOTALS),None)
    if end is None:return fail('operating_section_not_closed_by_other_activity')
    body=rr[start+1:end]
    if any(len(r)!=4 for r in body):return fail('unknown_operating_table_row_shape')
    # Exact fiscal contexts on every numeric fact, including blank disclosed cells.
    for r in [rr[start]]+body:
        if len({z['attrs'].get('ACODE') for z in r[1:]})!=1:return fail('row_concepts_differ_across_periods')
        for j,c in enumerate(r[1:]):
            if c['text'] and (c['attrs'].get('ADECIMAL')!='0' or 'ANEGATED' in c['attrs']):return fail('unsupported_numeric_sign_or_scale_attributes')
            context=c['attrs'].get('ACONTEXT','')
            if not context and c['text']=='' and len({z['attrs'].get('ACODE') for z in r[1:]})==1:continue
            expected=['C','P','BP'][j]+'FY'+str(fiscal_year-j)+'dFY_ifrs-full_ConsolidatedAndSeparateFinancialStatementsAxis_ifrs-full_SeparateMember'
            if context!=expected:return fail('operating_context_period_or_scope_mismatch')
    def aid(r):return r[1]['attrs'].get('ACODE','')
    def name(r):return re.sub(r'\s|[ⅠⅡⅢIVX().0-9]','',r[0]['text'])
    generated=[r for r in body if any(t in name(r) for t in ['영업에서창출','영업활동으로부터창출'])]
    if len(generated)>1:return fail('multiple_generated_cash_subtotals')
    # Explicit indentation in the source's English label is the hierarchy proof.
    def level(r):
        en=r[0]['attrs'].get('ENG','')
        return len(en)-len(en.lstrip('\u3000')) if en else None
    if any(level(r) is None or level(r)<1 for r in body):return fail('missing_source_row_hierarchy')
    selected=[]
    if generated:selected+=generated
    else:
        for r in body:
            a=aid(r);n=name(r)
            if a=='ifrs-full_ProfitLoss' or a in ['ifrs-full_AdjustmentsForReconcileProfitLoss','dart_AdjustmentsForAssetsLiabilitiesOfOperatingActivities'] or (a.endswith('_CashFlowsFromUsedInOperatingActivities') and ('비현금항목의조정' in n or '손익조정항목' in n)):
                selected.append(r)
        if not any(aid(r)=='ifrs-full_ProfitLoss' for r in selected):return fail('profit_or_generated_subtotal_absent')
    for r in body:
        a=aid(r);n=name(r)
        if 'ClassifiedAsOperatingActivities' in a or (a.startswith('entity') and a.endswith('_CashFlowsFromUsedInOperatingActivities') and ('배당금의수취' in n or '배당금수취' in n)):
            if r not in selected:selected.append(r)
    # Every top-level sibling must be represented; two unknown amounts that
    # cancel can never make the identity a proof. Generated-cash breakdown
    # rows are accepted only when their separate three-period identity holds.
    unselected=[r for r in body if level(r)==1 and r not in selected]
    breakdown=[]
    if generated and unselected:
        allowed={'ifrs-full_ProfitLoss','ifrs-full_AdjustmentsForReconcileProfitLoss','dart_AdjustmentsForAssetsLiabilitiesOfOperatingActivities'}
        if {aid(r) for r in unselected}!=allowed:return fail('unrecognized_top_level_sibling')
        for j in range(3):
            nums=[number(r[j+1]['text']) for r in unselected]
            if any(v is None for v in nums) or sum(nums)!=number(generated[0][j+1]['text']):return fail('generated_cash_subtotal_identity_failed')
        breakdown=unselected
    elif unselected:return fail('unrecognized_top_level_sibling')
    for r in body:
        if level(r)>1:
            parent=next((p for p in reversed(body[:body.index(r)]) if level(p)==1),None)
            if parent is None or parent not in selected or aid(parent) not in {'ifrs-full_AdjustmentsForReconcileProfitLoss','dart_AdjustmentsForAssetsLiabilitiesOfOperatingActivities'}:return fail('unproven_nested_parent')
    result['top_sibling_count']=sum(level(r)==1 for r in body)
    result['proven_generated_breakdown_rows']=[r[0]['text'] for r in breakdown]
    # Never reclassify an untagged or contradictory payment merely from an identity.
    suspicious=[r for r in body if ('이자' in name(r) and ('지급' in name(r) or '납부' in name(r))) and aid(r)!=PAID]
    if suspicious:return fail('unclassified_or_contradictory_operating_interest_row')
    if any(('법인세' in name(r) or '투자활동' in name(r) or '재무활동' in name(r)) for r in selected if aid(r)==PAID):return fail('combined_or_misnamed_interest_payment')
    ids=[aid(r) for r in selected]
    if len(ids)!=len(set(ids)):return fail('duplicate_component_accounts')
    interest=[r for r in selected if aid(r)==PAID]
    finance=[r for r in rr if len(r)==4 and r[1]['attrs'].get('ACODE')=='ifrs-full_InterestPaidClassifiedAsFinancingActivities']
    for financing_row in finance:
        if len({z['attrs'].get('ACODE') for z in financing_row[1:]})!=1:return fail('finance_interest_period_concept_mismatch')
        for j,cell in enumerate(financing_row[1:]):
            expected=['C','P','BP'][j]+'FY'+str(fiscal_year-j)+'dFY_ifrs-full_ConsolidatedAndSeparateFinancialStatementsAxis_ifrs-full_SeparateMember'
            if cell['text'] and (cell['attrs'].get('ACONTEXT')!=expected or cell['attrs'].get('ADECIMAL')!='0' or 'ANEGATED' in cell['attrs']):return fail('finance_interest_proof_cell_metadata_mismatch')
    for j,period in enumerate(PERIODS):
        year=fiscal_year-j; total=number(rr[start][j+1]['text'])
        known=[];unknown=[]
        for r in selected:
            v=number(r[j+1]['text'])
            ev={'account_id':aid(r),'account_name':r[0]['text'],'reported_text':r[j+1]['text'],'signed_value':v,'context':r[j+1]['attrs'].get('ACONTEXT')}
            (unknown if v is None else known).append(ev)
        inp=number(interest[0][j+1]['text']) if interest else None
        knownsum=sum(x['signed_value'] for x in known)
        api_interest=[r for r in records if r.get('sj_div')=='CF' and r.get('account_id')==PAID]
        api_values={abs(v) for r in api_interest if (v:=number(r.get(period,''))) is not None}
        primary_api_conflict=len(api_values)>1 or (bool(api_values) and (inp is None or api_values!={abs(inp)}))
        component_api_conflicts=[]
        for component in selected+finance:
            concept=aid(component)
            if not concept.startswith(('ifrs-full_','dart_')):continue
            primary_value=number(component[j+1]['text'])
            api_matches=[r for r in records if r.get('sj_div')=='CF' and r.get('account_id')==concept]
            magnitudes=concept in {PAID,'ifrs-full_InterestPaidClassifiedAsFinancingActivities','ifrs-full_IncomeTaxesPaidRefundClassifiedAsOperatingActivities'}
            api_nums={abs(v) if magnitudes else v for r in api_matches if (v:=number(r.get(period,''))) is not None}
            pv=abs(primary_value) if magnitudes and primary_value is not None else primary_value
            if len(api_nums)>1 or (api_nums and api_nums!={pv}):component_api_conflicts.append(concept)
        state={'raw_interest_paid_operating':abs(inp) if inp is not None else None,'operating_total':total,'known_component_sum':knownsum,'residual':total-knownsum,'known_components':known,'blank_components':unknown,'interest_paid_financing':number(finance[0][j+1]['text']) if len(finance)==1 else None}
        state['component_api_conflicts']=component_api_conflicts
        if component_api_conflicts:state.update(status='primary_api_component_conflict',operating_interest_addback=None,verified=False)
        elif primary_api_conflict:state.update(status='primary_api_interest_conflict',operating_interest_addback=None,verified=False)
        elif inp is not None:
            state.update(status='observed_primary',operating_interest_addback=abs(inp),verified=not unknown and total==knownsum)
        elif any(x['account_id']!=PAID for x in unknown):state.update(status='unknown_component_amount',operating_interest_addback=None,verified=False)
        elif total!=knownsum:state.update(status='nonzero_or_inconsistent_residual',operating_interest_addback=None,verified=False)
        else:
            if policy_quotes and not operating_policy and len(finance)==1 and number(finance[0][j+1]['text']) is not None:
                state.update(status='explicit_financing_classification_zero',operating_interest_addback=0,verified=True)
            else:
                state.update(status='identity_only_candidate_blank' if interest else 'identity_only_candidate_no_separate_line',operating_interest_addback=None,candidate_separately_disclosed_adjustment=0,verified=False,note='Exact CF identity does not prove that generated-cash or other aggregates exclude all interest payments.')
        result['periods'][str(year)]=state
    result['status']='verified_all_three' if all(s['verified'] for s in result['periods'].values()) else 'partial_or_unverified'
    result['raw_missing_preserved']=True
    return result


def scan(raw_dir, cash_csv, out, fiscal_year=2024, *, review_all=False):
    import csv,io
    if isinstance(fiscal_year,bool) or not isinstance(fiscal_year,int):raise ValueError('fiscal_year must be an integer')
    if type(review_all) is not bool:raise ValueError('review_all must be a boolean')
    raw_dir=Path(raw_dir);report=[]
    prior_year=fiscal_year-1
    for r in csv.DictReader(io.StringIO(Path(cash_csv).read_text(encoding='utf-8-sig'))):
        if not review_all and r['all_three_year_operating_interest_basis_verified']=='True':continue
        c=r['corp_code'];receipt=r['financial_receipt'];path=raw_dir/'document'/receipt/(receipt+'.xml')
        if not path.exists():report.append({'corp_code':c,'status':'source_unavailable'});continue
        fs_path=raw_dir/'fs'/f'{c}_{fiscal_year}_OFS.json'
        if not fs_path.exists():report.append({'corp_code':c,'fiscal_year':fiscal_year,'status':'source_unavailable','reason':'annual_OFS_API_source_unavailable'});continue
        fs=json.loads(fs_path.read_text())
        proof=prove(path,fs,c,fiscal_year)
        prior_fs_path=raw_dir/'fs'/f'{c}_{prior_year}_OFS.json'
        prior={'status':'source_unavailable'}
        if prior_fs_path.exists():
            prior_fs=json.loads(prior_fs_path.read_text());prior_rows=prior_fs.get('list',[])
            prior_receipts={z.get('rcept_no') for z in prior_rows}
            if len(prior_receipts)==1 and all(z.get('corp_code')==c and z.get('bsns_year')==str(prior_year) and z.get('reprt_code')=='11011' for z in prior_rows):
                prior_receipt=next(iter(prior_receipts));prior_path=raw_dir/'document'/prior_receipt/(prior_receipt+'.xml')
                if prior_path.exists():
                    prior_raw=prior_path.read_bytes();prior_text=__import__('textdec').dec(prior_raw)
                    if re.search(r'<COMPANY-NAME\b[^>]*AREGCIK="'+re.escape(c)+'"',prior_text) and '<DOCUMENT-NAME ACODE="11011">' in prior_text:
                        prior=extract_OFS_interest_policy(prior_text)
                        prior.update(receipt=prior_receipt,primary_sha256=hashlib.sha256(prior_raw).hexdigest(),fiscal_year=prior_year)
                        prior['status']='verified_consistent_policy' if prior['explicit_OFS_financing_interest_policy'] and not prior['conflicting_OFS_operating_interest_policy'] else 'no_explicit_consistent_policy'
        proof['prior_annual_policy_validation']=prior
        if prior['status']!='verified_consistent_policy':
            for year,state in proof.get('periods',{}).items():
                if int(year)<fiscal_year and state['status']=='explicit_financing_classification_zero':
                    state.update(status='policy_continuity_unverified',operating_interest_addback=None,verified=False)
            if proof['status']=='verified_all_three' and not all(z['verified'] for z in proof['periods'].values()):proof['status']='partial_or_unverified'
        report.append(proof)
    Path(out).write_text(json.dumps(report,ensure_ascii=False,indent=2))
    return report

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--raw-dir',required=True);p.add_argument('--cash-csv',required=True);p.add_argument('--out',required=True);p.add_argument('--year',type=int,default=2024);p.add_argument('--review-all',action='store_true');a=p.parse_args()
    report=scan(a.raw_dir,a.cash_csv,a.out,fiscal_year=a.year,review_all=a.review_all)
    print(json.dumps({'companies':len(report),'all_three':sum(x['status']=='verified_all_three' for x in report),'states':{x['corp_code']:x['status'] for x in report}},ensure_ascii=False))
