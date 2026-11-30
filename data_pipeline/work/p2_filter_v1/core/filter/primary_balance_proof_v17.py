"""Conservative source-XML proof for distinct noncurrent loan/bond BS siblings.
No network, no accounting-value imputation, no company-specific decisions.
"""
import hashlib
from pathlib import Path
import re
import xml.etree.ElementTree as ET

PERIODS = (('thstrm_amount',0),('frmtrm_amount',1),('bfefrmtrm_amount',2))
PAIR = {'dart_LongTermBorrowingsGross','dart_ConvertibleBonds'}


def verify_noncurrent_sibling_proofs(rows, document, scope, number, normalize):
    result={'status':'unverified','reason':'source_proof_not_established','proofs':[]}
    def reject(reason):
        return dict(result,reason=reason)
    bs=[r for r in rows if r.get('sj_div')=='BS']
    if not bs or scope not in ('OFS','CFS'):return reject('explicit_scope_required')
    metadata={}
    for field,pattern in [('corp_code',r'[0-9]{8}'),('bsns_year',r'[0-9]{4}'),('rcept_no',r'[0-9]{14}'),('reprt_code','11011'),('currency','KRW')]:
        values={str(r.get(field,'')) for r in bs}
        if len(values)!=1 or not re.fullmatch(pattern,next(iter(values))):return reject('api_metadata_conflict_or_missing_'+field)
        metadata[field]=next(iter(values))
    supplied_scopes={r.get('fs_div') for r in bs if r.get('fs_div') is not None}
    if supplied_scopes and supplied_scopes!={scope}:return reject('api_scope_conflict')
    p=Path(document)
    if p.suffix.lower()!='.xml' or p.stem!=metadata['rcept_no']:return reject('source_receipt_filename_mismatch')
    try:
        blob=p.read_bytes()
        if len(blob)>25_000_000:return reject('source_too_large_for_bounded_proof')
        text=__import__('textdec').dec(blob)
    except (OSError,UnicodeError):return reject('source_unreadable')
    company=re.search(r'<COMPANY-NAME\b[^>]*AREGCIK="([0-9]{8})"',text)
    if not company or company.group(1)!=metadata['corp_code']:return reject('source_company_mismatch')
    group_name='{XBRL}BS_'+('S' if scope=='OFS' else 'C')
    groups=re.findall(r'<TABLE-GROUP\b[^>]*ACLASS="'+re.escape(group_name)+r'"[^>]*>[\s\S]*?</TABLE-GROUP>',text)
    if len(groups)!=1:return reject('source_scope_group_missing_or_ambiguous')
    try:group=ET.fromstring(groups[0])
    except ET.ParseError:return reject('source_bs_group_not_parseable')
    units=[normalize(''.join(x.itertext())) for x in group.iter() if re.search(r'단위\s*[:：]', ''.join(x.itertext())) and x.tag in ('P','TE','TU')]
    if not units or any(not re.fullmatch(r'\(?단위[:：]원\)?',v) for v in units):return reject('source_unit_not_exact_KRW')
    xmlrows=[];year=int(metadata['bsns_year']);member='SeparateMember' if scope=='OFS' else 'ConsolidatedMember'
    for tr in group.iter('TR'):
        cells=list(tr);facts=[x for x in cells if x.get('ACODE') and x.get('ACONTEXT')]
        if not facts:continue
        if len(facts)!=3 or not cells:return reject('source_period_structure_ambiguous')
        label=''.join(cells[0].itertext()).strip('\r\n \t')
        indent=len(label)-len(label.lstrip('\u3000'))
        codes={x.get('ACODE') for x in facts}
        if len(codes)!=1:return reject('source_row_concept_conflict')
        values={};contexts={}
        for x in facts:
            ctx=x.get('ACONTEXT','');m=re.fullmatch(r'(?:CFY|PFY|BPFY)([0-9]{4})eFY_ifrs-full_ConsolidatedAndSeparateFinancialStatementsAxis_ifrs-full_'+member,ctx)
            if m is None:return reject('source_context_year_scope_or_dimensions_ambiguous')
            y=int(m.group(1));col=next((c for c,lag in PERIODS if year-lag==y),None)
            if col is None or col in values:return reject('source_period_conflict')
            if x.get('ADECIMAL')!='0' or x.get('ANEGATED','N')!='N':return reject('source_scale_or_display_sign_unverified')
            amount=number(''.join(x.itertext()).strip())
            if amount is None:return reject('source_amount_blank_or_invalid')
            values[col]=amount;contexts[col]=ctx
        xmlrows.append({'code':next(iter(codes)),'name':normalize(label),'indent':indent,'values':values,'contexts':contexts})
    if len(xmlrows)!=len(bs):return reject('whole_BS_row_count_mismatch')
    # Every API BS row is bound one-to-one to an XML row, including custom
    # concepts that the API replaced with its no-standard-code marker.
    bound=[];used=set()
    for xr in xmlrows:
        candidates=[r for r in bs if normalize(r.get('account_nm'))==xr['name'] and
            (r.get('account_id')==xr['code'] or (r.get('account_id')=='-표준계정코드 미사용-' and xr['code'].startswith('entity'+metadata['corp_code']+'_')))]
        if len(candidates)!=1 or id(candidates[0]) in used:return reject('whole_BS_concept_or_name_binding_ambiguous')
        ar=candidates[0]
        if any(number(ar.get(col))!=xr['values'][col] for col,_ in PERIODS):return reject('whole_BS_amount_mismatch')
        used.add(id(ar));bound.append((xr,ar))
    if len(used)!=len(bs):return reject('whole_BS_API_rows_unbound')
    concepts=[xr['code'] for xr,ar in bound]
    if len(set(concepts))!=len(concepts):return reject('source_BS_duplicate_concepts')
    nc=[i for i,(xr,ar) in enumerate(bound) if xr['code']=='ifrs-full_NoncurrentLiabilities']
    if len(nc)!=1:return reject('source_noncurrent_header_ambiguous')
    start=nc[0];header=bound[start][0]
    end=next((i for i in range(start+1,len(bound)) if bound[i][0]['indent']<=header['indent']),None)
    if end is None:return reject('source_noncurrent_section_not_bounded')
    body=bound[start+1:end]
    if not body or any(xr['indent']!=header['indent']+1 for xr,ar in body):return reject('source_noncurrent_not_flat_unique_siblings')
    pair=[(xr,ar) for xr,ar in body if xr['code'] in PAIR]
    if len(pair)!=2 or {xr['code'] for xr,ar in pair}!=PAIR:return reject('specific_noncurrent_pair_not_present')
    bycode={xr['code']:xr for xr,ar in bound}
    for code in ['ifrs-full_Assets','ifrs-full_Liabilities','ifrs-full_Equity','ifrs-full_CurrentLiabilities']:
        if code not in bycode:return reject('source_BS_identity_headers_missing')
    for col,lag in PERIODS:
        amounts=[xr['values'][col] for xr,ar in body];total=header['values'][col];pv=[xr['values'][col] for xr,ar in pair]
        if any(v<0 for v in amounts) or any(v<=1 for v in pv):continue
        if abs(total-sum(amounts))>1 or any(abs(total-(sum(amounts)-v))<=1 for v in pv):continue
        if abs(bycode['ifrs-full_Assets']['values'][col]-bycode['ifrs-full_Liabilities']['values'][col]-bycode['ifrs-full_Equity']['values'][col])>1:continue
        if abs(bycode['ifrs-full_Liabilities']['values'][col]-bycode['ifrs-full_CurrentLiabilities']['values'][col]-total)>1:continue
        result['proofs'].append({'pair':frozenset(id(ar) for xr,ar in pair),'period_column':col,'proof':{
            'method':'verified_XML_whole_BS_binding_and_noncurrent_sibling_identity',
            'source_sha256':hashlib.sha256(blob).hexdigest(),'source_receipt':metadata['rcept_no'],
            'source_company':metadata['corp_code'],'reporting_year':year,'fiscal_year':year-lag,
            'fs_div':scope,'currency':'KRW','period_column':col,'period_lag':lag,
            'all_BS_rows_matched':len(bs),'noncurrent_liabilities':total,'sum_all_components':sum(amounts),
            'candidate_account_ids':[xr['code'] for xr,ar in pair],'candidate_values':pv,
            'component_source_codes':[xr['code'] for xr,ar in body],
            'source_contexts':[xr['contexts'][col] for xr,ar in body]}})
    if result['proofs']:result.update(status='verified',reason='whole_BS_and_sibling_identities_verified')
    else:result['reason']='no_period_has_verified_disjoint_noncurrent_pair'
    return result
