import { Pressable, StyleSheet, Text, View } from 'react-native';
import { color } from '../theme';
import { comingSoon } from '../utils/comingSoon';

// 아래 떠 있는 탭(앨범, 캡처, 내정보). 캡처(11)는 다음 단계라 안내만 띄워요.
const TABS = [
  { key: 'Home', label: '앨범', icon: '▢' },
  { key: 'Shots', label: '캡처', icon: '⌗' },
  { key: 'MyInfo', label: '내정보', icon: '◯' },
];

export default function TabBar({ navigation, current }) {
  const go = (key) => {
    if (key === current) return;
    if (key === 'Shots') {
      comingSoon('캡처 모아 보기는 다음 단계에서 만들어요.');
      return;
    }
    navigation.reset({ index: 0, routes: [{ name: key }] });
  };
  return (
    <View style={styles.bar}>
      {TABS.map((tab) => {
        const on = tab.key === current;
        return (
          <Pressable
            key={tab.key}
            accessibilityRole="tab"
            accessibilityState={{ selected: on }}
            onPress={() => go(tab.key)}
            style={[styles.tab, on && styles.tabOn]}
          >
            <Text style={styles.icon}>{tab.icon}</Text>
            <Text style={[styles.text, on && styles.textOn]}>{tab.label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  bar: {
    position: 'absolute',
    bottom: 26,
    alignSelf: 'center',
    flexDirection: 'row',
    gap: 2,
    padding: 5,
    borderRadius: 34,
    backgroundColor: 'rgba(250,250,252,0.96)',
    shadowColor: '#000',
    shadowOpacity: 0.1,
    shadowRadius: 12,
    shadowOffset: { width: 0, height: 8 },
    elevation: 6,
  },
  tab: { width: 84, height: 54, borderRadius: 27, alignItems: 'center', justifyContent: 'center', gap: 2 },
  tabOn: { backgroundColor: '#E9E9EE' },
  icon: { fontSize: 18, color: color.text },
  text: { fontSize: 11, fontWeight: '500', color: color.text },
  textOn: { fontWeight: '700' },
});
