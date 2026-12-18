import { available, centerName, productName } from '../../stores/logistics.js'

export const quantity = (value) => new Intl.NumberFormat('ko-KR').format(value)

export const sections = {
  products: {
    title: '상품 관리', label: '상품 관리', icon: 'cube', description: '상품과 옵션별 SKU, 바코드 및 안전재고를 관리합니다.',
    create: '상품 등록', columns: [
      ['상품', 'name'], ['SKU', 'id'], ['브랜드', 'brand'], ['카테고리', 'category'], ['판매가', (row) => `${quantity(row.price)}원`], ['안전재고', 'safety'], ['판매 상태', 'status'],
    ],
  },
  centers: {
    title: '물류센터 관리', label: '물류센터', icon: 'warehouse', description: '물류센터와 센터별 보관 위치를 관리합니다.',
    create: '센터 등록', columns: [['센터명', 'name'], ['센터 코드', 'id'], ['위치', 'address'], ['운영 상태', 'status']],
  },
  orders: {
    title: '주문 관리', label: '주문 관리', icon: 'clipboard', description: '접수된 주문을 조회하고, 출고 센터를 배정합니다.',
    columns: [['주문번호', 'id'], ['수령인', 'customer'], ['배송 지역', 'address'], ['출고 센터', (row) => centerName(row.center)], ['접수일', 'date'], ['결제', 'payment'], ['상태', 'status']],
  },
  inbound: {
    title: '입고 관리', label: '입고 관리', icon: 'inbound', description: '입고 요청부터 수량 검수, LOT 등록 및 적치까지 처리합니다.',
    create: '입고 요청', columns: [['입고번호', 'id'], ['상품', (row) => productName(row.sku)], ['센터', (row) => centerName(row.center)], ['공급처', 'supplier'], ['예정 수량', 'quantity'], ['예정일', 'date'], ['상태', 'status']],
  },
  inventory: {
    title: '재고 관리', label: '재고 관리', icon: 'layers', description: '센터별 실재고, 예약재고와 LOT 사용기한을 확인합니다.',
    columns: [['상품', (row) => productName(row.sku)], ['센터', (row) => centerName(row.center)], ['LOT', 'lot'], ['위치', 'location'], ['실재고', 'actual'], ['예약', 'reserved'], ['가용', available], ['불량', 'defective'], ['격리', (row) => row.quarantined ?? 0], ['사용기한', 'expires']],
  },
  outbound: {
    title: '출고 관리', label: '출고 관리', icon: 'outbound', description: '출고 요청의 피킹과 패킹을 검수하고 출고를 확정합니다.',
    columns: [['출고번호', 'id'], ['주문번호', 'orderId'], ['센터', (row) => centerName(row.center)], ['요청일', 'date'], ['출고일', 'shippedAt'], ['상태', 'status']],
  },
  delivery: {
    title: '배송 관리', label: '배송 관리', icon: 'truck', description: '송장을 조회하고 배송 진행 상태와 변경 이력을 확인합니다.',
    columns: [['배송번호', 'id'], ['주문번호', 'orderId'], ['택배사', 'carrier'], ['송장번호', 'tracking'], ['센터', (row) => centerName(row.center)], ['예정일', 'due'], ['상태', 'status']],
  },
  returns: {
    title: '반품 관리', label: '반품 관리', icon: 'return', description: '반품을 등록하고 수거, 센터 도착 및 재고 반영까지 처리합니다.',
    create: '반품 등록', columns: [['반품번호', 'id'], ['주문번호', 'orderId'], ['반품 상품', (row) => productName(row.sku)], ['수량', 'quantity'], ['회수 센터', (row) => centerName(row.center)], ['회수 운송장', 'tracking'], ['접수일', 'date'], ['상태', 'status']],
  },
}

export const locationColumns = [['위치 코드', 'id'], ['센터', (row) => centerName(row.center)], ['구역', 'zone'], ['랙', 'rack'], ['선반', 'shelf']]
