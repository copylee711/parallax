import { tc } from './theme'
// 问题类型透镜（规格 06）。键与后端 app/pipeline/route.py 的 LENSES 一致。
// 每个透镜一个英文代号（HUD 用）、一种强调色和刘看山在分析开头说的一句话。
export type LensKey = 'debate' | 'review' | 'guide' | 'pick' | 'explain' | 'cause' | 'experience'

export interface RouteInfo {
  lens: LensKey
  name: string
  confidence: number
  low: boolean
  source: 'auto' | 'user' | 'fallback'
  by?: Record<string, [string, number]>
  applied?: LensKey   // 实际用来画图的透镜；各透镜的流水线接入前一律是 debate
}

export const LENS: Record<LensKey, { name: string; code: string; color: string; say: string }> = {
  debate: { name: '争鸣', code: 'debate', get color() { return tc('#56d4dd') }, say: '这是一道有正反两方的题，我把两颗星球都找出来。' },
  review: { name: '口碑', code: 'review', get color() { return tc('#f0c06e') }, say: '这是一道口碑题，看看大家夸什么、骂什么。' },
  guide: { name: '攻略', code: 'guide', get color() { return tc('#7ee787') }, say: '这是一道攻略题，我替你把航线画出来。' },
  pick: { name: '推荐', code: 'pick', get color() { return tc('#d2a8ff') }, say: '这是一道挑选题，看看哪些选项被推荐得最多。' },
  explain: { name: '解惑', code: 'explain', get color() { return tc('#79c0ff') }, say: '这是一道求证或科普题，先找最站得住的解释。' },
  cause: { name: '成因', code: 'cause', get color() { return tc('#ffa657') }, say: '这是一道问原因的题，看看大家把原因归到哪里。' },
  experience: { name: '经历', code: 'experience', get color() { return tc('#ff9bce') }, say: '这是一道问亲身经历的题，听听过来人怎么说。' },
}

export const lensOf = (r?: RouteInfo | null) => (r && LENS[r.lens] ? LENS[r.lens] : null)

/** 刘看山开场那句：判断出类型后说出来；透镜还没接入时如实说先按争鸣画 */
export function routeLine(r: RouteInfo | null | undefined): string | null {
  const l = lensOf(r)
  if (!r || !l) return null
  if (r.source === 'fallback') return null
  const base = r.low ? l.say.replace('这是一道', '看着像一道') : l.say
  if (r.applied && r.applied !== r.lens) return `${base.split('，')[0]}。这种画法还在造，先按正反两方画给你。`
  return base
}
