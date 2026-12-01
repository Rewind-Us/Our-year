import { Pressable, StyleSheet, Text, View } from 'react-native';
import { color, font, size, space } from '../theme';

// 화면 맨 위 줄이에요. 뒤로 가기, 가운데 제목, 오른쪽 자리를 둬요.
export default function Header({ title, onBack, right }) {
  return (
    <View style={styles.row}>
      <View style={styles.side}>
        {onBack ? (
          <Pressable accessibilityRole="button" accessibilityLabel="이전" onPress={onBack} hitSlop={8} style={styles.back}>
            <Text style={styles.backIcon}>‹</Text>
          </Pressable>
        ) : null}
      </View>
      <Text style={styles.title} numberOfLines={1}>{title}</Text>
      <View style={[styles.side, styles.right]}>{right}</View>
    </View>
  );
}

const styles = StyleSheet.create({
  row: { height: size.header, flexDirection: 'row', alignItems: 'center', paddingHorizontal: space.md },
  side: { width: size.touch * 2, justifyContent: 'center' },
  right: { alignItems: 'flex-end' },
  back: { width: size.touch, height: size.touch, justifyContent: 'center' },
  backIcon: { fontSize: 34, lineHeight: 38, color: color.text },
  title: { flex: 1, textAlign: 'center', ...font.label, fontSize: 15, color: color.text },
});
