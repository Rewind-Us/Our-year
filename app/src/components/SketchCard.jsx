import { StyleSheet, View } from 'react-native';
import Svg, { Path } from 'react-native-svg';
import { DIVIDER_PATH } from '../art/sketch';
import { color } from '../theme';
import SketchBorder from './SketchBorder';

// 흰 바탕에 손그림 테두리를 두른 카드예요. 눈송이가 카드 뒤로 지나가요.
// corner는 카드 모서리 둥글기와 같게 줘요(기본 28).
export default function SketchCard({ corner = 28, style, children, ...rest }) {
  return (
    <View style={[styles.card, { borderRadius: corner }, style]} {...rest}>
      <SketchBorder corner={corner} />
      {children}
    </View>
  );
}

// 카드 안 줄 사이에 긋는 손그림 구분선이에요.
export function SketchLine({ style }) {
  return (
    <Svg pointerEvents="none" width="100%" height={4} viewBox="0 0 100 4" preserveAspectRatio="none" style={[styles.line, style]}>
      <Path d={DIVIDER_PATH} fill="none" stroke="#CFC8BF" strokeWidth={1.3} strokeLinecap="round" vectorEffect="non-scaling-stroke" />
    </Svg>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: color.background },
  line: { position: 'absolute', left: 0, right: 0, bottom: -2, overflow: 'visible' },
});
