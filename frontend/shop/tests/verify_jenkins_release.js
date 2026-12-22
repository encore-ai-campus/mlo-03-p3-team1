import assert from 'node:assert/strict'
import { test } from 'node:test'

// 머지 후 실제 Jenkins 빌드와 운영 HTML을 대조하는 수동 검증용 테스트.
test('운영 HTML의 배포 커밋과 빌드 번호가 Jenkins 기록과 일치한다', async () => {
  const { FRONTEND_URL, GIT_COMMIT, BUILD_NUMBER } = process.env
  assert.ok(FRONTEND_URL, 'FRONTEND_URL이 필요합니다.')
  assert.match(GIT_COMMIT ?? '', /^[a-f0-9]{40}$/)
  assert.match(BUILD_NUMBER ?? '', /^[1-9][0-9]*$/)

  const response = await fetch(new URL('/', FRONTEND_URL), {
    cache: 'no-store',
    redirect: 'error',
    signal: AbortSignal.timeout(10000),
  })
  assert.equal(response.status, 200)
  const html = await response.text()
  const releases = [...html.matchAll(/<!-- omni ([a-f0-9]{40}-[0-9]+) -->/g)]
  assert.deepEqual(releases.map(match => match[1]), [GIT_COMMIT + '-' + BUILD_NUMBER])
})
