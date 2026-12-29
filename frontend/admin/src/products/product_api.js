import { ref } from 'vue'
import { adminRequest } from '../shared/admin_api'

const base = '/api/v1/admin/products'
export const options = ref(null)
export const accessError = ref('')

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
