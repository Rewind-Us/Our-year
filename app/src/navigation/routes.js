import ConsentScreen from '../screens/ConsentScreen';
import EmailSignupScreen from '../screens/EmailSignupScreen';
import HomeScreen from '../screens/HomeScreen';
import InviteScreen from '../screens/InviteScreen';
import JoinCodeScreen from '../screens/JoinCodeScreen';
import LoginScreen from '../screens/LoginScreen';
import NotifyScreen from '../screens/NotifyScreen';
import ProfileScreen from '../screens/ProfileScreen';
import IconPickScreen from '../screens/IconPickScreen';
import ResetPasswordScreen from '../screens/ResetPasswordScreen';
import RoomScreen from '../screens/RoomScreen';
import SelectScreen from '../screens/SelectScreen';
import StartScreen from '../screens/StartScreen';
import StatusScreen from '../screens/StatusScreen';
import AlbumDetailScreen from '../screens/AlbumDetailScreen';
import AlbumMenuScreen from '../screens/AlbumMenuScreen';
import ApproveScreen from '../screens/ApproveScreen';
import CandidatesScreen from '../screens/CandidatesScreen';
import EmptyScreen from '../screens/EmptyScreen';
import ExportScreen from '../screens/ExportScreen';
import MyInfoScreen from '../screens/MyInfoScreen';
import ProfileEditScreen from '../screens/ProfileEditScreen';
import IconSettingsScreen from '../screens/IconSettingsScreen';
import RecapScreen from '../screens/RecapScreen';
import WaitConfirmScreen from '../screens/WaitConfirmScreen';
import YearbookScreen from '../screens/YearbookScreen';
import BucketInviteScreen from '../screens/BucketInviteScreen';
import BucketOursScreen from '../screens/BucketOursScreen';
import BucketScreen from '../screens/BucketScreen';
import HiddenShotsScreen from '../screens/HiddenShotsScreen';
import ShotCategoryScreen from '../screens/ShotCategoryScreen';
import ShotDetailScreen from '../screens/ShotDetailScreen';
import ShotsScreen from '../screens/ShotsScreen';
import WithdrawDoneScreen from '../screens/WithdrawDoneScreen';
import WithdrawScreen from '../screens/WithdrawScreen';

// 앱 화면 목록이에요. wireframe은 와이어프레임 번호예요.
// component가 없는 화면은 자리표시 화면(PlaceholderScreen)이 보여 줘요.
// devParams는 개발용 「화면 목록」에서 바로 열 때 쓰는 예시 값이에요.
export const routes = [
  // 1줄: 가입과 방 만들기
  { name: 'Start', wireframe: '01', title: '로그인', component: StartScreen },
  { name: 'Login', wireframe: '01.1', title: '기존 계정 로그인', component: LoginScreen },
  { name: 'ResetPassword', title: '비밀번호 재설정', component: ResetPasswordScreen },
  { name: 'EmailSignup', wireframe: '01.3', title: '이메일 가입', component: EmailSignupScreen },
  { name: 'Consent', wireframe: '01.2', title: '개인정보 동의, 사진 접근 권한', component: ConsentScreen },
  { name: 'Profile', wireframe: '01.5', title: '프로필 설정', component: ProfileScreen },
  { name: 'IconPick', wireframe: '01.6', title: '앱 아이콘 고르기', component: IconPickScreen },
  { name: 'Home', wireframe: '02, 08', title: '홈, 앨범 목록', component: HomeScreen },
  { name: 'JoinCode', wireframe: '02.2', title: '새 앨범 시트', component: JoinCodeScreen, presentation: 'transparentModal' },

  // 2줄: 초대, 방 대기, 사진 고르기, 분석 상태
  { name: 'Invite', wireframe: '02.5', title: '초대 받은 친구', component: InviteScreen, devParams: { code: 'K7Q2MX9P' } },
  { name: 'Room', wireframe: '03', title: '방 대기', component: RoomScreen, needsRoom: true },
  { name: 'Select', wireframe: '04', title: '사진 고르기', component: SelectScreen, needsRoom: true },
  { name: 'Notify', wireframe: '04.5', title: '알림 권한', component: NotifyScreen, needsRoom: true, devParams: { count: 12 } },
  { name: 'Status', wireframe: '05', title: '분석 상태', component: StatusScreen, needsRoom: true },

  // 3줄: 공개 승인부터 회고, 이어북, 공유까지 (서버 API가 없어 예시 흐름)
  { name: 'Approve', wireframe: '06', title: '공개 승인', component: ApproveScreen, needsRoom: true },
  { name: 'Candidates', wireframe: '06.5', title: '후보 확인', component: CandidatesScreen, needsRoom: true },
  { name: 'WaitConfirm', wireframe: '06.7', title: '친구 확인 대기', component: WaitConfirmScreen, needsRoom: true },
  { name: 'Recap', wireframe: '07', title: '회고 카드', component: RecapScreen, needsRoom: true },
  { name: 'Empty', wireframe: '07.5', title: '후보 없음, 분석 실패', component: EmptyScreen, needsRoom: true, devParams: { kind: 'analysis_failed' } },
  { name: 'Yearbook', wireframe: '07.8', title: '이어북', component: YearbookScreen, needsRoom: true },
  { name: 'Export', wireframe: '09', title: '공유 시트', component: ExportScreen, needsRoom: true, presentation: 'transparentModal', devParams: { from: 'recap' } },

  // 4줄: 앨범, 내 정보, 탈퇴
  { name: 'AlbumDetail', wireframe: '08.5', title: '앨범 상세', component: AlbumDetailScreen, needsRoom: true },
  { name: 'AlbumMenu', wireframe: '08.6', title: '앨범 옵션', component: AlbumMenuScreen, needsRoom: true, presentation: 'transparentModal' },
  { name: 'MyInfo', wireframe: '10', title: '내 정보', component: MyInfoScreen },
  { name: 'ProfileEdit', wireframe: '10.2', title: '프로필 수정', component: ProfileEditScreen },
  { name: 'IconSettings', wireframe: '10.3', title: '앱 아이콘 바꾸기', component: IconSettingsScreen },
  { name: 'Withdraw', wireframe: '13', title: '회원 탈퇴', component: WithdrawScreen },
  { name: 'WithdrawDone', wireframe: '13.1', title: '탈퇴 완료', component: WithdrawDoneScreen },

  // 5줄: 저장만 했던 올해(캡처), 내년 버킷리스트
  { name: 'Shots', wireframe: '11', title: '저장만 했던 올해', component: ShotsScreen },
  { name: 'ShotCategory', wireframe: '11.2', title: '관심사별 모아 보기', component: ShotCategoryScreen, devParams: { cat: 'travel' } },
  { name: 'ShotDetail', wireframe: '11.5', title: '관심사 다시 보기', component: ShotDetailScreen },
  { name: 'HiddenShots', wireframe: '11.6', title: '숨긴 캡처', component: HiddenShotsScreen },
  { name: 'Bucket', wireframe: '12', title: '내년 버킷리스트', component: BucketScreen },
  { name: 'BucketInvite', wireframe: '12.5', title: '친구에게 제안하기', component: BucketInviteScreen, presentation: 'transparentModal', devParams: { friend: '지수' } },
  { name: 'BucketOurs', wireframe: '12.7', title: '우리 버킷리스트', component: BucketOursScreen, devParams: { friend: '지수' } },
];

export const routeByName = Object.fromEntries(routes.map((route) => [route.name, route]));
