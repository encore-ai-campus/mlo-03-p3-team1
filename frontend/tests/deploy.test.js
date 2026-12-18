import assert from 'node:assert/strict'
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
  const { html } = await assertFrontendResponse(baseUrl)
  assert.match(html, /<title>OMNI Logistics \| 물류 관리<\/title>/)
})

test('판매 사이트 경로가 별도 HTML과 JavaScript를 제공한다', async () => {
  const [store, logistics] = await Promise.all([
    assertFrontendResponse(new URL('/store/', baseUrl)),
    assertFrontendResponse(baseUrl),
  ])
  assert.match(store.html, /<title>OMNI Store \| 판매 사이트<\/title>/)
  assert.notEqual(store.bundlePath, logistics.bundlePath)
})
