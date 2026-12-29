import { ref } from 'vue'
import { adminRequest } from '../shared/admin_api.js'

const base = '/api/v1/admin/products'
export const options = ref(null)
export const accessError = ref('')

export const UNANSWERED = '서버 응답을 받지 못했습니다. 이미 처리됐을 수 있으니 입력한 내용을 바꾸지 말고 다시 시도해 주세요. 같은 상품 코드는 두 번 등록되지 않습니다.'
export const ALREADY_SAVED = '이 상품 코드는 이미 등록되어 있습니다. 응답을 받지 못한 직전 요청이 처리된 것일 수 있으며, 이번 요청으로 중복 등록되지는 않았습니다. 상품이 맞는지 담당자에게 확인해 주세요.'

// 요청을 보냈지만 서버의 처리 결과를 알 수 없는지. 연결이 끊겼거나 응답이 잘렸거나 중간 서버가 대신 답한 경우다.
export const noAnswer = error => !error.unsent && (!error.status || error.status < 400 || error.status >= 500)

export async function loadOptions() {
  options.value = null
  accessError.value = ''
  try {
    const data = await adminRequest(base + '/options')
    if (!data.categories.length || !data.centers.length) {
      accessError.value = '등록 가능한 카테고리 또는 물류센터가 없습니다.'
      return
    }
    options.value = data
  } catch (error) {
    accessError.value = error.message
  }
}

export function registerProduct(form) {
  return adminRequest(base, {
    ...form, image_url: form.image_url || null, flags: form.flags || null,
  })
}

export function republish(id) {
  return adminRequest(base + '/' + id + '/publish', {})
}
