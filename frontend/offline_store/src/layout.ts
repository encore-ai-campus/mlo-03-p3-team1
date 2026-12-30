import type { Footprint } from './motion'

export const width = 16
export const depth = 12
export const entrance = { x: 0, z: 4.35 }
export const side = Math.PI / 2

export type Product = { name: string; count: number; reserved: number }
export const available = (product: Product) => product.count - product.reserved
export function status(product: Product) {
  const quantity = available(product)
  return quantity === 0 ? '품절' : quantity <= 10 ? '부족' : '정상'
}

export type Display = Footprint & {
  code: string
  name: string
  title: string
  kind: 'wall' | 'aisle' | 'round'
  angle: number
  poster: number
  colors: number[]
  items: Product[]
}

function display(
  code: string,
  name: string,
  title: string,
  kind: Display['kind'],
  x: number,
  z: number,
  w: number,
  d: number,
  angle: number,
  poster: number,
  colors: number[],
  products: string[],
): Display {
  return {
    code,
    name,
    title,
    kind,
    x,
    z,
    w,
    d,
    angle,
    poster,
    colors,
    items: products.map((name, i) => ({
      name,
      count: code === 'H01' && i === 0 ? 1 : 3 + ((code.charCodeAt(0) * 7 + i * 11) % 23),
      reserved: 0,
    })),
  }
}

const mint = [0x86d9b2, 0x338e82, 0xc4ecde, 0x66bd8b]
const blue = [0x79c7ed, 0x4383ce, 0xbadbee, 0x93a5e7]
const rose = [0xfa96ae, 0xc54b60, 0xffb99f, 0xed6784]
const honey = [0xffc856, 0xf28e35, 0xfade9d, 0xe6a168]
const lilac = [0xc3a2ed, 0x9969bb, 0xedbbe4, 0x9190d9]

export const displays = [
  display('A01', '스킨케어', 'SKIN CARE', 'wall', -4.9, -5.55, 4.1, 0.85, 0, 0, mint, [
    '어성초 진정 토너',
    '시카 리페어 세럼',
    '그린티 수딩 젤',
    '판테놀 크림',
  ]),
  display('B01', '더모 코스메틱', 'DERMO', 'wall', 0.2, -5.55, 4.0, 0.85, 0, 2, blue, [
    '수분 장벽 크림',
    '히알루론산 앰플',
    '저자극 토너',
    '약산성 폼 워시',
  ]),
  display('C01', '메이크업', 'MAKE UP', 'wall', 5.45, -5.55, 4.45, 0.85, 0, 1, rose, [
    '벨벳 쿠션',
    '코랄 블러셔',
    '립 글로스',
    '로즈 팔레트',
  ]),
  display('D01', '헤어케어', 'HAIR CARE', 'wall', -7.55, -3.35, 0.85, 3.35, side, 3, honey, [
    '아르간 샴푸',
    '볼륨 헤어 미스트',
    '실크 오일',
    '데일리 트리트먼트',
  ]),
  display('E01', '바디케어', 'BODY CARE', 'wall', -7.55, 0.05, 0.85, 3.35, side, 0, lilac, [
    '머스크 바디 워시',
    '라벤더 바디 밀크',
    '쉐어 핸드크림',
    '소프트 스크럽',
  ]),
  display('F01', '마스크팩', 'MASK PACK', 'aisle', -3.2, -2.3, 3.65, 1.15, 0, 0, mint, [
    '티트리 시트 마스크',
    '수딩 패드',
    '시카 마스크',
    '콜라겐 마스크',
  ]),
  display('G01', '클렌징', 'CLEANSING', 'aisle', 2.1, -2.3, 3.65, 1.15, 0, 2, blue, [
    '아쿠아 클렌징 폼',
    '딥 클렌징 오일',
    '멜팅 밤',
    '미셀라 워터',
  ]),
  display('H01', '선케어', 'SUN CARE', 'aisle', -3.2, 0.85, 3.65, 1.15, 0, 3, honey, [
    '데일리 수분 선크림',
    '톤업 선크림',
    '쿨링 선스틱',
    '워터 선 젤',
  ]),
  display('I01', '립 메이크업', 'LIP COLOR', 'aisle', 2.1, 0.85, 3.65, 1.15, 0, 1, rose, [
    '워터 틴트',
    '플럼 립밤',
    '피치 글로스',
    '벨벳 립스틱',
  ]),
  display('J01', '향수', 'FRAGRANCE', 'aisle', 6.25, -1.8, 1.15, 3.6, -side, 0, lilac, [
    '코튼 오 드 퍼퓸',
    '베르가못 미스트',
    '플로럴 퍼퓸',
    '우디 롤온',
  ]),
  display('K01', '이달의 올영픽', 'OLIVE PICK', 'round', 3.6, 3.95, 2.35, 2.35, 0, 0, mint, [
    '시카 앰플 기획 세트',
    '수분 세럼',
    '그린티 에센스',
    '진정 크림',
  ]),
]

export const counter = { x: -5.75, z: 3.85, w: 1.02, d: 3.45 }
export const plants = [
  [-7.31, 5.36],
  [7.28, 5.36],
  [7.34, -4.47],
  [-7.38, -5.5],
]
export const cart = { x: 6.82, z: 1.25, w: 0.76, d: 1.16 }
export const baskets = { x: -2.56, z: 4.92, w: 1.03, d: 0.66 }
export const bench = { x: 6.26, z: 3.84, w: 0.5, d: 2 }
export const obstacles: Footprint[] = [
  ...displays,
  counter,
  cart,
  baskets,
  bench,
  ...plants.map(([x, z]) => ({ x, z, w: 0.65, d: 0.65 })),
  { x: -7.08, z: 3.65, w: 1.8, d: 3.04 },
]

export function distanceTo(p: { x: number; z: number }, box: Footprint) {
  return Math.hypot(Math.max(0, Math.abs(p.x - box.x) - box.w / 2), Math.max(0, Math.abs(p.z - box.z) - box.d / 2))
}

export function viewingSpot(display: Display) {
  const yaw = display.kind === 'round' ? -side : display.angle
  return {
    x: display.x + Math.sin(yaw) * (display.w / 2 + 0.64),
    z: display.z + Math.cos(yaw) * (display.d / 2 + 0.64),
    yaw,
  }
}

export function nearestDisplay(p: { x: number; z: number }) {
  let best = 1.35
  let near: Display | undefined
  for (const fixture of displays) {
    const distance = distanceTo(p, fixture)
    if (distance < best) {
      near = fixture
      best = distance
    }
  }
  return near
}
