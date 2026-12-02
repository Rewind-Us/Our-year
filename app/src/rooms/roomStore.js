import AsyncStorage from '@react-native-async-storage/async-storage';

// 서버에 아직 "내 방 목록" API가 없어서, 만들거나 들어간 방을 휴대폰에 기억해 둬요.
// 서버에 방 목록 API가 생기면 이 파일 대신 서버를 불러요.
const ROOMS = 'ouryear.rooms';

async function read(key, fallback) {
  try {
    const raw = await AsyncStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

async function write(key, value) {
  try {
    await AsyncStorage.setItem(key, JSON.stringify(value));
  } catch {
    // 저장에 실패해도 화면은 계속 써요.
  }
}

// [{ id, invite_code, added_at }] 최근 방부터
export const getRooms = () => read(ROOMS, []);

export async function addRoom(room) {
  const rooms = await getRooms();
  const rest = rooms.filter((r) => r.id !== room.id);
  await write(ROOMS, [{ id: room.id, invite_code: room.invite_code, added_at: new Date().toISOString() }, ...rest]);
}

export async function removeRoom(roomId) {
  const rooms = await getRooms();
  await write(ROOMS, rooms.filter((r) => r.id !== roomId));
}

// 예전 이름도 그대로 쓸 수 있게 둬요. (가장 최근 방)
export const setActiveRoom = addRoom;
export const getActiveRoom = async () => (await getRooms())[0] || null;
export const clearActiveRoom = async () => {
  const room = await getActiveRoom();
  if (room) await removeRoom(room.id);
};
