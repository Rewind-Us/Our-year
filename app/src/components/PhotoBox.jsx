import { Image } from 'expo-image';
import { useMemo } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { sizedSource } from '../photos/sizedSource';
import { color } from '../theme';

// 사진 한 칸. uri가 있으면 실제 사진, 없으면 회색 자리표시(친구 사진 등)예요.
// width를 주면 서버 사진은 긴 변을 그 크기로 줄여 받아요(KAN-144). 저장하거나 공유할 사진에는 쓰지 않아요.
export default function PhotoBox({ uri, width, style, label, radius = 18, onLoad, onDisplay, onError }) {
  const local = typeof uri === 'string';
  const url = local ? uri : uri?.uri;
  const token = local ? undefined : uri?.headers?.Authorization;
  // 방 정보를 다시 받을 때마다 새 객체가 와도, 주소와 토큰이 같으면 같은 사진이에요.
  const source = useMemo(() => sizedSource(url, token, width), [url, token, width]);
  return (
    <View style={[styles.box, { borderRadius: radius }, style]}>
      {source ? (
        <Image source={source} cachePolicy={local ? 'disk' : 'none'} onLoad={onLoad} onDisplay={onDisplay} onError={onError} style={StyleSheet.absoluteFill} contentFit="cover" />
      ) : label ? (
        <Text style={styles.label}>{label}</Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  box: { overflow: 'hidden', backgroundColor: '#EDEDED', alignItems: 'center', justifyContent: 'center' },
  label: { fontSize: 12, color: color.muted, textAlign: 'center', paddingHorizontal: 8 },
});
