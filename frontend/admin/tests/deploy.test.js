import assert from 'node:assert/strict'
import { readdir } from 'node:fs/promises'
import { after, before, test } from 'node:test'
import { preview } from 'vite'
import { assertFrontendResponse } from './deploy_assertions.js'

let server
let baseUrl

before(async () => {
  const previewServer = await preview({
    logLevel: 'silent',
    preview: { host: '127.0.0.1', port: 0 },
  })
  server = previewServer.httpServer
  baseUrl = `http://127.0.0.1:${server.address().port}`
})

after(async () => {
  if (server) {
    await new Promise((resolve, reject) => {
      server.close((error) => (error ? reject(error) : resolve()))
    })
  }
})

test('홈 페이지와 빌드된 JavaScript를 제공한다', async () => {
  await assertFrontendResponse(baseUrl)
})

test('3D 매장 프레임과 모델을 관리자 배포 경로에서 제공한다', async () => {
  const frame = await fetch(`${baseUrl}/assets/offline_store.html`)
  assert.equal(frame.status, 200)
  const html = await frame.text()
  assert.match(html, /<title>3D 매장 시뮬레이션<\/title>/)
  const entry = html.match(/<script\b[^>]*\bsrc="(\/assets\/[^"/]+\.js)"/)?.[1]
  assert.ok(entry)
  const files = await readdir(new URL('../dist/assets/', import.meta.url))
  const model = files.find(file => /^shelf_module-.*\.glb$/.test(file))
  assert.ok(model)
  for (const resource of [entry, `/assets/${model}`]) {
    const response = await fetch(baseUrl + resource)
    assert.equal(response.status, 200)
    assert.doesNotMatch(response.headers.get('content-type') ?? '', /^text\/html\b/)
    assert.ok((await response.arrayBuffer()).byteLength > 0)
  }
})
