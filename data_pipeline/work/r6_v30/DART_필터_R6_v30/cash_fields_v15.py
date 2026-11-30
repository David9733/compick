"""Conservative CF classification extension. Stdlib only; never score or impute.
A successful match is a canonical factual cell with the original row attached.
"""
import re
import unicodedata
from decimal import Decimal, InvalidOperation

PERIODS = ('thstrm_amount', 'frmtrm_amount', 'bfefrmtrm_amount')
ACTIVITIES = {'Operating':'operating','Investing':'investing','Financing':'financing'}
TOTALS = {f'ifrs-full_CashFlowsFromUsedIn{k}Activities':v for k,v in ACTIVITIES.items()}
FIELDS = {'ocf': {'ids': ['ifrs-full_CashFlowsFromUsedInOperatingActivities'], 'activity': 'operating'}}
for stem, token in [('interest_paid','InterestPaid'),('interest_received','InterestReceived'),('dividends_received','DividendsReceived')]:
    for en, ko in ACTIVITIES.items():
        FIELDS[f'{stem}_{ko}']={'ids':[f'ifrs-full_{token}ClassifiedAs{en}Activities'],'activity':ko,'stem':stem}
FIELDS['interest_expense_pnl']={'ids':['ifrs-full_InterestExpense','dart_InterestExpenseFinanceExpense'],'activity':None}


def norm(s):
    s=unicodedata.normalize('NFKC', str(s or ''))
    s=re.sub(r'[\u200b\u200c\u200d\u2060\ufeff\s·ㆍ,]', '', s)
    s=re.sub(r'^([IVXivx]+[.．]|[0-9]+[.)]|[가-하][.)])', '', s)
    return s


def number(raw):
    if raw is None: return None
    s=unicodedata.normalize('NFKC',str(raw)).strip().replace(',','').replace(' ','').replace('\u2212','-')
    if s in ('','-','—','–'): return None
    bracket=s.startswith('(') and s.endswith(')')
    if bracket:s=s[1:-1]
    triangle=s.startswith(('△','▲','Δ'))
    if triangle:s=s[1:]
    # Multiple negative markers are ambiguous rather than a mathematical double negation.
    if (bracket or triangle) and s.startswith(('-','+')): return None
    try: v=Decimal(s)
    except InvalidOperation: return None
    if not v.is_finite(): return None
    if bracket or triangle:v=-v
    return int(v) if v==v.to_integral_value() else float(v)


def _name_activity(n):
    found=[v for k,v in [('영업활동','operating'),('투자활동','investing'),('재무활동','financing')] if k in n]
    return found[0] if len(found)==1 else None


def _section_total(row):
    aid=row.get('account_id','')
    if aid in TOTALS:return TOTALS[aid]
    n=norm(row.get('account_nm'))
    # Only total CF lines, never changes-in-working-capital subtotals.
    if re.fullmatch(r'(영업|투자|재무)활동(으로인한|으로부터의|으로)?(순)?현금(흐름|유입\(유출\)|유입액\(유출액\)|유입|유출)(액)?',n):return _name_activity(n)
    return None


def _semantic_name(row, stem):
    n=norm(row.get('account_nm'))
    if any(t in n for t in ['조정','가산','차감','환급','환입','비현금','미수','미지급','손익']):return False
    if stem=='interest_paid':return bool(re.search(r'이자(비용)?(의)?(지급|납부)|지급(한)?이자',n))
    if stem=='interest_received':return bool(re.search(r'이자(수익)?(의)?(수취|수입|수령)|수취(한)?이자',n))
    if stem=='dividends_received':return bool(re.search(r'배당(금|수익)?(의)?(수취|수입|수령)|수취(한)?배당',n))
    return False


def _sections(rows):
    try:
        ordered=sorted(rows,key=lambda r:int(r['ord']))
        nums=[int(r['ord']) for r in ordered]
        if len(nums)!=len(set(nums)):return {},False
    except (KeyError,ValueError,TypeError):return {},False
    result={};blocks=[];current=None
    for r in ordered:
        total=_section_total(r)
        if total:
            current=[total,[]];blocks.append(current)
        elif any(t in norm(r.get('account_nm')) for t in ['현금및현금성자산의순증가','현금및현금성자산에대한환율']):current=None
        elif current:current[1].append(r)
    # A net-total row may appear at the END of its group. Never infer direction
    # from order alone: a following block needs independent standard-tag support
    # and must have no standard classified row contradicting its heading.
    for activity,block in blocks:
        known=[]
        for r in block:
            aid=r.get('account_id','')
            for en,category in ACTIVITIES.items():
                if aid.startswith('ifrs-full_') and f'ClassifiedAs{en}Activities' in aid:known.append(category)
        if known and set(known)=={activity}:
            for r in block:result[id(r)]=activity
    return result,True


def extract_cash_fields(rows, period_column='thstrm_amount'):
    if period_column not in PERIODS:raise ValueError('Unsupported period column')
    cf=[r for r in rows if r.get('sj_div')=='CF'];sections,section_ok=_sections(cf)
    result={}
    for key,spec in FIELDS.items():
        source=[];blocked=[];activity=spec['activity']
        for r in rows:
            aid=r.get('account_id','');n=norm(r.get('account_nm'))
            if key=='interest_expense_pnl':
                if r.get('sj_div') not in ('IS','CIS'):continue
                # Never substitute the broader finance-cost amount.
                if aid not in spec['ids'] or not re.fullmatch(r'(이자비용|차입금이자비용|지급이자)',n):continue
                hit=True
            elif r.get('sj_div')!='CF':continue
            elif key=='ocf':
                hit=aid in spec['ids'] or _section_total(r)=='operating'
                explicit=_name_activity(n)
                if hit and explicit and explicit!='operating':blocked.append(r);continue
            else:
                if not _semantic_name(r,spec['stem']):continue
                explicit=_name_activity(n);section=sections.get(id(r)) if section_ok else None
                if aid in spec['ids']:
                    if explicit and explicit!=activity:blocked.append(r);continue
                    # Standard activity tag is authoritative; section conflict is quarantined.
                    if section and section!=activity:blocked.append(r);continue
                    hit=True
                else:
                    # A competing standard classification cannot be reassigned by a heading/name.
                    if aid.startswith('ifrs-full_') and 'ClassifiedAs' in aid:continue
                    hit=(explicit==activity or (explicit is None and section==activity))
            if hit:source.append(r)
        numeric=[(r,number(r.get(period_column))) for r in source]
        present=[(r,v) for r,v in numeric if v is not None]
        # Paid CF fields are cash-payment magnitudes; raw signed cash flow retained below.
        is_payment=key.startswith('interest_paid_')
        vals={abs(v) if is_payment else v for r,v in present}
        if blocked:status='classification_conflict';value=None
        elif len(vals)>1:status='conflicting_rows';value=None
        elif len(vals)==1:status='matched';value=next(iter(vals))
        else:status='missing_or_invalid_amount' if source else 'unmapped';value=None
        result[key]={'value':value,'status':status,'classification':activity,
                     'transform':'cash_payment_magnitude_abs' if is_payment else 'reported_signed_amount',
                     'source_rows':[{'account_id':r.get('account_id'),'account_nm':r.get('account_nm'),'ord':r.get('ord'),'raw_amount':r.get(period_column),'period_column':period_column,'rcept_no':r.get('rcept_no'),'parsed_signed_amount':number(r.get(period_column))} for r in source+blocked],
                     'note':'Missing API line is not zero. No finance-cost substitute. Equal duplicates collapse; unequal values quarantine.'}
    return result
