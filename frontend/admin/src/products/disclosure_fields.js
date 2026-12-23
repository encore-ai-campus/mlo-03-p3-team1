// 상품정보제공고시 입력 항목. 최대 길이는 백엔드 ProductDisclosure 스키마와 같게 유지한다.
export const disclosureFields = [
  { key: 'volume_or_weight', label: '용량 또는 중량', max: 300, placeholder: '예) 본품 170ml' },
  { key: 'product_specification', label: '제품 주요 사양', max: 200, placeholder: '예) 모든 피부 타입' },
  { key: 'shelf_life', label: '사용기한 또는 개봉 후 사용기간', max: 200, placeholder: '예) 제조일로부터 36개월 / 개봉 후 12개월' },
  { key: 'country_of_origin', label: '제조국', max: 100, placeholder: '예) 대한민국' },
  { key: 'manufacturer', label: '제조업자', max: 200 },
  { key: 'responsible_seller', label: '책임판매업자', max: 200 },
  { key: 'customized_seller', label: '맞춤형화장품 판매업자', max: 200, value: '해당 없음' },
  { key: 'functional_cosmetic_status', label: '기능성 화장품 여부', max: 200, value: '해당 없음' },
  { key: 'customer_service_phone', label: '소비자 상담 전화번호', max: 30, placeholder: '예) 070-1234-5678' },
  { key: 'directions', label: '사용 방법', max: 10000, long: true },
  { key: 'ingredients', label: '전성분', max: 10000, long: true, placeholder: '쉼표로 구분해 입력하세요. 예) 정제수, 글리세린' },
  {
    key: 'precautions', label: '사용할 때의 주의사항', max: 10000, long: true,
    value: '1) 사용 중 또는 사용 후 붉은 반점, 부어오름, 가려움증 등의 이상이 생기면 전문가와 상담할 것. '
      + '2) 상처가 있는 부위에는 사용을 자제할 것. '
      + '3) 어린이의 손이 닿지 않는 곳에 보관하고 직사광선을 피할 것.',
  },
  {
    key: 'quality_guarantee', label: '품질보증기준', max: 10000, long: true,
    value: '본 제품에 이상이 있을 경우 소비자분쟁해결기준에 따라 교환 또는 환불해 드립니다.',
  },
]

export function emptyDisclosure() {
  return Object.fromEntries(disclosureFields.map(({ key, value = '' }) => [key, value]))
}
