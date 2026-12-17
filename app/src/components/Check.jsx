import { StyleSheet, View } from 'react-native';
import Svg, { Path } from 'react-native-svg';
import { color } from '../theme';
import SketchBorder from './SketchBorder';

// 동그란 손그림 체크 표시예요. on이면 검은 바탕에 흰 체크.
const CHECK = 'M4.8 12.3 C5.3 12.7 6.5 14.0 7.4 14.7 C8.3 15.4 9.3 16.7 10.1 16.7 C10.8 16.7 11.2 15.5 11.9 14.7 C12.6 13.9 13.5 12.7 14.3 11.8 C15.2 11.0 16.3 10.3 17.1 9.5 C17.9 8.7 18.9 7.4 19.2 7.0';

export default function Check({ on, size = 24 }) {
  const mark = Math.round(size / 2);
  return (
    <View style={[styles.circle, { width: size, height: size, borderRadius: size / 2 }, on ? styles.on : styles.off]}>
      <SketchBorder corner={size / 2} />
      {on ? (
        <Svg width={mark} height={mark} viewBox="0 0 24 24">
          <Path d={CHECK} fill="none" stroke={color.onPrimary} strokeWidth={4} strokeLinecap="round" strokeLinejoin="round" />
        </Svg>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  circle: { alignItems: 'center', justifyContent: 'center' },
  on: { backgroundColor: color.text },
  off: { backgroundColor: color.background },
});
