import { StyleSheet, Text, TextInput, View } from 'react-native';
import { color, font, radius, space } from '../theme';

// 테두리 안에 입력 칸 여러 개를 줄로 나눠 넣어요. (와이어프레임 01.1, 01.3)
export function FieldGroup({ children }) {
  const items = Array.isArray(children) ? children.filter(Boolean) : [children];
  return (
    <View style={styles.group}>
      {items.map((child, index) => (
        <View key={index} style={index < items.length - 1 ? styles.divider : null}>
          {child}
        </View>
      ))}
    </View>
  );
}

export function Field({ label, ...inputProps }) {
  return (
    <View style={styles.field}>
      <Text style={styles.label}>{label}</Text>
      <TextInput
        accessibilityLabel={label}
        placeholderTextColor={color.muted}
        style={styles.input}
        autoCorrect={false}
        {...inputProps}
      />
    </View>
  );
}

export function FormMessage({ children }) {
  if (!children) return null;
  return (
    <Text accessibilityRole="alert" accessibilityLiveRegion="polite" style={styles.message}>
      {children}
    </Text>
  );
}

const styles = StyleSheet.create({
  group: {
    borderWidth: 1.5,
    borderColor: color.text,
    borderRadius: radius.field,
    paddingHorizontal: 20,
    paddingVertical: space.xs,
  },
  divider: { borderBottomWidth: 1, borderBottomColor: color.line },
  field: { paddingVertical: 12, gap: space.xs },
  label: { ...font.label, fontSize: 12, color: color.muted },
  input: { fontSize: 17, color: color.text, padding: 0, minHeight: 24, outlineWidth: 0 },
  message: { ...font.label, color: color.text, marginTop: space.sm, marginHorizontal: space.xs },
});
