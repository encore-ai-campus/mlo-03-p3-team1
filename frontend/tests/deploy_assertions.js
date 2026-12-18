import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'

function fetchDirect(url) {
  return fetch(url, { redirect: 'error', signal: AbortSignal.timeout(5000) })
}

export async function assertFrontendResponse(baseUrl, expectedHtmlHash) {
  const pageUrl = new URL(baseUrl)
  assert.match(pageUrl.protocol, /^https?:$/)
  const page = await fetchDirect(pageUrl)
  assert.equal(page.status, 200)
  assert.match(page.headers.get('content-type') ?? '', /^text\/html\b/i)

  const htmlBytes = Buffer.from(await page.arrayBuffer())
  if (expectedHtmlHash) {
    const actualHash = createHash('sha256').update(htmlBytes).digest('hex')
    assert.equal(actualHash, expectedHtmlHash.toLowerCase(), '배포된 HTML이 Jenkins 빌드 결과와 달라요')
  }

  const html = htmlBytes.toString('utf8')
  assert.match(html, /<div id="app"><\/div>/)
  const bundlePath = html.match(/<script\b[^>]*\bsrc="([^"]+\.js)"/)?.[1]
  assert.ok(bundlePath, 'HTML에 빌드된 JavaScript 경로가 있어야 한다')

  const bundleUrl = new URL(bundlePath, pageUrl)
  assert.equal(bundleUrl.origin, pageUrl.origin, '배포 서버에서 JavaScript를 제공해야 한다')
  const bundle = await fetchDirect(bundleUrl)
  assert.equal(bundle.status, 200)
  assert.match(bundle.headers.get('content-type') ?? '', /^(?:text|application)\/javascript\b/i)
  assert.ok((await bundle.arrayBuffer()).byteLength > 0)
  return { html, bundlePath }
}

export async function assertDeployedFrontend(urlVariable) {
  const baseUrl = process.env[urlVariable]
  const htmlHash = process.env.HTML_HASH ?? ''

  assert.ok(baseUrl, `${urlVariable}에 HAProxy를 거치지 않는 서버의 홈 URL을 지정하세요`)
  assert.match(htmlHash, /^[a-f0-9]{64}$/i, 'HTML_HASH에 Jenkins 빌드의 index.html SHA-256을 지정하세요')
  await assertFrontendResponse(baseUrl, htmlHash)
}
