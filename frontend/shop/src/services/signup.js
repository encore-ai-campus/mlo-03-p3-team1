export async function signup(email, password) {
  const response = await fetch('/api/v1/user/auth/signup', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
    signal: AbortSignal.timeout(15000),
  })
  if (response.status === 409) return '이미 가입된 이메일입니다.'
  if ([400, 422].includes(response.status)) return '이메일과 비밀번호를 확인해 주세요.'
  if (response.status !== 201 || (await response.json()).success !== true) {
    throw new Error('가입 서비스 연결 실패')
  }
  return ''
}
