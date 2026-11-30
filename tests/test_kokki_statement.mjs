/** 실제 재무제표 같이 읽기: 줄·설명 계산 로직. 실제 앱 스냅샷만 사용. Run: node tests/test_kokki_statement.mjs */
import assert from 'node:assert/strict';
import {existsSync, readFileSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import vm from 'node:vm';
import {fileURLToPath} from 'node:url';
const root = fileURLToPath(new URL('../', import.meta.url));
const context = vm.createContext({});
vm.runInContext(readFileSync(root + 'frontend/kokki-quiz.js', 'utf8'), context);
const reader = context.COMPICKQuizCore.reader;
// 맥·리눅스는 .venv/bin, Windows는 .venv/Scripts. 없으면 PATH의 python3
const python = ['.venv/bin/python', '.venv/Scripts/python.exe'].map(x => root + x).find(x => existsSync(x)) || 'python3';
const reports = JSON.parse(execFileSync(python, ['-c', `
import json, sys
sys.path.insert(0, 'backend')
from data_reports import load_catalog, load_report
print(json.dumps([load_report(k,c['corp_code']) for k in ('general','finance') for c in load_catalog(k)], ensure_ascii=False, default=str))
`], {cwd: root, maxBuffer: 20 * 1024 * 1024, encoding: 'utf8'}));
const general = reports.filter(r => r.kind === 'general');
assert.equal(general.length, 34);
const forbidden = /좋은|나쁜|안전|위험|추천|유리|퇴사율/;
const eok = v => (v / 1e8).toLocaleString('ko-KR', {minimumFractionDigits: 1, maximumFractionDigits: 1}) + '억원';
const pct1 = v => v.toLocaleString('ko-KR', {minimumFractionDigits: 1, maximumFractionDigits: 1}) + '%';
const keys = ['revenue', 'op_income', 'net_income', 'total_assets', 'total_liabilities', 'total_equity', 'operating_cf'];
assert.deepEqual([...reader.lines.map(l => l.key)], keys);
assert.deepEqual([...reader.sections], ['손익계산서', '재무상태표', '현금흐름표']);

// 1) 실제 34사 × 공시 연도: 금액은 공시값의 억원(소수 첫째 자리), 계산 문장은 공시값으로 다시 계산한 값과 같다.
let checked = 0;
for (const r of general) {
  const years = reader.statementYears(r);
  assert(years.length >= 1, r.card.name);
  for (const year of years) {
    const s = reader.statement(r, year);
    assert.equal(s.company, r.card.name); assert.equal(s.year, year);
    assert.equal(s.lines.length, 7);
    assert.match(s.source, new RegExp(`^DART 사업보고서 별도재무제표, ${year}년`));
    const raw = Object.fromEntries(keys.map(k => [k, r.trend.find(x => x.metric_key === k && x.fiscal_year === year)?.value ?? null]));
    for (const line of s.lines) {
      const v = raw[line.key];
      assert.equal(line.text, v == null ? '확인 안 됨' : eok(v));
      assert.equal(line.text, v == null ? '확인 안 됨' : r.trend.find(x => x.metric_key === line.key && x.fiscal_year === year).display_text, `${r.card.name} ${year} ${line.key}`);
      const all = line.meaning + ' ' + line.fact;
      assert(!forbidden.test(all), all);
      assert(!/null|undefined|NaN|Infinity/.test(all), all);
    }
    const op = s.lines[1].fact, eq = s.lines[5].fact;
    if (raw.revenue > 0 && raw.op_income != null) assert(op.includes('영업이익률 ' + pct1(raw.op_income / raw.revenue * 100)), op);
    if (raw.total_assets > 0 && raw.total_equity != null) assert(eq.includes('자기자본비율 ' + pct1(raw.total_equity / raw.total_assets * 100)), eq);
    if (raw.net_income != null && raw.operating_cf != null) assert(s.lines[6].fact.includes(eok(Math.abs(raw.operating_cf - raw.net_income))));
    checked++;
  }
}
assert(checked >= 34 * 3);

// 2) 저축은행은 이 기능에서 다루지 않는다(가짜 줄을 만들지 않음).
assert.equal(reader.statement(reports.find(r => r.kind === 'finance'), 2025), null);
assert.equal(reader.statement(null, 2025), null);

// 3) 결측: 값 null, 확인 안 됨 상태, 행 없음 → '확인 안 됨'. 0이나 평균으로 채우지 않는다.
const base = general[0], year = base.card.fiscal_year;
const blank = {...base, trend: base.trend.map(x => x.fiscal_year === year && x.metric_key === 'revenue' ? {...x, value: null}
  : x.fiscal_year === year && x.metric_key === 'total_equity' ? {...x, status: 'not_confirmed'} : x).filter(x => !(x.fiscal_year === year && x.metric_key === 'operating_cf'))};
const s = reader.statement(blank, year), by = Object.fromEntries(s.lines.map(l => [l.key, l]));
for (const k of ['revenue', 'total_equity', 'operating_cf']) {
  assert.equal(by[k].text, '확인 안 됨'); assert.equal(by[k].value, null);
  assert.equal(by[k].fact, '이 줄의 공시값이 확인 안 됨이라 계산하지 않았어요.');
}
assert.match(by.op_income.fact, /계산에 필요한 매출액이 확인 안 됨이라 비율은 계산하지 않았어요/);
assert(!/영업이익률/.test(by.op_income.fact));
assert.match(by.total_liabilities.fact, /계산에 필요한 자본총계가 확인 안 됨/);
for (const l of s.lines) assert(!/0\.0억원|NaN|null/.test(l.text + l.fact), l.fact);
// 전년 매출이 없으면 증감은 계산하지 않는다.
const noPrev = {...base, trend: base.trend.filter(x => !(x.metric_key === 'revenue' && x.fiscal_year === year - 1))};
assert.match(reader.statement(noPrev, year).lines[0].fact, new RegExp(`${year - 1}년 매출액은 확인 안 됨이라 증감은 계산하지 않았어요`));
// 명시된 0은 관측값으로 그대로 보인다.
const zero = {...base, trend: base.trend.map(x => x.fiscal_year === year && x.metric_key === 'net_income' ? {...x, value: 0} : x)};
assert.equal(reader.statement(zero, year).lines[2].text, '0.0억원');
// 음수(손실)는 부호를 유지하고 판단 단어 없이 설명한다.
const loss = {...base, trend: base.trend.map(x => x.fiscal_year === year && x.metric_key === 'op_income' ? {...x, value: -1234567890} : x)};
const lossFact = reader.statement(loss, year).lines[1];
assert.equal(lossFact.text, '-12.3억원'); assert.match(lossFact.fact, /영업손실/); assert(!forbidden.test(lossFact.fact));
assert.equal(reader.amount(null), '확인 안 됨'); assert.equal(reader.amount(NaN), '확인 안 됨'); assert.equal(reader.amount(123456789012), '1,234.6억원');
console.log(`PASS: ${checked} real statements (34 fintech × years); missing → 확인 안 됨; ratios recomputed; banks excluded; word checks`);

// 2026-10-30 표준 재무제표: 예시 숫자의 합계·차감·대차가 맞고, 실제 값과 연결되는 줄은 7개
const std = reader.standard, ex = Object.fromEntries(std.map(l => [l.label, l.ex]));
assert.equal(ex['매출액'] + ex['매출원가'], ex['매출총이익']);
assert.equal(ex['매출총이익'] + ex['판매비와관리비'], ex['영업이익']);
assert.equal(ex['영업이익'] + ex['영업외수익'] + ex['영업외비용'], ex['법인세비용차감전순이익']);
assert.equal(ex['법인세비용차감전순이익'] + ex['법인세비용'], ex['당기순이익']);
assert.equal(ex['현금및현금성자산'] + ex['매출채권'] + ex['재고자산'], ex['유동자산']);
assert.equal(ex['유형자산'] + ex['무형자산'], ex['비유동자산']);
assert.equal(ex['유동자산'] + ex['비유동자산'], ex['자산총계']);
assert.equal(ex['매입채무'] + ex['단기차입금'], ex['유동부채']);
assert.equal(ex['유동부채'] + ex['비유동부채'], ex['부채총계']);
assert.equal(ex['자본금'] + ex['이익잉여금'], ex['자본총계']);
assert.equal(ex['부채총계'] + ex['자본총계'], ex['자산총계']);
assert.equal(ex['영업활동현금흐름'] + ex['투자활동현금흐름'] + ex['재무활동현금흐름'], ex['현금의 증감']);
assert.equal(ex['기초 현금'] + ex['현금의 증감'], ex['기말 현금']);
assert.equal(ex['기말 현금'], ex['현금및현금성자산']);
assert.equal(JSON.stringify(std.filter(l => l.key).map(l => l.key).sort()), JSON.stringify([...keys].sort()));
for (const l of std) { assert.doesNotMatch(l.meaning + l.tip, forbidden, l.label); }
console.log('PASS: standard statement example sums and 7 real-value links');
