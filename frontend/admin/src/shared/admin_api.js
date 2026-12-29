// 관리자 API 공용 호출과 로그인 상태. 로그인 쿠키는 HttpOnly라 화면에서 읽을 수 없고 브라우저가 자동으로 보낸다.
import { ref } from 'vue'

const AUTH = '/api/v1/admin/auth'
// 로그인한 관리자({ name }). 아직 확인하지 않았거나 로그인하지 않았으면 null이다.
export const admin = ref(null)
// 작업 중에 로그인이 만료됐는지. 화면을 유지한 채 로그인 창을 띄울 때 쓴다.
export const expired = ref(false)

export async function adminRequest(url, body, signal) {
  const timeout = AbortSignal.timeout(15000)
  const response = await fetch(url, {
    method: body ? 'POST' : 'GET',
    cache: 'no-store',
    // X-Omni-Request: 다른 사이트가 관리자 몰래 보낸 변경 요청을 서버가 구분하는 데 쓴다.
    headers: { 'Content-Type': 'application/json', 'X-Omni-Request': '1' },
    body: body ? JSON.stringify(body) : undefined,
    signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
  })
  let json = null
  try { json = await response.json() } catch {}
  if (!response.ok || !json) {
    const ended = response.status === 401 && !url.startsWith(AUTH)
    if (ended) expired.value = true
    // 화면이 충돌(409)·없음(404)을 구분해 처리하도록 서버 오류 코드와 상태를 함께 넘긴다.
    const error = new Error(ended ? '로그인이 만료되었습니다. 다시 로그인한 뒤 한 번 더 시도해 주세요.'
      : json?.error?.message || '관리자 서비스에 연결하지 못했습니다.')
    error.status = response.status
    error.code = json?.error?.code
    // 입력 검증 실패(422)는 어느 항목이 왜 거부됐는지 detail 배열로 온다.
    error.details = Array.isArray(json?.detail) ? json.detail : []
    throw error
  }
  return json.data
}

// 로그인했으면 true, 하지 않았으면 false. 서버에 연결하지 못하면 로그인 여부를 알 수 없으므로 오류를 던진다.
export async function checkSession() {
  try {
    admin.value = await adminRequest(AUTH + '/session')
  } catch (error) {
    if (error.status !== 401) throw error
    admin.value = null
  }
  return Boolean(admin.value)
}

export async function login(email, password) {
  admin.value = await adminRequest(AUTH + '/login', { email, password })
  expired.value = false
}

export function logout() {
  return adminRequest(AUTH + '/logout', {})
}

// 로그인 후 돌아갈 주소. 관리자 사이트 안의 경로만 받는다.
export function returnPath(value) {
  return typeof value === 'string' && /^\/admin(?=[/?#]|$)(?!\/login)/.test(value) ? value : '/admin'
}
