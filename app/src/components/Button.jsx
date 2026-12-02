import { Pressable, StyleSheet, Text } from 'react-native';
import { color, font, radius, size } from '../theme';

// variant
//   primary   검은 버튼
//   secondary 회색 버튼
//   outline   흰 바탕에 검은 테두리
//   text      글자만
export default function Button({ label, onPress, variant = 'primary', disabled = false, style, children, accessibilityLabel }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel}
      accessibilityState={{ disabled }}
      onPress={onPress}
      disabled={disabled}
      style={({ pressed }) => [
        styles.base,
        styles[variant],
        disabled && variant !== 'text' && styles.disabled,
        pressed && !disabled && styles.pressed,
        style,
      ]}
    >
      {children || (
        <Text style={[styles.label, variant !== 'primary' && styles.darkLabel, disabled && styles.disabledLabel]}>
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
  primary: { backgroundColor: color.primary },
  secondary: { backgroundColor: color.soft },
  outline: { backgroundColor: color.background, borderWidth: 1.5, borderColor: color.text },
  text: { backgroundColor: 'transparent', minHeight: size.touch, paddingHorizontal: 8 },
  disabled: { backgroundColor: color.soft, borderColor: color.soft },
  pressed: { opacity: 0.8 },
  label: { ...font.button, color: color.onPrimary },
  darkLabel: { color: color.text },
  disabledLabel: { color: color.muted },
});
