"""Validate disclosed employee aggregates without confusing estimates and disclosures.
The convex-bound test detects an impossible aggregate when exhaustive disjoint subgroup
means share a period. It does not prove an in-range aggregate is correct.
"""
import csv,json,math,re,sqlite3,shutil
from pathlib import Path

def number(v):
 try:
  n=float(str(v).replace(',','').strip());return n if math.isfinite(n) else None
 except (ValueError,TypeError):return None

def tenure_years(v):
 if v is None:return None
 s=str(v).strip()
 m=re.fullmatch(r'(\d+)\s*년\s*(?:(\d+)\s*(?:개월|월))?',s)
 if m:return int(m[1])+int(m[2] or 0)/12 if int(m[2] or 0)<12 else None
 m=re.fullmatch(r'(\d+)\s*-\s*(\d{1,2})',s)
 if m:return int(m[1])+int(m[2])/12 if int(m[2])<12 else None
 n=number(s.removesuffix('년').strip());return n if n is not None and n>=0 else None

def tenure_rounding_halfwidth(v):
 """Conservative error from the last reported year/month precision."""
 s=str(v).strip()
 if re.fullmatch(r'\d+\s*년\s*\d+\s*(?:개월|월)',s) or re.fullmatch(r'\d+\s*-\s*\d{1,2}',s):return 1/24
 if re.fullmatch(r'\d+\s*년',s):return .5
 s=s.removesuffix('년').strip()
 if re.fullmatch(r'\d+(?:\.\d+)?',s):return .5*10**(-len(s.split('.')[1])) if '.' in s else .5
 return None

def validate_employee_record(record,api_rows,fiscal_year=2024):
 """Return a copy. Never substitute derived tenure for tenure_disclosed.
 All nonzero employee groups must have unique department/gender identities,
 one common year-end date, complete headcounts, and parsed tenure. Require their
 headcount sum to match the stored company aggregate before applying the bound.
 """
 out=dict(record);old=number(record.get('tenure_disclosed'))
 out['tenure_disclosed_original_v12']=record.get('tenure_disclosed_original_v12',old)
 if old is None and str(record.get('tenure_validation_v12','')).startswith('quarantined'):
  old=number(record.get('tenure_disclosed_original_v12'))
 out['tenure_validation_v12']='unverified_insufficient_compatible_detail'
 out['tenure_derived_v12']=None;out['tenure_derived_provenance_v12']=''
 regular=number(record.get('emp_regular'))
 out['emp_regular_original_v12']=record.get('emp_regular_original_v12',regular)
 if regular is None and str(record.get('regular_validation_v12','')).startswith('quarantined_'):
  regular=number(record.get('emp_regular_original_v12'))
 out['regular_validation_v12']='unverified_insufficient_compatible_detail'
 counts=[number(r.get('sm')) for r in api_rows]
 keys=[(str(r.get('fo_bbm','')).strip(),str(r.get('sexdstn','')).strip()) for r in api_rows]
 record_year=number(record.get('사업연도'))
 year_ok=record_year is None or record_year==fiscal_year
 corp_ok=not record.get('corp_code') or all(not r.get('corp_code') or r['corp_code']==record['corp_code'] for r in api_rows)
 compatible=year_ok and corp_ok and bool(api_rows) and len(keys)==len(set(keys)) and all(k[1] in ('남','여') for k in keys) and {r.get('stlm_dt') for r in api_rows}=={f'{fiscal_year}-12-31'} and all(n is not None and n>=0 for n in counts)
 if not compatible:return out
 total=sum(counts);stored_count=number(record.get('emp_total'))
 if total<=0 or stored_count is None or abs(total-stored_count)>.5:return out
 contract=number(record.get('emp_contract'))
 if regular is not None and contract is not None and regular>=0 and contract>=0:
  if abs(regular+contract-total)>.5:
   out['emp_regular']=None
   out['regular_validation_v12']='quarantined_classification_total_mismatch'
  else:out['regular_validation_v12']='within_classification_total_not_full_source_verification'
 ts=[tenure_years(r.get('avrg_cnwk_sdytrn')) for r in api_rows]
 pos=[i for i,n in enumerate(counts) if n>0]
 if not all(ts[i] is not None for i in pos):return out
 if not all(tenure_rounding_halfwidth(api_rows[i].get('avrg_cnwk_sdytrn')) is not None for i in pos):return out
 lo=min(ts[i] for i in pos);hi=max(ts[i] for i in pos)
 lower=min(ts[i]-tenure_rounding_halfwidth(api_rows[i]['avrg_cnwk_sdytrn']) for i in pos)
 upper=max(ts[i]+tenure_rounding_halfwidth(api_rows[i]['avrg_cnwk_sdytrn']) for i in pos)
 estimate=sum(ts[i]*counts[i] for i in pos)/total
 out.update(tenure_detail_min_v12=lo,tenure_detail_max_v12=hi,tenure_detail_lower_bound_v12=lower,tenure_detail_upper_bound_v12=upper,tenure_derived_v12=estimate,tenure_derived_provenance_v12='headcount_weighted_rounded_API_subgroup_means_not_disclosed_total')
 if old is not None and (old<lower-1e-9 or old>upper+1e-9):
  out['tenure_disclosed']=None
  out['tenure_상태']='공시합계 검증 실패: 부문평균 범위 밖'
  out['tenure_validation_v12']='quarantined_outside_compatible_detail_convex_bounds'
 elif old is not None:out['tenure_validation_v12']='within_detail_bounds_not_full_source_verification'
 else:out['tenure_validation_v12']='missing_disclosed_total_derived_kept_separate'
 return out

def repair_database(input_path,output_path,raw_dir,fiscal_year=2024):
 """Copy original DB, preserve original value/provenance, quarantine invalid tenure."""
 raise RuntimeError('DB_CREATION_BLOCKED: legacy repair cannot bypass source completeness')
 src=Path(input_path).resolve();dst=Path(output_path).resolve()
 if src==dst:raise ValueError('output_path must differ from input_path')
 dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
 c=sqlite3.connect(dst);c.row_factory=sqlite3.Row
 original=[dict(r) for r in c.execute('SELECT * FROM nf_employee WHERE "사업연도"=?',[fiscal_year])]
 patched=[]
 for r in original:
  p=Path(raw_dir)/'emp'/f"{r['corp_code']}_{fiscal_year}.json"
  rows=json.loads(p.read_text()).get('list',[]) if p.exists() else []
  patched.append(validate_employee_record(r,rows,fiscal_year))
 columns={r[1] for r in c.execute('pragma table_info(nf_employee)')}
 new_fields={'tenure_disclosed_original_v12':'REAL','tenure_validation_v12':'TEXT','tenure_derived_v12':'REAL','tenure_derived_provenance_v12':'TEXT','tenure_detail_min_v12':'REAL','tenure_detail_max_v12':'REAL','tenure_detail_lower_bound_v12':'REAL','tenure_detail_upper_bound_v12':'REAL','emp_regular_original_v12':'REAL','regular_validation_v12':'TEXT'}
 for name,kind in new_fields.items():
  if name not in columns:c.execute(f'ALTER TABLE nf_employee ADD COLUMN {name} {kind}')
 for r in patched:
  values={k:r.get(k) for k in new_fields};values['tenure_disclosed']=r.get('tenure_disclosed');values['tenure_상태']=r.get('tenure_상태')
  if 'emp_regular' in columns:values['emp_regular']=r.get('emp_regular')
  c.execute('UPDATE nf_employee SET '+','.join('"'+k+'"=?' for k in values)+' WHERE corp_code=? AND "사업연도"=?',list(values.values())+[r['corp_code'],fiscal_year])
 c.commit();c.close()
 return {'input':str(src),'output':str(dst),'companies':len(patched),'quarantined':[r['corp_code'] for r in patched if r['tenure_validation_v12'].startswith('quarantined')],'regular_quarantined':[r['corp_code'] for r in patched if r['regular_validation_v12'].startswith('quarantined')],'derived_available':sum(r['tenure_derived_v12'] is not None for r in patched)}

if __name__=='__main__':
 raise SystemExit('DB_CREATION_BLOCKED: legacy database repair entrypoint disabled')
 here=Path(__file__).resolve().parent;root=here.parents[1];out=here;raw=root/'work/delivery/COMPICK_20261025/data/sample49_raw'
 if not raw.exists():raw=root/'data/sample49_raw'
 results=[]
 inputs={'original':root/'work/score_v6/점수키트_v6/fs_filtered_v11.sqlite','rebuilt':root/'work/delivery/COMPICK_20261025/data/sample49_rebuilt_finances_inherited_nonfin.sqlite'}
 if not inputs['original'].exists():inputs={'original':root/'score/fs_filtered_v11.sqlite','rebuilt':root/'data/sample49_rebuilt_finances_inherited_nonfin.sqlite'}
 for name,p in inputs.items():results.append(repair_database(p,out/f'{name}_strict_nonfinancial_v12.sqlite',raw))
 (out/'strict_nonfinancial_repair_summary.json').write_text(json.dumps(results,ensure_ascii=False,indent=2));print(json.dumps(results,ensure_ascii=False,indent=2))
