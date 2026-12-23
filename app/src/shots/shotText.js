// 아이폰이 캡처에서 읽은 글자를 서버 요청 모양으로 바꿔요(KAN-128, POST /shots/text).
// 한도는 서버(server/app/shots.py)와 같은 값이에요. 모델은 앞쪽 512토큰만 봐서 잘려도 결과에 영향이 거의 없어요.
export const LINES_MAX = 1000;
export const LINE_MAX_LENGTH = 1000;

export function toShotText({ w, h, lines }) {
  return {
    w,
    h,
    lines: lines
      .filter((line) => line.t.trim())
      .slice(0, LINES_MAX)
      .map((line) => ({ ...line, t: [...line.t].slice(0, LINE_MAX_LENGTH).join('') })),
  };
}

export function shotTextBody(asset, ocr) {
  return {
    client_shot_id: asset.id,
    captured_at: new Date(asset.creationTime).toISOString(),
    consent: true,
    ocr,
  };
}
