// 各透镜与星图组件共用的小工具：配色、比例、年份、阵营声量。
import { tc, bakesTheme } from '../lib/theme'
import type { Topic } from '../api'
import { shortVotes } from '../lib/rng'
bakesTheme()   // 本模块把主题色算成了常量，换主题要刷新（见 lib/theme.ts）

export const CAMP_COLORS = [tc('#56d4dd'), tc('#f0883e'), tc('#a371f7'), tc('#e3b341')]
export const KIND_NAME: Record<string, string> = { fact: '事实之争', value: '取舍不同', definition: '说法不同', prediction: '对未来的判断' }
export const KIND_NOTE: Record<string, string> = {
  fact: '可以查证：去找数据就能分出对错。',
  value: '不是谁对谁错，是看重的东西不一样。',
  definition: '双方说的不是一回事，先对齐概念。',
  prediction: '对未来的判断，时间会给答案。',
}

export const pct = (a: number) => Math.round(a * 100)
export const year = (s: number) => new Date(s * 1000).getFullYear()
export function campBasis(t: Topic): string {
  const grouped = t.camps.reduce((sum, c) => sum + c.size, 0)
  const rest = t.summary.answer_count - grouped
  return `占比按已归类的 ${grouped} 条计算` + (rest > 0 ? `，灰星为 ${rest} 条未归类回答` : '')
}
export const propOf = (t: Topic, id: string) => t.propositions.find(p => p.id === id)
export const campIndex = (t: Topic, id: string) => t.camps.findIndex(c => c.id === id)
/** 某个阵营的回答拿到的赞同总数（星球大小用的就是它） */
export const campVotes = (t: Topic, id: string) => shortVotes(t.answers.filter(a => a.camp === id).reduce((s, a) => s + a.votes, 0))
/** 近期的事（一场比赛、一条新闻）：一半以上的回答发在分析前 180 天内。这类题不讲"这些年怎么变"——
 *  早年的回答多半说的是别的比赛、别的事件，拿来对比会误导（用户反馈，2026-11-15） */
export function recentHeavy(t: Topic): boolean {
  if (!t.answers.length) return false
  const end = t.finished_at || t.created_at || Date.now() / 1000
  return t.answers.filter(a => a.created_at >= end - 180 * 86400).length / t.answers.length >= 0.5
}

/** 表态人数最多的那条共识 */
export const topConsensus = (t: Topic) => t.consensus.map(id => propOf(t, id)).filter(p => p).sort((a, b) => b!.stated_by - a!.stated_by)[0]
