import { Image } from 'expo-image';
import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { joinRoomByCode, updateProfile } from '../api/endpoints';
import { useAuth } from '../auth/AuthProvider';
import { takeAppleName } from '../auth/appleSignIn';
import Svg, { Circle, Path } from 'react-native-svg';
import Button from '../components/Button';
import { FormMessage } from '../components/FieldGroup';
import Screen from '../components/Screen';
import SketchBorder from '../components/SketchBorder';
import SketchCard from '../components/SketchCard';
import SketchPill from '../components/SketchPill';
import { NICKNAME_MAX_LENGTH } from '../config';
import { inviteFromClipboard } from '../invite/clipboardInvite';
import { clearPendingInvite, loadPendingInvite } from '../invite/pendingInvite';
import { getProfilePhoto, pickProfilePhoto } from '../profile/profilePhoto';
import { setActiveRoom } from '../rooms/roomStore';
import { color, font, radius } from '../theme';
import { joinErrorMessage } from './joinErrors';

// 01.5 프로필 설정
// 닉네임을 저장하고(PATCH /me), 초대 링크로 왔으면 그 방으로 바로 들어가요. 아니면 01.6 앱 아이콘 고르기로 가요.
// 프로필 사진은 앨범에서 골라 보여 주지만, 서버에 사진 저장 API가 없어서 이 휴대폰에만 기억해요.
// 사진이 없을 때 보이는 손그림 사람 모양
const PERSON_HEAD = 'M15.9 8.0 C15.9 8.5 15.8 9.2 15.6 9.7 C15.3 10.2 14.9 10.8 14.4 11.2 C14.0 11.6 13.3 11.9 12.7 12.0 C12.1 12.1 11.4 12.0 10.8 11.8 C10.2 11.6 9.8 11.3 9.4 10.9 C9.0 10.5 8.8 10.0 8.6 9.6 C8.3 9.2 8.2 8.8 8.2 8.3 C8.1 7.8 8.0 7.1 8.2 6.5 C8.5 6.0 9.3 5.4 9.7 5.0 C10.1 4.6 10.3 4.2 10.8 4.1 C11.4 3.9 12.4 3.9 13.0 4.0 C13.6 4.1 13.9 4.3 14.3 4.8 C14.7 5.2 15.2 5.9 15.4 6.4 C15.7 7.0 15.9 7.4 15.9 8.0 Z';
const PERSON_BODY = 'M4.0 21.2 C4.2 20.6 4.5 18.4 5.3 17.5 C6.1 16.5 7.5 16.0 8.7 15.5 C9.8 15.1 11.0 14.8 12.1 14.8 C13.2 14.7 14.1 14.9 15.3 15.3 C16.5 15.8 18.4 16.5 19.2 17.4 C19.9 18.4 19.9 20.3 20.0 20.9';

export default function ProfileScreen({ navigation }) {
  const { me, setMe } = useAuth();
  const [nickname, setNickname] = useState(me?.nickname || '');
  const [invite, setInvite] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');

  const [photo, setPhoto] = useState(null);

  useEffect(() => {
    // 초대 링크로 들어온 적이 없으면, 초대 웹 페이지에서 복사한 코드가 있는지 한 번 봐요(1.1).
    loadPendingInvite().then(async (saved) => setInvite(saved || (await inviteFromClipboard())));
    getProfilePhoto().then(setPhoto);
    // Apple로 처음 가입하면 Apple이 준 이름을 닉네임 기본값으로 넣어요(KAN-82). 사용자가 바꿀 수 있어요.
    takeAppleName().then((name) => {
      if (name) setNickname((current) => current || name.slice(0, NICKNAME_MAX_LENGTH));
    });
  }, []);

  const pickPhoto = async () => {
    try {
      const uri = await pickProfilePhoto();
      if (uri) setPhoto(uri);
    } catch {
      setMessage('사진을 불러오지 못했어요.');
    }
  };

  const trimmed = nickname.trim();
  const ready = trimmed.length > 0;

  const submit = async () => {
    if (!ready || busy) return;
    setBusy(true);
    setMessage('');
    try {
      const updated = await updateProfile({ nickname: trimmed });
      setMe(updated);
      if (invite) {
        try {
          const room = await joinRoomByCode(invite.code);
          await clearPendingInvite();
          await setActiveRoom(room);
          navigation.reset({ index: 1, routes: [{ name: 'Home' }, { name: 'Select', params: { roomId: room.id } }] });
          return;
        } catch (error) {
          // 방에 못 들어가면 안내를 보여 주고, 버튼은 「다음」으로 바뀌어 01.6으로 가요.
          await clearPendingInvite();
          setInvite(null);
          setMessage(joinErrorMessage(error));
          setBusy(false);
          return;
        }
      }
      // 마지막 단계 01.6 앱 아이콘 고르기로 가요(KAN-127). 초대로 온 친구는 바로 방으로 가요.
      navigation.navigate('IconPick');
      setBusy(false);
    } catch (error) {
      setMessage(error.message || '저장하지 못했어요. 다시 시도해 주세요.');
      setBusy(false);
    }
  };

  const buttonLabel = invite ? `${invite.owner_nickname || '친구'}님 방으로 들어가기` : '다음';

  return (
    <Screen
      onBack={navigation.canGoBack() ? navigation.goBack : undefined}
      headerRight={<Text style={styles.step}>1 / 2</Text>}
      eyebrow="처음 오셨네요."
      title={'친구에게 보일\n프로필을 만들어요'}
      footer={
        ready ? (
          <Button label={busy ? '저장하는 중' : buttonLabel} onPress={submit} disabled={busy} />
        ) : (
          <Button label="닉네임을 입력해 주세요" disabled />
        )
      }
    >
      <View style={styles.photoWrap}>
        <Pressable accessibilityRole="button" accessibilityLabel="프로필 사진 선택" onPress={pickPhoto} style={styles.photo}>
          {photo ? <Image source={{ uri: photo }} style={styles.photoImage} contentFit="cover" /> : (
            <Svg width={48} height={48} viewBox="0 0 24 24" fill="none" stroke="#8E8E93" strokeWidth={1.4} strokeLinecap="round" strokeLinejoin="round">
              <Path d={PERSON_HEAD} />
              <Path d={PERSON_BODY} />
            </Svg>
          )}
          <SketchBorder corner={66} />
        </Pressable>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="프로필 사진 선택"
          onPress={pickPhoto}
          style={styles.camera}
        >
          <SketchPill round />
          {/* 바탕 위에 보이도록 View로 감싸요(웹에서는 그냥 둔 svg가 바탕 아래로 가요). */}
          <View>
            <Svg width={18} height={18} viewBox="0 0 24 24" fill="none" stroke={color.onPrimary} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
              <Path d="M4 8h3l2-3h6l2 3h3v11H4z" />
              <Circle cx={12} cy={13} r={3.5} />
            </Svg>
          </View>
        </Pressable>
      </View>
      {/* 프로필 사진은 서버에 올리지 않아요(1.1에서 문구로 알려요). 친구 화면에는 닉네임에 맞춘 손그림 얼굴이 보여요. */}
      <Text style={styles.photoNote}>사진은 내 휴대폰에서만 보여요. 친구에게는 손그림 얼굴로 보여요.</Text>

      <SketchCard corner={radius.field} style={styles.field}>
        <Text style={styles.label}>닉네임</Text>
        <View style={styles.inputRow}>
          <TextInput
            accessibilityLabel="닉네임"
            value={nickname}
            onChangeText={(text) => setNickname(text.slice(0, NICKNAME_MAX_LENGTH))}
            placeholder="친구에게 보일 이름"
            placeholderTextColor={color.muted}
            maxLength={NICKNAME_MAX_LENGTH}
            style={styles.input}
            returnKeyType="done"
            onSubmitEditing={submit}
          />
          <Text style={styles.count}>{nickname.length}/{NICKNAME_MAX_LENGTH}</Text>
        </View>
      </SketchCard>
      <FormMessage>{message}</FormMessage>
    </Screen>
  );
}

const styles = StyleSheet.create({
  step: { fontSize: 14, color: color.muted },
  photoWrap: { alignSelf: 'center', width: 132, height: 132, marginTop: 44, marginBottom: 14 },
  photoNote: { fontSize: 13, lineHeight: 19, color: color.muted, textAlign: 'center', marginBottom: 24 },
  photo: {
    width: 132,
    height: 132,
    borderRadius: 66,
    backgroundColor: color.avatar,
    overflow: 'hidden',
    alignItems: 'center',
    justifyContent: 'center',
  },
  photoImage: { width: 132, height: 132, borderRadius: 66 },
  camera: {
    position: 'absolute',
    right: 0,
    bottom: 2,
    width: 44,
    height: 44,
    borderRadius: 22,
    alignItems: 'center',
    justifyContent: 'center',
  },
  field: { paddingVertical: 18, paddingHorizontal: 22, gap: 6 },
  label: { ...font.label, color: color.muted },
  inputRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  input: { flex: 1, fontSize: 22, fontWeight: '700', color: color.text, padding: 0, outlineWidth: 0 },
  count: { fontSize: 13, color: color.muted },
});
