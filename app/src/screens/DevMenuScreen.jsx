import { Pressable, StyleSheet, Text, View } from 'react-native';
import Screen from '../components/Screen';
import { routes } from '../navigation/routes';
import { color, font, space } from '../theme';

// 개발 중에만 보이는 화면 목록이에요. 원하는 화면으로 바로 이동해요.
export default function DevMenuScreen({ navigation }) {
  return (
    <Screen headerTitle="화면 목록" onBack={navigation.goBack}>
      <View style={styles.list}>
        {routes.map((route) => (
          <Pressable
            key={route.name}
            accessibilityRole="button"
            onPress={() => navigation.navigate(route.name)}
            style={({ pressed }) => [styles.row, pressed && styles.pressed]}
          >
            <Text style={styles.number}>{route.wireframe}</Text>
            <Text style={styles.name} numberOfLines={1}>{route.title.replace(/\n/g, ' ')}</Text>
          </Pressable>
        ))}
        <Pressable
          accessibilityRole="button"
          onPress={() => navigation.navigate('LegacyDemo')}
          style={({ pressed }) => [styles.row, pressed && styles.pressed]}
        >
          <Text style={styles.number}>KAN-8</Text>
          <Text style={styles.name} numberOfLines={1}>예전 웹 체험판 (예시 데이터)</Text>
        </Pressable>
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  list: { marginTop: space.sm },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: space.md,
    minHeight: 48,
    borderBottomWidth: 1,
    borderBottomColor: color.line,
  },
  pressed: { backgroundColor: color.soft },
  number: { ...font.label, width: 40, color: color.muted },
  name: { ...font.body, flex: 1, color: color.text },
});
