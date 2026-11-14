// PROTOTYPE — 用完即删。RidgeMap 视觉原型的数据准备。
// 数据来自 backend/prototype_ridgemap_data.py（单模型粗判立场，不是正式流水线）。
// data.json 不进仓库；用 glob 读取，文件缺失时构建不报错
const files = import.meta.glob('./data.json', { eager: true, import: 'default' })
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const raw: any = files['./data.json'] ?? { topic: '（缺少 data.json，先运行 backend/prototype_ridgemap_data.py）', answers: [], propositions: [] }

export type Stance = 's' | 'o' | 'n'
export type Camp = 'L' | 'R'
export interface Answer {
  id: string; title: string; url: string; author: string | null; badge: string | null
  votes: number; created_at: number; band: string; excerpt: string; x: number; camp: Camp
  stances: Record<string, Stance>
}
export interface Prop {
  id: string; text: string; type: 'fact' | 'value' | 'definition' | 'prediction'
  stats: Record<Camp, { s: number; o: number; n: number }>
  net: Record<Camp, number>; bridging: number; divisiveness: number; mentions: number
  kind: 'consensus' | 'crux' | 'other'
  supportX: number // 支持者的平均位置 0..1
}

export const BANDS = ['2012-2015', '2016-2018', '2019-2020', '2021-2022', '2023-2024', 'recent']
export const BAND_LABEL: Record<string, string> = {
  '2012-2015': '2012–15', '2016-2018': '2016–18', '2019-2020': '2019–20',
  '2021-2022': '2021–22', '2023-2024': '2023–24', recent: '近一年',
}
export const TYPE_LABEL = { fact: '事实', value: '价值', definition: '定义', prediction: '预测' } as const

export const topic: string = raw.topic
export const answers: Answer[] = raw.answers as Answer[]

const props0 = (raw.propositions as Omit<Prop, 'supportX'>[]).filter(p => p.mentions >= 3)
// 原型里的粗分：分裂度高 → 分歧；其余里两方都有人支持、提及够多的取前 3 → 共识。正式阈值见规格 02。
for (const p of props0) p.kind = p.divisiveness >= 0.35 ? 'crux' : 'other'
props0
  .filter(p => p.kind === 'other' && p.mentions >= 8 && p.stats.L.s > 0 && p.stats.R.s > 0)
  .sort((a, b) => b.bridging - a.bridging)
  .slice(0, 3)
  .forEach(p => (p.kind = 'consensus'))

export const props: Prop[] = props0.map(p => {
  const sup = answers.filter(a => a.stances[p.id] === 's')
  return { ...p, supportX: sup.length ? sup.reduce((t, a) => t + a.x, 0) / sup.length : 0.5 }
})

export const campSize = { L: answers.filter(a => a.camp === 'L').length, R: answers.filter(a => a.camp === 'R').length }
export const campCenter = {
  L: answers.filter(a => a.camp === 'L').reduce((t, a) => t + a.x, 0) / campSize.L,
  R: answers.filter(a => a.camp === 'R').reduce((t, a) => t + a.x, 0) / campSize.R,
}

// 阵营名：该阵营相对另一方最偏向支持的命题（原型用，正式版由模型命名）
function campMotto(c: Camp): string {
  const o: Camp = c === 'L' ? 'R' : 'L'
  const best = [...props].sort((a, b) => (b.net[c] - b.net[o]) - (a.net[c] - a.net[o]))[0]
  return best.text
}
export const campName = { L: campMotto('L'), R: campMotto('R') }

export const supportRate = (p: Prop, c: Camp) => p.stats[c].s / Math.max(1, p.stats[c].n)
export const opposeRate = (p: Prop, c: Camp) => p.stats[c].o / Math.max(1, p.stats[c].n)
export const year = (ts: number) => new Date(ts * 1000).getFullYear()

// 可复现的伪随机（保持每次布局一致）
export function rng(seed: number) {
  return () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646
}
export function gauss(r: () => number) {
  return Math.sqrt(-2 * Math.log(r() || 1e-9)) * Math.cos(2 * Math.PI * r())
}
