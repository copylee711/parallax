// 分析进度的前端状态：把 SSE 事件（01 §4）折叠成界面要的样子。
import type { PropType } from '../api'
import type { RouteInfo } from './lens'

export interface StageState { state: 'wait' | 'run' | 'done'; started?: number; ended?: number }
export interface LiveAnswer { id: string; author: string; badge: string; votes: number; year: number | null; excerpt: string; band: string }
export interface Live {
  stages: Record<string, StageState>
  bands: Record<string, number>
  total: number
  answers: LiveAnswer[]
  claims: { done: number; total: number; count: number }
  props: { id: string; text: string; type: PropType }[]
  stance: { done: number; total: number }
  search: { band: string; query: string; fresh: number } | null
  quote: LiveAnswer | null
  route: RouteInfo | null
}

export const emptyLive = (): Live => ({
  stages: {}, bands: {}, total: 0, answers: [], claims: { done: 0, total: 0, count: 0 }, props: [], stance: { done: 0, total: 0 }, search: null, quote: null, route: null,
})

/** 回放历史事件时时间戳都挤在一起，用时只在实时事件上记 */
export function applyEvent(live: Live, type: string, d: any, now = Date.now()): void {
  switch (type) {
    case 'stage': {
      const s = (live.stages[d.stage] ??= { state: 'wait' })
      if (d.state === 'start') { s.state = 'run'; s.started = now } else { s.state = 'done'; s.ended = now }
      break
    }
    case 'search': {
      const band = String(d.arm).split('|')[1] ?? ''
      live.bands[band] = (live.bands[band] ?? 0) + (d.new ?? 0)
      live.total = d.total_answers ?? live.total
      live.search = { band, query: d.query ?? '', fresh: d.new ?? 0 }
      break
    }
    case 'answer':
      live.answers.push(d)
      // 引文只换赞同多的，避免一闪而过的低质量摘录
      if (!live.quote || d.votes >= (live.quote.votes ?? 0) * 0.5) live.quote = d
      if (live.answers.length > 40) live.answers.splice(0, live.answers.length - 40)
      break
    case 'claims':
      live.claims = { done: d.done, total: d.total, count: d.claim_count }
      break
    case 'propositions':
      live.props = d.items
      break
    case 'stance':
      live.stance = { done: d.done, total: d.total }
      break
    case 'route':
      live.route = d
      break
  }
}
