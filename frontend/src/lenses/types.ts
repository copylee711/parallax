// 透镜插件（规格 06 §6）：每种题型一个插件，决定结果页演示的分页与分拍、侧栏的栏目。
// 星图场景（lib/starScene.ts）与探索交互是共用的；插件只描述"讲什么、按什么顺序讲、镜头对准哪里"。
import type { Topic } from '../api'
import type { Focus, Stage } from '../lib/starScene'

// HUD 卡片按内容分类，样式各不相同（规格 05 §4）：
//   camp 派系：阵营色顶带 + 星球图标 + 三格读数；voice 观点：左侧立场色粗线 + 大引号；data 数据：虚线框、等宽读数
// 新透镜会在这里加 step（步骤）、option（选项）、aspect（方面）
export type Kind = 'camp' | 'voice' | 'data'
export const KIND_LABEL: Record<Kind, string> = { camp: 'planet · 派系', voice: 'voice · 观点', data: 'readout · 数据' }

export interface Card { kindLabel?: string; tag: string; title: string; color?: string; lines: string[]; meter?: number; kind?: Kind; metrics?: [string, string][] }
export interface Beat { ms: number; focus?: Focus; say?: string; card?: Card; voice?: string }
/** body 决定左上角标题区下面画什么：answer 答案卡、meta 结论读数、planets 星球图例、crux、time …… */
export interface Slide { label: string; title: string; stage: Stage; body: string; beats: Beat[] }

export interface DeckCtx {
  /** 刚从分析中原地切过来（开场台词不同、第一拍更长） */
  arrive: boolean
}

export interface LensPlugin {
  key: string
  /** 演示的分页；第一页的答案卡由 common.ts 统一加在最前面 */
  slides: (t: Topic, ctx: DeckCtx) => Slide[]
  /** 侧栏栏目：[键, 名称, 只在阅读视图出现] */
  tabs: [string, string, boolean?][]
  /** 星图要看的议题：可以把透镜自己的条目换成"行星"（口碑：方面当卫星），加中心天体。不给就用原议题 */
  view?: (t: Topic) => Topic
  /** 开场页最后一拍与侧栏顶部的四个读数：[数值, 标签] */
  metrics?: (t: Topic) => [string, string][]
  /** 开场页最后一拍刘看山说的话 */
  closing?: (t: Topic) => string
}
