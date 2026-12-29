// 관리자 API 공용 호출과 로그인 상태. 로그인 쿠키는 HttpOnly라 화면에서 읽을 수 없고 브라우저가 자동으로 보낸다.
import { ref } from 'vue'

const AUTH = '/api/v1/admin/auth'
const EXPIRED = '로그인이 만료되었습니다. 다시 로그인한 뒤 한 번 더 시도해 주세요.'
const CHANGED = 'omni-admin-changed'
// 로그인한 관리자({ admin_id, name, expires_in }). 아직 확인하지 않았거나 로그인하지 않았으면 null이다.
export const admin = ref(null)
// 작업 중에 로그인이 만료됐는지. 업무 화면을 가리고 로그인 창을 띄운다. 입력한 내용은 남아 있다.
export const expired = ref(false)
// 만료된 뒤 같은 관리자가 다시 로그인한 횟수. 화면이 데이터를 새로 받는 신호로 쓴다.
export const renewals = ref(0)

let channel
let timer
let deadline = Infinity
// 로그인할 때마다 늘린다. 로그인하기 전에 보낸 요청의 늦은 응답이 새 로그인 상태를 바꾸지 않게 한다.
let version = 0
// 페이지를 비우고 새로 여는 중인지. 이때 도착한 응답은 화면에 넘기지 않고, 변경 요청도 보내지 않는다.
let leaving = false

export async function adminRequest(url, body, signal) {
  if (body && !url.startsWith(AUTH)) await confirmBeforeChange()
  const started = version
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
  if (leaving) return new Promise(() => {})
  if (!response.ok || !json) {
    const ended = response.status === 401 && !url.startsWith(AUTH)
    if (ended && started === version) expired.value = true
    // 화면이 충돌(409)·없음(404)을 구분해 처리하도록 서버 오류 코드와 상태를 함께 넘긴다.
    const error = new Error(ended ? EXPIRED
      : json?.error?.message || '관리자 서비스에 연결하지 못했습니다.')
    error.status = response.status
    error.code = json?.error?.code
    // 입력 검증 실패(422)는 어느 항목이 왜 거부됐는지 detail 배열로 온다.
    error.details = Array.isArray(json?.detail) ? json.detail : []
    throw error
  }
  return json.data
}

function accept(data) {
  admin.value = data
  clearTimeout(timer)
  // 만료 시각은 서버가 정한다. 남은 시간을 모르면(이전 버전 서버) 다음 요청의 401로 알게 된다.
  deadline = data.expires_in ? Date.now() + data.expires_in * 1000 : Infinity
  if (data.expires_in) timer = setTimeout(checkNow, data.expires_in * 1000)
  if (!expired.value) return
  expired.value = false
  renewals.value += 1
}

// 업무 화면에 남은 조회 결과, 초안, 진행 중인 요청을 모두 비우도록 페이지를 새로 연다.
function clearPage(path) {
  leaving = true
  clearTimeout(timer)
  if (path) location.replace(path)
  else {
    sessionStorage.setItem(CHANGED, '1')
    location.reload()
  }
}

// 계정이 바뀌어 화면을 비웠는지 한 번만 알려 준다.
export function takeChangedNotice() {
  const changed = sessionStorage.getItem(CHANGED)
  sessionStorage.removeItem(CHANGED)
  return Boolean(changed)
}

// 로그인했으면 true, 하지 않았으면 false. 서버에 연결하지 못하면 로그인 여부를 알 수 없으므로 오류를 던진다.
export async function checkSession() {
  try {
    accept(await adminRequest(AUTH + '/session'))
  } catch (error) {
    if (error.status !== 401) throw error
    admin.value = null
  }
  return Boolean(admin.value)
}

// 이 화면의 관리자가 지금도 로그인해 있는지 서버에 확인한다. 만료됐으면 화면을 가리고, 다른 계정이면 비운다.
async function confirmAdmin() {
  const started = version
  let current
  try {
    current = await adminRequest(AUTH + '/session')
  } catch (error) {
    if (error.status !== 401) throw error
    if (started === version) expired.value = true
    return !expired.value
  }
  if (started !== version) return !expired.value
  const { admin_id: id, name } = admin.value
  // 번호를 알려 주지 않는 이전 버전 서버에서는 이름으로 비교한다.
  if (id && current.admin_id ? id !== current.admin_id : name !== current.name) {
    clearPage()
    return false
  }
  accept(current)
  return true
}

// 다른 탭에서 계정이 바뀌었을 수 있으므로 변경 요청을 보내기 직전에 확인한다. unsent: 요청을 보내지 않았다는 표시.
async function confirmBeforeChange() {
  if (!admin.value) return // 비교할 관리자가 없다. 로그인하지 않은 요청은 서버가 거절한다.
  let message = EXPIRED
  try {
    if (!leaving && await confirmAdmin()) return
  } catch {
    message = '로그인 상태를 확인하지 못해 저장하지 않았습니다. 잠시 후 다시 시도해 주세요.'
  }
  throw Object.assign(new Error(message), { unsent: true, details: [] })
}

function checkNow() {
  if (!admin.value || leaving) return
  if (Date.now() >= deadline) expired.value = true
  return confirmAdmin().catch(() => {})
}

// 다른 탭의 로그인·로그아웃을 받고, 탭으로 돌아올 때 로그인 상태를 확인한다. 화면을 열 때 한 번 부른다.
export function watchSession() {
  channel = new BroadcastChannel('omni-admin')
  channel.onmessage = ({ data }) => {
    if (!admin.value || leaving) return
    if (data === 'logout') clearPage('/admin/login')
    // 확인하지 못하면 다른 계정일 수 있으므로 가린다.
    else confirmAdmin().catch(() => { expired.value = true })
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) checkNow() })
}

export async function login(email, password) {
  const before = admin.value
  const current = await adminRequest(AUTH + '/login', { email, password })
  version += 1
  channel?.postMessage('login')
  // 이전 화면의 관리자와 같은 사람이라고 확인된 경우에만 작성 중인 내용을 남긴다.
  if (before && !(before.admin_id && before.admin_id === current.admin_id)) clearPage()
  else accept(current)
}

export async function logout() {
  await adminRequest(AUTH + '/logout', {})
  channel?.postMessage('logout')
  clearPage('/admin/login')
}

// 다시 로그인하지 않고 작성 중인 내용을 버린다.
export function discard() {
  clearPage('/admin/login')
}

// 로그인 후 돌아갈 주소. 관리자 사이트 안의 경로만 받는다.
export function returnPath(value) {
  return typeof value === 'string' && /^\/admin(?=[/?#]|$)(?!\/login)/.test(value) ? value : '/admin'
}
