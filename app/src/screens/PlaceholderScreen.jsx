import { StyleSheet, Text, View } from 'react-native';
import Button from '../components/Button';
import Screen from '../components/Screen';
import { routeByName } from '../navigation/routes';
import { color, font, radius, space } from '../theme';

// 아직 만들지 않은 화면이에요. 와이어프레임 번호와 다음 화면으로 가는 버튼만 보여 줘요.
export default function PlaceholderScreen({ navigation, route }) {
  const info = routeByName[route.name];

  const go = (target) => {
    if (target.reset) {
      navigation.reset({ index: 0, routes: [{ name: target.to }] });
    } else if (target.replace) {
      navigation.replace(target.to);
    } else {
      navigation.navigate(target.to);
    }
  };

  const canGoBack = navigation.canGoBack() && !info.hideBack;

  return (
    <Screen
      onBack={canGoBack ? navigation.goBack : undefined}
      headerRight={__DEV__ ? <Button label="화면 목록" variant="text" onPress={() => navigation.navigate('DevMenu')} /> : null}
      eyebrow={info.eyebrow}
      title={info.title}
      description={info.description}
      footer={info.next.map((target) => (
        <Button key={target.label} label={target.label} variant={target.variant} onPress={() => go(target)} />
      ))}
    >
      <View style={styles.placeholder}>
        <Text style={styles.badge}>와이어프레임 {info.wireframe}</Text>
        <Text style={styles.note}>화면 내용은 다음 작업에서 만들어요.</Text>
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
