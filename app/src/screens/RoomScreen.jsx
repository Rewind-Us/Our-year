import * as Clipboard from 'expo-clipboard';
import { useFocusEffect } from '@react-navigation/native';
import { useCallback, useState } from 'react';
import { ActivityIndicator, Pressable, Share, StyleSheet, Text, View } from 'react-native';
import { getRoom } from '../api/endpoints';
import Avatar from '../components/Avatar';
import Button from '../components/Button';
import { FormMessage } from '../components/FieldGroup';
import Screen from '../components/Screen';
import SketchCard from '../components/SketchCard';
import Svg, { Path, Rect } from 'react-native-svg';
import { DEMO_MODE } from '../config';
import { inviteLink } from '../invite/pendingInvite';
import { removeRoom } from '../rooms/roomStore';
import { color, space } from '../theme';

// 03 방 대기
// 방 정보를 GET /rooms/{id}로 불러오고, 친구가 들어올 때까지 3초마다 다시 확인해요.
const POLL_MS = 3000;

export default function RoomScreen({ navigation, route }) {
  const { roomId } = route.params;
  const [room, setRoom] = useState(route.params.room || null);
  const [message, setMessage] = useState('');
  const [copied, setCopied] = useState(false);

  useFocusEffect(
    useCallback(() => {
      let alive = true;
      let timer = null;
      const load = async () => {
        try {
          const data = await getRoom(roomId);
          if (!alive) return;
          setRoom(data);
          setMessage('');
          if (data.members.length < data.capacity) timer = setTimeout(load, POLL_MS);
        } catch (error) {
          if (!alive) return;
          if (error.code === 'room_not_found' || error.code === 'not_room_member') {
            // 없어졌거나 내가 참여자가 아닌 방이에요. 기억해 둔 방을 지우고 다시 확인하지 않아요.
            await removeRoom(roomId);
            setMessage('이 방을 찾을 수 없어요. 홈에서 새 방을 만들어 주세요.');
            return;
          }
          setMessage(error.code === 'network_error' ? '서버에 연결하지 못했어요. 다시 확인하고 있어요.' : error.message);
          timer = setTimeout(load, POLL_MS);
        }
      };
      load();
      return () => {
        alive = false;
        if (timer) clearTimeout(timer);
      };
    }, [roomId]),
  );

  const back = () => {
    if (navigation.canGoBack()) navigation.goBack();
    else navigation.reset({ index: 0, routes: [{ name: 'Home' }] });
  };

  if (!room) {
    return (
      <Screen onBack={back}>
        <View style={styles.loading}>
          <ActivityIndicator color={color.text} accessibilityLabel="방을 불러오는 중" />
        </View>
        <FormMessage>{message}</FormMessage>
      </Screen>
    );
  }

  const me = room.members.find((m) => m.is_me) || room.members[0];
  const friend = room.members.find((m) => !m.is_me);
  const joined = Boolean(friend);
  const submitted = !DEMO_MODE && me?.submission_status === 'submitted';

  const copy = async () => {
    await Clipboard.setStringAsync(room.invite_code);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  const share = () => {
    const link = inviteLink(room.invite_code);
    Share.share({
      message: `${me?.nickname ? `${me.nickname}님이` : '친구가'} 초대했어요.\n같은 날 찍은 사진을 모아 함께한 순간을 찾아봐요.\n초대 코드: ${room.invite_code}\n${link}`,
    }).catch(() => {});
  };

  return (
    <Screen
      onBack={back}
      eyebrow={joined ? '둘 다 모였어요' : '방을 만들었어요.'}
      title={joined ? `${friend.nickname || '친구'}님이\n들어왔어요` : '친구를\n기다리고 있어요'}
      footer={
        <View style={styles.footerStack}>
          {/* 캔버스 03처럼 아래 버튼 바로 위에 둬요(KAN-76). */}
          <Button label="기다리는 동안 이어북 만들기" variant="secondary" onPress={() =>
            navigation.navigate('Yearbook', { roomId, personalFirst: true, returnTo: 'Room' })} />
          <View style={styles.footer}>
            <Button label="링크 공유" variant="outline" onPress={share} style={styles.half} />
            <Button
              label={submitted ? "제출 상태 보기" : "사진 고르기"}
              onPress={() => navigation.navigate(submitted ? 'Status' : 'Select', { roomId })}
              disabled={!joined}
              style={styles.half}
            />
          </View>
        </View>
      }
    >
      <SketchCard style={styles.card}>
        <View style={styles.person}>
          <Avatar name={me?.nickname} size={72} />
          <Text style={styles.name}>{me?.nickname || '나'}</Text>
        </View>
        <View style={styles.lines}>
          <View style={[styles.line, styles.lineSolid]} />
          <View style={[styles.line, joined ? styles.lineSolid : styles.lineDashed]} />
        </View>
        <View style={styles.person}>
          {joined ? <Avatar name={friend.nickname} size={72} /> : <Avatar dashed size={72} label="＋" />}
          <Text style={[styles.name, !joined && styles.muted]}>{joined ? friend.nickname : '대기 중'}</Text>
        </View>
      </SketchCard>

      <SketchCard style={styles.codeBox}>
        <Text style={styles.codeLabel}>초대 코드</Text>
        <Text style={styles.code} adjustsFontSizeToFit numberOfLines={1}>{room.invite_code}</Text>
        <View style={styles.codeFoot}>
          <Text style={styles.codeNote}>
            {joined ? '이제 각자 사진을 고르면 돼요.' : '친구가 들어오면 사진을 고를 수 있어요.'}
          </Text>
          <Pressable accessibilityRole="button" onPress={copy} style={styles.copy}>
            <Text style={styles.copyText}>{copied ? '복사됨' : '복사'}</Text>
            <Svg width={22} height={22} viewBox="0 0 24 24" fill="none" stroke={color.text} strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round">
              <Rect x={8} y={8} width={12} height={12} rx={2} />
              <Path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3" />
            </Svg>
          </Pressable>
        </View>
      </SketchCard>
      {/* 제목 바로 아래에 붙어 있던 버튼을 초대 코드 아래로 내렸어요(KAN-122). 친구를 기다리는 동안 할 다음 일이에요. */}
      <View style={styles.yearbook}>
        <Text style={styles.yearbookNote}>친구를 기다리는 동안 내 사진으로 올해를 먼저 묶어 볼 수 있어요.</Text>
        <Button label="기다리는 동안 이어북 만들기" variant="secondary" onPress={() =>
          navigation.navigate('Yearbook', { roomId, personalFirst: true, returnTo: 'Room' })} />
      </View>
      <FormMessage>{message}</FormMessage>
    </Screen>
  );
}

const styles = StyleSheet.create({
  loading: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  yearbook: { marginTop: 28, gap: 10 },
  yearbookNote: { fontSize: 14, lineHeight: 20, color: color.subtle, textAlign: 'center' },
  card: {
    marginTop: 28,
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 26,
    paddingHorizontal: 22,
  },
  person: { alignItems: 'center', gap: 10 },
  name: { fontSize: 14, fontWeight: '700', color: color.text },
  muted: { color: color.muted },
  lines: { flex: 1, flexDirection: 'row', marginHorizontal: space.sm, marginBottom: 30 },
  line: { flex: 1, borderTopWidth: 1.5 },
  lineSolid: { borderColor: color.text },
  lineDashed: { borderColor: color.dashedLight, borderStyle: 'dashed' },
  codeBox: {
    marginTop: 12,
    paddingVertical: 20,
    paddingHorizontal: 22,
    gap: 6,
  },
  codeLabel: { fontSize: 14, color: color.subtle },
  code: { fontSize: 56, fontWeight: '900', letterSpacing: 6, lineHeight: 62, color: color.text },
  codeFoot: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: 6 },
  codeNote: { flex: 1, fontSize: 13, color: color.subtle },
  copy: { height: 44, flexDirection: 'row', alignItems: 'center', gap: 8, paddingLeft: space.md },
  copyText: { fontSize: 16, fontWeight: '700', color: color.text },
  footerStack: { gap: 12 },
  footer: { flexDirection: 'row', gap: 10 },
  half: { flex: 1 },
});
