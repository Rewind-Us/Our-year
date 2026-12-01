import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useAuth } from '../auth/AuthProvider';
import Screen from '../components/Screen';
import { routes } from '../navigation/routes';
import { getActiveRoom } from '../rooms/roomStore';
import { color, font, space } from '../theme';

// 개발 중에만 보이는 화면 목록이에요. 원하는 화면으로 바로 이동해요.
// 방이 필요한 화면(03~05)은 마지막으로 만든 방으로 열어요. 방이 없으면 홈에서 먼저 방을 만들어요.
export default function DevMenuScreen({ navigation }) {
  const { session, signOut } = useAuth();
  const [room, setRoom] = useState(null);
  useEffect(() => {
    getActiveRoom().then(setRoom);
  }, []);
  return (
    <Screen headerTitle="화면 목록" onBack={navigation.goBack}>
      <View style={styles.list}>
        {routes.map((route) => (
          <Pressable
            key={route.name}
            accessibilityRole="button"
            disabled={route.needsRoom && !room}
            onPress={() =>
              navigation.navigate(route.name, { ...(route.devParams || {}), ...(route.needsRoom ? { roomId: room.id } : {}) })
            }
            style={({ pressed }) => [styles.row, pressed && styles.pressed]}
          >
            <Text style={styles.number}>{route.wireframe}</Text>
            <Text style={[styles.name, route.needsRoom && !room && styles.off]} numberOfLines={1}>
              {route.title}
              {route.component ? '' : ' (다음 작업)'}
              {route.needsRoom && !room ? ' (방 필요)' : ''}
            </Text>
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
        {session ? (
          <Pressable
            accessibilityRole="button"
            onPress={signOut}
            style={({ pressed }) => [styles.row, pressed && styles.pressed]}
          >
            <Text style={styles.number}>계정</Text>
            <Text style={styles.name} numberOfLines={1}>로그아웃 ({session.user.email})</Text>
          </Pressable>
        ) : null}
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
  off: { color: color.muted },
});
