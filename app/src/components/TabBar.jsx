import { Pressable, StyleSheet, Text, View } from 'react-native';
import Svg, { Path } from 'react-native-svg';
import { color } from '../theme';
import SketchBorder from './SketchBorder';
import { tabReset } from '../navigation/tabSwitch';

// 아래 떠 있는 탭(앨범, 캡처, 내 정보).
// 아이콘은 최종 디자인의 손그림 선이에요.
const TABS = [
  {
    key: 'Home',
    label: '앨범',
    icon: [
      'M18.0 6.0 C18.8 6.0 19.1 5.9 19.5 6.2 C20.0 6.5 20.5 7.3 20.8 7.7 C21.1 8.1 21.1 8.1 21.1 8.8 C21.1 9.4 21.1 10.6 21.0 11.6 C21.0 12.5 20.8 13.8 20.8 14.6 C20.9 15.5 21.3 16.1 21.3 16.7 C21.3 17.4 21.1 18.1 20.8 18.6 C20.5 19.0 19.9 19.2 19.4 19.5 C19.0 19.7 18.8 19.9 18.1 20.0 C17.4 20.1 16.2 20.1 15.1 20.1 C14.1 20.1 12.7 20.1 11.8 20.2 C10.8 20.2 10.3 20.4 9.3 20.3 C8.4 20.2 6.9 19.9 6.1 19.7 C5.2 19.6 4.6 19.6 4.2 19.4 C3.8 19.1 3.9 18.7 3.7 18.4 C3.5 18.0 3.0 17.9 2.9 17.3 C2.8 16.6 2.9 15.3 2.9 14.4 C2.9 13.4 2.9 12.2 3.0 11.4 C3.0 10.5 3.0 9.9 3.1 9.2 C3.1 8.5 3.0 7.8 3.2 7.3 C3.4 6.8 4.0 6.3 4.4 6.1 C4.9 5.9 5.2 6.2 6.0 6.2 C6.8 6.2 8.1 6.1 9.1 6.0 C10.1 6.0 11.2 5.8 12.2 5.8 C13.2 5.8 14.1 5.9 15.0 5.9 C16.0 5.9 17.3 5.9 18.0 6.0 Z',
      'M7.0 3.1 C7.6 3.1 9.5 3.0 10.6 3.0 C11.7 3.0 12.6 3.0 13.7 3.0 C14.7 3.0 16.3 2.9 16.8 2.9',
    ],
  },
  {
    key: 'Shots',
    label: '캡처',
    icon: [
      'M7.5 3.1 C7.0 3.1 5.5 2.8 4.7 3.1 C3.9 3.3 3.2 3.9 2.9 4.7 C2.6 5.5 2.9 7.2 2.9 7.7',
      'M16.3 3.1 C16.9 3.2 18.8 3.3 19.5 3.5 C20.2 3.8 20.4 3.9 20.6 4.5 C20.8 5.1 20.7 6.8 20.8 7.2',
      'M2.7 16.6 C2.9 17.1 3.1 19.0 3.4 19.7 C3.7 20.4 3.9 20.4 4.6 20.6 C5.2 20.9 7.1 21.0 7.5 21.1',
      'M21.3 16.2 C21.2 16.7 21.1 18.4 20.9 19.1 C20.6 19.8 20.3 20.2 19.6 20.5 C18.9 20.8 17.2 21.0 16.7 21.1',
    ],
  },
  {
    key: 'MyInfo',
    label: '내 정보',
    icon: [
      'M15.9 8.0 C15.9 8.5 15.8 9.2 15.6 9.7 C15.3 10.2 14.9 10.8 14.4 11.2 C14.0 11.6 13.3 11.9 12.7 12.0 C12.1 12.1 11.4 12.0 10.8 11.8 C10.2 11.6 9.8 11.3 9.4 10.9 C9.0 10.5 8.8 10.0 8.6 9.6 C8.3 9.2 8.2 8.8 8.2 8.3 C8.1 7.8 8.0 7.1 8.2 6.5 C8.5 6.0 9.3 5.4 9.7 5.0 C10.1 4.6 10.3 4.2 10.8 4.1 C11.4 3.9 12.4 3.9 13.0 4.0 C13.6 4.1 13.9 4.3 14.3 4.8 C14.7 5.2 15.2 5.9 15.4 6.4 C15.7 7.0 15.9 7.4 15.9 8.0 Z',
      'M4.0 21.2 C4.2 20.6 4.5 18.4 5.3 17.5 C6.1 16.5 7.5 16.0 8.7 15.5 C9.8 15.1 11.0 14.8 12.1 14.8 C13.2 14.7 14.1 14.9 15.3 15.3 C16.5 15.8 18.4 16.5 19.2 17.4 C19.9 18.4 19.9 20.3 20.0 20.9',
    ],
  },
];

export default function TabBar({ navigation, current }) {
  const go = (key) => {
    if (key === current) return;
    navigation.reset(tabReset(key));
  };
  return (
    <View style={styles.bar}>
      <SketchBorder corner={31} />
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
            <Svg width={22} height={22} viewBox="0 0 24 24" fill="none" stroke={color.text} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
              {tab.icon.map((d) => <Path key={d} d={d} />)}
            </Svg>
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
  text: { fontSize: 11, fontWeight: '500', color: color.text },
  textOn: { fontWeight: '700' },
});
