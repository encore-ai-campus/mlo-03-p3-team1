import assert from 'node:assert/strict'
import { after, before, test } from 'node:test'
import { preview } from 'vite'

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
  const page = await fetch(`${baseUrl}/`)
  assert.equal(page.status, 200)
  assert.match(page.headers.get('content-type') ?? '', /^text\/html\b/)

  const html = await page.text()
  assert.match(html, /<div id="app"><\/div>/)

  const bundlePath = html.match(/<script\b[^>]*\bsrc="([^"]+\.js)"/)?.[1]
  assert.ok(bundlePath, 'HTML에 빌드된 JavaScript 경로가 있어야 한다')

  const bundle = await fetch(new URL(bundlePath, baseUrl))
  assert.equal(bundle.status, 200)
  assert.match(bundle.headers.get('content-type') ?? '', /^(?:text|application)\/javascript\b/)
  assert.ok((await bundle.text()).length > 0)
})
