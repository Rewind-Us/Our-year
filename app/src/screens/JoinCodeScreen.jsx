import { useEffect, useRef, useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { createRoom, extractInviteCode, joinRoomByCode } from '../api/endpoints';
import Button from '../components/Button';
import SketchBorder from '../components/SketchBorder';
import { shouldAskNotifications } from '../push/pushTokens';
import { setActiveRoom } from '../rooms/roomStore';
import { color, radius, space } from '../theme';
import { joinError } from './joinErrors';

// 02.2 새 앨범 시트
// 새 방을 만들거나, 친구에게 받은 초대 코드로 참여해요.
// 서버 초대 코드는 8자(예: K7Q2-MX9P)라서 와이어프레임의 4칸 대신 입력 칸 하나에 보여 줘요.
const CODE_LENGTH = 8;

export default function JoinCodeScreen({ navigation, route }) {
  const inputRef = useRef(null);
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (route.params?.focusCode) setTimeout(() => inputRef.current?.focus(), 300);
  }, [route.params?.focusCode]);

  const close = () => navigation.goBack();

  const newRoom = async () => {
    if (busy) return;
    setBusy(true);
    try {
      const room = await createRoom();
      await setActiveRoom(room);
      // 방을 만든 직후에 친구 입장 알림을 받을지 물어요(1.1). 이미 정했으면 바로 방으로 가요.
      if (await shouldAskNotifications()) navigation.replace('Notify', { roomId: room.id, room, after: 'room' });
      else navigation.replace('Room', { roomId: room.id, room });
    } catch (e) {
      setError({ title: '방을 만들지 못했어요', body: e.message || '다시 시도해 주세요.' });
      setBusy(false);
    }
  };

  const join = async () => {
    if (code.length < CODE_LENGTH || busy) return;
    setBusy(true);
    setError(null);
    try {
      const room = await joinRoomByCode(code);
      await setActiveRoom(room);
      navigation.replace('Select', { roomId: room.id });
    } catch (e) {
      setError(joinError(e));
      setBusy(false);
    }
  };

  const retry = () => {
    setError(null);
    setCode('');
    inputRef.current?.focus();
  };

  // 화면에는 K7Q2-MX9P처럼 4자리마다 하이픈을 넣어 보여 줘요.
  const shown = code.length > 4 ? `${code.slice(0, 4)}-${code.slice(4)}` : code;

  return (
    <View style={styles.root}>
      <Pressable accessibilityRole="button" accessibilityLabel="닫기" onPress={close} style={styles.backdrop} />
      <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <SafeAreaView edges={['bottom']} style={styles.sheet}>
          <View style={styles.grabber} />
          <View style={styles.titleRow}>
            <Text accessibilityRole="header" style={styles.title}>새 앨범</Text>
            <Pressable accessibilityRole="button" accessibilityLabel="닫기" onPress={close} hitSlop={6} style={styles.close}>
              <Text style={styles.closeText}>×</Text>
            </Pressable>
          </View>

          <Pressable accessibilityRole="button" onPress={newRoom} disabled={busy} style={styles.create}>
            <SketchBorder corner={20} />
            <View style={styles.createIcon}><Text style={styles.createPlus}>＋</Text></View>
            <View style={styles.createText}>
              <Text style={styles.createTitle}>새 방 만들기</Text>
              <Text style={styles.createSub}>초대 코드를 만들어 친구에게 보내요</Text>
            </View>
            <Text style={styles.chevron}>›</Text>
          </Pressable>

          <View style={styles.divider}>
            <View style={styles.dividerLine} />
            <Text style={styles.dividerText}>또는 받은 코드로</Text>
            <View style={styles.dividerLine} />
          </View>

          {/* 보통 입력 칸이라 아이폰 기본 기능으로 꾹 눌러 붙여넣을 수 있어요. */}
          <TextInput
            ref={inputRef}
            value={shown}
            onChangeText={(text) => {
              setError(null);
              setCode(extractInviteCode(text));
            }}
            placeholder="받은 초대 코드"
            placeholderTextColor="#C7C7CC"
            autoCapitalize="characters"
            autoCorrect={false}
            spellCheck={false}
            accessibilityLabel="초대 코드"
            style={[styles.codeInput, error && styles.codeInputError]}
            returnKeyType="go"
            onSubmitEditing={join}
          />

          {error ? (
            <>
              <View accessibilityRole="alert" style={styles.error}>
                <SketchBorder corner={14} />
                <Text style={styles.errorIcon}>!</Text>
                <View style={styles.errorText}>
                  <Text style={styles.errorTitle}>{error.title}</Text>
                  <Text style={styles.errorBody}>{error.body}</Text>
                </View>
              </View>
              <Button label="다시 입력" onPress={retry} style={styles.submit} />
            </>
          ) : (
            <Button
              label={busy ? '들어가는 중' : '참여하기'}
              onPress={join}
              disabled={busy || code.length < CODE_LENGTH}
              style={styles.submit}
            />
          )}
        </SafeAreaView>
      </KeyboardAvoidingView>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, justifyContent: 'flex-end' },
  backdrop: { ...StyleSheet.absoluteFill, backgroundColor: color.backdrop },
  sheet: {
    backgroundColor: color.background,
    borderTopLeftRadius: radius.card,
    borderTopRightRadius: radius.card,
    paddingHorizontal: 20,
    paddingTop: 10,
    paddingBottom: space.xl,
  },
  grabber: { alignSelf: 'center', width: 40, height: 5, borderRadius: 3, backgroundColor: '#D1D1D6' },
  titleRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 14, marginBottom: 18 },
  title: { fontSize: 22, fontWeight: '800', color: color.text },
  close: { width: 32, height: 32, borderRadius: 16, backgroundColor: '#F2F2F7', alignItems: 'center', justifyContent: 'center' },
  closeText: { fontSize: 20, lineHeight: 22, color: color.muted },
  create: { flexDirection: 'row', alignItems: 'center', gap: 14, padding: space.md, borderRadius: 20, backgroundColor: '#F2F2F7' },
  createIcon: { width: 44, height: 44, borderRadius: 22, backgroundColor: color.text, alignItems: 'center', justifyContent: 'center' },
  createPlus: { color: color.onPrimary, fontSize: 20, fontWeight: '700' },
  createText: { flex: 1, gap: 2 },
  createTitle: { fontSize: 16, fontWeight: '700', color: color.text },
  createSub: { fontSize: 13, color: color.muted },
  chevron: { fontSize: 22, color: '#AEAEB2' },
  divider: { flexDirection: 'row', alignItems: 'center', gap: 10, marginTop: 18, marginBottom: 14 },
  dividerLine: { flex: 1, height: 1, backgroundColor: '#E5E5EA' },
  dividerText: { fontSize: 13, color: color.muted },
  codeInput: {
    height: 62,
    paddingHorizontal: 18,
    borderRadius: radius.tile,
    backgroundColor: '#F2F2F7',
    borderWidth: 1.5,
    borderColor: 'transparent',
    textAlign: 'center',
    fontSize: 22,
    fontWeight: '800',
    letterSpacing: 2,
    color: color.text,
    outlineWidth: 0,
  },
  codeInputError: { borderColor: color.text },
  error: { flexDirection: 'row', gap: 8, marginTop: 12, paddingVertical: 12, paddingHorizontal: 14, borderRadius: 14, backgroundColor: '#F2F2F7' },
  errorIcon: {
    width: 18,
    height: 18,
    borderRadius: 9,
    borderWidth: 2,
    borderColor: color.text,
    textAlign: 'center',
    fontSize: 11,
    fontWeight: '900',
    lineHeight: 14,
    color: color.text,
    marginTop: 1,
  },
  errorText: { flex: 1, gap: 2 },
  errorTitle: { fontSize: 14, fontWeight: '700', color: color.text },
  errorBody: { fontSize: 14, lineHeight: 20, color: color.subtle },
  submit: { marginTop: 14, minHeight: 54 },
});
