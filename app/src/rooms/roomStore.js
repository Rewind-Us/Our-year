import AsyncStorage from '@react-native-async-storage/async-storage';

// 서버에 아직 "내 방 목록" API가 없어서, 지금 진행 중인 방을 휴대폰에 기억해 둬요.
// 사진 제출과 분석 상태 API도 아직 없어서, 제출한 사진 수를 여기에 임시로 저장해요.
// 서버에 해당 API가 생기면 이 파일 대신 서버를 불러요.
const ACTIVE_ROOM = 'ouryear.activeRoom';
const SUBMISSION = (roomId) => `ouryear.submission.${roomId}`;

async function read(key) {
  try {
    const raw = await AsyncStorage.getItem(key);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

async function write(key, value) {
  try {
    await AsyncStorage.setItem(key, JSON.stringify(value));
  } catch {
    // 저장에 실패해도 화면은 계속 써요.
  }
}

export const getActiveRoom = () => read(ACTIVE_ROOM);
export const clearActiveRoom = async () => {
  try {
    await AsyncStorage.removeItem(ACTIVE_ROOM);
  } catch {
    // 무시해요.
  }
};
export const setActiveRoom = (room) => write(ACTIVE_ROOM, { id: room.id, invite_code: room.invite_code });

// 예시 제출. photoIds는 기기 사진 ID예요. 서버 사진 제출 API가 생기면 바꿔요.
export const saveSubmission = (roomId, photoIds) =>
  write(SUBMISSION(roomId), { photo_ids: photoIds, submitted_at: new Date().toISOString() });
export const getSubmission = (roomId) => read(SUBMISSION(roomId));
