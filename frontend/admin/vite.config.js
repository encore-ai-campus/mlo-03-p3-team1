import { fileURLToPath } from 'node:url'
import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import '../offline_store/sync_kit.mjs'

const path = relative => fileURLToPath(new URL(relative, import.meta.url))
const adminRoot = path('./')
const offlineStoreRoot = path('../offline_store')

export default defineConfig(({ mode }) => ({
  plugins: [vue()],
  resolve: { alias: { '@offline_store': offlineStoreRoot }, dedupe: ['three'] },
  server: {
    port: 5174, strictPort: true,
    fs: { allow: [adminRoot, offlineStoreRoot] },
    proxy: { '/api/v1/': 'http://127.0.0.1:' + (Number(loadEnv(mode, process.cwd(), 'OMNI_DEV_API_PORT').OMNI_DEV_API_PORT) || 8000) },
  },
  preview: { port: 4174, strictPort: true },
  build: {
    outDir: 'dist',
    rollupOptions: {
      input: { admin: path('./index.html'), offline_store: path('./assets/offline_store.html') },
      output: { manualChunks(id) {
        if (id.endsWith('/three/build/three.core.js')) return 'three_core'
        if (id.endsWith('/three/build/three.module.js')) return 'three_renderer'
      } },
    },
  },
}))
