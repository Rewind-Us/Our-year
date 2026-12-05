import * as MediaLibrary from 'expo-media-library/legacy';
import { useRef, useState } from 'react';
import { Platform, Pressable, Share, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { captureRef, releaseCapture } from 'react-native-view-shot';
import Button from '../components/Button';
import PhotoBox from '../components/PhotoBox';
import { friendPhoto, myPhoto, recapItems } from '../rooms/linkingView';
import { useLinking } from '../rooms/useLinking';
import { color, radius, space } from '../theme';
import { comingSoon } from '../utils/comingSoon';

// 09 공유 시트 (이어북, 회고 카드, 앨범에서 열려요)
// 회고 카드는 이미지로 사진 앱에 저장할 수 있어요. 이어북 영상 만들기와 인스타그램 스토리 공유는 다음 단계예요.
// 카카오톡, 메시지는 아이폰 공유 창을 열어요.
const TARGETS = [
  { key: 'insta', label: '인스타그램\n스토리', icon: '◎' },
  { key: 'kakao', label: '카카오톡', icon: '💬' },
  { key: 'message', label: '메시지', icon: '✉' },
  { key: 'link', label: '링크 복사', icon: '🔗' },
];

export default function ExportScreen({ navigation, route }) {
  const { roomId, from = 'yearbook', momentId } = route.params;
  const { data, now, myName, friendName } = useLinking(roomId, { poll: true });
  const [format, setFormat] = useState(from === 'yearbook' ? 'video' : 'image');
  const [saved, setSaved] = useState('');
  const cardRef = useRef(null);
  const exporting = useRef(false);
  const [busy, setBusy] = useState(false);
  const [loadedPhotos, setLoadedPhotos] = useState({});
  const year = new Date().getFullYear();

  const moments = data ? recapItems(data, now) : [];
  const moment = moments.find((m) => m.candidate_id === momentId) || moments[0];
  const title = `${myName} & ${friendName}`;
  const mySource = moment ? myPhoto(moment).preview_url : null;
  const friendSource = moment ? friendPhoto(moment)?.preview_url : null;
  const sourceKey = (source) => typeof source === 'string' ? source : source?.uri;
  const cardReady = Boolean(moment) && [mySource, friendSource].every((source) => !source || loadedPhotos[sourceKey(source)]);
  const markLoaded = (source) => setLoadedPhotos((prev) => ({ ...prev, [sourceKey(source)]: true }));

  const exportImage = async (useFile, failure) => {
    if (exporting.current || !cardReady || !cardRef.current) return;
    exporting.current = true;
    setBusy(true);
    setSaved('');
    let uri;
    try {
      uri = await captureRef(cardRef.current, { format: 'png', quality: 1 });
      await useFile(uri);
    } catch {
      setSaved(failure);
    } finally {
      if (uri) releaseCapture(uri);
      exporting.current = false;
      setBusy(false);
    }
  };

  const share = async (key) => {
    if (key === 'insta') return comingSoon('인스타그램 스토리 공유는 다음 단계에서 붙여요.');
    if (key === 'link') return comingSoon('공유 링크는 웹 페이지가 생기면 붙여요.');
    if (format === 'image' && Platform.OS === 'ios') {
      return exportImage((url) => Share.share({ url }), '회고 카드를 공유하지 못했어요.');
    }
    const text = format === 'video' ? `${year} 이어북, ${title}의 올해` : `${year}, ${title}, ${moments.length}개의 순간`;
    return Share.share({ message: `올해 우리는\n${text}` }).catch(() => {});
  };

  const save = async () => {
    setSaved('');
    if (format === 'video') {
      comingSoon('이어북 영상 저장은 다음 단계에서 만들어요.');
      return;
    }
    return exportImage(async (uri) => {
      const perm = await MediaLibrary.requestPermissionsAsync(true);
      if (!perm.granted) return setSaved('사진 저장 권한을 확인해 주세요.');
      await MediaLibrary.saveToLibraryAsync(uri);
      setSaved('사진 앱에 저장했어요');
    }, '회고 카드를 저장하지 못했어요.');
  };

  const close = () => navigation.goBack();

  return (
    <View style={styles.root}>
      <Pressable accessibilityRole="button" accessibilityLabel="닫기" onPress={close} style={styles.backdrop} />
      <SafeAreaView edges={['bottom']} style={styles.sheet}>
        <View style={styles.grabber} />
        <View style={styles.titleRow}>
          <Text accessibilityRole="header" style={styles.title}>공유</Text>
          <Pressable accessibilityRole="button" accessibilityLabel="닫기" onPress={close} style={styles.close}>
            <Text style={styles.closeText}>×</Text>
          </Pressable>
        </View>

        <View accessibilityRole="tablist" style={styles.tabs}>
          {[['video', '이어북 영상'], ['image', '회고 카드']].map(([key, label]) => (
            <Pressable
              key={key}
              accessibilityRole="tab"
              accessibilityState={{ selected: key === format }}
              onPress={() => {
                if (busy) return;
                setFormat(key);
                setSaved('');
              }}
              style={[styles.tab, key === format && styles.tabOn]}
            >
              <Text style={[styles.tabText, key === format && styles.tabTextOn]}>{label}</Text>
            </Pressable>
          ))}
        </View>

        <View ref={cardRef} collapsable={false} style={styles.preview}>
          {format === 'video' ? (
            <View style={styles.videoCard}>
              <Text style={styles.cardEyebrow}>{year} 이어북</Text>
              <Text style={styles.cardTitle}>{title}의 올해</Text>
              <View style={styles.playBadge}><Text style={styles.playText}>▶</Text></View>
            </View>
          ) : (
            <View style={styles.imageCard}>
              <Text style={styles.cardEyebrow}>{year}, {moments.length}개의 순간</Text>
              <Text style={styles.cardTitle}>{title}</Text>
              <View style={styles.pair}>
                <PhotoBox uri={mySource} onLoad={() => markLoaded(mySource)} radius={12} style={styles.pairPhoto} />
                <PhotoBox uri={friendSource} onLoad={() => markLoaded(friendSource)} radius={12} style={styles.pairPhoto} label={`${friendName}의 사진`} />
              </View>
            </View>
          )}
        </View>

        <View style={styles.targets}>
          {TARGETS.map((t) => (
            <Pressable key={t.key} accessibilityRole="button" disabled={busy || (format === 'image' && !cardReady)} onPress={() => share(t.key)} style={styles.target}>
              <View style={styles.targetIcon}><Text style={styles.targetIconText}>{t.icon}</Text></View>
              <Text style={styles.targetText}>{t.label}</Text>
            </Pressable>
          ))}
        </View>

        <Button label={format === 'video' ? '영상 저장' : from === 'recap' ? '이 카드 저장' : '이미지 저장'} disabled={busy || (format === 'image' && !cardReady)} onPress={save} />
        {saved ? <Text accessibilityRole="alert" style={styles.saved}>{saved}</Text> : null}
      </SafeAreaView>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, justifyContent: 'flex-end' },
  backdrop: { ...StyleSheet.absoluteFillObject, backgroundColor: color.backdrop },
  sheet: { backgroundColor: color.background, borderTopLeftRadius: radius.card, borderTopRightRadius: radius.card, paddingHorizontal: 20, paddingTop: 10, paddingBottom: space.lg },
  grabber: { alignSelf: 'center', width: 40, height: 5, borderRadius: 3, backgroundColor: '#D1D1D6' },
  titleRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 14, marginBottom: 14 },
  title: { fontSize: 22, fontWeight: '800', color: color.text },
  close: { width: 32, height: 32, borderRadius: 16, backgroundColor: color.soft, alignItems: 'center', justifyContent: 'center' },
  closeText: { fontSize: 20, lineHeight: 22, color: color.muted },
  tabs: { flexDirection: 'row', padding: 3, borderRadius: 12, backgroundColor: color.soft },
  tab: { flex: 1, height: 34, borderRadius: 10, alignItems: 'center', justifyContent: 'center' },
  tabOn: { backgroundColor: color.background, shadowColor: '#000', shadowOpacity: 0.12, shadowRadius: 3, shadowOffset: { width: 0, height: 1 } },
  tabText: { fontSize: 14, fontWeight: '500', color: color.text },
  tabTextOn: { fontWeight: '700' },
  preview: { marginTop: 14, alignItems: 'center', backgroundColor: color.background },
  videoCard: { width: 150, height: 230, borderRadius: 18, backgroundColor: color.soft, padding: 14, justifyContent: 'flex-end', gap: 4 },
  imageCard: { width: 240, borderRadius: 18, borderWidth: 1.5, borderColor: color.text, padding: 12, gap: 6, backgroundColor: color.background },
  cardEyebrow: { fontSize: 11, color: color.muted },
  cardTitle: { fontSize: 16, fontWeight: '900', color: color.text },
  playBadge: { position: 'absolute', top: 90, alignSelf: 'center', width: 44, height: 44, borderRadius: 22, backgroundColor: color.text, alignItems: 'center', justifyContent: 'center' },
  playText: { color: color.onPrimary, fontSize: 16 },
  pair: { flexDirection: 'row', gap: 6 },
  pairPhoto: { flex: 1, height: 130 },
  targets: { flexDirection: 'row', justifyContent: 'space-between', marginVertical: 18 },
  target: { alignItems: 'center', gap: 6, width: 72 },
  targetIcon: { width: 52, height: 52, borderRadius: 26, backgroundColor: color.soft, alignItems: 'center', justifyContent: 'center' },
  targetIconText: { fontSize: 20 },
  targetText: { fontSize: 11, lineHeight: 14, textAlign: 'center', color: color.text },
  saved: { marginTop: 10, textAlign: 'center', fontSize: 13, fontWeight: '600', color: color.text },
});
