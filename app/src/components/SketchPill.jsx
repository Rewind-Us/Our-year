import { StyleSheet, View } from 'react-native';
import Svg, { Path } from 'react-native-svg';
import { DOT_PATH, PILL_PATH } from '../art/sketch';
import { color } from '../theme';

// 꽉 찬 알약 버튼 바탕(최종 디자인의 붉은 갈색 손그림 버튼). 버튼 크기에 맞춰 늘려요.
// round면 동그라미 버튼 바탕을 그려요.
// 버튼 여백과 상관없이 버튼 전체를 채우도록 감싼 칸 안에서 100%로 그려요.
// (웹은 크기를 주지 않으면 viewBox 비율로 높이가 정해지고, 아이폰은 버튼 여백만큼 폭이 줄어요.)
export default function SketchPill({ fill = color.primary, round = false }) {
  return (
    <View pointerEvents="none" style={StyleSheet.absoluteFill}>
      <Svg width="100%" height="100%" viewBox={round ? '0 0 44 44' : '0 0 326 54'} preserveAspectRatio="none" style={styles.svg}>
        <Path d={round ? DOT_PATH : PILL_PATH} fill={fill} stroke={color.ink} strokeWidth={1.3} strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
      </Svg>
    </View>
  );
}

const styles = StyleSheet.create({ svg: { overflow: 'visible' } });
