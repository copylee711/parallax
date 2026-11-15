// 各透镜与星图组件共用的小工具：配色、比例、年份、阵营声量。
import type { Topic } from '../api'
import { shortVotes } from '../lib/rng'

export const CAMP_COLORS = ['#56d4dd', '#f0883e', '#a371f7', '#e3b341']
export const KIND_NAME: Record<string, string> = { fact: '事实之争', value: '取舍不同', definition: '说法不同', prediction: '对未来的判断' }
export const KIND_NOTE: Record<string, string> = {
  fact: '可以查证：去找数据就能分出对错。',
  value: '不是谁对谁错，是看重的东西不一样。',
  definition: '双方说的不是一回事，先对齐概念。',
  prediction: '对未来的判断，时间会给答案。',
}

export const pct = (a: number) => Math.round(a * 100)
export const year = (s: number) => new Date(s * 1000).getFullYear()
export const propOf = (t: Topic, id: string) => t.propositions.find(p => p.id === id)
export const campIndex = (t: Topic, id: string) => t.camps.findIndex(c => c.id === id)
/** 某个阵营的回答拿到的赞同总数（星球大小用的就是它） */
export const campVotes = (t: Topic, id: string) => shortVotes(t.answers.filter(a => a.camp === id).reduce((s, a) => s + a.votes, 0))
/** 表态人数最多的那条共识 */
export const topConsensus = (t: Topic) => t.consensus.map(id => propOf(t, id)).filter(p => p).sort((a, b) => b!.stated_by - a!.stated_by)[0]
