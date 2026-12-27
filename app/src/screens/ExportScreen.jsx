import * as Clipboard from 'expo-clipboard';
import * as MediaLibrary from 'expo-media-library/legacy';
import { useEffect, useRef, useState } from 'react';
import { Platform, Pressable, Share, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { captureRef, releaseCapture } from 'react-native-view-shot';
import Svg, { Path } from 'react-native-svg';
import { CLOSE, DOWNLOAD } from '../art/icons';
import Button from '../components/Button';
import Icon from '../components/Icon';
import PhotoBox from '../components/PhotoBox';
import SketchBorder from '../components/SketchBorder';
import { formatWhen, friendPhoto, myPhoto, recapItems } from '../rooms/linkingView';
import { createShareLink, getShareLink, revokeShareLink } from '../api/endpoints';
import { DEMO_MODE, TARGET_YEAR } from '../config';
import { canShareToStory, shareToStory, STORY_SIZE } from '../share/instagramStory';
import { shareLinkError, shareLinkNotice, shareLinkResult } from '../share/shareLinkView';
import { useLinking } from '../rooms/useLinking';
import { color, font, radius, space } from '../theme';
import { useYearbookVideo } from '../share/useYearbookVideo';

// 09 공유 시트 (이어북, 회고 카드, 앨범에서 열려요)
// 회고 카드는 이미지로 사진 앱에 저장할 수 있어요. 이어북 영상은 휴대폰 안에서 세로 MP4로 만들어 저장, 공유해요(KAN-88).
// 인스타그램 스토리: 회고 카드는 저장하는 카드 그대로, 이어북은 영상(만들 수 없으면 사진)을 보내요. 인스타가 없으면 아이폰 공유 창으로 보내요.
// 카카오톡, 메시지는 아이폰 공유 창을 열어요.
// 링크 복사는 회고 공유 링크를 만들어요(KAN-89). 두 사람이 모두 동의해야 열리고, 열린 링크만 복사해요.
const TARGETS = [
  { key: 'insta', label: '인스타그램\n스토리', icon: 'M7 3h10a4 4 0 0 1 4 4v10a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4V7a4 4 0 0 1 4-4zM12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7zM17.5 6.5v.01' },
  { key: 'kakao', label: '카카오톡', icon: 'M12 4c5 0 9 3.1 9 7s-4 7-9 7c-.8 0-1.6-.1-2.3-.2L5 20l1.2-3.6C4.2 15.1 3 13.2 3 11c0-3.9 4-7 9-7z' },
  { key: 'message', label: '메시지', icon: 'M4 5h16v11H8l-4 4z' },
  { key: 'link', label: '링크 복사', icon: 'M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1' },
];

export default function ExportScreen({ navigation, route }) {
  // roomId가 없으면 친구 없이 만든 이어북이에요. 회고 카드와 공유 링크는 앨범이 있어야 해서 숨겨요(KAN-144).
  const { roomId, from = 'yearbook', momentId, coverUri, coverFriendUri, videoPages, videoTitle } = route.params;
  const { data, now, myName, friendName } = useLinking(roomId, { poll: true });
  const [format, setFormat] = useState(from === 'yearbook' ? 'video' : 'image');
  const [saved, setSaved] = useState('');
  const cardRef = useRef(null);
  const storyRef = useRef(null);
  const exporting = useRef(false);
  const [busy, setBusy] = useState(false);
  const [loadedPhotos, setLoadedPhotos] = useState({});
  const [link, setLink] = useState(null);
  const [videoFailed, setVideoFailed] = useState(false);

  // 친구가 만든 링크가 있는지 보려고 열 때 한 번 읽어요. 실패해도 시트는 그대로 써요.
  useEffect(() => {
    if (DEMO_MODE || !roomId) return undefined;
    let active = true;
    getShareLink(roomId).then((state) => active && setLink(state.link)).catch(() => {});
    return () => { active = false; };
  }, [roomId]);
  const year = TARGET_YEAR;
  const video = useYearbookVideo({ pages: videoPages, year, title: videoTitle || `${myName}의 올해` });

  const moments = data ? recapItems(data, now) : [];
  const moment = moments.find((m) => m.candidate_id === momentId) || moments[0];
  const title = `${myName} & ${friendName}`;
  // 순간 하나씩 저장하니까 카드에는 그 순간의 날짜를 적어요.
  const when = moment ? formatWhen(myPhoto(moment).captured_at) : '';
  const mySource = moment ? myPhoto(moment).preview_url : null;
  const friendSource = moment ? friendPhoto(moment)?.preview_url : null;
  const sourceKey = (source) => typeof source === 'string' ? source : source?.uri;
  const cardReady = Boolean(moment) && [mySource, friendSource].every((source) => !source || loadedPhotos[sourceKey(source)]);
  const markLoaded = (source) => setLoadedPhotos((prev) => ({ ...prev, [sourceKey(source)]: true }));
  // 인스타 스토리: 회고 카드 탭은 저장하는 카드 그대로, 이어북 탭은 이어북 사진만 보내요.
  const storyPhotos = [coverUri, coverFriendUri].filter(Boolean);
  const storyReady = format === 'video'
    ? storyPhotos.length > 0 && storyPhotos.every((source) => loadedPhotos[sourceKey(source)])
    : cardReady;

  const exportImage = async (useFile, failure, { ref = cardRef, ready = cardReady, options } = {}) => {
    if (exporting.current || !ready || !ref.current) return;
    exporting.current = true;
    setBusy(true);
    setSaved('');
    let uri;
    try {
      uri = await captureRef(ref.current, { format: 'png', quality: 1, ...options });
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
    if (key === 'insta') {
      const card = format === 'image';
      // 이어북 탭은 영상을 만들 수 있으면 영상을 스토리 배경으로 보내요. 안 되면 아래처럼 사진을 보내요.
      if (!card && video.available) {
        return withVideo(async (uri) => {
          if (!(await canShareToStory())) return Share.share({ url: uri });
          await shareToStory({ backgroundVideo: uri });
        }, '인스타그램으로 공유하지 못했어요.');
      }
      const story = card ? {} : { ref: storyRef, ready: storyReady, options: STORY_SIZE };
      return exportImage(async (url) => {
        if (!(await canShareToStory())) return Share.share({ url });
        // 회고 카드는 흰 배경 위 스티커로 올려서 크기와 위치를 인스타에서 바꿀 수 있어요.
        await shareToStory(card ? { stickerImage: url } : { backgroundImage: url });
      }, '인스타그램으로 공유하지 못했어요.', story);
    }
    if (key === 'link') return copyLink();
    if (format === 'image' && Platform.OS === 'ios') {
      return exportImage((url) => Share.share({ url }), '회고 카드를 공유하지 못했어요.');
    }
    if (format === 'video' && video.available) {
      return withVideo((uri) => Share.share({ url: uri }), '영상을 공유하지 못했어요.');
    }
    const text = format === 'video' ? `${year} 이어북, ${roomId ? `${title}의 올해` : videoTitle}` : `${title}, ${when}`;
    return Share.share({ message: `올해 우리는\n${text}` }).catch(() => {});
  };

  const copyLink = async () => {
    if (exporting.current) return;
    setSaved('');
    if (DEMO_MODE) {
      await Clipboard.setStringAsync('https://our-year-api.fly.dev/s/demo');
      setSaved('예시 링크를 복사했어요.');
      return;
    }
    exporting.current = true;
    setBusy(true);
    try {
      const next = await createShareLink(roomId);
      setLink(next);
      const result = shareLinkResult(next);
      if (result.copy) await Clipboard.setStringAsync(next.url);
      setSaved(result.message);
    } catch (error) {
      setSaved(shareLinkError(error));
    } finally {
      exporting.current = false;
      setBusy(false);
    }
  };

  const turnOffLink = async () => {
    if (!link || exporting.current) return;
    exporting.current = true;
    setBusy(true);
    try {
      await revokeShareLink(roomId, link.link_id);
      setLink(null);
      setSaved('링크를 껐어요. 이제 링크로 볼 수 없어요.');
    } catch {
      setSaved('링크를 끄지 못했어요. 잠시 후 다시 시도해 주세요.');
    } finally {
      exporting.current = false;
      setBusy(false);
    }
  };

  // 영상은 처음 한 번 만들고(사진 12장 기준 수 초) 저장과 공유에 다시 써요.
  const withVideo = async (useFile, failure) => {
    if (exporting.current) return;
    exporting.current = true;
    setBusy(true);
    setSaved('');
    setVideoFailed(false);
    try {
      let uri;
      try {
        uri = await video.make();
      } catch {
        setVideoFailed(true);
        return;
      }
      await useFile(uri);
    } catch {
      setSaved(failure);
    } finally {
      exporting.current = false;
      setBusy(false);
    }
  };

  // 실패한 뒤 「다시 시도」는 영상만 다시 만들어 둬요. 다 되면 저장, 공유 버튼이 다시 나와요.
  const retryVideo = () => withVideo(async () => {}, '');

  const save = async () => {
    setSaved('');
    if (format === 'video') {
      if (!video.available) {
        setSaved(videoPages?.length ? '이 버전에서는 영상을 만들 수 없어요. 앱을 업데이트해 주세요.' : '이어북에 사진을 넣으면 영상을 만들 수 있어요.');
        return;
      }
      return withVideo(async (uri) => {
        const perm = await MediaLibrary.requestPermissionsAsync(true);
        if (!perm.granted) return setSaved('사진 저장 권한을 확인해 주세요.');
        await MediaLibrary.saveToLibraryAsync(uri);
        setSaved('사진 앱에 영상을 저장했어요');
      }, '영상을 저장하지 못했어요.');
    }
    return exportImage(async (uri) => {
      const perm = await MediaLibrary.requestPermissionsAsync(true);
      if (!perm.granted) return setSaved('사진 저장 권한을 확인해 주세요.');
      await MediaLibrary.saveToLibraryAsync(uri);
      setSaved('사진 앱에 저장했어요');
    }, '회고 카드를 저장하지 못했어요.');
  };

  const close = () => navigation.goBack();
  const onVideo = format === 'video';
  const videoMaking = onVideo && video.rendering;
  const videoError = onVideo && videoFailed && !video.rendering;
  const percent = Math.round(video.progress * 100);

  return (
    <View style={styles.root}>
      <Pressable accessibilityRole="button" accessibilityLabel="닫기" onPress={close} style={styles.backdrop} />
      <SafeAreaView edges={['bottom']} style={styles.sheet}>
        <View style={styles.grabber} />
        <View style={styles.titleRow}>
          <Text accessibilityRole="header" style={styles.title}>공유</Text>
          <Pressable accessibilityRole="button" accessibilityLabel="닫기" onPress={close} hitSlop={6} style={styles.close}>
            <Icon paths={CLOSE} size={14} stroke={color.muted} strokeWidth={3} />
          </Pressable>
        </View>

        {roomId ? <View accessibilityRole="tablist" style={styles.tabs}>
          {[['video', '이어북 영상'], ['image', '회고 카드']].map(([key, label]) => (
            <Pressable
              key={key}
              accessibilityRole="tab"
              accessibilityState={{ selected: key === format }}
              onPress={() => {
                if (busy) return;
                setFormat(key);
                setSaved('');
                setVideoFailed(false);
              }}
              style={[styles.tab, key === format && styles.tabOn]}
            >
              <Text style={[styles.tabText, key === format && styles.tabTextOn]}>{label}</Text>
            </Pressable>
          ))}
        </View> : null}

        <View style={styles.preview}>
          {format === 'video' ? (
            <View style={styles.videoCard} accessibilityLabel={`${year} 이어북 영상`}>
              {videoMaking ? <View style={[styles.videoFill, { height: `${percent}%` }]} /> : null}
              <SketchBorder corner={16} />
              {videoError ? <Text style={styles.videoMark}>!</Text> : null}
              {!videoMaking && !videoError ? (
                <View style={styles.playBadge}>
                  <Svg width={14} height={14} viewBox="0 0 24 24"><Path d="M8 5v14l11-7z" fill={color.onPrimary} /></Svg>
                </View>
              ) : null}
            </View>
          ) : (
            // 저장하는 이미지는 손그림 테두리를 포함한 이 카드까지예요(좌우 여백 없이).
            <View ref={cardRef} collapsable={false} style={styles.imageCard}>
              <SketchBorder corner={18} />
              <Text style={styles.cardEyebrow}>{when}</Text>
              <Text style={styles.cardTitle}>{title}</Text>
              <View style={styles.pair}>
                <PhotoBox uri={mySource} onLoad={() => markLoaded(mySource)} radius={12} style={styles.pairPhoto} />
                <PhotoBox uri={friendSource} onLoad={() => markLoaded(friendSource)} radius={12} style={styles.pairPhoto} label={`${friendName}의 사진`} />
              </View>
              <View style={styles.cardFoot}>
                <Text style={styles.cardBrand}>{year}</Text>
                <Text style={styles.cardBrand}>올해 우리는</Text>
              </View>
            </View>
          )}
        </View>

        {video.element}
        {/* 인스타 스토리로 보낼 9:16 이미지. 화면 밖에 그려 두고 캡처해요. */}
        <View ref={storyRef} collapsable={false} style={styles.story} pointerEvents="none" accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
          <View style={styles.storyPhotos}>
            {storyPhotos.map((source) => (
              <PhotoBox key={sourceKey(source)} uri={source} onLoad={() => markLoaded(source)} radius={0} style={styles.storyPhoto} />
            ))}
          </View>
        </View>

        {videoMaking || videoError ? (
          <View style={styles.videoStatus}>
            <Text accessibilityRole="alert" style={styles.videoHead}>{videoMaking ? `영상을 만들고 있어요, ${percent}%` : '영상을 만들지 못했어요'}</Text>
            {videoError ? <Text style={styles.videoSub}>인터넷 연결을 확인하고 다시 시도해 주세요.</Text> : null}
            {videoMaking ? (
              <View accessibilityRole="progressbar" accessibilityLabel="영상 만드는 중" accessibilityValue={{ min: 0, max: 100, now: percent }} style={styles.bar}>
                <View style={[styles.barFill, { width: `${percent}%` }]} />
              </View>
            ) : null}
          </View>
        ) : (
        <View style={styles.targets}>
          {TARGETS.filter((t) => roomId || t.key !== 'link').map((t) => (
            <Pressable key={t.key} accessibilityRole="button" disabled={busy || (t.key === 'link' ? false : t.key === 'insta' ? !(storyReady || (format === 'video' && video.available)) : format === 'image' && !cardReady)} onPress={() => share(t.key)} style={styles.target}>
              <View style={styles.targetIcon}>
                <SketchBorder corner={28} />
                <View><Icon paths={[t.icon]} size={22} strokeWidth={1.8} /></View>
              </View>
              <Text style={styles.targetText}>{t.label}</Text>
            </Pressable>
          ))}
        </View>
        )}

        {videoMaking ? (
          <View accessibilityState={{ disabled: true }} style={styles.waitSave}>
            <SketchBorder corner={27} />
            <Text style={styles.waitSaveText}>다 되면 저장할 수 있어요</Text>
          </View>
        ) : (
          <Button disabled={busy || (format === 'image' && !cardReady)} onPress={videoError ? retryVideo : save} style={styles.save}>
            <View style={styles.saveRow}>
              <Icon paths={DOWNLOAD} size={18} stroke={busy || (format === 'image' && !cardReady) ? color.muted : color.onPrimary} />
              <Text style={[styles.saveLabel, (busy || (format === 'image' && !cardReady)) && styles.saveOff]}>
                {videoError ? '다시 시도' : format === 'video' ? '영상 저장' : from === 'recap' ? '이 카드 저장' : '이미지 저장'}
              </Text>
            </View>
          </Button>
        )}
        {saved ? <Text accessibilityRole="alert" style={styles.saved}>{saved}</Text> : null}
        {!saved && shareLinkNotice(link) ? <Text style={styles.saved}>{shareLinkNotice(link)}</Text> : null}
        {link && link.viewer_consented ? (
          <Button label="공유 링크 끄기" variant="text" disabled={busy} onPress={turnOffLink} style={styles.linkOff} />
        ) : null}
      </SafeAreaView>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, justifyContent: 'flex-end' },
  backdrop: { ...StyleSheet.absoluteFill, backgroundColor: color.backdrop },
  sheet: { backgroundColor: color.background, borderTopLeftRadius: radius.card, borderTopRightRadius: radius.card, paddingHorizontal: 20, paddingTop: 10, paddingBottom: space.lg },
  grabber: { alignSelf: 'center', width: 40, height: 5, borderRadius: 3, backgroundColor: '#D1D1D6' },
  titleRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 14, marginBottom: 14 },
  title: { fontSize: 22, fontWeight: '800', color: color.text },
  close: { width: 32, height: 32, borderRadius: 16, backgroundColor: color.soft, alignItems: 'center', justifyContent: 'center' },
  tabs: { flexDirection: 'row', padding: 2, borderRadius: 10, backgroundColor: color.soft },
  tab: { flex: 1, minHeight: 34, paddingVertical: 6, borderRadius: 8, alignItems: 'center', justifyContent: 'center' },
  tabOn: { backgroundColor: color.background, shadowColor: '#000', shadowOpacity: 0.12, shadowRadius: 3, shadowOffset: { width: 0, height: 1 } },
  tabText: { fontSize: 14, fontWeight: '500', color: color.text },
  tabTextOn: { fontWeight: '700' },
  preview: { marginTop: 18, alignItems: 'center', backgroundColor: color.background },
  videoCard: { width: 96, height: 170, borderRadius: 16, backgroundColor: '#EDEDED', alignItems: 'center', justifyContent: 'center' },
  imageCard: { width: 240, borderRadius: 18, padding: 12, gap: 6, backgroundColor: color.background },
  cardEyebrow: { marginTop: 3, fontSize: 11, color: color.muted },
  cardTitle: { marginTop: -4, fontSize: 16, fontWeight: '900', color: color.text },
  playBadge: { width: 36, height: 36, borderRadius: 18, backgroundColor: color.text, alignItems: 'center', justifyContent: 'center' },
  pair: { flexDirection: 'row', gap: 6 },
  pairPhoto: { flex: 1, height: 130 },
  // 저장, 공유한 카드 맨 아래. 왼쪽은 연도, 오른쪽은 앱 이름. 날짜처럼 회색으로 아주 작게 둬요.
  cardFoot: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: -2 },
  cardBrand: { fontSize: 5.5, lineHeight: 5, letterSpacing: -0.1, color: color.muted },
  story: { position: 'absolute', left: -10000, top: 0, width: 270, height: 480, backgroundColor: '#FFFFFF' },
  storyPhotos: { flex: 1 },
  storyPhoto: { flex: 1 },
  targets: { flexDirection: 'row', gap: 4, marginTop: 18 },
  target: { flex: 1, alignItems: 'center', gap: 8 },
  targetIcon: { width: 56, height: 56, borderRadius: 28, backgroundColor: color.background, alignItems: 'center', justifyContent: 'center' },
  targetText: { fontSize: 12, fontWeight: '600', lineHeight: 16, textAlign: 'center', color: color.text },
  save: { minHeight: 54, marginTop: 18 },
  saveRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  saveLabel: { ...font.button, color: color.onPrimary },
  saveOff: { color: color.muted },
  linkOff: { marginTop: 4, alignSelf: 'center' },
  videoFill: { position: 'absolute', left: 0, right: 0, bottom: 0, borderBottomLeftRadius: 16, borderBottomRightRadius: 16, backgroundColor: '#DADADA' },
  videoMark: { fontSize: 28, fontWeight: '800', color: '#9E9E9E' },
  videoStatus: { marginTop: 14, alignItems: 'center', gap: 6 },
  videoHead: { fontSize: 16, fontWeight: '800', color: color.text, textAlign: 'center' },
  videoSub: { fontSize: 13, lineHeight: 19, color: color.muted, textAlign: 'center' },
  bar: { width: 200, height: 6, marginTop: 4, borderRadius: 3, backgroundColor: color.soft, overflow: 'hidden' },
  barFill: { height: 6, backgroundColor: color.text },
  waitSave: { minHeight: 54, marginTop: 18, borderRadius: 27, alignItems: 'center', justifyContent: 'center' },
  waitSaveText: { ...font.button, color: color.muted },
  saved: { marginTop: 10, textAlign: 'center', fontSize: 13, fontWeight: '600', color: color.muted },
});
