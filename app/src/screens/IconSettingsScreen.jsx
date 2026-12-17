import { useEffect, useState } from 'react';
import { StyleSheet, Text } from 'react-native';
import { getAppIconKey, setAppIconKey } from '../appIcon/appIcons';
import AppIconGrid from '../components/AppIconGrid';
import Screen from '../components/Screen';
import SketchCard from '../components/SketchCard';
import { color } from '../theme';

// 10.3 앱 아이콘 바꾸기 (내 정보에서, KAN-127)
// 누르면 바로 홈 화면 아이콘을 바꿔요. 못 바꾸면 원래 칸으로 되돌려요.
export default function IconSettingsScreen({ navigation }) {
  const [value, setValue] = useState('default');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');

  useEffect(() => {
    getAppIconKey().then(setValue);
  }, []);

  const pick = async (key) => {
    if (busy || key === value) return;
    const before = value;
    setValue(key);
    setBusy(true);
    setMessage('');
    try {
      await setAppIconKey(key);
    } catch {
      setValue(before);
      setMessage('아이콘을 바꾸지 못했어요. 잠시 후 다시 시도해 주세요.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Screen onBack={navigation.goBack} headerTitle="앱 아이콘">
      <SketchCard corner={28} style={styles.card}>
        <AppIconGrid value={value} onChange={pick} size={92} disabled={busy} />
      </SketchCard>
      {message ? <Text style={styles.error}>{message}</Text> : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  card: { marginTop: 24, paddingTop: 26, paddingBottom: 28, paddingHorizontal: 20 },
  error: { marginTop: 14, marginHorizontal: 4, fontSize: 13, lineHeight: 20, color: color.primary },
});
