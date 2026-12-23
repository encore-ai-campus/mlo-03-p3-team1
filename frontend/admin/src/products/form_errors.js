// 상품 등록 입력 오류를 항목별 안내 문구로 바꾼다. 키는 입력란의 name과 같다. (고시 항목은 disclosure.항목명)
import { disclosureFields } from './disclosure_fields.js'

const labels = {
  source_goods_no: '상품 코드', brand_name: '브랜드', product_name: '상품명', category_id: '카테고리',
  list_price: '정상가', sale_price: '판매가', image_url: '이미지 주소', flags: '상품 태그',
  warehouse_id: '입고 물류센터', quantity: '입고 수량',
  ...Object.fromEntries(disclosureFields.map(f => ['disclosure.' + f.key, f.label])),
}

function withParticle(word) {
  const code = word.charCodeAt(word.length - 1) - 0xac00
  return word + (code >= 0 && code < 11172 && code % 28 ? '을' : '를')
}

const required = (name, verb = '입력') => `${withParticle(labels[name])} ${verb}해 주세요.`

const integer = (name, min, max) =>
  `${labels[name]}에는 ${Number(min).toLocaleString('ko-KR')}~${Number(max).toLocaleString('ko-KR')} 사이의 정수를 입력해 주세요.`

// 전송 전에 입력란 하나를 검사한다. 문제가 없으면 빈 문자열을 돌려준다.
export function inputError(el) {
  const { validity: v, name, type } = el
  if (v.badInput || v.rangeUnderflow || v.rangeOverflow || v.stepMismatch) return integer(name, el.min, el.max)
  if (el.required && !el.value.trim()) return required(name, type === 'select-one' ? '선택' : '입력')
  if (v.typeMismatch || v.patternMismatch) return '이미지 주소는 http:// 또는 https://로 시작하는 주소로 입력해 주세요.'
  return v.valid ? '' : `${labels[name]} 값을 확인해 주세요.`
}

// 서버의 422 응답(FastAPI detail 배열)을 { 입력란 name: 안내 문구 }로 바꾼다.
export function serverErrors(details) {
  const errors = {}
  for (const { type, loc = [], msg = '', ctx } of details || []) {
    let name = loc.slice(1).join('.')
    // 정상가와 판매가를 함께 보는 검사는 위치가 body뿐이라 판매가에 표시한다.
    if (!name && type === 'value_error') name = 'sale_price'
    if (!labels[name] || errors[name]) continue
    errors[name] = type === 'missing' || type === 'string_too_short' ? required(name)
      : type === 'string_too_long' ? `${withParticle(labels[name])} ${ctx?.max_length}자 이하로 입력해 주세요.`
        : type === 'value_error' ? msg.replace(/^Value error, /, '')
          : `${labels[name]} 값을 확인해 주세요.`
  }
  return errors
}
