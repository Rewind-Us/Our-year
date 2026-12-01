import { Pressable, StyleSheet, Text } from 'react-native';
import { color, font, radius, size } from '../theme';

// variant: primary(검은 버튼), secondary(회색 버튼), text(글자만)
export default function Button({ label, onPress, variant = 'primary', disabled = false, style }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled }}
      onPress={onPress}
      disabled={disabled}
      style={({ pressed }) => [
        styles.base,
        styles[variant],
        disabled && styles.disabled,
        pressed && !disabled && styles.pressed,
        style,
      ]}
    >
      <Text style={[styles.label, variant !== 'primary' && styles.subtleLabel, disabled && styles.disabledLabel]}>
        {label}
      </Text>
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
  text: { backgroundColor: 'transparent', minHeight: size.touch },
  disabled: { backgroundColor: color.soft },
  pressed: { opacity: 0.8 },
  label: { ...font.button, color: color.onPrimary },
  subtleLabel: { color: color.text },
  disabledLabel: { color: color.muted },
});
