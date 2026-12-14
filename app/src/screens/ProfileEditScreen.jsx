import { Image } from 'expo-image';
import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { updateProfile } from '../api/endpoints';
import { useAuth } from '../auth/AuthProvider';
import Svg, { Circle, Path } from 'react-native-svg';
import Avatar from '../components/Avatar';
import Button from '../components/Button';
import { FormMessage } from '../components/FieldGroup';
import Screen from '../components/Screen';
import SketchBorder from '../components/SketchBorder';
import SketchPill from '../components/SketchPill';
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
            {photo ? <Image source={{ uri: photo }} style={styles.photoImage} contentFit="cover" /> : <Avatar name={trimmed || me?.nickname} size={132} />}
          </Pressable>
          <Pressable accessibilityRole="button" accessibilityLabel="프로필 사진 바꾸기" onPress={pick} style={styles.camera}>
            <SketchPill round fill={color.primary} />
            <View>
              <Svg width={18} height={18} viewBox="0 0 24 24" fill="none" stroke={color.onPrimary} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
                <Path d="M4 8h3l2-3h6l2 3h3v11H4z" />
                <Circle cx={12} cy={13} r={3.5} />
              </Svg>
            </View>
          </Pressable>
        </View>
        {photo ? (
          <Pressable accessibilityRole="button" onPress={removePhoto} style={styles.remove}>
            <Text style={styles.removeText}>사진 지우기</Text>
          </Pressable>
        ) : null}
        <Text style={styles.photoNote}>사진은 내 휴대폰에서만 보여요. 친구에게는 손그림 얼굴로 보여요.</Text>
      </View>

      <View style={styles.field}>
        <SketchBorder corner={24} />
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
      <FormMessage>{message}</FormMessage>
    </Screen>
  );
}

const styles = StyleSheet.create({
  photoArea: { alignItems: 'center', marginTop: 36, marginBottom: 32, gap: 12 },
  photoWrap: { width: 132, height: 132 },
  photo: { width: 132, height: 132, borderRadius: 66, overflow: 'hidden' },
  photoImage: { width: 132, height: 132 },
  camera: { position: 'absolute', right: 0, bottom: 2, width: 44, height: 44, borderRadius: 22, borderWidth: 3, borderColor: color.background, backgroundColor: color.background, alignItems: 'center', justifyContent: 'center' },
  remove: { height: 36, paddingHorizontal: 14, justifyContent: 'center' },
  removeText: { fontSize: 14, color: color.muted },
  photoNote: { fontSize: 13, lineHeight: 19, color: color.muted, textAlign: 'center' },
  field: { paddingVertical: 18, paddingHorizontal: 22, borderRadius: radius.field, backgroundColor: color.background, gap: 6 },
  label: { ...font.label, color: color.muted },
  inputRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  input: { flex: 1, minWidth: 0, fontSize: 22, fontWeight: '700', color: color.text, padding: 0, outlineWidth: 0 },
  count: { fontSize: 13, color: color.muted },
});
