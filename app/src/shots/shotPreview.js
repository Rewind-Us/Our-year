// 캡처 그림을 찾을 곳을 순서대로 돌려줘요(KAN-128). 앞의 것을 못 불러오면 다음 것을 써요.
// 1. 이 휴대폰의 사진첩: client_shot_id가 사진첩 ID예요. 사진을 지웠거나 다른 휴대폰이면 없어요.
// 2. 서버: 예전에 이미지로 올린 캡처만 있어요. 글자만 올린 캡처는 preview_url이 null이에요.
export function previewSources(shot, { apiUrl, authorization, library, width }) {
  const sources = [];
  if (library && shot.client_shot_id) sources.push({ uri: `ph://${shot.client_shot_id}` });
  const path = `/shots/${encodeURIComponent(shot.shot_id)}/preview`;
  // 로그인 토큰은 우리 서버의 미리보기 주소에만 보내요.
  if (authorization && shot.preview_url === path) {
    sources.push({ uri: `${apiUrl}${path}${width ? `?width=${width}` : ''}`, headers: { Authorization: authorization } });
  }
  return sources;
}
