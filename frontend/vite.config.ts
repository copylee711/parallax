import { defineConfig, loadEnv, type Plugin } from 'vite'
import vue from '@vitejs/plugin-vue'
import { viteSingleFile } from 'vite-plugin-singlefile'
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

// 离线演示版的数据快照：offline/data.json（node offline/fetch-data.mjs 生成，不进仓库）。只有 offline 模式才读，其余导出 null。
function offlineData(offline: boolean): Plugin {
  const file = fileURLToPath(new URL('./offline/data.json', import.meta.url))
  const id = 'virtual:offline-data'
  return {
    name: 'offline-data',
    resolveId: (s) => (s === id ? '\0' + id : null),
    load: (s) => (s === '\0' + id ? `export default ${offline && existsSync(file) ? readFileSync(file, 'utf8') : 'null'}` : null),
  }
}

// 开发时把 /api 转发到后端。默认本地（uv run uvicorn app.main:app --port 8000）；
// 只改前端时可以直接读线上数据：在 frontend/.env.development.local 写 PARALLAX_API=https://parallax.copylee.cn（旧名 CHENGLING_API 仍可用）
// npm run build:offline：打成单个 HTML（dist-offline/parallax-offline.html），接口走内嵌快照，断网也能演示。
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, fileURLToPath(new URL('.', import.meta.url)), ['PARALLAX_', 'CHENGLING_'])
  const target = env.PARALLAX_API || env.CHENGLING_API || 'http://127.0.0.1:8000'
  const offline = mode === 'offline'
  return {
    plugins: [vue(), offlineData(offline), ...(offline ? [viteSingleFile({ removeViteModuleLoader: true, outputFileName: 'parallax-offline.html' })] : [])],
    ...(offline ? { publicDir: false as const, build: { outDir: 'dist-offline' } } : {}),
    server: { proxy: { '/api': { target, changeOrigin: true }, '/auth': { target, changeOrigin: true } } },
  }
})
