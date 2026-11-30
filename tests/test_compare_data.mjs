// 자료 창의 중복 행과 은행 점수 보류 표시를 실제 UI 함수로 확인한다.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const window = {};
const context = vm.createContext({window});
const src = fs.readFileSync(new URL('../frontend/data-bridge.js', import.meta.url), 'utf8')
  .replace(/\}\)\(\);\s*$/, 'window.__test = { sourceRows, bankScore, bankScoreNote };})();');
vm.runInContext(src, context);
const {sourceRows, bankScore, bankScoreNote} = window.__test;
const report = {trend: [
  {metric_key: 'revenue', fiscal_year: 2025, display_text: '100원'},
  {metric_key: 'revenue', fiscal_year: 2024, display_text: '90원'},
], metrics: [
  {metric_key: 'revenue', fiscal_year: 2025, display_text: '100원', help: '원자료'},
  {metric_key: 'current_ratio', fiscal_year: 2025, display_text: '50%'},
]};
const rows = sourceRows(report);
assert.equal(rows.length, 3);
assert.equal(rows.find(r => r.metric_key === 'revenue' && r.fiscal_year === 2025).help, '원자료');
assert.equal(rows.find(r => r.metric_key === 'revenue' && r.fiscal_year === 2024).display_text, '90원');
console.log('ok 같은 연도·지표 중복 제거, 연도별 원자료와 산정 기준 보존');
assert.equal(sourceRows({}).length, 0);
console.log('ok 비어 있는 원자료');
const bank = card => ({kind: 'finance', card});
assert.equal(bankScore(bank({bank_score: 0, bank_score_status: 'scored'})), 0);
assert.match(bankScoreNote(bank({bank_score: 0, bank_score_status: 'scored'})), /0\.0 \/ 100/);
console.log('ok 은행 0점은 점수로 표시');
const held = bank({bank_score: 94.13, bank_score_status: 'withheld', bank_score_reason: '대출 비중 30% 미만'});
assert.equal(bankScore(held), null);
assert.equal(bankScoreNote(held), '비교 보류 · 대출 비중 30% 미만');
assert.equal(bankScore(bank({bank_score: null, bank_score_status: 'scored'})), null);
console.log('ok 보류 은행의 잔존 점수 숨김과 사유 표시');
console.log('4/4 passed');
