import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode }) => ({
  plugins: [vue()],
  server: { proxy: { '/api/v1/user': 'http://127.0.0.1:8000' } },
  publicDir: mode === 'admin' ? false : 'public',
  build: {
    outDir: ['user', 'admin'].includes(mode) ? `dist_${mode}` : 'dist',
    rollupOptions: {
      output: {
        manualChunks(id) {
          // Cache Three.js independently of changes to the driving scene.
          if (id.endsWith('/three/build/three.core.js')) return 'three_core'
          if (id.endsWith('/three/build/three.module.js')) return 'three_renderer'
        },
      },
    },
  },
}))
