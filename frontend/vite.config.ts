import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// Where the dev proxy sends /api. 127.0.0.1 and not localhost: on Windows localhost
// tries IPv6 first and uvicorn only listens on IPv4.
const apiTarget = process.env.API_PROXY_TARGET ?? 'http://127.0.0.1:3000'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': {
        target: apiTarget,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
  },
})
