import * as Notifications from 'expo-notifications';
import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import Button from '../components/Button';
import Screen from '../components/Screen';
import SketchBorder from '../components/SketchBorder';
import { requestNotifications } from '../push/pushTokens';
import { color, space } from '../theme';

// 04.5 알림 권한
// 아직 알림 권한을 묻지 않았을 때만 보여 줘요. 이미 정했으면 바로 다음 화면으로 넘어가요.
// 두 군데서 열려요(1.1). 방을 만든 직후(after: 'room')면 방 화면으로, 사진을 제출한 뒤면 분석 상태로 가요.
// 허용하면 푸시 토큰을 서버에 등록해요(KAN-83). 실제 발송에는 EAS에 올린 Apple 푸시 키가 필요해요.
// 방을 만든 직후에 보여 줄 예시예요. 이름은 예시예요.
const ROOM_EXAMPLES = [
  { time: '지금', text: '민지님이 들어왔어요. 이제 같이 보낸 날 사진을 골라 보세요.' },
  { time: '3분 전', text: '친구가 사진을 다 골랐어요. 분석을 시작할게요.' },
  { time: '1시간 전', text: '같이 보낸 순간을 찾았어요. 확인해 볼까요?' },
];

const EXAMPLES = [
  { time: '지금', text: '친구가 사진을 다 골랐어요. 분석을 시작할게요.' },
  // 후보 수는 분석이 끝나야 알 수 있어요(최대 24개). 예시라서 개수는 적지 않아요.
  { time: '3분 전', text: '같이 보낸 순간을 찾았어요. 확인해 볼까요?' },
  { time: '1시간 전', text: '친구도 확인을 마쳤어요. 회고 카드가 완성됐어요.' },
];

export default function NotifyScreen({ navigation, route }) {
  const { roomId, count, after, room } = route.params;
  const afterRoom = after === 'room';
  const [busy, setBusy] = useState(false);

  const next = () => (afterRoom ? navigation.replace('Room', { roomId, room }) : navigation.replace('Status', { roomId }));

  useEffect(() => {
    Notifications.getPermissionsAsync()
      .then((p) => {
        if (p.status !== 'undetermined') next();
      })
      .catch(() => {});
    // 처음 한 번만 확인해요.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const allow = async () => {
    setBusy(true);
    try {
      // 허용하면 바로 토큰을 등록해요. 실패해도 다음 로그인 때 다시 등록해요.
      await requestNotifications();
    } catch {
      // 권한 창을 못 띄워도 넘어가요.
    }
    next();
  };

  return (
    <Screen
      headerTitle=" "
      eyebrow={afterRoom ? '방을 만들었어요' : `사진 ${count}장을 제출했어요`}
      title={afterRoom ? '친구가 들어오면\n알려 드릴까요?' : '친구가 다 고르면\n알려 드릴까요?'}
      description={afterRoom ? '친구를 기다리는 동안 앱을 닫아도 돼요. 이럴 때만 알려 드려요.' : '기다리는 동안 앱을 닫아도 돼요. 이럴 때만 알려 드려요.'}
      footer={
        <>
          <Button label="알림 받기" onPress={allow} disabled={busy} />
          <Button label="나중에 할게요" variant="text" onPress={next} style={styles.later} />
        </>
      }
    >
      <View style={styles.list}>
        {(afterRoom ? ROOM_EXAMPLES : EXAMPLES).map((item, index) => (
          <View key={item.time} style={[styles.card, { opacity: 1 - index * 0.25 }]}>
            <SketchBorder corner={22} />
            <View style={styles.icon} />
            <View style={styles.body}>
              <View style={styles.head}>
                <Text style={styles.app}>올해 우리는</Text>
                <Text style={styles.time}>{item.time}</Text>
              </View>
              <Text style={styles.text}>{item.text}</Text>
            </View>
          </View>
        ))}
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  list: { marginTop: 26, gap: space.sm },
  later: { minHeight: 48 },
  card: { flexDirection: 'row', gap: 12, padding: 14, borderRadius: 22, backgroundColor: color.soft },
  icon: { width: 38, height: 38, borderRadius: 10, backgroundColor: color.text },
  body: { flex: 1, gap: 3 },
  head: { flexDirection: 'row', justifyContent: 'space-between' },
  app: { fontSize: 13, fontWeight: '700', color: color.text },
  time: { fontSize: 13, color: color.muted },
  text: { fontSize: 14, lineHeight: 20, color: color.text },
});
