import { useEffect, useState } from 'react';
import { getAllShots, retryShot } from '../api/shots';
import { mapLimit } from '../photos/mapLimit';
import {
  CAN_READ_SHOT_TEXT, countScreenshots, readScreenshots, readShotText, requestScreenshotPermission, uploadScreenshot,
} from '../photos/screenshots';
import { getDeletedShots } from './deletedShots';
import { retriableShots } from './shotView';

// 캡처 올리기(KAN-102). 화면이 아니라 이 모듈이 올리기를 들고 있어서, 다른 탭으로 가도 멈추지 않고 이어서 올려요.
// 캡처 화면은 useShotUpload()로 진행 상태만 보여 줘요. 한 번에 하나만 돌아요.
const CONCURRENCY = 4;
// 이 오류가 나면 나머지도 안 되니 멈춰요: 연결 끊김, 로그인 만료, 권한 없음, 서버 점검
const STOP_STATUSES = [0, 401, 403, 503];
// 글자만 올릴 때(KAN-128)는 캡처를 올린다고 하지 않고 읽었다고 해요.
const DONE = CAN_READ_SHOT_TEXT ? '읽었어요' : '올렸어요';

// owner는 올리기를 시작한 계정이에요. 다른 계정으로 다시 로그인하면 이전 계정의 안내 문구를 보여 주지 않아요.
let state = { busy: false, notice: '', total: null, owner: null };
const listeners = new Set();
let running = null;

function update(patch) {
  state = { ...state, ...patch };
  listeners.forEach((listener) => listener(state));
}

export function useShotUpload(owner) {
  const [current, setCurrent] = useState(state);
  useEffect(() => {
    listeners.add(setCurrent);
    setCurrent(state);
    return () => {
      listeners.delete(setCurrent);
    };
  }, []);
  return current.owner === owner ? current : { busy: current.busy, notice: '', total: null, owner };
}

function start(owner, work) {
  if (!running) {
    update({ owner });
    running = work().finally(() => {
      running = null;
      update({ busy: false });
    });
  }
  return running;
}

export const startShotUpload = (year, owner) => start(owner, () => upload(year, owner));
// 분석에 실패한 캡처를 한 번에 다시 분석해요(KAN-141). 올리기와 겹치지 않게 같은 자리에서 하나만 돌아요.
export const startShotRetry = (owner) => start(owner, retryFailed);

async function retryFailed() {
  update({ busy: true, notice: '' });
  const signal = new AbortController().signal;
  let sent = 0;
  let failed = 0;
  try {
    const shots = retriableShots(await getAllShots({ include_hidden: true }, { signal }), CAN_READ_SHOT_TEXT);
    await mapLimit(shots, CONCURRENCY, async (shot) => {
      try {
        // 서버에 이미지가 있으면 그걸로, 없으면 사진첩에서 글자를 다시 읽어 보내요.
        await retryShot(shot.shot_id, shot.preview_url ? undefined : await readShotText(shot.client_shot_id), { signal });
        sent += 1;
        update({ notice: `${sent} / ${shots.length}장을 다시 분석해요.` });
      } catch (err) {
        if (STOP_STATUSES.includes(err.status)) throw err;
        if (err.status !== 409) failed += 1; // 409는 그사이 이미 다시 분석하기 시작한 캡처예요.
      }
    });
    update({
      notice: failed
        ? `${sent}장을 다시 분석해요. ${failed}장은 다시 시도해 주세요.`
        : `${sent}장을 다시 분석해요.`,
    });
  } catch (err) {
    const reason = err.message || '다시 분석하지 못했어요.';
    update({ notice: sent ? `${sent}장을 다시 분석해요. ${reason}` : reason });
  }
}

async function upload(year, owner) {
  update({ busy: true, notice: '' });
  const signal = new AbortController().signal;
  let sent = 0;
  let failed = 0;
  let found = false;
  try {
    if (!(await requestScreenshotPermission())) {
      update({ notice: '사진첩 접근을 허용해 주세요.' });
      return;
    }
    update({ total: await countScreenshots(year) });
    const shots = await getAllShots({ include_hidden: true }, { signal });
    // 이미 올린 캡처와 앱에서 지운 캡처는 다시 올리지 않아요.
    const knownIds = new Set([...shots.map((shot) => shot.client_shot_id), ...await getDeletedShots(owner)]);
    const pending = [];
    for await (const asset of readScreenshots(year, signal)) {
      found = true;
      if (!knownIds.has(asset.id)) pending.push(asset);
    }
    // 한 장씩 차례로 올리면 수백 장이 오래 걸려서 최대 4장씩 동시에 올려요.
    await mapLimit(pending, CONCURRENCY, async (asset) => {
      try {
        await uploadScreenshot(asset, signal);
        sent += 1;
        update({ notice: `${sent} / ${pending.length}장 ${DONE}.` });
      } catch (err) {
        if (STOP_STATUSES.includes(err.status) || err.code === 'shot_count_out_of_range') throw err;
        failed += 1;
      }
    });
    if (failed) update({ notice: `새 캡처 ${sent}장을 ${DONE}. ${failed}장은 다시 시도해 주세요.` });
    // 다시 올리기 중이었으면 이번에 올린 수만 세요. 전체 수(168장)와 헷갈리지 않게 「새 캡처」라고 해요(KAN-122).
    else if (sent) update({ notice: `새 캡처 ${sent}장을 ${DONE}.` });
    else update({ notice: found ? `${CAN_READ_SHOT_TEXT ? '읽을' : '올릴'} 새 캡처가 없어요.` : '올해 저장한 캡처가 없어요.' });
  } catch (err) {
    const reason = err.message || `캡처를 ${CAN_READ_SHOT_TEXT ? '읽지' : '올리지'} 못했어요.`;
    update({ notice: sent ? `${sent}장 ${DONE}. ${reason}` : reason });
  }
}
