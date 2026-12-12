import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { getAppIconKey, setAppIconKey } from '../appIcon/appIcons';
import AppIconGrid from '../components/AppIconGrid';
import Button from '../components/Button';
import Screen from '../components/Screen';
import { color } from '../theme';

// 01.6 앱 아이콘 고르기 (가입 마지막 단계, KAN-127)
// 고른 아이콘은 「시작하기」를 누를 때 바꿔요. 기본 아이콘이면 그대로 홈으로 가요.
export default function IconPickScreen({ navigation }) {
  const [value, setValue] = useState('default');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    getAppIconKey().then(setValue);
  }, []);

  const start = async () => {
    if (busy) return;
    setBusy(true);
    try {
      await setAppIconKey(value);
    } catch {
      // 아이콘을 못 바꿔도 가입은 끝났어요. 내 정보에서 다시 바꿀 수 있어요.
    }
    navigation.reset({ index: 0, routes: [{ name: 'Home' }] });
  };

  return (
    <Screen
      onBack={navigation.canGoBack() ? navigation.goBack : undefined}
      headerRight={<Text style={styles.step}>2 / 2</Text>}
      eyebrow="마지막으로,"
      title={'홈 화면에 둘\n아이콘을 골라요'}
      description="나중에 내 정보에서 언제든 바꿀 수 있어요."
      footer={<Button label={busy ? '바꾸는 중' : '시작하기'} onPress={start} disabled={busy} />}
    >
      <View style={styles.grid}>
        <AppIconGrid value={value} onChange={setValue} size={100} disabled={busy} />
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  step: { fontSize: 14, color: color.muted },
  grid: { marginTop: 40, paddingHorizontal: 6 },
});
