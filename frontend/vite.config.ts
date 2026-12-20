import { defineConfig, loadEnv, type Plugin } from 'vite'
import vue from '@vitejs/plugin-vue'
import { viteSingleFile } from 'vite-plugin-singlefile'
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

// 离线演示版的数据快照：offline/data.json（node offline/fetch-data.mjs 生成，不进仓库），整份内嵌。
// 线上存档（archive 模式）只内嵌目录：议题 id 与问题、快答问题 → id；详情运行时从 /archive-data/ 按需取
// （frontend/archive-data/，offline/export-archive.py 生成，不进仓库）。其余模式导出 null。
function offlineData(mode: string): Plugin {
  const file = fileURLToPath(new URL('./offline/data.json', import.meta.url))
  const index = fileURLToPath(new URL('./archive-data/index.json', import.meta.url))
  const id = 'virtual:offline-data'
  const content = () => {
    if (mode === 'offline' && existsSync(file)) return readFileSync(file, 'utf8')
    if (mode === 'archive') {
      if (!existsSync(index)) throw new Error('缺少 archive-data/index.json：先运行 offline/export-archive.py')
      const ix = JSON.parse(readFileSync(index, 'utf8'))
      const topics = Object.fromEntries(ix.topics.map((t: { topic_id: string; question: string }) => [t.topic_id, { id: t.topic_id, question: t.question }]))
      return JSON.stringify({ archive: true, built_at: ix.built_at, topics, quickByQuestion: ix.quick })
    }
    return 'null'
  }
  return {
    name: 'offline-data',
    resolveId: (s) => (s === id ? '\0' + id : null),
    load: (s) => (s === '\0' + id ? `export default ${content()}` : null),
  }
}

// 开发时把 /api 转发到后端。默认本地（uv run uvicorn app.main:app --port 8000）；
// 只改前端时可以直接读线上数据：在 frontend/.env.development.local 写 PARALLAX_API=https://parallax.copylee.cn（旧名 CHENGLING_API 仍可用）
// npm run build:offline：打成单个 HTML（dist-offline/parallax-offline.html），接口走内嵌快照，断网也能演示。
// npm run build:archive：赛后线上存档（dist-archive/ + archive-data/），纯静态，接口走按需加载的存档数据。
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, fileURLToPath(new URL('.', import.meta.url)), ['PARALLAX_', 'CHENGLING_'])
  const target = env.PARALLAX_API || env.CHENGLING_API || 'http://127.0.0.1:8000'
  const offline = mode === 'offline'
  return {
    plugins: [vue(), offlineData(mode), ...(offline ? [viteSingleFile({ removeViteModuleLoader: true, outputFileName: 'parallax-offline.html' })] : [])],
    ...(offline ? { publicDir: false as const, build: { outDir: 'dist-offline' } } : {}),
    ...(mode === 'archive' ? { build: { outDir: 'dist-archive' } } : {}),
    server: { proxy: { '/api': { target, changeOrigin: true }, '/auth': { target, changeOrigin: true } } },
  }
})
