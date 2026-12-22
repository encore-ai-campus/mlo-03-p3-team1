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
