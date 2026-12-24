import react from '@vitejs/plugin-react';
import { loadEnv } from 'vite';
import { defineConfig } from 'vitest/config';

export default defineConfig(({ mode }) => ({
  plugins: [react()],
  server: {
    port: 5173,
    // Stock ledger API of the center mode; same setting as the shop and admin apps.
    proxy: {
      '^/api/v1/user/products(?:[/?]|$)': 'http://127.0.0.1:' + (Number(loadEnv(mode, process.cwd(), 'OMNI_DEV_').OMNI_DEV_PRODUCT_API_PORT) || 8002),
      '/api/v1/': 'http://127.0.0.1:' + (Number(loadEnv(mode, process.cwd(), 'OMNI_DEV_').OMNI_DEV_API_PORT) || 8000),
    },
  },
  build: {
    // Rapier ships its physics engine as inline WASM (~2 MB, no dependencies): keep it in its own
    // long-term cacheable chunk. (Splitting react/three by hand broke module init order — keep it simple.)
    chunkSizeWarningLimit: 2500,
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [{ name: 'rapier-wasm', test: /node_modules[\\/]@dimforge[\\/]/ }],
        },
      },
    },
  },
  test: {
    environment: 'node',
    include: ['src/**/*.test.ts'],
  },
}));
