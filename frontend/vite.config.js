import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  publicDir: 'logistics/public',
  build: {
    rollupOptions: {
      input: {
        logistics: fileURLToPath(new URL('./index.html', import.meta.url)),
        store: fileURLToPath(new URL('./store/index.html', import.meta.url)),
      },
    },
  },
})
