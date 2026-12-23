// 관리자 API 공용 호출. 관리자 인증 구현 전 임시 토큰(ADMIN_API_TOKEN)을 X-Admin-Token 헤더로 보낸다.
// 토큰은 메모리에만 두어 메뉴를 옮겨도 유지되고, 새로고침하면 다시 입력한다.
import { ref } from 'vue'

export const adminToken = ref('')

export async function adminRequest(url, token, body) {
  const response = await fetch(url, {
    method: body ? 'POST' : 'GET',
    cache: 'no-store',
    headers: { 'Content-Type': 'application/json', 'X-Admin-Token': token },
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(15000),
  })
  let json = null
  try { json = await response.json() } catch {}
  if (!response.ok) {
    // 화면이 충돌(409)·없음(404)을 구분해 처리하도록 서버 오류 코드와 상태를 함께 넘긴다.
    const error = new Error(json?.error?.message || '관리자 서비스에 연결하지 못했습니다.')
    error.status = response.status
    error.code = json?.error?.code
    // 입력 검증 실패(422)는 어느 항목이 왜 거부됐는지 detail 배열로 온다.
    error.details = Array.isArray(json?.detail) ? json.detail : []
    throw error
  }
  return json.data
}
