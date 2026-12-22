import assert from 'node:assert/strict'
import test from 'node:test'
import vue from '@vitejs/plugin-vue'
import { createServer } from 'vite'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { createMemoryHistory, createRouter } from 'vue-router'

test('상품 정보를 받은 쇼핑몰이 초기화되어 홈을 렌더링한다', async t => {
  const server = await createServer({
    configFile: false,
    plugins: [vue()],
    optimizeDeps: { noDiscovery: true },
    server: { middlewareMode: true, watch: null, ws: false },
  })
  t.after(() => server.close())
  const { default: BeautyShop } = await server.ssrLoadModule('/src/stores/views/BeautyShop.vue')
  const { installCatalog } = await server.ssrLoadModule('/src/stores/services/catalog.js')
  installCatalog({
    categories: [
      { id: 1, parent: null, name: '스킨케어' },
      { id: 2, parent: 1, name: '토너' },
    ],
    products: [{ id: 1, category: 2, brand: '브랜드', name: '토너', price: 10000, stock: 3 }],
    links: [],
  })

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', component: BeautyShop }],
  })
  const app = createSSRApp(BeautyShop).use(router)
  await router.push('/')
  const warnings = []
  app.config.warnHandler = message => warnings.push(message)
  globalThis.window = { scrollTo() {} }
  globalThis.location = new URL('https://storefront.test/')
  t.after(() => {
    delete globalThis.window
    delete globalThis.location
  })
  const html = await renderToString(app)
  assert.deepEqual(warnings, [])
  assert.match(html, /<h1>/)
  assert.match(html, /매장 재고 찾기/)
})
