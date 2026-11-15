// 透镜插件注册表与共用的开场页（规格 06 §4.1、§6）。
import type { Topic } from '../api'
import { debate } from './debate'
import type { DeckCtx, LensPlugin, Slide } from './types'

const PLUGINS: Record<string, LensPlugin> = { debate }

/** 结果实际用哪个透镜画（topic.lens）；没接入的透镜一律按争鸣 */
export const lensPlugin = (t: Topic): LensPlugin => PLUGINS[t.lens ?? 'debate'] ?? debate

/** 开场页：有答案卡就逐句给出答案，最后一拍出读数；旧结果没有答案卡时用一句话结论页 */
export function openingSlide(t: Topic, ctx: DeckCtx): Slide {
  const s = t.summary
  const hello = ctx.arrive ? '到了。星按真正的看法重新聚团……先回答你的问题。' : `我读完了 ${s.answer_count} 个回答。先回答你的问题。`
  const card = t.answer_card ?? []
  if (card.length) return {
    label: 'answer', body: 'answer', stage: { kind: 'verdict' }, title: t.question,
    beats: [
      { ms: ctx.arrive ? 4200 : 3000, say: hello },
      // 一句一拍，按句子长短给时间
      ...card.map(c => ({ ms: 2600 + c.text.length * 90 })),
      { ms: 2800, say: `${s.consensus_count} 条共识，${s.crux_count} 处真正的分歧。` },
    ],
  }
  return {
    label: 'verdict', body: 'meta', stage: { kind: 'verdict' }, title: s.one_liner || t.question,
    beats: [
      { ms: ctx.arrive ? 4600 : 3600, say: ctx.arrive ? '到了。星按真正的看法重新聚团……先说结论。' : `我读完了 ${s.answer_count} 个回答。先说结论。` },
      { ms: 2400 },
      { ms: 2800, say: `${s.consensus_count} 条共识，${s.crux_count} 处真正的分歧。` },
    ],
  }
}

export function deckSlides(t: Topic, ctx: DeckCtx): Slide[] {
  return [openingSlide(t, ctx), ...lensPlugin(t).slides(t, ctx)]
}

export type { Beat, Card, Kind, Slide } from './types'
export { KIND_LABEL } from './types'
