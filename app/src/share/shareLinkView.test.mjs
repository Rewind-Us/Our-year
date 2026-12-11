import assert from 'node:assert/strict';
import test from 'node:test';
import { shareLinkError, shareLinkNotice, shareLinkResult } from './shareLinkView.js';

const link = (fields) => ({ link_status: 'pending_consent', viewer_consented: true, ...fields });

test('열린 링크만 복사해요', () => {
  assert.equal(shareLinkResult(link({ link_status: 'active' }), '민지').copy, true);
  const pending = shareLinkResult(link(), '민지');
  assert.equal(pending.copy, false);
  assert.match(pending.message, /친구도 동의하면/);
  assert.equal(shareLinkResult(link({ link_status: 'revoked' })).copy, false);
});

test('친구가 만든 링크에 아직 동의 안 했을 때만 안내해요', () => {
  assert.match(shareLinkNotice(link({ viewer_consented: false })), /친구가 회고 공유 링크/);
  assert.equal(shareLinkNotice(link(), '우경'), '');
  assert.equal(shareLinkNotice(null, '우경'), '');
});

test('오류 문구', () => {
  assert.match(shareLinkError({ code: 'recap_not_ready' }), /회고 카드가 생기면/);
  assert.match(shareLinkError({ status: 0 }), /인터넷/);
});
