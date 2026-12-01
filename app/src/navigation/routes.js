// 와이어프레임 01~07 화면 목록과 화면끼리 이어지는 버튼이에요.
// 지금은 모든 화면이 자리표시 화면(PlaceholderScreen)이에요.
// 각 화면을 실제로 만들 때 screens/에 파일을 만들고 component에 넣어요.
//
// next: 아래 버튼 목록. to는 이동할 화면 이름, reset은 뒤로 가기 기록을 지우고 이동해요.

export const routes = [
  {
    name: 'Start',
    wireframe: '01',
    title: '올해 우리는',
    description: '같은 날, 서로 다른 시선',
    hideHeader: true,
    next: [
      { label: '이메일로 가입하기', to: 'EmailSignup', variant: 'secondary' },
      { label: '로그인', to: 'Login', variant: 'text' },
    ],
  },
  {
    name: 'Login',
    wireframe: '01.1',
    eyebrow: '다시 오셨네요.',
    title: '로그인',
    next: [
      { label: '로그인', to: 'Home', reset: true },
      { label: '가입하기', to: 'EmailSignup', variant: 'text' },
    ],
  },
  {
    name: 'EmailSignup',
    wireframe: '01.3',
    eyebrow: '처음 오셨네요.',
    title: '이메일로 가입하기',
    next: [{ label: '다음', to: 'Consent' }],
  },
  {
    name: 'Consent',
    wireframe: '01.2',
    eyebrow: '시작하기 전에',
    title: '사진은 이렇게 다뤄요',
    next: [{ label: '동의하고 계속', to: 'Profile' }],
  },
  {
    name: 'Profile',
    wireframe: '01.5',
    eyebrow: '처음 오셨네요.',
    title: '친구에게 보일\n프로필을 만들어요',
    next: [{ label: '시작하기', to: 'Home', reset: true }],
  },
  {
    name: 'Home',
    wireframe: '02',
    title: '아직 앨범이 없어요',
    description: '친구와 방을 만들고 같이 보낸 날 사진을 고르면 첫 앨범이 생겨요.',
    hideBack: true,
    next: [
      { label: '새 방 만들기', to: 'Room' },
      { label: '초대 코드로 참여', to: 'JoinCode', variant: 'secondary' },
    ],
  },
  {
    name: 'JoinCode',
    wireframe: '02.2',
    title: '새 앨범',
    description: '새 방을 만들거나 친구에게 받은 코드로 참여해요.',
    presentation: 'modal',
    next: [
      { label: '새 방 만들기', to: 'Room', variant: 'secondary' },
      { label: '참여하기', to: 'Select' },
    ],
  },
  {
    name: 'Invite',
    wireframe: '02.5',
    eyebrow: '초대장이 도착했어요',
    title: '올해를\n같이 이어 보자고 해요',
    next: [{ label: '방에 들어가기', to: 'Select' }],
  },
  {
    name: 'Room',
    wireframe: '03',
    title: '친구를\n기다리고 있어요',
    description: '친구가 들어오면 사진을 고를 수 있어요.',
    next: [{ label: '사진 고르기', to: 'Select' }],
  },
  {
    name: 'Select',
    wireframe: '04',
    title: '사진 고르기',
    description: '달별로, 연도별로 한 번에 고를 수 있어요.',
    next: [{ label: '분석에 동의하고 제출', to: 'Notify' }],
  },
  {
    name: 'Notify',
    wireframe: '04.5',
    title: '친구가 다 고르면\n알려 드릴까요?',
    description: '기다리는 동안 앱을 닫아도 돼요.',
    next: [
      { label: '알림 받기', to: 'Status', replace: true },
      { label: '나중에 할게요', to: 'Status', variant: 'text', replace: true },
    ],
  },
  {
    name: 'Status',
    wireframe: '05',
    title: '같이 보낸 순간을\n찾고 있어요',
    next: [
      { label: '공개할 사진 고르기', to: 'Approve' },
      { label: '분석 실패 화면 보기', to: 'Empty', variant: 'text' },
    ],
  },
  {
    name: 'Approve',
    wireframe: '06',
    title: '친구에게 보여 줄\n사진을 골라요',
    description: '공개한 사진만 친구 화면과 후보에 나와요.',
    next: [{ label: '승인하고 후보 보기', to: 'Candidates' }],
  },
  {
    name: 'Candidates',
    wireframe: '06.5',
    title: '같은 순간이 맞나요?',
    next: [
      { label: '확인 마치기', to: 'WaitConfirm' },
      { label: '사진 다시 고르기', to: 'Select', variant: 'text' },
    ],
  },
  {
    name: 'WaitConfirm',
    wireframe: '06.7',
    title: '친구가\n확인하고 있어요',
    description: '둘 다 "맞아요"를 누른 순간만 회고에 담겨요.',
    next: [{ label: '회고 카드 보기', to: 'Recap' }],
  },
  {
    name: 'Recap',
    wireframe: '07',
    title: '회고 카드',
    next: [{ label: '완료', to: 'Home', reset: true }],
  },
  {
    name: 'Empty',
    wireframe: '07.5',
    title: '같이 보낸 순간을\n찾지 못했어요',
    description: '같은 날 함께 있었던 사진으로 다시 골라 보세요.',
    next: [
      { label: '다시 고르기', to: 'Select' },
      { label: '앨범으로', to: 'Home', variant: 'text', reset: true },
    ],
  },
];

export const routeByName = Object.fromEntries(routes.map((route) => [route.name, route]));
