import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      '/analyze': 'http://127.0.0.1:8010',
      '/convert': 'http://127.0.0.1:8010',
      '/compress': 'http://127.0.0.1:8010',
      '/jobs': 'http://127.0.0.1:8010',
      '/download': 'http://127.0.0.1:8010',
      '/files': 'http://127.0.0.1:8010',
      '/ai': 'http://127.0.0.1:8010',
      '/export': 'http://127.0.0.1:8010',
      '/merge': 'http://127.0.0.1:8010',
      '/pdf': 'http://127.0.0.1:8010',
      '/images-to-pdf': 'http://127.0.0.1:8010',
      '/health': 'http://127.0.0.1:8010',
    },
  },
})
