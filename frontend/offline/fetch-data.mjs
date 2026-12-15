// 离线演示版的数据：从线上把要演示的议题、热榜、快答原样拉下来，存成 offline/data.json。
// 用法：node offline/fetch-data.mjs   （在 frontend 目录下运行；会调用一次快答与对照直答，已缓存的不再计次）
// 要换演示内容，改下面三个列表后重跑，再 npm run build:offline。
import { writeFileSync } from 'node:fs'

const BASE = process.env.PARALLAX_API || 'https://parallax.copylee.cn'
// 带分析事件流的议题（可以用 ?replay 现场重放"分析中"动画）
const MAIN_TOPICS = ['t_6561db4591', 't_c6ba253e17']
// 其余要能点开的议题（热榜和精选里的会自动加进来）
const EXTRA_TOPICS = ['t_88ca362a7a', 't_2b5fc26388', 't_8f3a023714']
const QUICK_QUESTIONS = ['年轻人应该买房还是租房']

async function get(path) {
  const r = await fetch(BASE + path)
  const b = await r.json()
  if (!b.ok) throw new Error(`${path}: ${b.error?.message}`)
  return b.data
}

async function sse(path, body) {
  const r = await fetch(BASE + path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status} ${await r.text()}`)
  return r.text()
}

const out = { built_at: new Date().toISOString(), topics: {}, streams: {}, hot: null, curated: null, quick: {}, quickByQuestion: {}, zhida: {} }

out.hot = await get('/api/hot')
out.curated = await get('/api/curated')
const ids = new Set([...MAIN_TOPICS, ...EXTRA_TOPICS, ...out.hot.items.map(t => t.topic_id), ...out.curated.items.map(t => t.topic_id)])
for (const id of ids) {
  out.topics[id] = await get(`/api/topics/${id}`)
  console.log('议题', id, out.topics[id].question)
}
for (const id of MAIN_TOPICS) {
  const r = await fetch(`${BASE}/api/topics/${id}/stream?cursor=0`)
  out.streams[id] = await r.text()
  console.log('事件流', id, out.streams[id].length, '字节')
}
// 外链缩略图离线加载不了，去掉，卡片改用星图缩略
for (const t of [...out.hot.items, ...out.curated.items]) t.thumbnail = ''

for (const q of QUICK_QUESTIONS) {
  const text = await sse('/api/quick', { question: q })
  const id = text.match(/event: done\ndata: (\{.*\})/)?.[1] && JSON.parse(text.match(/event: done\ndata: (\{.*\})/)[1]).id
  if (!id) throw new Error('快答没有返回 id：' + text.slice(-300))
  out.quick[id] = await get(`/api/quick/${id}`)
  out.quickByQuestion[q] = id
  const r = await fetch(`${BASE}/api/quick/${id}/zhida`, { method: 'POST' })
  const b = await r.json()
  if (b.ok) out.zhida[id] = b.data
  console.log('快答', q, id, b.ok ? '含对照直答' : '对照直答失败：' + b.error?.message)
}

writeFileSync(new URL('./data.json', import.meta.url), JSON.stringify(out))
console.log('已写入 offline/data.json')
