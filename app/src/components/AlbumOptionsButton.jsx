import { useNavigation } from '@react-navigation/native';
import { Pressable, StyleSheet } from 'react-native';
import Svg, { Circle } from 'react-native-svg';
import { color, size } from '../theme';

// 08.6 앨범 옵션(···)을 여는 버튼이에요. 회고가 나오기 전에도 앨범에서 나가거나 친구를 신고할 수 있게 진행 화면마다 둬요(KAN-134).
// canManage={false}면 「친구에게 공개한 사진 관리」를, alone이면 「친구 신고하기」를 메뉴에서 빼요.
export default function AlbumOptionsButton({ roomId, canManage = true, alone = false, style }) {
  const navigation = useNavigation();
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel="앨범 옵션"
      onPress={() => navigation.navigate('AlbumMenu', { roomId, canManage, alone })}
      style={[styles.button, style]}
    >
      <Svg width={20} height={20} viewBox="0 0 24 24" fill={color.text}>
        <Circle cx={5} cy={12} r={1.8} />
        <Circle cx={12} cy={12} r={1.8} />
        <Circle cx={19} cy={12} r={1.8} />
      </Svg>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  button: { width: size.touch, height: size.touch, alignItems: 'center', justifyContent: 'center' },
});
