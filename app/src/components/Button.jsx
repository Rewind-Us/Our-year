import { useState } from 'react';
import { Pressable, StyleSheet, Text } from 'react-native';
import { color, font, radius, size } from '../theme';
import SketchBorder from './SketchBorder';
import SketchPill from './SketchPill';

// variant (최종 디자인의 손그림 버튼)
//   primary   붉은 갈색으로 칠한 손그림 알약(누를 수 없으면 흰 바탕에 테두리만)
//   secondary 흰 바탕에 손그림 테두리, 회색 글자
//   outline   흰 바탕에 손그림 테두리, 검은 글자
//   pill      회색 바탕에 손그림 테두리, 작은 알약(헤더 오른쪽 「완료」, 「하나씩 보기」 등)
//   text      글자만
export default function Button({ label, onPress, variant = 'primary', disabled = false, style, children, accessibilityLabel }) {
  // 버튼이 낮으면(예: 40px) 모서리 손그림도 그만큼 작게 그려요.
  const [corner, setCorner] = useState(26);
  const sketched = variant !== 'text';
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel}
      accessibilityState={{ disabled }}
      onPress={onPress}
      disabled={disabled}
      onLayout={sketched ? (e) => setCorner(Math.min(26, Math.floor(e.nativeEvent.layout.height / 2))) : undefined}
      style={({ pressed }) => [
        styles.base,
        styles[variant],
        disabled && variant !== 'text' && styles.disabled,
        disabled && variant === 'primary' && styles.primaryOff,
        pressed && !disabled && styles.pressed,
        style,
      ]}
    >
      {variant === 'primary' && !disabled ? <SketchPill fill={color.primary} /> : null}
      {variant === 'secondary' || variant === 'outline' || variant === 'pill' || (variant === 'primary' && disabled) ? <SketchBorder corner={corner} /> : null}
      {children || (
        <Text style={[styles.label, variant !== 'primary' && styles.darkLabel, variant === 'pill' && styles.pillLabel, disabled && styles.disabledLabel]}>
          {label}
        </Text>
      )}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  base: {
    minHeight: size.button,
    borderRadius: radius.button,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 20,
  },
  primary: { backgroundColor: 'transparent' },
  secondary: { backgroundColor: color.background },
  outline: { backgroundColor: color.background },
  pill: { minHeight: 40, paddingHorizontal: 16, borderRadius: 20, backgroundColor: color.soft },
  text: { backgroundColor: 'transparent', minHeight: size.touch, paddingHorizontal: 8 },
  disabled: { opacity: 0.9 },
  primaryOff: { backgroundColor: color.background },
  pressed: { opacity: 0.8 },
  label: { ...font.button, color: color.onPrimary },
  darkLabel: { color: color.text },
  pillLabel: { fontSize: 14, fontWeight: '700' },
  disabledLabel: { color: color.muted },
});
