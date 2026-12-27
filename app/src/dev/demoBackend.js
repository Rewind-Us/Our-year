import AsyncStorage from '@react-native-async-storage/async-storage';

// 예시 모드(EXPO_PUBLIC_DEMO=1)에서 쓰는 가짜 Supabase 로그인과 가짜 서버예요.
// Supabase 키나 서버 없이 휴대폰 하나로 01~05 화면을 끝까지 눌러 볼 수 있어요.
// 데이터는 앱 안에만 있고, 앱을 다시 켜면 로그인만 남고 나머지(방, 닉네임)는 지워져요.
// 방을 만들면 5초 뒤에 예시 친구 「지수」가 들어와요.

const SESSION_KEY = 'ouryear.demoSession';
const FRIEND = { user_id: 'demo-friend', nickname: '지수' };
const db = { users: {}, consented: new Set(), nick: {}, rooms: {}, photoTimes: {} };

// 찍은 시각 맞추기 예시(KAN-143). 친구는 8초 뒤에 오고, 나와 닷새에 하루꼴로 같이 찍은 것으로 봐요.
const DEMO_FRIEND_MS = 8000;
const DAY_MINUTES = 24 * 60;

function demoPhotoTimes(sent) {
  if (!sent) return { status: 'not_sent', minutes: [] };
  if (Date.now() - sent.at < DEMO_FRIEND_MS) return { status: 'waiting', minutes: [] };
  const days = new Map();
  for (const minute of sent.minutes) {
    const day = Math.floor(minute / DAY_MINUTES);
    if (day % 5 === 0) days.set(day, [...(days.get(day) || []), minute]);
  }
  const turns = [...days.values()].flatMap((list) => list.map((minute, turn) => ({ minute, turn })));
  return { status: 'ready', minutes: turns.sort((a, b) => a.turn - b.turn).slice(0, 120).map(({ minute }) => minute) };
}

const wait = (ms) => new Promise((r) => setTimeout(r, ms));

// ---------- 가짜 Supabase 로그인 ----------
const listeners = new Set();
let session = null;

function makeSession(email) {
  return {
    access_token: `demo-${email}`,
    token_type: 'bearer',
    expires_in: 3600,
    user: { id: `demo-${email}`, email, identities: [{ provider: 'email' }] },
  };
}

function emit(event) {
  listeners.forEach((cb) => cb(event, session));
}

async function setSession(next, event) {
  session = next;
  try {
    if (next) await AsyncStorage.setItem(SESSION_KEY, JSON.stringify(next));
    else await AsyncStorage.removeItem(SESSION_KEY);
  } catch {
    // 저장 실패는 무시해요.
  }
  emit(event);
}

function authError(code) {
  const error = new Error(code);
  error.code = code;
  return error;
}

export const demoSupabase = {
  auth: {
    onAuthStateChange(callback) {
      listeners.add(callback);
      AsyncStorage.getItem(SESSION_KEY)
        .then((raw) => {
          session = raw ? JSON.parse(raw) : null;
          // 앱을 다시 켜면 메모리 데이터가 사라지니, 저장된 계정은 동의와 닉네임을 마친 것으로 봐요.
          if (session) {
            const email = session.user.email;
            db.users[email] = db.users[email] || 'password123';
            db.consented.add(email);
            db.nick[email] = db.nick[email] || email.split('@')[0];
          }
        })
        .catch(() => {})
        .finally(() => callback('INITIAL_SESSION', session));
      return { data: { subscription: { unsubscribe: () => listeners.delete(callback) } } };
    },
    async signInWithPassword({ email, password }) {
      await wait(300);
      if (!db.users[email] || db.users[email] !== password) return { error: authError('invalid_credentials') };
      await setSession(makeSession(email), 'SIGNED_IN');
      return { data: { session }, error: null };
    },
    async signUp({ email, password }) {
      await wait(300);
      if (db.users[email]) return { data: { user: { identities: [] }, session: null }, error: null };
      db.users[email] = password;
      await setSession(makeSession(email), 'SIGNED_IN');
      return { data: { user: session.user, session }, error: null };
    },
    async signOut() {
      await setSession(null, 'SIGNED_OUT');
      return { error: null };
    },
  },
};

// ---------- 가짜 서버 ----------
const codeChars = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789';
const newCode = () => Array.from({ length: 8 }, () => codeChars[Math.floor(Math.random() * codeChars.length)]).join('');
const showCode = (code) => `${code.slice(0, 4)}-${code.slice(4)}`;
const clean = (raw) => (raw || '').toUpperCase().replace(/[^A-Z0-9]/g, '');

function fail(status, code, message) {
  return { status, data: { detail: { code, message } } };
}

function me(email) {
  return {
    id: `demo-${email}`,
    email,
    nickname: db.nick[email] || null,
    needs_consent: !db.consented.has(email),
    needs_profile: !db.nick[email],
    consents: [],
  };
}

function roomOut(room, viewer) {
  return {
    id: room.id,
    status: 'awaiting_submission',
    invite_code: showCode(room.code),
    capacity: 2,
    viewer_id: viewer,
    members: room.members.map((id, i) => ({
      user_id: id,
      nickname: id === FRIEND.user_id ? FRIEND.nickname : db.nick[id] || id,
      seat: i + 1,
      is_me: id === viewer,
      joined_at: new Date().toISOString(),
    })),
    created_at: room.created_at,
  };
}

export async function demoServer(method, path, body, token) {
  await wait(250);
  const email = token && token.startsWith('demo-') ? token.slice(5) : null;

  if (method === 'GET' && path.startsWith('/invites/')) {
    const code = clean(decodeURIComponent(path.split('/')[2]));
    const room = Object.values(db.rooms).find((r) => r.code === code);
    if (!room) return fail(404, 'invite_not_found', '초대 코드를 찾을 수 없어요.');
    return {
      status: 200,
      data: {
        room_id: room.id,
        invite_code: showCode(room.code),
        owner_nickname: db.nick[room.members[0]] || '친구',
        member_count: room.members.length,
        capacity: 2,
        is_full: room.members.length >= 2,
      },
    };
  }

  if (!email) return fail(401, 'unauthorized', '로그인이 필요해요.');

  if (method === 'GET' && path === '/me') return { status: 200, data: me(email) };
  if (method === 'POST' && path === '/me/consents') {
    db.consented.add(email);
    return { status: 201, data: me(email) };
  }
  if (method === 'PATCH' && path === '/me') {
    db.nick[email] = body.nickname.trim();
    return { status: 200, data: me(email) };
  }
  if (method === 'DELETE' && path === '/me') {
    const mine = Object.values(db.rooms).filter((r) => r.members.includes(email));
    mine.forEach((r) => delete db.rooms[r.id]);
    delete db.users[email];
    delete db.nick[email];
    db.consented.delete(email);
    return { status: 200, data: { deleted: true, closed_rooms: mine.length, apple_revoke: 'not_apple_user' } };
  }
  if (method === 'POST' && path === '/rooms') {
    const room = { id: `room-${Date.now()}`, code: newCode(), members: [email], created_at: new Date().toISOString() };
    db.rooms[room.id] = room;
    // 예시 친구가 5초 뒤에 들어와요.
    setTimeout(() => {
      if (room.members.length < 2) room.members.push(FRIEND.user_id);
    }, 5000);
    return { status: 201, data: roomOut(room, email) };
  }
  const join = path.match(/^\/rooms\/([^/]+)\/join$/);
  if (method === 'POST' && join) {
    const room = db.rooms[join[1]];
    if (!room || room.code !== clean(body.invite_code)) return fail(404, 'invite_not_found', '초대 코드를 찾을 수 없어요.');
    if (!room.members.includes(email)) {
      if (room.members.length >= 2) return fail(409, 'room_full', '방이 가득 찼어요.');
      room.members.push(email);
    }
    return { status: 200, data: roomOut(room, email) };
  }
  const read = path.match(/^\/rooms\/([^/]+)$/);
  if (method === 'GET' && read) {
    const room = db.rooms[read[1]];
    if (!room) return fail(404, 'room_not_found', '방을 찾을 수 없어요.');
    if (!room.members.includes(email)) return fail(403, 'not_room_member', '이 방의 참여자가 아니에요.');
    return { status: 200, data: roomOut(room, email) };
  }
  const times = path.match(/^\/rooms\/([^/]+)\/photo-times$/);
  if (times) {
    if (method === 'PUT') {
      const sent = db.photoTimes[times[1]];
      db.photoTimes[times[1]] = { minutes: body.minutes, at: sent?.at ?? Date.now() };
    }
    return { status: 200, data: demoPhotoTimes(db.photoTimes[times[1]]) };
  }
  return fail(404, 'not_found', '예시 모드에 없는 API예요.');
}
