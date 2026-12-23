import { Pressable, StyleSheet, Text } from 'react-native';
import { ARROW } from '../art/icons';
import { color } from '../theme';
import Icon from './Icon';
import SketchBorder from './SketchBorder';

// 「하나씩 다시 보기」처럼 손그림 테두리를 두른 작은 버튼이에요. arrow={false}면 화살표를 빼요.
export default function PillButton({ label, onPress, style, arrow = true }) {
  return (
    <Pressable accessibilityRole="button" onPress={onPress} style={[styles.pill, style]}>
      <SketchBorder corner={18} />
      <Text style={styles.label}>{label}</Text>
      {arrow ? <Icon paths={ARROW} size={16} strokeWidth={2.4} /> : null}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  pill: { flexDirection: 'row', alignItems: 'center', gap: 4, minHeight: 36, paddingVertical: 6, paddingHorizontal: 14, borderRadius: 18, backgroundColor: color.background },
  label: { fontSize: 14, fontWeight: '700', color: color.text },
});
