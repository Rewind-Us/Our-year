import { Pressable, StyleSheet, Text, View } from 'react-native';
import { color, font, size, space } from '../theme';

// 화면 맨 위 줄이에요. 왼쪽 뒤로 가기, 가운데 제목, 오른쪽 자리(닫기 버튼, 진행 표시 등)를 둬요.
export default function Header({ title, onBack, onClose, right }) {
  return (
    <View style={styles.row}>
      <View style={styles.side}>
        {onBack ? (
          <Pressable accessibilityRole="button" accessibilityLabel="이전" onPress={onBack} hitSlop={8} style={styles.icon}>
            <Text style={styles.backIcon}>‹</Text>
          </Pressable>
        ) : null}
      </View>
      <Text style={styles.title} numberOfLines={1}>{title}</Text>
      <View style={[styles.side, styles.right]}>
        {right}
        {onClose ? (
          <Pressable accessibilityRole="button" accessibilityLabel="닫기" onPress={onClose} hitSlop={8} style={styles.icon}>
            <Text style={styles.closeIcon}>×</Text>
          </Pressable>
        ) : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  row: { height: size.header, flexDirection: 'row', alignItems: 'center', paddingHorizontal: space.md },
  side: { minWidth: size.touch * 2, flexDirection: 'row', alignItems: 'center' },
  right: { justifyContent: 'flex-end' },
  icon: { width: size.touch, height: size.touch, justifyContent: 'center', alignItems: 'center' },
  backIcon: { fontSize: 36, lineHeight: 40, color: color.text, marginLeft: -12 },
  closeIcon: { fontSize: 32, lineHeight: 36, color: color.text, marginRight: -6 },
  title: { flex: 1, textAlign: 'center', ...font.label, fontSize: 15, color: color.text },
});
