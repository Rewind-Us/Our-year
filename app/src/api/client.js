import { API_URL, DEMO_MODE } from '../config';
import { demoServer } from '../dev/demoBackend';

// 서버 호출은 모두 이 파일을 거쳐요.
// 필드 이름은 서버와 같은 snake_case를 그대로 써요. 이름을 바꿔 주는 코드는 두지 않아요.

let tokenProvider = async () => null;

// AuthProvider가 Supabase 세션의 access token을 돌려주는 함수를 등록해요.
export function setTokenProvider(provider) {
  tokenProvider = provider;
}

export async function getAuthorizationHeaders() {
  const token = await tokenProvider();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export class ApiError extends Error {
  constructor({ status, code, message, body }) {
    super(message || code || `HTTP ${status}`);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.body = body;
  }
}

// 서버 오류는 {"detail": {"code": "...", "message": "..."}} 모양이에요.
// FastAPI 입력 검사 오류(422)는 detail이 배열이라 code를 validation_error로 맞춰요.
function readError(status, body) {
  const detail = body && body.detail;
  if (detail && typeof detail === 'object' && !Array.isArray(detail)) {
    return { code: detail.code, message: detail.message };
  }
  if (Array.isArray(detail)) return { code: 'validation_error' };
  if (typeof detail === 'string') return { code: 'error', message: detail };
  return { code: status >= 500 ? 'server_error' : 'error' };
}

export async function request(path, { method = 'GET', body, auth = true, signal } = {}) {
  const headers = { Accept: 'application/json' };
  const isForm = body instanceof FormData;
  if (body !== undefined && !isForm) headers['Content-Type'] = 'application/json';
  if (auth) Object.assign(headers, await getAuthorizationHeaders());

  if (DEMO_MODE) {
    const token = auth ? await tokenProvider() : null;
    const { status, data } = await demoServer(method, path, body, token);
    if (status >= 400) throw new ApiError({ status, ...readError(status, data), body: data });
    return data;
  }

  let response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      headers,
      body: isForm || body === undefined ? body : JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (error && error.name === 'AbortError') throw error;
    throw new ApiError({ status: 0, code: 'network_error', message: '서버에 연결하지 못했어요.' });
  }

  const text = await response.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = text;
    }
  }

  if (!response.ok) {
    throw new ApiError({ status: response.status, ...readError(response.status, data), body: data });
  }
  return data;
}

export const api = {
  get: (path, options) => request(path, { ...options, method: 'GET' }),
  post: (path, body, options) => request(path, { ...options, method: 'POST', body }),
  put: (path, body, options) => request(path, { ...options, method: 'PUT', body }),
  patch: (path, body, options) => request(path, { ...options, method: 'PATCH', body }),
  delete: (path, body, options) => request(path, { ...options, method: 'DELETE', body }),
};
