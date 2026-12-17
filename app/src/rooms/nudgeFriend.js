import { Share } from 'react-native';

// 기다리는 화면에서 친구를 한 번 더 불러요(1.1). 친구는 이미 방에 있어서 링크 없이 문구만 보내요.
// kind: 'submit'(사진 고르기를 기다릴 때), 'confirm'(같은 순간 확인을 기다릴 때)
export function nudgeFriend(kind, myName) {
  const who = myName && myName !== '나' ? `${myName}님이` : '친구가';
  const ask = kind === 'confirm'
    ? '앱을 열어 같은 순간이 맞는지 확인해 주세요.'
    : '앱을 열어 같이 보낸 날 사진을 골라 주세요.';
  return Share.share({ message: `${who} 「올해 우리는」에서 기다리고 있어요.\n${ask}` }).catch(() => {});
}
