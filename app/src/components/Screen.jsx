import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { color, font, space } from '../theme';
import Header from './Header';

// 모든 화면의 기본 틀이에요.
// 위에서부터 헤더, 소제목과 제목, 본문(스크롤), 아래 버튼 영역 순서예요.
export default function Screen({ headerTitle, onBack, headerRight, eyebrow, title, description, children, footer }) {
  const showHeader = Boolean(headerTitle || onBack || headerRight);
  return (
    <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
      {showHeader ? <Header title={headerTitle} onBack={onBack} right={headerRight} /> : null}
      <ScrollView contentContainerStyle={[styles.content, !showHeader && styles.noHeader]} keyboardShouldPersistTaps="handled">
        {eyebrow ? <Text style={styles.eyebrow}>{eyebrow}</Text> : null}
        {title ? <Text accessibilityRole="header" style={styles.title}>{title}</Text> : null}
        {description ? <Text style={styles.description}>{description}</Text> : null}
        {children}
      </ScrollView>
      {footer ? <View style={styles.footer}>{footer}</View> : null}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: color.background },
  content: { flexGrow: 1, paddingHorizontal: space.lg, paddingTop: space.sm, paddingBottom: space.lg },
  noHeader: { paddingTop: space.xl },
  eyebrow: { ...font.subtitle, color: color.muted, marginBottom: space.xs },
  title: { ...font.title, color: color.text },
  description: { ...font.body, color: color.muted, marginTop: space.sm },
  footer: { gap: space.sm, paddingHorizontal: space.lg, paddingTop: space.md, paddingBottom: space.md },
});
