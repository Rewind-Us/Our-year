import { StyleSheet, Text, View } from 'react-native';
import { color } from '../theme';

// 동그란 체크 표시예요. on이면 검은 바탕에 흰 체크.
export default function Check({ on, size = 24 }) {
  return (
    <View
      style={[
        styles.circle,
        { width: size, height: size, borderRadius: size / 2 },
        on ? styles.on : styles.off,
      ]}
    >
      {on ? <Text style={[styles.mark, { fontSize: size * 0.55 }]}>✓</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  circle: { alignItems: 'center', justifyContent: 'center', borderWidth: 1.5, borderColor: color.text },
  on: { backgroundColor: color.text },
  off: { backgroundColor: color.background },
  mark: { color: color.onPrimary, fontWeight: '900' },
});
