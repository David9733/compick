"""Explicit CSV -> DB schemas, including empty tables and exact integer amounts.
Never infer identifiers, receipt numbers or raw evidence as numbers.
"""
import csv,re,sqlite3
from pathlib import Path
from decimal import Decimal,InvalidOperation

TEXT={'corp_code','stock_code','induty_code','acc_mt','rcept_no','fs_div','fs_div_used','status','api_status','원값','원계정명','account_id','원계정코드','정규계정명','숫자해석','부호기준출처','부호검증근거','텍스트','당기','전기','전전기'}
INTEGER={'보고서연도','값연도','사업연도','fiscal_year','기간차','행수','미확인행수','전체','확보','해당없음','표개수','문단개수','글자수'}
EMPLOYEE_NUMERIC={'emp_total','emp_total_부분합','emp_regular','emp_contract','emp_male','emp_female','tenure_disclosed','salary_disclosed','tenure_derived_v12','tenure_disclosed_original_v12','tenure_detail_min_v12','tenure_detail_max_v12','tenure_detail_lower_bound_v12','tenure_detail_upper_bound_v12','원문_직원수','원문_평균근속','원문_1인평균급여','원문_급여단위_배수'}

def ident(s):return '"'+s.replace('"','""')+'"'
def text_col(c,extra):
 return c in TEXT or c in extra or 'rcept' in c.lower() or 'sha256' in c.lower() or c.endswith('_출처접수번호') or c.endswith('_status')

def numeric_type(values):
 numbers=[]
 for value in values:
  try:d=Decimal(value)
  except InvalidOperation:return None
  if not d.is_finite():raise ValueError('Nonfinite numeric storage value')
  numbers.append(d)
 if not numbers:return 'DOUBLE'
 scale=max(max(0,-d.as_tuple().exponent) for d in numbers)
 integer_digits=max(max(1,d.adjusted()+1) for d in numbers)
 if scale==0:
  if all(-(2**63)<=d<2**63 for d in numbers):return 'BIGINT'
  if all(-(2**127)<=d<2**127 for d in numbers):return 'HUGEINT'
 if integer_digits+scale>38:raise ValueError('Numeric precision exceeds exact DuckDB decimal capacity')
 return f'DECIMAL(38,{scale})'

def schema(cols,rows,text_columns=(),numeric_columns=()):
 result={}
 for col in cols:
  values=[r[col] for r in rows if r[col]!='']
  if text_col(col,text_columns):kind='VARCHAR'
  elif col in INTEGER or col.endswith('_출처보고서'):kind='BIGINT'
  else:kind=numeric_type(values) if values else ('DOUBLE' if col in EMPLOYEE_NUMERIC or col in numeric_columns else 'VARCHAR')
  result[col]=kind or 'VARCHAR'
 return result

def write_csv_tables(database,tables,*,text_columns=(),numeric_columns=(),replace_database=False):
 raise RuntimeError('DB_CREATION_BLOCKED: storage writer is disabled during missing-data recovery')
 database=Path(database)
 if replace_database:database.unlink(missing_ok=True)
 duck=database.suffix=='.duckdb'
 if duck:
  import duckdb
  con=duckdb.connect(str(database))
 else:con=sqlite3.connect(database)
 try:
  con.execute('BEGIN TRANSACTION')
  for name,path in tables.items():
   with Path(path).open(encoding='utf-8-sig',newline='') as f:
    reader=csv.DictReader(f);cols=reader.fieldnames;rows=list(reader)
   if not cols:raise ValueError('CSV schema missing')
   types=schema(cols,rows,text_columns,numeric_columns)
   con.execute(f'DROP TABLE IF EXISTS {ident(name)}')
   definition=', '.join(ident(c)+' '+(t if duck else ('TEXT' if t=='VARCHAR' else 'NUMERIC')) for c,t in types.items())
   con.execute(f'CREATE TABLE {ident(name)} ({definition})')
   def value(col,v):
    if v=='':return None
    t=types[col]
    if t=='VARCHAR':return v
    d=Decimal(v)
    if not d.is_finite():raise ValueError('Nonfinite numeric storage value')
    if d==d.to_integral_value():
     n=int(d)
     if not duck and not -(2**63)<=n<2**63:raise ValueError('Integer exceeds exact SQLite capacity')
     return n
    return d if duck else float(d)
   if rows:con.executemany(f'INSERT INTO {ident(name)} VALUES ({",".join("?" for _ in cols)})',[[value(c,r[c]) for c in cols] for r in rows])
  con.commit()
 except BaseException:
  con.rollback();raise
 finally:con.close()
