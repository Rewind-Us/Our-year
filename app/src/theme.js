// 색, 글자, 간격을 한곳에 모아요. 디자인이 나오면 이 파일만 고쳐요.
// 지금 값은 흑백 와이어프레임에서 가져왔어요.
export const color = {
  background: '#FFFFFF',
  text: '#111111',
  subtle: '#3A3A3A',
  muted: '#6B6B6B',
  soft: '#F2F2F2',
  avatar: '#E5E5EA',
  line: '#E6E6E6',
  dashed: '#9E9E9E',
  dashedLight: '#BDBDBD',
  primary: '#111111',
  onPrimary: '#FFFFFF',
  backdrop: 'rgba(0,0,0,0.32)',
  // 한도를 넘었을 때처럼 꼭 알려야 하는 안내
  danger: '#C62828',
  dangerSoft: '#FDECEC',
};

export const font = {
  title: { fontSize: 30, fontWeight: '800', letterSpacing: -1, lineHeight: 39 },
  subtitle: { fontSize: 15, lineHeight: 22 },
  body: { fontSize: 15, lineHeight: 22 },
  small: { fontSize: 14, lineHeight: 21 },
  label: { fontSize: 13, fontWeight: '600' },
  button: { fontSize: 16, fontWeight: '700' },
  caption: { fontSize: 12, lineHeight: 18 },
};

export const space = {
  xs: 4,
  sm: 8,
  md: 16,
  lg: 24,
  xl: 32,
};

export const radius = {
  button: 29,
  card: 28,
  field: 24,
  tile: 16,
};

export const size = {
  button: 58,
  header: 64,
  touch: 44,
};
