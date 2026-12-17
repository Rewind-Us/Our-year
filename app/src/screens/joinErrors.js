// 초대 코드로 방에 들어갈 때 생기는 오류를 화면 문구로 바꿔요. (와이어프레임 02.2)
export function joinError(error) {
  switch (error?.code) {
    case 'invite_not_found':
    case 'validation_error':
      return { title: '이 코드로 된 방이 없어요', body: '친구에게 받은 코드를 다시 확인해 주세요.' };
    case 'room_full':
      return { title: '이미 두 사람이 들어간 방이에요', body: '첫 베타는 한 방에 두 명까지 함께할 수 있어요.' };
    case 'consent_required':
    case 'profile_required':
      return { title: '프로필을 먼저 만들어 주세요', body: '동의와 닉네임을 마치면 들어갈 수 있어요.' };
    case 'network_error':
      return { title: '서버에 연결하지 못했어요', body: '인터넷 연결을 확인해 주세요.' };
    default:
      return { title: '방에 들어가지 못했어요', body: '다시 확인해 주세요.' };
  }
}

export function joinErrorMessage(error) {
  const { title, body } = joinError(error);
  return `${title} ${body}`;
}
