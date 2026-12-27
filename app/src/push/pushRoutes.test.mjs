import test from 'node:test';
import assert from 'node:assert/strict';
import { routeForPush } from './pushRoutes.js';

const room = (status) => async () => ({ status, round: 1 });
const list = (...visibility) => async () => ({ round: 1, items: visibility.map((v) => ({ viewer_visibility: v })) });

test('친구가 들어온 알림은 방 대기 화면으로 가요', async () => {
  assert.deepEqual(await routeForPush({ type: 'friend_joined', room_id: 'r' }, room('waiting')), { name: 'Room', params: { roomId: 'r' } });
});

test('찍은 시각을 맞추는 알림은 05로 가고, 05가 사진 고르기로 이어 줘요', async () => {
  for (const type of ['photo_times_waiting', 'photo_times_ready']) {
    assert.deepEqual(await routeForPush({ type, room_id: 'r' }, room('awaiting_submission')), { name: 'Status', params: { roomId: 'r' } });
  }
});

test('공개 여부를 아직 안 정한 후보가 있으면 공개 승인으로 가요', async () => {
  const target = await routeForPush({ type: 'analysis_finished', room_id: 'r' }, room('reviewing'), list('approved', 'pending'));
  assert.equal(target.name, 'Approve');
});

test('공개 승인을 다 했으면 후보 확인으로 가요', async () => {
  const target = await routeForPush({ type: 'friend_reviewed', room_id: 'r' }, room('reviewing'), list('approved', 'declined'));
  assert.equal(target.name, 'Candidates');
});

test('후보를 못 읽거나 다른 회차면 공개 승인으로 가요', async () => {
  const fail = async () => { throw new Error('x'); };
  assert.equal((await routeForPush({ type: 'analysis_finished', room_id: 'r' }, room('reviewing'), fail)).name, 'Approve');
  const old = async () => ({ round: 0, items: [{ viewer_visibility: 'approved' }] });
  assert.equal((await routeForPush({ type: 'analysis_finished', room_id: 'r' }, room('reviewing'), old)).name, 'Approve');
});

test('후보 없음, 실패, 회고 준비는 전과 같아요', async () => {
  assert.deepEqual(await routeForPush({ type: 'analysis_finished', room_id: 'r' }, room('no_candidates')), { name: 'Empty', params: { roomId: 'r', kind: 'no_candidates' } });
  assert.equal((await routeForPush({ type: 'recap_ready', room_id: 'r' }, room('recap_ready'))).name, 'Recap');
  assert.equal((await routeForPush({ type: 'analysis_finished', room_id: 'r' }, async () => { throw new Error('x'); })).name, 'Status');
});
