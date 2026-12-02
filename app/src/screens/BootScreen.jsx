import { ActivityIndicator, StyleSheet, View } from 'react-native';
import { useAuth } from '../auth/AuthProvider';
import Button from '../components/Button';
import Screen from '../components/Screen';
import { color } from '../theme';

// 저장된 로그인을 불러오는 동안, 또는 서버에서 내 정보를 못 받았을 때 보여요.
export default function BootScreen() {
  const { status, reloadMe, signOut } = useAuth();

  if (status === 'meError') {
    return (
      <Screen
        title={'서버에 연결하지\n못했어요'}
        description="인터넷 연결을 확인하고 다시 시도해 주세요."
        footer={
          <>
            <Button label="다시 시도" onPress={reloadMe} />
            <Button label="로그아웃" variant="text" onPress={signOut} />
          </>
        }
      />
    );
  }

  return (
    <View style={styles.center}>
      <ActivityIndicator color={color.text} accessibilityLabel="불러오는 중" />
    </View>
  );
}

const styles = StyleSheet.create({
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: color.background },
});
