// 콕이 기분 규칙 테스트: node tests/test_kokki_moods.mjs
import { createRequire } from 'node:module';
import assert from 'node:assert/strict';
const require = createRequire(import.meta.url);
const { mood, inputFromReport, remarks } = require('../frontend/kokki-moods.js');

const FORBIDDEN = /좋은|나쁜|안전|위험|추천/;
const g = (scores, extra = {}) => ({ kind: 'general', scores, statuses: { company: 'scored', employment: 'scored', pay: 'scored' }, flags: [], ...extra });
const cases = [];
const t = (name, fn) => cases.push([name, fn]);

t('pay strongest >= 80 holds coins', () => {
  const m = mood(g({ company: 60, employment: 55, pay: 88, commute: null }));
  assert.equal(m.item, 'coins'); assert.equal(m.pose, 'happy');
  assert.equal(m.caption, '콕이: 급여 점수가 제일 높아서 동전 주머니를 들었어요.');
});
t('company >= 80 holds trophy with proud pose', () => {
  const m = mood(g({ company: 82, employment: 71, pay: 63 }));
  assert.equal(m.item, 'trophy'); assert.equal(m.pose, 'proud');
});
t('employment >= 80 holds shield and says people stay long', () => {
  const m = mood(g({ company: 67, employment: 80, pay: 44 }));
  assert.equal(m.item, 'shield'); assert.match(m.caption, /오래 다니는 사람이 많은 편/);
});
t('commute >= 80 holds map', () => assert.equal(mood(g({ company: 60, employment: 60, pay: 60, commute: 95 })).item, 'map'));
t('big gap without strong criterion holds scale', () => {
  const m = mood(g({ company: 70, employment: 18, pay: 7 }));
  assert.equal(m.item, 'scale'); assert.equal(m.caption, '콕이: 회사와 급여 점수 차이가 63점이라 저울을 들었어요.');
});
t('josa 과 after 받침 (출퇴근)', () => assert.match(mood(g({ company: 20, employment: 30, pay: 25, commute: 75 })).caption, /출퇴근과 회사/));
t('even scores: no item', () => { const m = mood(g({ company: 55, employment: 55, pay: 63 })); assert.equal(m.item, null); assert.equal(m.key, 'even'); });
t('withheld score -> question + curious', () => {
  const m = mood(g({ company: null, employment: 35, pay: 28 }, { statuses: { company: 'withheld', employment: 'scored_partial', pay: 'scored' }, flags: ['operating_loss'] }));
  assert.equal(m.key, 'missing'); assert.equal(m.pose, 'curious'); assert.equal(m.item, 'question'); assert.match(m.caption, /자료가 모자라요/);
});
t('scored_partial counts as scored', () => assert.notEqual(mood(g({ company: 50, employment: 50, pay: 50 }, { statuses: { company: 'scored', employment: 'scored_partial', pay: 'scored' } })).key, 'missing'));
t('warning flags beat strong criterion -> magnifier + focus', () => {
  const m = mood(g({ company: 45, employment: 66, pay: 90 }, { flags: ['operating_loss', 'cash_outflow', 'net_loss'] }));
  assert.equal(m.item, 'magnifier'); assert.equal(m.pose, 'focus'); assert.match(m.caption, /숫자를 꼭 확인해 봐요/);
});
t('info-only flags do not trigger magnifier', () => assert.notEqual(mood(g({ company: 70, employment: 50, pay: 50 }, { flags: ['settlement_caution', 'current_ratio_below_100'] })).item, 'magnifier'));
// 2026-10-31 저축은행도 핀테크와 같은 general 모양 입력(bank_score=회사 점수, 고용·급여 없음, 출퇴근 포함)으로 본다
const bank = (card, commute = null) => inputFromReport({ kind: 'finance', card: { bank_score_status: 'scored', ...card } }, commute);
t('bank input is general-shaped with company=bank_score, employment/pay null, commute kept', () => {
  const i = bank({ bank_score: 61 }, 70);
  assert.equal(i.kind, 'general'); assert.deepEqual(i.scores, { company: 61, employment: null, pay: null, commute: 70 });
});
t('bank withheld -> question', () => assert.equal(mood(bank({ bank_score_status: 'withheld', bank_score: null })).item, 'question'));
t('bank withheld ignores a stray bank_score', () => assert.equal(bank({ bank_score_status: 'withheld', bank_score: 55 }).scores.company, null));
t('bank loan-share withholding keeps the actual reason, not missing-data wording', () => {
  const card = { bank_score_status: 'withheld', bank_score_status_text: '대출금÷총자산 30% 미만', bank_score: null };
  const m = mood(inputFromReport({kind: 'finance', card}));
  assert.match(m.caption, /비교 보류/); assert.match(m.caption, /대출금÷총자산 30% 미만/);
  assert.doesNotMatch(m.caption, /자료가 모자라/); assert.equal(m.label, '비교 보류');
});
t('bank without score keeps a neutral fallback', () => assert.match(mood(bank({ bank_score_status: 'held', bank_score: null })).caption, /사유와 공시값/));
t('bank withheld remarks stay one line', () => {
  const card = { bank_score_status: 'withheld', bank_score: null, bank_area_capital: 99, bank_area_liquidity: 1 };
  const lines = remarks(inputFromReport({ kind: 'finance', card }), card);
  assert.equal(lines.length, 1); assert.match(lines[0], /비교 보류/);
});
t('bank zero is scored and explains its position', () => {
  const card = { bank_score_status: 'scored', bank_score: 0 };
  const i = inputFromReport({ kind: 'finance', card });
  assert.notEqual(mood(i).label, '비교 보류');
  assert.match(remarks(i, card).join(''), /같은 해 저축은행 사이의 위치/);
});
t('bank deficit -> magnifier', () => assert.equal(mood(bank({ bank_score: 70, bank_deficit: true })).item, 'magnifier'));
t('bank strong company score holds trophy without saying 제일 높', () => {
  const m = mood(bank({ bank_score: 85 }));
  assert.equal(m.item, 'trophy'); assert.doesNotMatch(m.caption, /제일 높/);
});
t('bank commute counts like fintech', () => assert.equal(mood(bank({ bank_score: 50 }, 95)).item, 'map'));
t('bank remarks never mention employment/pay or print empty values', () => {
  const cards = [{ bank_score: 85, bank_area_capital: 90, bank_area_liquidity: 40 }, { bank_score: 30 }, { bank_score: 60, bank_deficit: true }, { bank_score_status: 'withheld' }];
  for (const card of cards) for (const c of [null, 20, 95]) {
    const i = bank(card, c); const txt = remarks(i, { bank_score_status: 'scored', ...card }).join(' ') + mood(i).label;
    assert.doesNotMatch(txt, /고용|급여|undefined|null|NaN/, txt); assert.doesNotMatch(txt, /좋은|나쁜|안전|위험|추천|유리|퇴사율/, txt);
  }
});
t('inputFromReport maps card fields', () => {
  const i = inputFromReport({ kind: 'general', card: { company_score: 82, employment_score: 71, pay_score: 63, company_status: 'scored', employment_status: 'scored', pay_status: 'scored', flags: ['net_loss'] } }, 50);
  assert.deepEqual(i.scores, { company: 82, employment: 71, pay: 63, commute: 50 }); assert.deepEqual(i.flags, ['net_loss']);
  assert.equal(inputFromReport({ kind: 'finance', card: { bank_score_status: 'scored', bank_score: 1, bank_area_capital: 5 } }).scores.company, 1);
});
t('no forbidden judgment words in any caption/label', () => {
  const inputs = [g({ company: 90, employment: 10, pay: 50 }), g({ company: 50, employment: 90, pay: 50 }), g({ company: 50, employment: 50, pay: 90 }), g({ company: 50, employment: 50, pay: 50, commute: 90 }),
    g({ company: 70, employment: 10, pay: 20 }), g({ company: 50, employment: 52, pay: 51 }), g({ company: 60, employment: 30, pay: 25 }), g({ company: null, employment: 1, pay: 1 }), g({ company: 1, employment: 1, pay: 1 }, { flags: ['capital_impairment'] }),
    bank({ bank_score_status: 'withheld' }), bank({ bank_score: 1, bank_deficit: true }), bank({ bank_score: 90 }), bank({ bank_score: 40 }, 80), bank({ bank_score: 40 })];
  inputs.forEach(x => { const m = mood(x); assert.doesNotMatch(m.caption + m.label, FORBIDDEN, m.caption); assert.match(m.caption, /요\.$/); });
});
let fail = 0;
for (const [name, fn] of cases) { try { fn(); console.log('ok  ', name); } catch (err) { fail++; console.log('FAIL', name, '\n  ', err.message); } }
console.log(`${cases.length - fail}/${cases.length} passed`);
process.exit(fail ? 1 : 0);
