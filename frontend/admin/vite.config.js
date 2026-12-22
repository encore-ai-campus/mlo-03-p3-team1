import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode }) => ({
  plugins: [vue()],
  server: {
    port: 5174, strictPort: true,
    proxy: { '/api/v1/': 'http://127.0.0.1:' + (Number(loadEnv(mode, process.cwd(), 'OMNI_DEV_API_PORT').OMNI_DEV_API_PORT) || 8000) },
  },
  preview: { port: 4174, strictPort: true },
  build: { outDir: 'dist', rollupOptions: { output: { manualChunks(id) {
    if (id.endsWith('/three/build/three.core.js')) return 'three_core'
    if (id.endsWith('/three/build/three.module.js')) return 'three_renderer'
  } } } },
}))
