import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { color, font, space } from '../theme';
import Header from './Header';
import Snow from './Snow';

// 모든 화면의 기본 틀이에요.
// 위에서부터 헤더, 소제목과 제목, 본문(스크롤), 아래 버튼 영역 순서예요.
// scroll={false}면 본문이 화면 높이를 채우고 스크롤하지 않아요.
// top은 소제목 위에 넣는 줄이에요(예: 06.5 달 칩).
// backdrop은 화면 전체 기준으로 겹쳐 두는 층이에요(예: 시작 화면 로고를 화면 한가운데에).
// art는 본문 아래 빈자리에 두는 손그림이에요. artGap은 그림과 아래 버튼 영역 사이 간격이에요.
export default function Screen({
  headerTitle,
  onBack,
  onClose,
  headerRight,
  top,
  eyebrow,
  title,
  description,
  children,
  footer,
  scroll = true,
  backgroundColor,
  art,
  artGap = 38,
  titleStyle,
  backdrop,
  footerStyle,
}) {
  const showHeader = Boolean(headerTitle || onBack || onClose || headerRight);
  const heading = (
    <>
      {top}
      {eyebrow ? <Text style={styles.eyebrow}>{eyebrow}</Text> : null}
      {title ? <Text accessibilityRole="header" style={[styles.title, titleStyle]}>{title}</Text> : null}
      {description ? <Text style={styles.description}>{description}</Text> : null}
    </>
  );
  return (
    <SafeAreaView style={[styles.safe, backgroundColor && { backgroundColor }]} edges={['top', 'bottom']}>
      <Snow />
      {backdrop ? <View pointerEvents="box-none" style={StyleSheet.absoluteFill}>{backdrop}</View> : null}
      {showHeader ? <Header title={headerTitle} onBack={onBack} onClose={onClose} right={headerRight} /> : null}
      {scroll ? (
        // 키보드가 올라오면 그만큼 여백을 두고, 쓰고 있는 입력 칸이 보이게 올려요(iOS, KAN-144).
        <ScrollView contentContainerStyle={[styles.content, !showHeader && styles.noHeader]} keyboardShouldPersistTaps="handled" automaticallyAdjustKeyboardInsets>
          {heading}
          {children}
          {art ? <View style={[styles.art, { paddingBottom: Math.max(0, artGap - space.lg) }]} pointerEvents="none" accessibilityElementsHidden importantForAccessibility="no-hide-descendants">{art}</View> : null}
        </ScrollView>
      ) : (
        <View style={[styles.content, styles.fill, !showHeader && styles.noHeader]}>
          {heading}
          {children}
        </View>
      )}
      {footer ? <View style={[styles.footer, footerStyle]}>{footer}</View> : null}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: color.background },
  content: { flexGrow: 1, paddingHorizontal: space.lg, paddingTop: space.sm, paddingBottom: space.lg },
  fill: { flex: 1 },
  art: { flexGrow: 1, justifyContent: 'flex-end', alignItems: 'center', paddingTop: space.md },
  noHeader: { paddingTop: space.xl },
  eyebrow: { ...font.subtitle, color: color.muted, marginBottom: 6 },
  title: { ...font.title, color: color.text },
  description: { ...font.small, color: color.muted, marginTop: space.sm },
  footer: { gap: 6, paddingHorizontal: space.lg, paddingTop: space.md, paddingBottom: space.md },
});
