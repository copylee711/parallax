import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath } from 'node:url'

// 开发时把 /api 转发到后端。默认本地（uv run uvicorn app.main:app --port 8000）；
// 只改前端时可以直接读线上数据：在 frontend/.env.development.local 写 PARALLAX_API=https://parallax.copylee.cn（旧名 CHENGLING_API 仍可用）
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, fileURLToPath(new URL('.', import.meta.url)), ['PARALLAX_', 'CHENGLING_'])
  const target = env.PARALLAX_API || env.CHENGLING_API || 'http://127.0.0.1:8000'
  return { plugins: [vue()], server: { proxy: { '/api': { target, changeOrigin: true }, '/auth': { target, changeOrigin: true } } } }
})
