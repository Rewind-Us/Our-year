import Svg, { Path } from 'react-native-svg';
import { color } from '../theme';

// 손그림 선 아이콘(art/icons.js의 경로 목록)을 그려요.
export default function Icon({ paths, size = 18, stroke = color.text, strokeWidth = 2.2, style }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={stroke} strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" style={style}>
      {paths.map((d) => <Path key={d} d={d} />)}
    </Svg>
  );
}
