// 아래 탭(앨범, 캡처, 내 정보)으로 화면을 바꿀 때 쓰는 규칙이에요(KAN-104).
// 탭은 스택을 새로 시작(reset)해서 바꾸는데, native stack은 이걸 화면 교체로 보고 새 화면을 옆에서 밀어 넣어요.
// 일반 iOS 탭처럼 바로 바뀌도록, 탭으로 연 화면에만 표시를 남기고 그때는 애니메이션을 꺼요.
export const TAB_SWITCH_PARAM = 'viaTab';

export function tabReset(key) {
  return { index: 0, routes: [{ name: key, params: { [TAB_SWITCH_PARAM]: true } }] };
}

export function tabSwitchOptions(params) {
  return params?.[TAB_SWITCH_PARAM] ? { animation: 'none' } : {};
}
