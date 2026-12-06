// 接口层：类型与请求。字段定义见 docs/design/01-数据契约与接口.md。
import type { LensKey, RouteInfo } from './lib/lens'

export type PropType = 'fact' | 'value' | 'definition' | 'prediction'
export type Stance = 1 | -1

export interface Summary {
  answer_count: number
  proposition_count: number
  consensus_count: number
  crux_count: number
  controversy: number
  one_liner: string
  /** 口碑透镜：整体好评率 */
  temperature?: number | null
  /** 攻略透镜：主航道的站数 */
  route_len?: number
  /** 推荐透镜：推荐里像带货的比例、推荐最多的选项 */
  ad_share?: number
  top_pick?: string | null
}

export interface Answer {
  id: string
  type: string
  title: string
  url: string
  author: string
  badge: string
  authority: number
  votes: number
  comments: number
  created_at: number
  excerpt: string
  camp: string | null
  x: number | null
  stances: Record<string, Stance>
}

export interface CampStat { stated: number; support: number; oppose: number }

export interface Proposition {
  id: string
  text: string
  type: PropType
  stated_by: number
  support: number
  oppose: number
  by_camp: Record<string, CampStat>
  bridging: number | null
  divisiveness: number | null
}

export interface Camp {
  id: string
  label: string
  size: number
  share: number
  signature: string[]
  top_answers: string[]
  /** 透镜自己给的颜色（口碑：按好评率从红到绿）；没有就用阵营色 */
  color?: string
}

export interface Source { title: string; url: string; host: string; published_at?: number }

export interface Crux {
  proposition: string
  kind: PropType
  question: string
  sides: { camp: string; stance: 'support' | 'oppose'; argument?: string; answers: string[] }[]
  check: { verdict: string; confidence: number; note: string; sources: Source[] } | null
}

export interface Band {
  label: string
  from: number | null   // "近一年"为 null
  to: number | null
  answer_count: number
  dominant: string[]
  net_support: Record<string, number>
}

export interface Prediction {
  id: string
  proposition: string
  claim: string
  made_in: string
  backers: number
  verdict: string
  note: string
  evidence: Source[]
  answers: string[]
}

export interface Coverage {
  rounds: { arm: string; returned: number; new_answers: number; new_propositions: number }[]
  discovered: number
  estimated_unseen: number | null
  saturated: boolean
  searches_used: number
}

export type Status = 'queued' | 'running' | 'done' | 'failed'

export interface Topic {
  id: string
  question: string
  status: Status
  source: string
  created_at: number
  finished_at: number
  summary: Summary
  sample_ok: boolean
  camp_strength: 'none' | 'weak' | 'clear'
  camps: Camp[]
  propositions: Proposition[]
  consensus: string[]
  cruxes: Crux[]
  timeline: { bands: Band[]; predictions: Prediction[] } | null
  coverage: Coverage
  answers: Answer[]
  notices: string[]
  partial?: boolean
  lens?: LensKey
  route?: RouteInfo
  /** 答案卡（规格 06 §4.1）：每句绑定一条聚合结果；旧结果没有 */
  answer_card?: AnswerSentence[]
  /** 各透镜的专属数据（规格 06 §6） */
  lens_data?: { review?: ReviewData; guide?: import('./lenses/guide').GuideData; pick?: import('./lenses/pick').PickData }
}

/** 口碑透镜（规格 06 §4.2）：方面 = 一条正面陈述，support 是夸、oppose 是批评 */
export interface ReviewAspect {
  id: string
  name: string
  statement: string
  stated_by: number
  support: number
  oppose: number
  rate: number | null          // 好评率；表态少于 5 个时为 null
  polarized: boolean
  mention: number
  praise: string[]             // 夸的代表回答
  criticism: string[]          // 批评的代表回答
}
export interface ReviewData {
  subject: string
  overall: string              // 整体陈述的 id（a0）
  temperature: number | null   // 整体好评率
  temperature_by_band: { label: string; from: number; to: number; answer_count: number; stated: number; rate: number }[]
  aspects: ReviewAspect[]
  main_aspect: Record<string, string>
  overall_stats: { stated_by: number; support: number; oppose: number; rate: number | null; praise: string[]; criticism: string[] }
}

export interface AnswerSentence {
  text: string
  basis: string                 // 命题 id
  kind: 'consensus' | 'crux' | 'majority' | 'split' | 'overall' | 'praise' | 'criticism'
  stated: number
  support: number
  oppose: number
  answers: string[]             // 来源回答 id
}

/** 未完成时接口只返回这几个字段 */
export interface TopicStub {
  id: string
  question: string
  status: Status
  error?: { code: string; message: string }
  partial?: undefined
}

export interface TopicItem { topic_id: string; question: string; summary: Summary; has_timeline?: boolean; headline?: { made_in: string; claim: string; verdict: string; backers: number } | null; route?: RouteInfo; day?: string }

export class ApiError extends Error {
  code: string
  constructor(code: string, message: string) { super(message); this.code = code }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, init)
  } catch {
    throw new ApiError('network', '连不上服务器，检查一下网络再试。')
  }
  let body: { ok: boolean; data?: T; error?: { code: string; message: string } }
  try {
    body = await res.json()
  } catch {
    throw new ApiError('internal', '服务器返回了看不懂的内容，请稍后再试。')
  }
  if (!body.ok) throw new ApiError(body.error?.code ?? 'internal', body.error?.message ?? '出了点问题。')
  return body.data as T
}

export const api = {
  status: () => call<{ accepting: boolean; judges: string[] }>('/api/status'),
  hot: () => call<{ date: string | null; items: TopicItem[] }>('/api/hot'),
  curated: () => call<{ items: TopicItem[] }>('/api/curated'),
  topic: (id: string) => call<Topic | TopicStub>(`/api/topics/${encodeURIComponent(id)}`),
  submit: (question: string) => call<{ topic_id: string; status: Status; cached: boolean }>('/api/topics', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question }),
  }),
  /** 你站哪边（03 §6）：只比对已算好的结果，不调模型 */
  quiz: (id: string, answers: Record<string, QuizPick>) => call<QuizResult>(`/api/topics/${encodeURIComponent(id)}/quiz`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ answers }),
  }),
}

export type QuizPick = 'support' | 'oppose' | 'unsure'
export interface QuizResult {
  camp: string | null
  camps: { id: string; label: string; closeness: number | null }[]
  compared: number
  agree_with: number | null
  agreeing: string[]
  read_next: Pick<Answer, 'id' | 'author' | 'badge' | 'url' | 'title' | 'excerpt' | 'votes' | 'camp' | 'created_at'>[]
}

export const isFull = (t: Topic | TopicStub | null): t is Topic => !!t && 'propositions' in t

/** 分析进度事件（01 §4）。EventSource 断线会自动重连并带上 Last-Event-ID，后端从断点补发。 */
export interface StreamHandlers {
  onEvent: (type: string, data: any) => void
  onConnection?: (ok: boolean) => void
}

export const EVENT_TYPES = ['stage', 'route', 'search', 'answer', 'claims', 'propositions', 'stance', 'camps', 'partial',
  'check', 'prediction', 'done', 'error'] as const

export function openStream(id: string, h: StreamHandlers): () => void {
  const es = new EventSource(`/api/topics/${encodeURIComponent(id)}/stream?cursor=0`)
  let closed = false
  const close = () => { closed = true; es.close() }
  for (const t of EVENT_TYPES) {
    es.addEventListener(t, (e) => {
      h.onConnection?.(true)
      h.onEvent(t, JSON.parse((e as MessageEvent).data))
      if (t === 'done' || (t === 'error' && JSON.parse((e as MessageEvent).data).fatal)) close()
    })
  }
  es.onopen = () => h.onConnection?.(true)
  es.onerror = () => { if (!closed) h.onConnection?.(false) }
  return close
}

export const year = (ts: number) => new Date(ts * 1000).getFullYear()
export const pct = (x: number | null | undefined) => (x == null ? '—' : Math.round(x * 100) + '%')
export const TYPE_LABEL: Record<PropType, string> = { fact: '事实', value: '价值', definition: '定义', prediction: '预测' }

// ---------------------------------------------------------------- 快答（规格 07、01 §6）
export interface QuickSource {
  id: string
  kind: 'zhihu' | 'web'
  title: string
  url: string
  author: string
  badge: string
  votes: number
  created_at: number
  site?: string
  text: string
}

export interface QuickWidget {
  id: string
  kind: string
  after: number
  [k: string]: any
}

export interface QuickDeep { suggest: boolean; lens: LensKey; reason?: string; topic_id?: string }

export interface QuickSaved {
  id: string
  question: string
  route: { lens: LensKey; name: string; confidence: number; low: boolean }
  sources: QuickSource[]
  body: string
  widgets: QuickWidget[]
  deep: QuickDeep
}

export const quickApi = {
  get: (id: string) => call<QuickSaved>(`/api/quick/${encodeURIComponent(id)}`),
  /** 对照直答（07 §6）：知乎直答对同一问题的原样回答 */
  zhida: (id: string) => call<{ content: string; model: string; cached: boolean }>(`/api/quick/${encodeURIComponent(id)}/zhida`, { method: 'POST' }),
}

/** POST /api/quick 直接返回事件流；EventSource 只支持 GET，这里用 fetch 读流自己切事件。 */
export function quickStream(question: string, onEvent: (type: string, data: any) => void,
                            signal?: AbortSignal): Promise<void> {
  return postStream('/api/quick', { question }, onEvent, signal)
}

/** 追问（01 §3、02 §I）：事件 sources / delta / widget / done / error，组件与引用写法同快答。 */
export function askStream(topicId: string, message: string, history: { role: 'user' | 'assistant'; content: string }[],
                          onEvent: (type: string, data: any) => void, signal?: AbortSignal): Promise<void> {
  return postStream(`/api/topics/${encodeURIComponent(topicId)}/ask`, { message, history }, onEvent, signal)
}

/** 快答追问（07 §5）：只依据这次快答的来源表作答，事件同深研追问。 */
export function quickAskStream(qid: string, message: string, history: { role: 'user' | 'assistant'; content: string }[],
                               onEvent: (type: string, data: any) => void, signal?: AbortSignal): Promise<void> {
  return postStream(`/api/quick/${encodeURIComponent(qid)}/ask`, { message, history }, onEvent, signal)
}

async function postStream(url: string, body: unknown, onEvent: (type: string, data: any) => void,
                          signal?: AbortSignal): Promise<void> {
  let res: Response
  try {
    res = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' },
                             body: JSON.stringify(body), signal })
  } catch (e) {
    if ((e as Error).name === 'AbortError') return
    throw new ApiError('network', '连不上服务器，检查一下网络再试。')
  }
  if (!res.ok || !res.body) {
    let msg = '出了点问题，请稍后再试。'
    let code = 'internal'
    try { const b = await res.json(); msg = b.error?.message ?? msg; code = b.error?.code ?? code } catch { /* 不是 JSON */ }
    throw new ApiError(code, msg)
  }
  const reader = res.body.getReader()
  const dec = new TextDecoder()
  let buf = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buf += dec.decode(value, { stream: true })
    let cut: number
    while ((cut = buf.indexOf('\n\n')) >= 0) {
      const block = buf.slice(0, cut)
      buf = buf.slice(cut + 2)
      const type = block.match(/^event: (.+)$/m)?.[1]
      const data = block.match(/^data: (.+)$/m)?.[1]
      if (type && data) onEvent(type, JSON.parse(data))
    }
  }
}
