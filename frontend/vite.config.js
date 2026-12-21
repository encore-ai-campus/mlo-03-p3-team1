import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode }) => ({
  plugins: [vue()],
  server: { proxy: Object.fromEntries(['/api/v1/user', '/api/v1/admin'].map(path =>
    [path, 'http://127.0.0.1:' + (Number(loadEnv(mode, process.cwd(), 'OMNI_DEV_API_PORT').OMNI_DEV_API_PORT) || 8000)])) },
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
