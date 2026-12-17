import { StyleSheet, Text, View } from 'react-native';
import { SvgXml } from 'react-native-svg';
import { FACES } from '../art/drawings';
import { color } from '../theme';

// 동그란 프로필이에요. 손그림 얼굴로 보여 줘요. 예시의 하루, 지수는 정해진 얼굴이고,
// 다른 이름은 이름에 따라 두 얼굴 중 하나를 골라요(같은 이름은 늘 같은 얼굴).
// dashed면 아직 비어 있는 자리예요.
const FACE_LIST = Object.values(FACES);
function faceFor(name) {
  if (!name) return null;
  if (FACES[name]) return FACES[name];
  let sum = 0;
  for (const ch of name) sum += ch.codePointAt(0);
  return FACE_LIST[sum % FACE_LIST.length];
}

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
      {faceFor(name) ? <SvgXml xml={faceFor(name)} width={size} height={size} /> : <Text style={[styles.initial, { fontSize: size / 3 }]}>{(name || '?').slice(0, 1)}</Text>}
    </View>
  );
}

const styles = StyleSheet.create({
  base: { alignItems: 'center', justifyContent: 'center' },
  filled: { backgroundColor: color.avatar, overflow: 'hidden' },
  dashed: { borderWidth: 1.5, borderStyle: 'dashed', borderColor: color.dashed },
  initial: { fontWeight: '800', color: color.text },
  dashedText: { fontSize: 15, fontWeight: '700', color: color.muted },
});
