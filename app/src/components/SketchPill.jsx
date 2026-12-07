import { StyleSheet } from 'react-native';
import Svg, { Path } from 'react-native-svg';
import { DOT_PATH, PILL_PATH } from '../art/sketch';
import { color } from '../theme';

// 꽉 찬 알약 버튼 바탕(최종 디자인의 붉은 갈색 손그림 버튼). 버튼 크기에 맞춰 늘려요.
// round면 동그라미 버튼 바탕을 그려요.
export default function SketchPill({ fill = color.primary, round = false }) {
  return (
    <Svg pointerEvents="none" viewBox={round ? '0 0 44 44' : '0 0 326 54'} preserveAspectRatio="none" style={[StyleSheet.absoluteFill, styles.svg]}>
      <Path d={round ? DOT_PATH : PILL_PATH} fill={fill} stroke={color.ink} strokeWidth={1.3} strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
    </Svg>
  );
}

const styles = StyleSheet.create({ svg: { overflow: 'visible' } });
