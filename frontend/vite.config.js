import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/ws': { target: 'ws://localhost:8000', ws: true },
      '/bhajans': 'http://localhost:8000',
      '/load': 'http://localhost:8000',
      '/pause': 'http://localhost:8000',
      '/advance': 'http://localhost:8000',
    }
  }
})
