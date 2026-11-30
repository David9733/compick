// 서버의 페이지 보정과 빠른 필터 변경 시 응답 순서를 검사한다.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const source = readFileSync(new URL('../frontend/news-rss.js', import.meta.url), 'utf8');
function setup(request) {
  let saves = 0;
  const ctx = vm.createContext({ window: {}, user: { rssRequest: JSON.stringify(request), rssPage: request.page }, COMPICK: { save() { saves++; } } });
  vm.runInContext(source, ctx);
  return { ctx, api: ctx.window.COMPICKNews, saves: () => saves };
}
const reply = (n, page, more = {}) => ({ news_response: { items: [], companies: [], filters: { nonce: n }, page, fetched_at: '2026-10-29T00:00:00Z', ...more } });

{
  const { ctx, api, saves } = setup({ n: 'current-1', page: 99 });
  assert.equal(api.receive(reply('current-1', 3)), true);
  assert.equal(ctx.user.rssPage, 3);
  assert.equal(JSON.parse(ctx.user.rssRequest).page, 3);
  assert.equal(saves(), 1);
  assert.equal(api.receive(reply('current-1', 3)), false);
  assert.equal(saves(), 1, '페이지 보정을 다시 보내는 루프가 없어야 함');
  console.log('ok 서버가 보정한 마지막 페이지를 화면과 저장 상태에 반영');
}
{
  const { ctx, api, saves } = setup({ n: 'new-filter', page: 2 });
  assert.equal(api.receive(reply('new-filter', 2)), true);
  assert.equal(api.receive(reply('old-filter', 0)), false);
  assert.equal(ctx.user.rssPage, 2);
  assert.equal(saves(), 0);
  assert.equal(api.receive(reply('new-filter', 2)), false, '오래된 응답이 최신 payload를 덮어쓰지 않아야 함');
  console.log('ok 늦게 도착한 이전 필터 응답 무시');
}
{
  const { api } = setup({ n: 'related-1', page: 0, related: 'unknown:1' });
  assert.equal(api.receive(reply('related-1', 0)), true);
  assert.equal(api.related('unknown:1').items.length, 0);
  assert.equal(api.ensure(), false, '없는 관련 기업에 재요청하지 않아야 함');
  console.log('ok 없는 관련 기업 응답 재요청 방지');
}

