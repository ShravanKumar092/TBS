import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
const apiTarget = process.env.API_PROXY_TARGET || 'http://127.0.0.1:8000'
const proxyTarget = { target: apiTarget, changeOrigin: true }
export default defineConfig({ plugins: [react()], server: { host: '0.0.0.0', proxy: { '/api': proxyTarget, '/health': proxyTarget } } })
