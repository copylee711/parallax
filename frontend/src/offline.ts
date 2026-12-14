// 离线演示版（npm run build:offline，产物是一个不联网也能打开的 HTML）。
// 拦截 fetch 与 EventSource：/api 请求一律用内嵌的快照（offline/fetch-data.mjs 拉下来的线上数据）应答，
// 其余请求照常放行。只在 offline 模式下由 main.ts 加载，线上版不包含这段代码和数据。
import snapshot from 'virtual:offline-data'

type Snap = {
  topics: Record<string, any>
  streams: Record<string, string>
  hot: any
  curated: any
  quick: Record<string, any>
  quickByQuestion: Record<string, string>
  zhida: Record<string, any>
}
const data = snapshot as Snap

const OFFLINE_MSG = '离线演示版只收录了几道议题，这个操作需要联网使用线上版 parallax.copylee.cn。'
const norm = (s: string) => s.replace(/[\s\p{P}]/gu, '').toLowerCase()
const sleep = (ms: number) => new Promise(r => setTimeout(r, ms))

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
const ok = (d: unknown) => json({ ok: true, data: d })
const fail = (code: string, message: string, status = 400) => json({ ok: false, error: { code, message } }, status)

// ---------------------------------------------------------------- 你站哪边：与后端 pipeline/quiz.py 的 score 一致
function quizScore(result: any, picks: Record<string, string>) {
  const VALUE: Record<string, number> = { support: 1, oppose: -1 }
  const mine: Record<string, number> = {}
  for (const [k, v] of Object.entries(picks)) if (v in VALUE) mine[k] = VALUE[v]
  const answers: Record<string, any> = {}
  for (const a of result.answers ?? []) answers[a.id] = a
  const perAnswer: Record<string, number> = {}
  const opposite: Record<string, number> = {}
  for (const a of result.answers ?? []) {
    const st = a.stances ?? {}
    const both = Object.keys(mine).filter(p => st[p] === 1 || st[p] === -1)
    if (!both.length) continue
    const same = both.filter(p => st[p] === mine[p]).length
    perAnswer[a.id] = same / both.length
    opposite[a.id] = both.length - same
  }
  const byCamp = (result.camps ?? []).map((c: any) => {
    const vals = Object.entries(perAnswer).filter(([id]) => answers[id].camp === c.id).map(([, v]) => v)
    return { id: c.id, label: c.label || c.id, closeness: vals.length ? Math.round(vals.reduce((x, y) => x + y, 0) / vals.length * 1000) / 1000 : null }
  })
  const ranked = byCamp.filter((c: any) => c.closeness != null).sort((a: any, b: any) => b.closeness - a.closeness)
  const camp = ranked[0]?.id ?? null
  const agreeing = Object.entries(perAnswer).filter(([, v]) => v > 0.5).map(([id]) => id)
  const far = ranked.length > 1 ? ranked[ranked.length - 1].id : null
  const pool = Object.values(answers).filter((a: any) => far && a.camp === far && a.excerpt)
  pool.sort((a: any, b: any) => (opposite[b.id] ?? 0) - (opposite[a.id] ?? 0) || (b.authority ?? 0) - (a.authority ?? 0) || (b.votes ?? 0) - (a.votes ?? 0))
  const keep = ['id', 'author', 'badge', 'url', 'title', 'excerpt', 'votes', 'camp', 'created_at']
  const n = Object.keys(perAnswer).length
  return {
    camp, camps: byCamp, compared: n,
    agree_with: n ? Math.round(agreeing.length / n * 1000) / 1000 : null,
    agreeing,
    read_next: pool.slice(0, 2).map((a: any) => Object.fromEntries(keep.map(k => [k, a[k]]))),
  }
}

// ---------------------------------------------------------------- 快答：按后端 replay 的事件顺序，把正文切小段慢慢吐，看起来和现场生成一样
function quickStream(saved: any): Response {
  const enc = new TextEncoder()
  let seq = 0
  const ev = (type: string, d: unknown) => enc.encode(`id: ${++seq}\nevent: ${type}\ndata: ${JSON.stringify(d)}\n\n`)
  const body = new ReadableStream<Uint8Array>({
    async start(ctl) {
      ctl.enqueue(ev('meta', { id: saved.id, question: saved.question, cached: false }))
      await sleep(600)
      ctl.enqueue(ev('route', saved.route))
      await sleep(900)
      ctl.enqueue(ev('sources', { items: saved.sources }))
      await sleep(1200)
      const widgets = [...saved.widgets]
      let count = 0
      for (const p of String(saved.body).split('\n')) {
        for (let i = 0; i < p.length; i += 5) {
          ctl.enqueue(ev('delta', { text: p.slice(i, i + 5) }))
          await sleep(28)
        }
        ctl.enqueue(ev('delta', { text: '\n' }))
        if (p.trim()) count++
        while (widgets.length && (widgets[0].after ?? 0) <= count) {
          ctl.enqueue(ev('widget', widgets.shift()))
          await sleep(300)
        }
      }
      for (const w of widgets) ctl.enqueue(ev('widget', w))
      ctl.enqueue(ev('deep', saved.deep))
      ctl.enqueue(ev('done', { id: saved.id }))
      ctl.close()
    },
  })
  return new Response(body, { headers: { 'Content-Type': 'text/event-stream' } })
}

async function readBody(init?: RequestInit): Promise<any> {
  try { return init?.body ? JSON.parse(String(init.body)) : {} } catch { return {} }
}

async function handle(path: string, init?: RequestInit): Promise<Response> {
  const method = (init?.method ?? 'GET').toUpperCase()
  const [p] = path.split('?')
  let m: RegExpMatchArray | null

  if (p === '/api/status') return ok({ accepting: true, judges: ['jev', 'pplx'] })
  if (p === '/api/me') return ok({ user: null, tier: 'guest', limits: { deep: 5, quick: 30, ask: 40 }, used: { deep: 0, quick: 0, ask: 0 }, login: false })
  if (p === '/api/hot') return ok(data.hot)
  if (p === '/api/curated') return ok(data.curated)

  if (p === '/api/topics' && method === 'POST') {
    const q = norm(String((await readBody(init)).question ?? ''))
    const hit = Object.values(data.topics).find((t: any) => norm(t.question) === q)
    return hit ? ok({ topic_id: hit.id, status: 'done', cached: true }) : fail('offline', OFFLINE_MSG)
  }
  if ((m = p.match(/^\/api\/topics\/([\w-]+)\/stream$/))) {
    const s = data.streams[m[1]]
    return s ? new Response(s, { headers: { 'Content-Type': 'text/event-stream' } }) : fail('offline', OFFLINE_MSG, 404)
  }
  if ((m = p.match(/^\/api\/topics\/([\w-]+)\/quiz$/))) {
    const t = data.topics[m[1]]
    if (!t) return fail('not_found', OFFLINE_MSG, 404)
    const answers = (await readBody(init)).answers ?? {}
    const known = new Set((t.propositions ?? []).map((x: any) => x.id))
    const picks = Object.fromEntries(Object.entries(answers).filter(([k, v]) => known.has(k) && ['support', 'oppose', 'unsure'].includes(v as string))) as Record<string, string>
    const n = Object.keys(picks).length
    if (n < 2 || n > 8 || Object.values(picks).every(v => v === 'unsure')) return fail('bad_request', '至少对两条说法作答，并且至少表一次态。')
    return ok(quizScore(t, picks))
  }
  if ((m = p.match(/^\/api\/topics\/([\w-]+)$/))) {
    const t = data.topics[m[1]]
    return t ? ok(t) : fail('not_found', '离线演示版没有收录这个议题。', 404)
  }

  if (p === '/api/quick' && method === 'POST') {
    const q = norm(String((await readBody(init)).question ?? ''))
    const id = Object.entries(data.quickByQuestion).find(([k]) => norm(k) === q)?.[1]
    return id && data.quick[id] ? quickStream(data.quick[id]) : fail('offline', OFFLINE_MSG)
  }
  if ((m = p.match(/^\/api\/quick\/([\w-]+)\/zhida$/))) {
    const z = data.zhida[m[1]]
    if (!z) return fail('offline', OFFLINE_MSG)
    await sleep(1500)
    return ok({ ...z, cached: true })
  }
  if ((m = p.match(/^\/api\/quick\/([\w-]+)$/))) {
    const s = data.quick[m[1]]
    return s ? ok(s) : fail('not_found', '离线演示版没有收录这次快答。', 404)
  }
  // 追问、登录、激活等需要现场调用模型或账户的接口
  return fail('offline', OFFLINE_MSG)
}

/** 只实现星图页用到的部分：按存好的事件流逐条派发 */
class OfflineEventSource extends EventTarget {
  onopen: ((e: Event) => void) | null = null
  onerror: ((e: Event) => void) | null = null
  readyState = 0
  constructor(url: string) {
    super()
    const id = url.match(/\/api\/topics\/([\w-]+)\/stream/)?.[1] ?? ''
    const text = data.streams[id] ?? ''
    setTimeout(async () => {
      this.readyState = 1
      this.onopen?.(new Event('open'))
      for (const block of text.split(/\r?\n\r?\n/)) {
        if (this.readyState === 2) return
        const type = block.match(/^event: (.+)$/m)?.[1]
        const d = block.match(/^data: (.+)$/m)?.[1]
        if (type && d) this.dispatchEvent(new MessageEvent(type, { data: d }))
        await sleep(20)
      }
    }, 50)
  }
  close() { this.readyState = 2 }
}

export function install() {
  const real = window.fetch.bind(window)
  window.fetch = (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
    const path = url.startsWith('/') ? url : (() => { try { const u = new URL(url); return u.protocol.startsWith('http') && u.pathname.startsWith('/api/') ? u.pathname + u.search : null } catch { return null } })()
    if (path && (path.startsWith('/api/') || path.startsWith('/auth/'))) return handle(path, init)
    return real(input, init)
  }
  ;(window as unknown as { EventSource: unknown }).EventSource = OfflineEventSource
}
