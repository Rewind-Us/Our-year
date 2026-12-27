import { useState } from 'react';
import { Modal, Pressable, StyleSheet, Text, View } from 'react-native';
import { color, font, space } from '../theme';
import Button from './Button';
import PhotoBox from './PhotoBox';
import SketchBorder from './SketchBorder';
import Screen from './Screen';
import { CARD_WIDTH } from '../photos/sizedSource';

export default function YearbookSuggestions({ proposals, pages, friendName, busy, onClose, onApply }) {
  const [chosen, setChosen] = useState(() => new Set());
  const count = proposals.filter(({ month }) => chosen.has(month)).length;
  return (
    <Modal visible animationType="slide" onRequestClose={onClose}>
      <Screen onClose={onClose} title={`${friendName}님과 함께한 달`} titleStyle={styles.title} description="바꿀 달만 골라 주세요." footer={
        <Button label={count ? `${count}개월 바꾸기` : '지금 사진 유지하기'} disabled={busy || !proposals.length}
          onPress={() => onApply(chosen)} />
      }>
        {proposals.length ? null : <Text style={styles.note}>지금 바꿀 수 있는 달이 없어요.</Text>}
        {proposals.map((pair) => (
          <View key={pair.id} style={styles.card}>
            <SketchBorder corner={22} />
            <View style={styles.heading}>
              <Text accessibilityRole="header" style={styles.month}>{pair.month}월</Text>
              <Pressable accessibilityRole="checkbox" hitSlop={5} accessibilityLabel={`${pair.month}월 사진 바꾸기`} accessibilityState={{ checked: chosen.has(pair.month) }}
                onPress={() => setChosen((previous) => {
                  const next = new Set(previous);
                  if (next.has(pair.month)) next.delete(pair.month);
                  else next.add(pair.month);
                  return next;
                })} style={[styles.choice, chosen.has(pair.month) && styles.choiceActive]}>
                <SketchBorder corner={17} />
                <Text style={[styles.choiceText, chosen.has(pair.month) && styles.activeText]}>
                  {chosen.has(pair.month) ? '바꾸기' : '유지'}
                </Text>
              </Pressable>
            </View>
            <View style={styles.row}>
              <View style={styles.column}>
                <Text style={styles.note}>현재</Text>
                <PhotoBox uri={pages[pair.month]?.uri} label="빈 달" width={CARD_WIDTH} radius={8} style={styles.tall} />
              </View>
              <View style={styles.column}>
                <Text style={styles.note}>잇기로 바꾼 뒤</Text>
                <View style={styles.row}>
                  <PhotoBox uri={pair.own} width={CARD_WIDTH} radius={8} style={styles.tall} />
                  {pair.friend ? <PhotoBox uri={pair.friend} width={CARD_WIDTH} radius={8} style={styles.tall} /> : null}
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
  // 캔버스 07.8.3: 04처럼 큰 제목, 손그림 카드와 칩(KAN-76)
  title: { fontSize: 34, marginTop: 4 },
  card: { borderRadius: 22, padding: space.md, gap: space.sm, marginTop: space.md },
  heading: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  month: { fontSize: 22, fontWeight: '800', color: color.text },
  choice: { paddingHorizontal: 14, minHeight: 34, justifyContent: 'center', borderRadius: 17, backgroundColor: color.soft },
  choiceActive: { backgroundColor: color.primary },
  choiceText: { fontSize: 13, fontWeight: '700', color: color.text },
  activeText: { color: color.onPrimary },
  row: { flexDirection: 'row', gap: space.sm },
  column: { flex: 1, gap: space.xs },
  note: { ...font.small, color: color.muted },
  tall: { flex: 1, height: 112 },
});
