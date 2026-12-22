import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode }) => ({
  plugins: [vue()],
  server: {
    port: 5173, strictPort: true,
    proxy: { '/api/v1/': 'http://127.0.0.1:' + (Number(loadEnv(mode, process.cwd(), 'OMNI_DEV_API_PORT').OMNI_DEV_API_PORT) || 8000) },
  },
  preview: { port: 4173, strictPort: true },
  build: { outDir: 'dist' },
}))
