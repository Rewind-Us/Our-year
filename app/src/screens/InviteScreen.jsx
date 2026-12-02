import { useEffect, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';
import { cleanInviteCode, joinRoom, previewInvite } from '../api/endpoints';
import { useAuth } from '../auth/AuthProvider';
import Avatar from '../components/Avatar';
import Button from '../components/Button';
import { FormMessage } from '../components/FieldGroup';
import Screen from '../components/Screen';
import { savePendingInvite } from '../invite/pendingInvite';
import { setActiveRoom } from '../rooms/roomStore';
import { color, font, radius, space } from '../theme';
import { joinError, joinErrorMessage } from './joinErrors';

// 02.5 초대 받은 친구
// 초대 링크(ouryear://invite/코드)로 열려요. 로그인 없이 미리보기(GET /invites/{코드})를 보여 줘요.
// 가입한 사람은 바로 참여하고, 처음 온 사람은 코드를 기억해 두었다가 가입과 프로필을 마치면 들어가요.
export default function InviteScreen({ navigation, route }) {
  const code = cleanInviteCode(route.params?.code);
  const { status, me } = useAuth();
  const [preview, setPreview] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');

  const ready = status === 'signedIn' && me && !me.needs_consent && !me.needs_profile;

  useEffect(() => {
    let alive = true;
    previewInvite(code)
      .then((data) => alive && setPreview(data))
      .catch((error) => alive && setLoadError(joinError(error)));
    return () => {
      alive = false;
    };
  }, [code]);

  const close = () => {
    if (navigation.canGoBack()) navigation.goBack();
    else navigation.reset({ index: 0, routes: [{ name: status === 'signedIn' ? 'Home' : 'Start' }] });
  };

  const enter = async () => {
    if (!preview || busy) return;
    if (!ready) {
      // 가입, 동의, 프로필을 마친 뒤 이 방으로 들어오도록 기억해요.
      await savePendingInvite({ code, room_id: preview.room_id, owner_nickname: preview.owner_nickname });
      if (status === 'signedIn') {
        navigation.reset({ index: 0, routes: [{ name: me?.needs_consent ? 'Consent' : 'Profile' }] });
      } else {
        navigation.reset({ index: 0, routes: [{ name: 'Start' }] });
      }
      return;
    }
    setBusy(true);
    setMessage('');
    try {
      const room = await joinRoom(preview.room_id, code);
      await setActiveRoom(room);
      navigation.reset({ index: 1, routes: [{ name: 'Home' }, { name: 'Select', params: { roomId: room.id } }] });
    } catch (error) {
      setMessage(joinErrorMessage(error));
      setBusy(false);
    }
  };

  if (loadError) {
    return (
      <Screen
        onClose={close}
        eyebrow="초대장"
        title={loadError.title}
        description={loadError.body}
        footer={<Button label="닫기" onPress={close} />}
      />
    );
  }

  if (!preview) {
    return (
      <Screen onClose={close}>
        <View style={styles.loading}>
          <ActivityIndicator color={color.text} accessibilityLabel="초대장을 불러오는 중" />
        </View>
      </Screen>
    );
  }

  const owner = preview.owner_nickname || '친구';

  return (
    <Screen
      onClose={close}
      eyebrow="초대장이 도착했어요"
      title={`${owner}님이 올해를\n같이 이어 보자고 해요`}
      footer={
        // 꽉 찬 방이어도 이미 참여한 사람은 들어갈 수 있어서, 로그인을 마친 사람에게는 버튼을 열어 둬요.
        preview.is_full && !ready ? (
          <Button label="이미 두 사람이 들어간 방이에요" disabled />
        ) : (
          <>
            <Button label={busy ? '들어가는 중' : '방에 들어가기'} onPress={enter} disabled={busy} />
            {!ready ? <Text style={styles.note}>처음이라면 가입 후 바로 이 방으로 들어와요</Text> : null}
          </>
        )
      }
    >
      <View style={styles.card}>
        <View style={styles.people}>
          <View style={styles.person}>
            <Avatar name={owner} size={80} />
            <Text style={styles.name}>{owner}</Text>
          </View>
          <View style={styles.dash} />
          <View style={styles.person}>
            <Avatar dashed size={80} label="나" />
            <Text style={[styles.name, styles.muted]}>들어가기 전</Text>
          </View>
        </View>
        <View style={styles.codeRow}>
          <Text style={styles.codeLabel}>초대 코드</Text>
          <Text style={styles.code}>{preview.invite_code}</Text>
        </View>
      </View>

      <View style={styles.steps}>
        <Text style={styles.stepsTitle}>들어가면 이렇게 돼요</Text>
        <Text style={styles.stepsBody}>
          1. 각자 같이 보낸 날 사진을 골라요{'\n'}2. 같은 순간을 찾으면 둘 다 확인해요{'\n'}3. 두 시선을 담은 회고 카드가 생겨요
        </Text>
      </View>
      <FormMessage>{message}</FormMessage>
    </Screen>
  );
}

const styles = StyleSheet.create({
  loading: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  card: {
    marginTop: space.xl,
    paddingTop: 30,
    paddingBottom: 26,
    paddingHorizontal: 22,
    borderRadius: radius.card,
    borderWidth: 1.5,
    borderColor: color.text,
    gap: 22,
  },
  people: { flexDirection: 'row', alignItems: 'center' },
  person: { alignItems: 'center', gap: 8 },
  dash: { flex: 1, marginHorizontal: 8, marginBottom: 28, borderTopWidth: 1.5, borderStyle: 'dashed', borderColor: color.dashed },
  name: { fontSize: 14, fontWeight: '700', color: color.text },
  muted: { color: color.muted },
  codeRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 14,
    paddingHorizontal: space.md,
    borderRadius: 18,
    backgroundColor: color.soft,
  },
  codeLabel: { fontSize: 14, color: color.subtle },
  code: { fontSize: 20, fontWeight: '900', letterSpacing: 3, color: color.text },
  steps: { marginTop: 12, padding: 18, paddingHorizontal: 22, borderRadius: radius.card, backgroundColor: color.soft, gap: 10 },
  stepsTitle: { fontSize: 15, fontWeight: '800', color: color.text },
  stepsBody: { ...font.small, lineHeight: 22, color: color.subtle },
  note: { ...font.caption, color: color.muted, textAlign: 'center', paddingVertical: space.sm },
});
