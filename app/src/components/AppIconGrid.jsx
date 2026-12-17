import { Image } from 'expo-image';
import { Pressable, StyleSheet, View } from 'react-native';
import { APP_ICONS } from '../appIcon/appIcons';
import { color } from '../theme';
import SketchBorder from './SketchBorder';

// 앱 아이콘 9가지를 3칸씩 보여 줘요(01.6, 10.3). 고른 칸은 바깥에 붉은 손그림 테두리를 둘러요.
export default function AppIconGrid({ value, onChange, size = 100, disabled }) {
  const corner = Math.round(size * 0.24);
  return (
    <View accessibilityRole="radiogroup" accessibilityLabel="앱 아이콘" style={styles.grid}>
      {APP_ICONS.map((icon) => {
        const on = icon.key === value;
        return (
          <Pressable
            key={icon.key}
            accessibilityRole="radio"
            accessibilityLabel={icon.name}
            accessibilityState={{ checked: on, disabled: Boolean(disabled) }}
            disabled={disabled}
            onPress={() => onChange(icon.key)}
            style={{ width: size, height: size }}
          >
            <Image source={icon.source} style={{ width: size, height: size, borderRadius: corner }} contentFit="cover" />
            <SketchBorder corner={corner} />
            {on ? (
              <View pointerEvents="none" style={[styles.ring, { borderRadius: corner + 6 }]}>
                <SketchBorder corner={corner + 6} tint={color.primary} width={2.6} />
              </View>
            ) : null}
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  grid: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between', rowGap: 22 },
  ring: { position: 'absolute', left: -6, top: -6, right: -6, bottom: -6 },
});
