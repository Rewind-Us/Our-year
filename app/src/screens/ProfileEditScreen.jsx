import { Image } from 'expo-image';
import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { updateProfile } from '../api/endpoints';
import { useAuth } from '../auth/AuthProvider';
import Avatar from '../components/Avatar';
import Button from '../components/Button';
import { FormMessage } from '../components/FieldGroup';
import Screen from '../components/Screen';
import { NICKNAME_MAX_LENGTH } from '../config';
import { getProfilePhoto, pickProfilePhoto, setProfilePhoto } from '../profile/profilePhoto';
import { color, font, radius } from '../theme';

// 10.2 프로필 수정
// 닉네임은 서버에 저장해요(PATCH /me). 프로필 사진은 이 휴대폰에만 기억해요.
export default function ProfileEditScreen({ navigation }) {
  const { me, setMe } = useAuth();
  const [nickname, setNickname] = useState(me?.nickname || '');
  const [photo, setPhoto] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');

  useEffect(() => {
    getProfilePhoto().then(setPhoto);
  }, []);

  const trimmed = nickname.trim();

  const pick = async () => {
    try {
      const uri = await pickProfilePhoto();
      if (uri) setPhoto(uri);
    } catch {
      setMessage('사진을 불러오지 못했어요.');
    }
  };

  const removePhoto = async () => {
    await setProfilePhoto(null);
    setPhoto(null);
  };

  const save = async () => {
    if (!trimmed || busy) return;
    setBusy(true);
    setMessage('');
    try {
      if (trimmed !== me?.nickname) setMe(await updateProfile({ nickname: trimmed }));
      navigation.goBack();
    } catch (error) {
      setMessage(error.message || '저장하지 못했어요. 다시 시도해 주세요.');
      setBusy(false);
    }
  };

  return (
    <Screen
      onBack={navigation.goBack}
      headerTitle="프로필 수정"
      footer={<Button label={busy ? '저장하는 중' : '저장'} onPress={save} disabled={!trimmed || busy} />}
    >
      <View style={styles.photoArea}>
        <View style={styles.photoWrap}>
          <Pressable accessibilityRole="button" accessibilityLabel="프로필 사진 바꾸기" onPress={pick} style={styles.photo}>
            {photo ? <Image source={{ uri: photo }} style={styles.photoImage} contentFit="cover" /> : <Avatar name={trimmed || me?.nickname} size={120} />}
          </Pressable>
          <Pressable accessibilityRole="button" accessibilityLabel="프로필 사진 바꾸기" onPress={pick} style={styles.camera}>
            <Text style={styles.cameraIcon}>＋</Text>
          </Pressable>
        </View>
        {photo ? (
          <Pressable accessibilityRole="button" onPress={removePhoto} style={styles.remove}>
            <Text style={styles.removeText}>사진 지우기</Text>
          </Pressable>
        ) : null}
      </View>

      <View style={styles.field}>
        <Text style={styles.label}>닉네임</Text>
        <View style={styles.inputRow}>
          <TextInput
            accessibilityLabel="닉네임"
            value={nickname}
            onChangeText={(t) => setNickname(t.slice(0, NICKNAME_MAX_LENGTH))}
            placeholder="친구에게 보일 이름"
            placeholderTextColor={color.muted}
            maxLength={NICKNAME_MAX_LENGTH}
            style={styles.input}
          />
          <Text style={styles.count}>{nickname.length}/{NICKNAME_MAX_LENGTH}</Text>
        </View>
      </View>
      <Text style={styles.note}>바꾼 이름은 함께하는 모든 앨범에 바로 보여요.</Text>
      <FormMessage>{message}</FormMessage>
    </Screen>
  );
}

const styles = StyleSheet.create({
  photoArea: { alignItems: 'center', marginTop: 24, marginBottom: 28, gap: 10 },
  photoWrap: { width: 120, height: 120 },
  photo: { width: 120, height: 120, borderRadius: 60, overflow: 'hidden' },
  photoImage: { width: 120, height: 120 },
  camera: { position: 'absolute', right: -2, bottom: 0, width: 40, height: 40, borderRadius: 20, borderWidth: 3, borderColor: color.background, backgroundColor: color.text, alignItems: 'center', justifyContent: 'center' },
  cameraIcon: { color: color.onPrimary, fontSize: 18, fontWeight: '700' },
  remove: { paddingVertical: 6 },
  removeText: { fontSize: 13, color: color.muted, textDecorationLine: 'underline' },
  field: { paddingVertical: 18, paddingHorizontal: 22, borderRadius: radius.field, borderWidth: 1.5, borderColor: color.text, gap: 6 },
  label: { ...font.label, color: color.muted },
  inputRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  input: { flex: 1, fontSize: 22, fontWeight: '700', color: color.text, padding: 0, outlineWidth: 0 },
  count: { fontSize: 13, color: color.muted },
  note: { marginTop: 10, fontSize: 13, color: color.muted },
});
