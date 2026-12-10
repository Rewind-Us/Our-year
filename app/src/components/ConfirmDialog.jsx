import { Modal, Pressable, StyleSheet, Text, View } from 'react-native';
import { color } from '../theme';

// 확인 창이에요. (앨범 나가기, 삭제, 탈퇴 등) danger면 확인 글자를 빨갛게 보여요.
export default function ConfirmDialog({ visible, title, body, okLabel, onOk, onCancel, danger = false }) {
  return (
    <Modal transparent visible={visible} animationType="fade" onRequestClose={onCancel}>
      <View style={styles.backdrop}>
        <View accessibilityRole="alert" style={styles.box}>
          <View style={styles.text}>
            <Text style={styles.title}>{title}</Text>
            {body ? <Text style={styles.body}>{body}</Text> : null}
          </View>
          <View style={styles.buttons}>
            <Pressable accessibilityRole="button" onPress={onCancel} style={styles.button}>
              <Text style={styles.cancel}>취소</Text>
            </Pressable>
            <Pressable accessibilityRole="button" onPress={onOk} style={[styles.button, styles.okButton]}>
              <Text style={[styles.ok, danger && styles.okDanger]}>{okLabel}</Text>
            </Pressable>
          </View>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: color.backdrop, alignItems: 'center', justifyContent: 'center' },
  box: { width: 280, borderRadius: 16, backgroundColor: 'rgba(250,250,250,0.98)', overflow: 'hidden' },
  text: { paddingTop: 20, paddingHorizontal: 18, paddingBottom: 16, gap: 6, alignItems: 'center' },
  title: { fontSize: 16, fontWeight: '700', color: color.text, textAlign: 'center' },
  body: { fontSize: 13, lineHeight: 19, color: color.subtle, textAlign: 'center' },
  buttons: { flexDirection: 'row', borderTopWidth: 1, borderTopColor: '#DADADA' },
  button: { flex: 1, height: 46, alignItems: 'center', justifyContent: 'center' },
  okButton: { borderLeftWidth: 1, borderLeftColor: '#DADADA' },
  cancel: { fontSize: 16, color: color.text },
  ok: { fontSize: 16, fontWeight: '700', color: color.text },
  okDanger: { color: color.danger },
});
