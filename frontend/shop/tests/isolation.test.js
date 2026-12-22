import assert from 'node:assert/strict'
import test from 'node:test'
import { readFileSync, readdirSync } from 'node:fs'
import { dirname, resolve, relative, isAbsolute } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('../', import.meta.url))
function files(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap(entry => {
    const path = resolve(dir, entry.name)
    return entry.isDirectory() ? files(path) : [path]
  })
}

test('앱 소스는 다른 프로젝트의 파일을 직접 import하지 않는다', () => {
  for (const file of files(resolve(root, 'src')).filter(p => /\.(js|vue|css)$/.test(p))) {
    const source = readFileSync(file, 'utf8')
    for (const match of source.matchAll(/(?:from\s*|import\s*\(\s*|import\s*|url\(\s*)['"](\.[^'"]+)['"]/g)) {
      const path = relative(root, resolve(dirname(file), match[1]))
      assert(!path.startsWith('..') && !isAbsolute(path), `${file}: ${match[1]}`)
    }
  }
  const pkg = JSON.parse(readFileSync(resolve(root, 'package.json'), 'utf8'))
  for (const value of Object.values({ ...pkg.dependencies, ...pkg.devDependencies })) {
    assert(!/^(file:|link:|workspace:)/.test(value), '다른 앱의 설치 경로에 의존하면 안 됩니다.')
  }
})
