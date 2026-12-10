import { Image } from 'expo-image';
import { StyleSheet, Text, View } from 'react-native';
import { color } from '../theme';

// 사진 한 칸. uri가 있으면 실제 사진, 없으면 회색 자리표시(친구 사진 등)예요.
export default function PhotoBox({ uri, style, label, radius = 18, onLoad, onDisplay, onError }) {
  return (
    <View style={[styles.box, { borderRadius: radius }, style]}>
      {uri ? (
        <Image source={typeof uri === 'string' ? { uri } : uri} cachePolicy={typeof uri === 'string' ? 'disk' : 'none'} onLoad={onLoad} onDisplay={onDisplay} onError={onError} style={StyleSheet.absoluteFill} contentFit="cover" />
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
