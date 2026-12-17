import { StyleSheet, Text, View } from 'react-native';
import Button from '../components/Button';
import Screen from '../components/Screen';
import { routeByName } from '../navigation/routes';
import { color, font, radius, space } from '../theme';

// 아직 만들지 않은 화면이에요(와이어프레임 06 이후). 번호와 이름만 보여 줘요.
export default function PlaceholderScreen({ navigation, route }) {
  const info = routeByName[route.name];
  return (
    <Screen
      onBack={navigation.canGoBack() ? navigation.goBack : undefined}
      title={info.title}
      footer={<Button label="홈으로" variant="secondary" onPress={() => navigation.reset({ index: 0, routes: [{ name: 'Home' }] })} />}
    >
      <View style={styles.placeholder}>
        <Text style={styles.badge}>와이어프레임 {info.wireframe}</Text>
        <Text style={styles.note}>다음 작업에서 만들어요.</Text>
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  placeholder: {
    marginTop: space.lg,
    padding: space.lg,
    borderRadius: radius.card,
    borderWidth: 1,
    borderStyle: 'dashed',
    borderColor: color.line,
    alignItems: 'center',
    gap: space.xs,
  },
  badge: { ...font.label, color: color.text },
  note: { ...font.caption, color: color.muted },
});
