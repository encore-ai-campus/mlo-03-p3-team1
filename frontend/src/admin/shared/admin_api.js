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
  if (!response.ok) throw new Error(json?.error?.message || '관리자 서비스에 연결하지 못했습니다.')
  return json.data
}
