import { useState } from 'react';
import { StyleSheet, View } from 'react-native';
import Svg, { Path } from 'react-native-svg';
import { SKETCH_EDGES } from '../art/sketch';
import { color } from '../theme';

// 최종 디자인의 삐뚤빼뚤 손그림 테두리예요.
// 모서리 4개는 그대로 그리고, 변 4개는 상자 크기에 맞춰 늘려요(9조각). 감싼 상자 위에 겹쳐 그려요.
const C = 26;
const stroke = { stroke: color.ink, strokeWidth: 1.3, fill: 'none', strokeLinecap: 'round' };

function Piece({ name, x, y, w, h, stretch, line }) {
  const { viewBox, paths } = SKETCH_EDGES[name];
  if (w <= 0 || h <= 0) return null;
  return (
    <Svg width={w} height={h} viewBox={viewBox} preserveAspectRatio={stretch ? 'none' : 'xMidYMid meet'} style={[styles.piece, { left: x, top: y }]}>
      {paths.map((d, i) => (
        <Path key={i} d={d} {...stroke} {...line} vectorEffect="non-scaling-stroke" />
      ))}
    </Svg>
  );
}

// tint, width로 선 색과 굵기를 바꿀 수 있어요(예: 고른 칸의 붉은 테두리).
export default function SketchBorder({ corner = C, tint, width }) {
  const line = { ...(tint ? { stroke: tint } : null), ...(width ? { strokeWidth: width } : null) };
  // 상자 크기를 재서 조각마다 정확한 크기로 그려요.
  const [box, setBox] = useState(null);
  const c = box ? Math.min(corner, box.w / 2, box.h / 2) : corner;
  return (
    <View
      pointerEvents="none"
      style={StyleSheet.absoluteFill}
      onLayout={(e) => setBox({ w: e.nativeEvent.layout.width, h: e.nativeEvent.layout.height })}
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
    >
      {box ? (
        <>
          <Piece name="tl" x={0} y={0} w={c} h={c} line={line} />
          <Piece name="tr" x={box.w - c} y={0} w={c} h={c} line={line} />
          <Piece name="br" x={box.w - c} y={box.h - c} w={c} h={c} line={line} />
          <Piece name="bl" x={0} y={box.h - c} w={c} h={c} line={line} />
          <Piece name="top" stretch x={c} y={0} w={box.w - 2 * c} h={c} line={line} />
          <Piece name="bottom" stretch x={c} y={box.h - c} w={box.w - 2 * c} h={c} line={line} />
          <Piece name="left" stretch x={0} y={c} w={c} h={box.h - 2 * c} line={line} />
          <Piece name="right" stretch x={box.w - c} y={c} w={c} h={box.h - 2 * c} line={line} />
        </>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  piece: { position: 'absolute', overflow: 'visible' },
});
