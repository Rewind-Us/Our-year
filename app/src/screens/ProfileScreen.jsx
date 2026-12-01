import AsyncStorage from '@react-native-async-storage/async-storage';
import { Image } from 'expo-image';
import * as ImagePicker from 'expo-image-picker';
import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { joinRoomByCode, updateProfile } from '../api/endpoints';
import { useAuth } from '../auth/AuthProvider';
import Button from '../components/Button';
import { FormMessage } from '../components/FieldGroup';
import Screen from '../components/Screen';
import { NICKNAME_MAX_LENGTH } from '../config';
import { clearPendingInvite, loadPendingInvite } from '../invite/pendingInvite';
import { setActiveRoom } from '../rooms/roomStore';
import { color, font, radius } from '../theme';
import { joinErrorMessage } from './joinErrors';

// 01.5 프로필 설정
// 닉네임을 저장하고(PATCH /me), 초대 링크로 왔으면 그 방으로 바로 들어가요.
// 프로필 사진은 앨범에서 골라 보여 주지만, 서버에 사진 저장 API가 없어서 이 휴대폰에만 기억해요.
const PHOTO_KEY = 'ouryear.profilePhoto';
export default function ProfileScreen({ navigation }) {
  const { me, setMe } = useAuth();
  const [nickname, setNickname] = useState(me?.nickname || '');
  const [invite, setInvite] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');

  const [photo, setPhoto] = useState(null);

  useEffect(() => {
    loadPendingInvite().then(setInvite);
    AsyncStorage.getItem(PHOTO_KEY).then(setPhoto).catch(() => {});
  }, []);

  const pickPhoto = async () => {
    try {
      const result = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: ['images'],
        allowsEditing: true,
        aspect: [1, 1],
        quality: 0.7,
      });
      if (result.canceled || !result.assets?.length) return;
      const uri = result.assets[0].uri;
      setPhoto(uri);
      AsyncStorage.setItem(PHOTO_KEY, uri).catch(() => {});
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
          // 방에 못 들어가면 안내를 보여 주고, 버튼은 「시작하기」로 바뀌어 홈으로 가요.
          await clearPendingInvite();
          setInvite(null);
          setMessage(joinErrorMessage(error));
          setBusy(false);
          return;
        }
      }
      navigation.reset({ index: 0, routes: [{ name: 'Home' }] });
    } catch (error) {
      setMessage(error.message || '저장하지 못했어요. 다시 시도해 주세요.');
      setBusy(false);
    }
  };

  const buttonLabel = invite ? `${invite.owner_nickname || '친구'}님 방으로 들어가기` : '시작하기';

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
          {photo ? <Image source={{ uri: photo }} style={styles.photoImage} contentFit="cover" /> : <Text style={styles.photoIcon}>👤</Text>}
        </Pressable>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="프로필 사진 선택"
          onPress={pickPhoto}
          style={styles.camera}
        >
          <Text style={styles.cameraIcon}>＋</Text>
        </Pressable>
      </View>

      <View style={styles.field}>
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
      </View>
      <FormMessage>{message}</FormMessage>
    </Screen>
  );
}

const styles = StyleSheet.create({
  step: { fontSize: 14, color: color.muted },
  photoWrap: { alignSelf: 'center', width: 132, height: 132, marginTop: 44, marginBottom: 36 },
  photo: {
    width: 132,
    height: 132,
    borderRadius: 66,
    backgroundColor: color.avatar,
    overflow: 'hidden',
    alignItems: 'center',
    justifyContent: 'center',
  },
  photoIcon: { fontSize: 44, opacity: 0.5 },
  photoImage: { width: 132, height: 132, borderRadius: 66 },
  camera: {
    position: 'absolute',
    right: 0,
    bottom: 2,
    width: 44,
    height: 44,
    borderRadius: 22,
    borderWidth: 3,
    borderColor: color.background,
    backgroundColor: color.text,
    alignItems: 'center',
    justifyContent: 'center',
  },
  cameraIcon: { color: color.onPrimary, fontSize: 20, fontWeight: '700' },
  field: {
    paddingVertical: 18,
    paddingHorizontal: 22,
    borderRadius: radius.field,
    borderWidth: 1.5,
    borderColor: color.text,
    gap: 6,
  },
  label: { ...font.label, color: color.muted },
  inputRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  input: { flex: 1, fontSize: 22, fontWeight: '700', color: color.text, padding: 0, outlineWidth: 0 },
  count: { fontSize: 13, color: color.muted },
});
