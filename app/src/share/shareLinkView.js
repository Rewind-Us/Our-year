// 회고 공유 링크 문구(KAN-89). 서버 계약은 docs/share-api.md예요.

// 링크 버튼을 누른 뒤 보여 줄 문구와, 링크를 복사할지 정해요.
// 이름 뒤 조사(이/가)가 이름마다 달라서 문구에는 「친구」라고 써요.
export function shareLinkResult(link) {
  if (!link) return { copy: false, message: '링크를 만들지 못했어요. 잠시 후 다시 시도해 주세요.' };
  if (link.link_status === 'active') return { copy: true, message: '링크를 복사했어요. 링크를 가진 누구나 볼 수 있어요.' };
  if (link.link_status === 'pending_consent') {
    return { copy: false, message: '친구도 동의하면 링크가 열려요. 친구에게 알림을 보냈어요.' };
  }
  return { copy: false, message: '닫힌 링크예요. 다시 눌러 새 링크를 만들어 주세요.' };
}

// 공유 시트 위에 띄울 안내. 친구가 만든 링크에 아직 동의하지 않았을 때만 있어요.
export function shareLinkNotice(link) {
  if (!link || link.link_status !== 'pending_consent' || link.viewer_consented) return '';
  return '친구가 회고 공유 링크를 만들었어요. 링크 복사를 누르면 동의하고 링크가 열려요.';
}

// 링크 만들기 실패 문구.
export function shareLinkError(error) {
  if (error?.code === 'recap_not_ready') return '회고 카드가 생기면 링크로 공유할 수 있어요.';
  if (error?.code === 'partner_left') return '친구가 앨범을 나가서 링크를 만들 수 없어요.';
  if (error?.status === 0) return '인터넷 연결을 확인하고 다시 시도해 주세요.';
  return '링크를 만들지 못했어요. 잠시 후 다시 시도해 주세요.';
}
