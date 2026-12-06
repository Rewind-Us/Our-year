import { useEffect, useRef, useState } from 'react';
import { AccessibilityInfo, Animated, Easing, StyleSheet, useWindowDimensions, View } from 'react-native';
import Svg, { Path } from 'react-native-svg';
import { SNOWFLAKES } from '../art/sketch';
import { color } from '../theme';

// 최종 디자인의 눈 내리는 효과예요. 손그림 눈송이가 위에서 아래로 천천히 떨어지며 좌우로 살짝 흔들려요.
// 캔버스보다 덜 정신없게 12개 중 고르게 떨어진 6개만 쓰고, 1.6배 느리게(16~24초) 떨어뜨려요.
// 「동작 줄이기」를 켠 사람에게는 움직이지 않고 제자리에 보여요. 화면 뒤에 깔고 눌러도 아무 일 없어요.
const PICK = [11, 3, 5, 7, 2, 9];
const SLOW = 1.6;
const FLAKES = PICK.map((i) => ({ ...SNOWFLAKES[i], duration: SNOWFLAKES[i].duration * SLOW, delay: SNOWFLAKES[i].delay * SLOW }));

function Flake({ flake, height, scale, still }) {
  const fall = useRef(new Animated.Value(0)).current;
  const sway = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    if (still) return undefined;
    const total = flake.duration * 1000;
    // 디자인의 시작 지연(음수)만큼 이미 떨어진 자리에서 시작해요.
    const start = ((-flake.delay % flake.duration) / flake.duration) || 0;
    fall.setValue(start);
    const first = Animated.timing(fall, { toValue: 1, duration: total * (1 - start), easing: Easing.linear, useNativeDriver: true });
    const loop = Animated.loop(Animated.timing(fall, { toValue: 1, duration: total, easing: Easing.linear, useNativeDriver: true }), { resetBeforeIteration: true });
    first.start(({ finished }) => {
      if (finished) {
        fall.setValue(0);
        loop.start();
      }
    });
    const swing = Animated.loop(
      Animated.sequence([
        Animated.timing(sway, { toValue: 1, duration: 1700, easing: Easing.inOut(Easing.ease), useNativeDriver: true }),
        Animated.timing(sway, { toValue: 0, duration: 1700, easing: Easing.inOut(Easing.ease), useNativeDriver: true }),
      ]),
    );
    swing.start();
    return () => {
      first.stop();
      loop.stop();
      swing.stop();
    };
  }, [fall, sway, flake, still]);
  const translateY = still
    ? (((-flake.delay % flake.duration) / flake.duration) || 0.3) * height
    : fall.interpolate({ inputRange: [0, 1], outputRange: [-30, height + 30] });
  const translateX = still ? 0 : sway.interpolate({ inputRange: [0, 1], outputRange: [-7, 7] });
  return (
    <Animated.View style={[styles.flake, { left: flake.left * scale, transform: [{ translateY }, { translateX }] }]}>
      <Svg width={flake.size} height={flake.size} viewBox={`0 0 ${flake.size} ${flake.size}`}>
        <Path d={flake.d} fill={color.background} stroke={color.ink} strokeWidth={1.2} />
      </Svg>
    </Animated.View>
  );
}

export default function Snow() {
  const { width, height } = useWindowDimensions();
  const [still, setStill] = useState(false);
  useEffect(() => {
    AccessibilityInfo.isReduceMotionEnabled().then(setStill).catch(() => {});
    const sub = AccessibilityInfo.addEventListener('reduceMotionChanged', setStill);
    return () => sub?.remove?.();
  }, []);
  return (
    <View pointerEvents="none" style={StyleSheet.absoluteFill} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      {FLAKES.map((f, i) => (
        <Flake key={i} flake={f} height={height} scale={width / 390} still={still} />
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  flake: { position: 'absolute', top: 0 },
});
