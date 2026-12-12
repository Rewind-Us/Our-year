import { useState } from 'react';
import { Modal, Pressable, StyleSheet, Text, View } from 'react-native';
import { color, font, radius, space } from '../theme';
import Button from './Button';
import PhotoBox from './PhotoBox';
import Screen from './Screen';

export default function YearbookSuggestions({ proposals, pages, friendName, busy, onClose, onApply }) {
  const [chosen, setChosen] = useState(() => new Set());
  const count = proposals.filter(({ month }) => chosen.has(month)).length;
  return (
    <Modal visible animationType="slide" onRequestClose={onClose}>
      <Screen headerTitle="이어북 달 바꾸기" onClose={onClose} title={`${friendName}님과 함께한 달`} footer={
        <Button label={count ? `${count}개월 바꾸기` : '지금 사진 유지하기'} disabled={busy || !proposals.length}
          onPress={() => onApply(chosen)} />
      }>
        {proposals.length ? null : <Text style={styles.note}>지금 바꿀 수 있는 달이 없어요.</Text>}
        {proposals.map((pair) => (
          <View key={pair.id} style={styles.card}>
            <View style={styles.heading}>
              <Text accessibilityRole="header" style={styles.month}>{pair.month}월</Text>
              <Pressable accessibilityRole="checkbox" accessibilityLabel={`${pair.month}월 사진 바꾸기`} accessibilityState={{ checked: chosen.has(pair.month) }}
                onPress={() => setChosen((previous) => {
                  const next = new Set(previous);
                  if (next.has(pair.month)) next.delete(pair.month);
                  else next.add(pair.month);
                  return next;
                })} style={[styles.choice, chosen.has(pair.month) && styles.choiceActive]}>
                <Text style={[styles.choiceText, chosen.has(pair.month) && styles.activeText]}>
                  {chosen.has(pair.month) ? '바꾸기' : '유지'}
                </Text>
              </Pressable>
            </View>
            <View style={styles.row}>
              <View style={styles.column}>
                <Text style={styles.note}>현재</Text>
                <PhotoBox uri={pages[pair.month]?.uri} label="빈 달" radius={8} style={styles.tall} />
              </View>
              <View style={styles.column}>
                <Text style={styles.note}>잇기로 바꾼 뒤</Text>
                <View style={styles.row}>
                  <PhotoBox uri={pair.own} radius={8} style={styles.tall} />
                  {pair.friend ? <PhotoBox uri={pair.friend} radius={8} style={styles.tall} /> : null}
                </View>
              </View>
            </View>
          </View>
        ))}
      </Screen>
    </Modal>
  );
}

const styles = StyleSheet.create({
  card: { borderWidth: 1, borderColor: color.line, borderRadius: radius.tile, padding: space.md, gap: space.sm, marginTop: space.md },
  heading: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  month: { ...font.button, color: color.ink },
  choice: { paddingHorizontal: space.md, minHeight: 44, justifyContent: 'center', borderRadius: radius.button, backgroundColor: color.soft },
  choiceActive: { backgroundColor: color.primary },
  choiceText: { ...font.label, color: color.ink },
  activeText: { color: color.onPrimary },
  row: { flexDirection: 'row', gap: space.sm },
  column: { flex: 1, gap: space.xs },
  note: { ...font.small, color: color.muted },
  tall: { flex: 1, height: 112 },
});
