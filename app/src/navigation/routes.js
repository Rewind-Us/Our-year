import ConsentScreen from '../screens/ConsentScreen';
import EmailSignupScreen from '../screens/EmailSignupScreen';
import HomeScreen from '../screens/HomeScreen';
import InviteScreen from '../screens/InviteScreen';
import JoinCodeScreen from '../screens/JoinCodeScreen';
import LoginScreen from '../screens/LoginScreen';
import NotifyScreen from '../screens/NotifyScreen';
import ProfileScreen from '../screens/ProfileScreen';
import RoomScreen from '../screens/RoomScreen';
import SelectScreen from '../screens/SelectScreen';
import StartScreen from '../screens/StartScreen';
import StatusScreen from '../screens/StatusScreen';

// 앱 화면 목록이에요. wireframe은 와이어프레임 번호예요.
// component가 없는 화면은 자리표시 화면(PlaceholderScreen)이 보여 줘요. (06 이후는 다음 작업)
// devParams는 개발용 「화면 목록」에서 바로 열 때 쓰는 예시 값이에요.
export const routes = [
  // 1줄: 가입과 방 만들기
  { name: 'Start', wireframe: '01', title: '로그인', component: StartScreen },
  { name: 'Login', wireframe: '01.1', title: '기존 계정 로그인', component: LoginScreen },
  { name: 'EmailSignup', wireframe: '01.3', title: '이메일 가입', component: EmailSignupScreen },
  { name: 'Consent', wireframe: '01.2', title: '개인정보 동의, 사진 접근 권한', component: ConsentScreen },
  { name: 'Profile', wireframe: '01.5', title: '프로필 설정', component: ProfileScreen },
  { name: 'Home', wireframe: '02', title: '홈', component: HomeScreen },
  { name: 'JoinCode', wireframe: '02.2', title: '새 앨범 시트', component: JoinCodeScreen, presentation: 'transparentModal' },

  // 2줄: 초대, 방 대기, 사진 고르기, 분석 상태
  { name: 'Invite', wireframe: '02.5', title: '초대 받은 친구', component: InviteScreen, devParams: { code: 'K7Q2MX9P' } },
  { name: 'Room', wireframe: '03', title: '방 대기', component: RoomScreen, needsRoom: true },
  { name: 'Select', wireframe: '04', title: '사진 고르기', component: SelectScreen, needsRoom: true },
  { name: 'Notify', wireframe: '04.5', title: '알림 권한', component: NotifyScreen, needsRoom: true, devParams: { count: 12 } },
  { name: 'Status', wireframe: '05', title: '분석 상태', component: StatusScreen, needsRoom: true },

  // 3줄: 다음 작업
  { name: 'Approve', wireframe: '06', title: '공개 승인' },
  { name: 'Candidates', wireframe: '06.5', title: '후보 확인' },
  { name: 'WaitConfirm', wireframe: '06.7', title: '친구 확인 대기' },
  { name: 'Recap', wireframe: '07', title: '회고 카드' },
  { name: 'Empty', wireframe: '07.5', title: '후보 없음, 분석 실패' },
];

export const routeByName = Object.fromEntries(routes.map((route) => [route.name, route]));
