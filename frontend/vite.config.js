import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode }) => ({
  plugins: [vue()],
  publicDir: mode === 'admin' ? false : 'public',
  build: {
    outDir: ['user', 'admin'].includes(mode) ? `dist_${mode}` : 'dist',
  },
}))
