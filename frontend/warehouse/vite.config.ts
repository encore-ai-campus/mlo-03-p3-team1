import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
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
});
