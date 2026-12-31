// 가상 물류센터(frontend/warehouse)의 src/center/centers.ts와 같은 목록이다.
const centers = ['DC-01', 'DC-02', 'DC-03', 'DC-04', 'DC-05']

// 운영은 관리자와 같은 호스트의 /warehouse/, 개발은 5175번 포트의 별도 서버를 쓴다.
const base = import.meta.env?.DEV ? `http://${location.hostname}:5175/` : '/warehouse/'

/** 거점을 주면 그 센터의 운영 화면 주소를, 시뮬레이션이 없는 거점이면 null을 돌려준다. */
export function warehouseUrl(site) {
  if (!site) return base
  return site.type === '중앙 물류센터' && centers.includes(site.id) ? `${base}?center=${site.id}` : null
}
