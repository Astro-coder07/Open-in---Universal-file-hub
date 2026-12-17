import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      '/analyze': 'http://127.0.0.1:8000',
      '/convert': 'http://127.0.0.1:8000',
      '/compress': 'http://127.0.0.1:8000',
      '/jobs': 'http://127.0.0.1:8000',
      '/download': 'http://127.0.0.1:8000',
      '/files': 'http://127.0.0.1:8000',
      '/ai': 'http://127.0.0.1:8000',
      '/export': 'http://127.0.0.1:8000',
      '/merge': 'http://127.0.0.1:8000',
      '/pdf': 'http://127.0.0.1:8000',
      '/images-to-pdf': 'http://127.0.0.1:8000',
      '/health': 'http://127.0.0.1:8000',
    },
  },
})
