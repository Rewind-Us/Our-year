// 화면 칸에 맞춰 받을 사진 크기(긴 변)예요. 서버는 최대 1280px로 보관해요.
export const COVER_WIDTH = 240; // 홈 표지(약 45pt)
export const CARD_WIDTH = 480; // 앨범, 회고 카드, 공개 승인 칸(약 140pt)

// 서버 사진(토큰이 있는 주소)에만 width를 붙여요. 휴대폰 사진(ph://, file://)은 그대로 써요.
export function sizedSource(uri, token, width) {
  if (!uri) return null;
  if (!token) return { uri };
  return { uri: width ? `${uri}?width=${width}` : uri, headers: { Authorization: token } };
}
