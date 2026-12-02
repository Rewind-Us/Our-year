import { StyleSheet, Text, View } from 'react-native';
import { color } from '../theme';

// 이름 첫 글자를 넣은 동그란 프로필이에요. dashed면 아직 비어 있는 자리예요.
export default function Avatar({ name, size = 72, dashed = false, label }) {
  const circle = { width: size, height: size, borderRadius: size / 2 };
  if (dashed) {
    return (
      <View style={[styles.base, styles.dashed, circle]} accessibilityLabel={label || '빈 자리'}>
        {label ? <Text style={styles.dashedText}>{label}</Text> : null}
      </View>
    );
  }
  return (
    <View style={[styles.base, styles.filled, circle]} accessibilityLabel={name}>
      <Text style={[styles.initial, { fontSize: size / 3 }]}>{(name || '?').slice(0, 1)}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  base: { alignItems: 'center', justifyContent: 'center' },
  filled: { backgroundColor: color.avatar },
  dashed: { borderWidth: 1.5, borderStyle: 'dashed', borderColor: color.dashed },
  initial: { fontWeight: '800', color: color.text },
  dashedText: { fontSize: 15, fontWeight: '700', color: color.muted },
});
