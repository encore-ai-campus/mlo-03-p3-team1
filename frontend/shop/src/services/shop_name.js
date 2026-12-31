// 기존 원본 데이터의 상호를 Shop 표시명으로 치환한다.
const sourceName = '\uc62c\ub9ac\ube0c\uc601'

export function shopName(name) {
  return name?.replaceAll(sourceName, '엄니도영')
}
