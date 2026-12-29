// 관리자 API 공용 호출과 로그인 상태. 로그인 쿠키는 HttpOnly라 화면에서 읽을 수 없고 브라우저가 자동으로 보낸다.
import { computed, ref } from 'vue'

const AUTH = '/api/v1/admin/auth'
const EXPIRED = '로그인이 만료되었습니다. 다시 로그인한 뒤 한 번 더 시도해 주세요.'
const CHANGED = 'omni-admin-changed'
// 로그인한 관리자({ admin_id, name, expires_in }). 아직 확인하지 않았거나 로그인하지 않았으면 null이다.
export const admin = ref(null)
// 작업 중에 로그인이 만료됐는지. 업무 화면을 가리고 로그인 창을 띄운다. 입력한 내용은 남아 있다.
export const expired = ref(false)
// 탭으로 돌아왔거나 다른 탭에서 로그인해 계정을 다시 확인하는 중('checking')이거나, 확인하지 못했는지('failed').
export const verification = ref('')
// 업무 화면을 가릴지. 누가 로그인해 있는지 확인된 동안에만 보여 준다.
export const locked = computed(() => expired.value || Boolean(verification.value))
// 만료된 뒤 같은 관리자가 다시 로그인한 횟수. 화면이 데이터를 새로 받는 신호로 쓴다.
export const renewals = ref(0)

let channel
let timer
let deadline = Infinity
// 로그인할 때마다 늘린다. 로그인하기 전에 보낸 요청의 늦은 응답이 새 로그인 상태를 바꾸지 않게 한다.
let version = 0
// 가장 나중에 시작한 확인. 확인이 겹치면 이 결과만 화면에 반영하고, 변경 요청을 보낼지도 이 결과로 정한다.
let latest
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

const MAX_SECONDS = 24 * 60 * 60 // 서버 설정 ADMIN_SESSION_SECONDS의 상한
const whole = (value, max) => Number.isInteger(value) && value > 0 && value <= max
const complete = data => whole(data?.admin_id, Number.MAX_SAFE_INTEGER) && whole(data.expires_in, MAX_SECONDS)
  && typeof data.name === 'string' && data.name.trim() !== ''

// 로그인·세션 응답을 받는다. 관리자 번호, 이름, 남은 시간이 없거나 올바르지 않으면(이전 버전 서버) 같은 관리자인지, 언제 만료되는지
// 알 수 없으므로 이름으로 짐작하지 않고 확인 실패로 처리한다.
async function requestAdmin(path, body) {
  const data = await adminRequest(AUTH + path, body)
  if (complete(data)) return data
  throw Object.assign(new Error('서버가 관리자 정보를 모두 보내지 않아 화면을 열 수 없습니다. 서버 담당자에게 알려 주세요.'), { incomplete: true })
}

function accept(data) {
  admin.value = data
  clearTimeout(timer)
  // 만료 시각은 서버가 정한다.
  deadline = Date.now() + data.expires_in * 1000
  timer = setTimeout(checkNow, data.expires_in * 1000)
  latest = Promise.resolve(true) // 먼저 보낸 확인의 늦은 응답이 이 로그인을 되돌리지 않게 한다.
  verification.value = ''
  if (!expired.value) return
  expired.value = false
  renewals.value += 1
}

// 업무 화면에 남은 조회 결과, 초안, 진행 중인 요청을 모두 비우도록 페이지를 새로 연다.
function clearPage(path) {
  leaving = true
  verification.value = 'checking' // 새로 열릴 때까지 가린다.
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
    accept(await requestAdmin('/session'))
  } catch (error) {
    if (error.status !== 401) throw error
    admin.value = null
  }
  return Boolean(admin.value)
}

// 이 화면의 관리자가 지금도 로그인해 있는지 서버에 확인한다. 만료됐으면 화면을 가리고, 다른 계정이면 비운다.
// 그사이 새 확인이나 로그인이 있었으면 이 응답은 오래된 것이므로 버리고 false를 돌려준다.
function confirmAdmin() {
  const run = (async () => {
    const outdated = () => leaving || run !== latest
    let current
    try {
      current = await requestAdmin('/session')
    } catch (error) {
      if (outdated()) return false
      if (error.status !== 401) throw error
      expired.value = true
      verification.value = ''
      return false
    }
    if (outdated()) return false
    if (admin.value.admin_id !== current.admin_id) {
      clearPage()
      return false
    }
    accept(current)
    return true
  })()
  latest = run
  return run
}

// 확인하는 동안 새 확인이 시작됐으면 그 결과까지 기다려, 마지막에 확인한 상태를 돌려준다.
async function confirmLatest() {
  confirmAdmin()
  let run
  let same
  do {
    run = latest
    same = await run
  } while (run !== latest)
  return same && !leaving
}

// 다른 탭에서 계정이 바뀌었을 수 있으므로 변경 요청을 보내기 직전에 확인한다. unsent: 요청을 보내지 않았다는 표시.
async function confirmBeforeChange() {
  if (!admin.value) return // 비교할 관리자가 없다. 로그인하지 않은 요청은 서버가 거절한다.
  let message = EXPIRED
  try {
    if (!leaving && await confirmLatest()) return
  } catch {
    verification.value = 'failed'
    message = '로그인 상태를 확인하지 못해 저장하지 않았습니다. 잠시 후 다시 시도해 주세요.'
  }
  throw Object.assign(new Error(message), { unsent: true, details: [] })
}

// 확인이 끝날 때까지 업무 화면을 가린다. 연결하지 못했으면 가린 채로 두고 다시 시도하게 한다.
export async function checkNow() {
  if (!admin.value || leaving) return
  if (Date.now() >= deadline) expired.value = true
  if (!verification.value) verification.value = 'checking'
  try { await confirmAdmin() } catch { verification.value = 'failed' }
}

// 다른 탭의 로그인·로그아웃을 받고, 탭으로 돌아올 때 로그인 상태를 확인한다. 화면을 열 때 한 번 부른다.
export function watchSession() {
  channel = new BroadcastChannel('omni-admin')
  channel.onmessage = ({ data }) => {
    if (!admin.value || leaving) return
    if (data === 'logout') clearPage('/admin/login')
    else checkNow()
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) checkNow() })
}

export async function login(email, password) {
  const before = admin.value
  let current
  try {
    current = await requestAdmin('/login', { email, password })
  } catch (error) {
    // 쿠키는 이미 새 로그인으로 바뀌었으므로 다른 탭도 계정을 확인하게 한다.
    if (error.incomplete) channel?.postMessage('login')
    throw error
  }
  version += 1
  channel?.postMessage('login')
  // 같은 관리자면 작성 중인 내용을 남기고, 다르면 비운다.
  if (before && before.admin_id !== current.admin_id) clearPage()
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
